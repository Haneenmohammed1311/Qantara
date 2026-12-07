import pytest

from app.services.rfp import (
    RfpNotFound, extract_clauses, load_rfp, render_segments, resolve_ref, segment_rfp,
    segmentation_fingerprint, strip_html,
)
from tests.conftest import DATA


def test_load_existing_rfp():
    assert "Al Noor Home Goods" in load_rfp("rfp_1", DATA)


@pytest.mark.parametrize("bad", ["../config", "rfp_1.txt", "RFP_1", "", "a/b", "missing"])
def test_unsafe_or_unknown_ids_rejected(bad):
    with pytest.raises(RfpNotFound):
        load_rfp(bad, DATA)


def test_numbered_clauses_keep_their_numbers():
    ids = extract_clauses(load_rfp("rfp_1", DATA))
    assert {"3", "3.2", "4.1", "5.3", "6.1", "8.1"} <= ids
    assert "9.9" not in ids


def test_unnumbered_text_gets_s_ids():
    segs = segment_rfp("Intro paragraph about the project.\n\nSecond paragraph with more detail.\n\n2.1 A numbered one")
    assert [s.id for s in segs] == ["S1", "S2", "2.1"]


def test_markdown_headings_and_bold_numbers():
    text = "# **1.0** Instructions\nDo this.\n\n## 3.1 Baseline Requirements\nThe system shall work."
    assert [s.id for s in segment_rfp(text)] == ["1.0", "3.1"]


def test_restarted_numbering_does_not_reuse_ids():
    segs = segment_rfp("1. First list item\n2. Second\n\nSome text.\n\n1. Another list starts again")
    ids = [s.id for s in segs]
    assert len(ids) == len(set(ids))


def test_continuation_lines_join_their_segment():
    segs = segment_rfp("3.2 Shoppers can search\nin Arabic and English\n\n3.3 Product pages")
    assert segs[0].text == "3.2 Shoppers can search in Arabic and English"


@pytest.mark.parametrize(
    "ref,expected",
    [("3.2", "3.2"), ("[3.2]", "3.2"), ("RFP clause 3.2", "3.2"), ("s5", "S5"), ("Section 9.9", None), ("none", None)],
)
def test_resolve_ref(ref, expected):
    assert resolve_ref(ref, {"3.2", "S5", "4.1"}) == expected


def test_render_segments_shows_ids():
    out = render_segments(segment_rfp("3.2 Search\n\n3.3 Pages"))
    assert out.splitlines() == ["[3.2] 3.2 Search", "[3.3] 3.3 Pages"]


def test_real_public_rfq_is_segmented():
    """A real US government RFQ (CC0) in markdown, nothing like our tidy samples."""
    text = load_rfp("rfp_real_challengegov", DATA)
    segs = segment_rfp(text)
    ids = {s.id for s in segs}
    assert len(segs) > 50
    assert {"1.0", "3.0", "3.1", "3.2", "4.0", "5.0"} <= ids
    assert len(ids) == len(segs)


def test_html_tags_are_removed_and_entities_decoded():
    assert strip_html("<p>Fast &amp; secure</p><p>Second</p>").split() == ["Fast", "&", "secure", "Second"]


def test_html_tables_become_a_one_line_marker():
    out = strip_html("Before\n<table><tr><td>a</td></tr><tr><td>b</td></tr></table>\nAfter")
    assert "[Table omitted: 2 rows]" in out and "<td>" not in out


def test_plain_text_with_a_less_than_sign_is_untouched():
    assert strip_html("Latency must be < 3 seconds and > 1 second") == "Latency must be < 3 seconds and > 1 second"


def test_blockquote_markers_are_removed():
    segs = segment_rfp("17. > Requires two-factor\n> authentication for admins.")
    assert segs[0].text == "17. Requires two-factor authentication for admins."


def test_real_rfq_has_no_html_left():
    segs = segment_rfp(load_rfp("rfp_real_challengegov", DATA))
    assert not any("<table" in s.text or "<span" in s.text for s in segs)


def test_fingerprint_changes_when_the_cut_changes():
    a = segmentation_fingerprint(segment_rfp("1. One\n\n2. Two"))
    assert a == segmentation_fingerprint(segment_rfp("1. One\n\n2. Two"))
    assert a != segmentation_fingerprint(segment_rfp("1. One\n\n2. Two changed"))
