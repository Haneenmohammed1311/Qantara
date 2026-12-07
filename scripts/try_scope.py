"""Run the live scoping flow from the terminal, without starting the server.

Run:  uv run python -m scripts.try_scope rfp_1
      uv run python -m scripts.try_scope rfp_1 --save    (also overwrite the saved fallback scope)
"""
from __future__ import annotations

import argparse
import json
import sys

from app.core.config import get_pricing_config, get_settings
from app.services.llm import GeminiClient
from decimal import Decimal

from app.schemas.costing import HoursQuoteRequest
from app.services.costing import quote_from_hours
from app.services.projects import calibration_factor, load_projects
from app.services.quality import analyze
from app.services.retrieval import make_retriever
from app.services.rfp import load_rfp, segment_rfp, segmentation_fingerprint
from app.services.scoping import scope_rfp


def main() -> None:
    parser = argparse.ArgumentParser(description="Scope an RFP with Gemini")
    parser.add_argument("rfp_id")
    parser.add_argument("--save", action="store_true", help="save the result as data/cache/scope_<id>.json")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set. Put it in the .env file.")

    projects = load_projects(settings.data_dir / "past_projects.json")
    bundle = make_retriever(settings.retriever, projects, settings.chroma_dir, settings.embedding_model)
    for warning in bundle.warnings:
        print("WARNING:", warning)

    text = load_rfp(args.rfp_id, settings.data_dir)
    llm = GeminiClient(settings.gemini_api_key, settings.gemini_model)
    outcome = scope_rfp(text, llm, projects, bundle.retriever)

    scope = outcome.scope
    cfg = get_pricing_config()
    factor = calibration_factor(projects)
    calibrated = round(scope.total_expected_hours * factor, 1)
    segments = segment_rfp(text)
    info = analyze(scope, segments, outcome.similar, bundle.retriever.kind, calibrated,
                   cfg.engineers, float(cfg.hours_per_engineer_week))

    print(f"\nAttempts: {outcome.attempts}   Model confidence: {scope.confidence}   "
          f"Adjusted confidence: {info.adjusted_confidence}   Evidence: {info.evidence}")
    print(f"Duration (model): {scope.duration_weeks} weeks   Implied engineers: {info.implied_engineers} "
          f"(pricing assumes {cfg.engineers})")
    print("Similar projects:", ", ".join(f"{p.id} ({s:.2f})" for p, s in outcome.similar) or "none")

    print(f"\n{'Item':46} {'O/M/P':14} Expected")
    for e in scope.epics:
        print(f"{e.title[:45]:46} {e.hours_optimistic}/{e.hours_likely}/{e.hours_pessimistic:<8} {e.expected_hours}")
        for ref in e.rfp_clause_refs[:3]:
            print(f"     [{ref}] {info.citations.get(ref, '')}")
        if len(e.rfp_clause_refs) > 3:
            print(f"     ... and {len(e.rfp_clause_refs) - 3} more citations")
    print(f"\nTotal expected: {scope.total_expected_hours} h   Calibrated x{factor}: {calibrated} h")

    low = sum(e.hours_optimistic for e in scope.epics) * factor
    high = sum(e.hours_pessimistic for e in scope.epics) * factor
    cost = quote_from_hours(
        HoursQuoteRequest(hours=Decimal(str(calibrated)), hours_low=Decimal(str(round(low, 1))),
                          hours_high=Decimal(str(round(high, 1)))), cfg)
    mp = cost.minimum_price_usd
    print(f"\nHours range (calibrated): {round(low)} / {calibrated} / {round(high)}   "
          f"Team of {cost.engineers} needs {cost.duration_weeks} weeks")
    print(f"Labour cost at {cost.blended_hourly_cost_egp} EGP/h: {cost.labour_cost_egp} EGP (rate card confirmed: {cost.rate_card_confirmed})")
    print(f"Minimum price for a {int(cfg.target_margin * 100)}% margin at {cost.fx_rate} EGP/USD: "
          f"USD {mp.low} / {mp.expected} / {mp.high}   (low / expected / high)")

    print("\nAssumptions:")
    for a in scope.assumptions:
        print("  -", a)
    print("Risks:")
    for r in scope.risks:
        print("  -", r)

    cov = info.coverage
    print(f"\nCoverage: {cov['cited_segments']} of {cov['content_segments']} content segments are cited.")
    print("Longest segments no item cites (may be administrative text):")
    for u in cov["uncited_preview"][:5]:
        print(f"  [{u['id']}] {u['snippet']}")

    for note in outcome.notes + info.warnings:
        print("NOTE:", note)

    if args.save:
        path = settings.data_dir / "cache" / f"scope_{args.rfp_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(scope.model_dump_json())
        data.pop("total_expected_hours", None)
        for epic in data["epics"]:
            epic.pop("expected_hours", None)
        data["_segmentation"] = segmentation_fingerprint(segments)  # ties the citations to this exact cut of the RFP
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Saved", path)


if __name__ == "__main__":
    main()
