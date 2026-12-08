# Export Deal Desk

A hackathon prototype that helps an Egyptian software house **price a hard-currency contract before
promising it**. It reads a client's RFP, drafts a scope with hour estimates, and shows the margin
under exchange-rate and payroll scenarios, including how much margin could fund a pay-protection pool.

> **Status:** prototype for a 2-day hackathon. Includes the Scenario Pack v1 financial tools (break-even rate, cash curve, price corridor, capacity floor, retention plan) and a web page at `/app/`. Past projects, engineers and all pricing figures are
> sample assumptions, not market data. One RFP in `data/` is a real public document (see
> `data/SOURCES.md`). The retention radar and the web front end are not built yet (see the roadmap).

**New here? Follow [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md), which walks through every step from opening VS Code.**

## The financial tools (T13 to T22)

```mermaid
flowchart LR
    H["Scoped hours<br/>low / expected / high"] --> C["Contract cost<br/>rate card + overhead per hour"]
    C --> R1["1 Break-even exchange rate<br/>and scenario grid"]
    C --> R2["2 Cash curve<br/>funding gap by client delay"]
    C --> R3["3 Price corridor<br/>floor, ceiling, bid test"]
    C --> R4["4 Capacity-aware floor"]
    C --> R5["5 Retention funding plan"]
    A["Assumptions registry<br/>label + source + date"] --> C
    R1 --> O["One call: POST /deals/analyze"]
    R2 --> O
    R3 --> O
    R4 --> O
    R5 --> O
    O --> W["Web page /app/"]
```

Every number in `data/config.json` is listed in `data/assumptions.json` with a label: **SOURCED** (public benchmark about other
companies or countries), **DERIVED** (calculated from sourced numbers), **KNOB** (a choice with no source) or **YOURS** (you changed it).
Nothing here is a fact about your agency. All money is calculated by deterministic code. AI only reads the RFP.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/deals/analyze` | One contract in, all five tools out, with the assumptions used |
| POST | `/api/v1/risk/break-even` | Break-even rate, target rate, cushion, 3x3 scenario grid |
| POST | `/api/v1/cash/curve` | Month-by-month cash, funding gap, payback month |
| POST | `/api/v1/pricing/corridor` | Floor, ceiling, target price, bid cost, minimum win probability |
| POST | `/api/v1/capacity/floor` | Idle hours, bench floor, full floor, guardrail |
| POST | `/api/v1/retention/plan` | Budget cap, break-even departures, indexation windfall share |
| POST | `/api/v1/startup/unit-economics` | Our own company: LTV, CAC, break-even customers |
| GET | `/api/v1/assumptions` | Every number with label, source and date |
| POST | `/api/v1/rfps/terms` | Find the client's budget, tender type, payment terms, validity (needs a person to confirm) |
| GET | `/app/` | The web page |

The first quote simulator endpoints (`/quotes`, `/quotes/scenarios`) still use the older flat-base model in `config.json` under `pricing`.

### Formulas in one place

- Employer cost per month = pay + 18.75% x min(pay, EGP 16,700) + other on-costs. Cost per billable hour = that / 113 hours.
- Contract cost = hours x (blended hourly labour + overhead per hour) + tools. Overhead per hour = 68.5% of labour (or monthly overhead / (engineers x billable hours)).
- Break-even rate = cost / price. Margin % = 1 - break-even rate / today's rate (when every cost is in pounds).
- Floor price = cost / ((1 - target margin) x rate). Ceiling = lowest of client budget (confirmed), hours x high market rate, past price.
- Minimum win probability = bid cost / margin. Retention budget cap = programme effect x turnover x replacement cost factor.

## What it does

```mermaid
flowchart LR
    A["Client RFP (text)"] --> S0["Cut into segments<br/>+ Chroma finds similar projects"]
    S0 --> B["Scoping<br/>AI drafts epics + hours"]
    B --> C{"Valid? cited segments exist,<br/>hour order, known projects"}
    C -- "no, retry once" --> B
    C -- yes --> D["Calibrate hours<br/>with past projects"]
    D --> E["Pricing engine<br/>plain Python, no AI"]
    E --> F["Quote: margin, retention pool,<br/>FX x payroll scenarios"]
```

The AI is used in exactly one place (drafting the scope). Money is calculated by ordinary, tested code.

## Quick start (Windows, uv)

```
uv sync
copy .env.example .env      # then fill GEMINI_API_KEY and GEMINI_MODEL
uv run pytest
uv run python -m scripts.build_index     # builds the Chroma index (downloads the model once)
uv run python -m scripts.try_scope rfp_1  # first live Gemini call
uv run uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for interactive API docs.
Without a Gemini key the scope endpoint returns a saved scope (clearly marked `cache_fallback`).

### Environment variables

| Name | Needed for | Default |
|---|---|---|
| `GEMINI_API_KEY` | Live scoping | none (saved scopes are used) |
| `GEMINI_MODEL` | Which Gemini model to call | `gemini-3.6-flash` (check the current free-tier name in Google AI Studio) |
| `RETRIEVER` | `chroma` (semantic) or `keyword` | `chroma` |
| `EMBEDDING_MODEL` | Embedding model for Chroma | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` |
| `DATA_DIR` | Where sample data lives | `./data` |

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Is the service up |
| GET | `/api/v1/defaults` | Starting values for the sliders |
| POST | `/api/v1/quotes` | Price a quote: price, FX rate, payroll increase |
| POST | `/api/v1/quotes/scenarios` | 3x3 grid: FX -10% / 0 / +10% by payroll +0% / +15% / +30% |
| POST | `/api/v1/quotes/from-hours` | Scoped hours in, labour cost, minimum price (low / expected / high) and an optional full quote out |
| POST | `/api/v1/rfps/scope` | Scope an RFP (`rfp_id` or pasted `text`), optional `use_cache` |

## How scoping works, step by step

```mermaid
sequenceDiagram
    participant U as Client (page or Swagger)
    participant R as rfps route
    participant S as scoping service
    participant C as Chroma
    participant M as Gemini
    U->>R: POST /rfps/scope {rfp_id}
    R->>S: RFP text + past projects
    S->>S: 1. cut the RFP into segments with ids
    S->>C: 2. search similar past projects (by chunk)
    C-->>S: top 3 with similarity
    S->>M: 3. prompt + JSON schema (temp 0.2)
    M-->>S: JSON scope
    S->>S: 4. validate (schema, cited segments exist, project ids known)
    alt invalid (first try)
        S->>M: 5. same prompt + the error message
        M-->>S: corrected JSON
    end
    S-->>R: scope or ScopingError
    R->>R: 6. calibrate hours, add warnings
    R-->>U: ScopeResponse (source: gemini | cache | cache_fallback)
```

If the model call fails or the scope stays invalid, the route returns the saved scope for that RFP
(source `cache_fallback`). If no saved scope exists it returns 502 or 503 with a clear message.

## From scoped hours to a minimum price (T5)

```mermaid
flowchart LR
    H["Calibrated hours<br/>low / expected / high"] --> L["x blended hourly cost<br/>(rate card)"]
    L --> C["Labour cost<br/>x (1 + payroll increase) + tools"]
    C --> M["Minimum price =<br/>cost / (1 - overhead - target margin) / fx"]
    H --> D["Duration = hours / (engineers x 40 h)<br/>or engineers = hours / (weeks x 40 h)"]
```

`data/config.json` holds a **placeholder rate card**: monthly pay per level, team mix, employer load, billable hours per
month and tools. `rate_card.confirmed` is `false` until you replace the numbers, and every response says so.
The founder still chooses the price. The tool shows the **minimum** price that reaches the target margin and warns if the
chosen price is below it, or if the margin is so high (above 60%) that the hours or rates are probably wrong.

## How a quote is priced

```mermaid
flowchart TD
    P["price in USD x EGP per USD"] --> REV["Revenue (EGP)"]
    BASE["labour base x (1 + payroll increase)"] --> COST["Total cost"]
    OVH["overhead % x revenue"] --> COST
    REV --> MAR["Margin = revenue - total cost"]
    COST --> MAR
    MAR --> SUR["Surplus above target margin"]
    SUR --> POOL["Retention pool = share x surplus"]
    POOL --> PER["Per engineer per month"]
```

Export-IT (ITIDA) support is **not** counted. It is paid after the year and depends on company size,
so it is shown only as upside. Re-check the current terms on the ITIDA site before presenting.

## Project structure

```mermaid
flowchart TB
    main["app/main.py"] --> api["app/api/ (routes)"]
    api --> svc["app/services/ (logic)"]
    api --> sch["app/schemas/ (data shapes)"]
    svc --> sch
    svc --> core["app/core/config.py (settings)"]
    svc --> data[("data/ (samples + cache)")]
```

| Path | Role |
|---|---|
| `app/main.py` | Creates the app and registers routes |
| `app/core/config.py` | Environment settings and business assumptions |
| `app/schemas/quote.py` | Quote request, result, scenario cell |
| `app/schemas/scope.py` | What the AI must return (epics, hours, confidence) |
| `app/schemas/scoping.py` | Scope request and response |
| `app/services/pricing.py` | Pricing engine and scenario grid. Accepts labour from scoped hours |
| `app/services/costing.py` | Hours to money: blended hourly cost, duration, team size, minimum price |
| `app/schemas/costing.py` | Request and response shapes for `from-hours` |
| `app/services/rfp.py` | Load an RFP safely, cut it into citable segments, resolve cited ids |
| `app/services/projects.py` | Project model, keyword similarity, calibration factor |
| `app/services/quality.py` | Checks computed in code: citation cleanup, evidence strength, adjusted confidence, coverage, team-size consistency |
| `app/services/retrieval.py` | Chroma retriever (semantic) and keyword retriever behind one interface |
| `app/services/engineers.py` | Loads the sample engineers for the radar |
| `app/services/llm.py` | Gemini behind a small interface |
| `app/services/scoping.py` | Prompt, validation, retry, saved scopes |
| `app/api/quotes.py`, `app/api/rfps.py`, `app/api/finance.py` | HTTP routes |
| `app/services/risk.py`, `cash.py`, `corridor.py`, `capacity.py`, `retention.py`, `startup.py` | The financial engines |
| `app/services/deals.py` | Orchestrator: runs every engine for one contract |
| `app/services/assumptions.py` | Registry of labelled, sourced assumptions |
| `app/services/extraction.py` | Finds budget and terms in an RFP, verified word for word |
| `app/static/index.html` | The web page |
| `scripts/` | `build_index.py` (build Chroma index), `try_scope.py` (live scoping from the terminal) |
| `docs/GETTING_STARTED.md` | Step-by-step setup from opening VS Code |
| `tests/` | 221 tests (hand-calculated pricing, scoping with a fake model, Chroma with a fake embedding, quality checks) |
| `data/` | Sample RFPs, past projects, engineers, config, saved scopes |

## Data files

| File | Notes |
|---|---|
| `data/rfp_real_challengegov.txt` | **Real** public RFQ (GSA, Challenge.gov platform, CC0). Source and license in `data/SOURCES.md` |
| `data/rfp_1.txt`, `rfp_2.txt` | Fictional RFPs written for the demo |
| `data/past_projects.json` | 12 **sample** projects. 9 are `train` (indexed in Chroma, used for calibration), 3 are `test` (held out for the accuracy check). Replace with real history when you can |
| `data/engineers.json` | 10 **sample** engineers for the retention radar (not built yet) |
| `data/config.json` | The values the engines use (Scenario Pack v1). Confirm before presenting |
| `data/assumptions.json` | Label, source and date for every value in `config.json` |
| `data/cache/scope_rfp_*.json` | **Hand-written** fallback scopes, not model output. Replace them with `try_scope --save` |
| `data/chroma/` | The vector index. Generated, git-ignored |

## What the scope response checks for you

| Field | Meaning |
|---|---|
| `adjusted_confidence` | The model's confidence, capped when similar past projects are weak and lowered when hour ranges are very wide. `needs_senior_review` uses this number |
| `evidence_strength` | `strong` (similarity 0.50 or more), `weak` (0.35 to 0.50), `none`, or `unknown` for keyword search. **Thresholds are provisional**, tuned on two examples |
| `citations` | Every cited segment id with its first words, so a reader can check each citation |
| `coverage` | How many requirement segments are cited and the longest ones that are not. Administrative text will appear here, so read it as a prompt for questions, not as an error |
| `implied_engineers` | Calibrated hours divided by (duration weeks x hours per engineer-week). If it differs a lot from `engineers` in `config.json`, a warning is added. Hours, duration and team size must agree before pricing is trustworthy |
| `calibrated_range` | Optimistic, expected and pessimistic hour totals (each x the calibration factor). Send them to `from-hours` for a price range |
| `warnings` | Retries, dropped heading citations, weak evidence, team-size mismatch, fallback reasons, stale saved scopes |

### Saved scopes are tied to the exact RFP text

Citations are segment ids (`S44`, `3.2`). If the RFP file or the way it is cut changes, the ids point elsewhere. Each saved scope therefore carries a
`_segmentation` fingerprint. A mismatch means the saved scope is **not shown** and a warning explains why; a missing fingerprint shows it with a warning.
Re-save with `uv run python -m scripts.try_scope <rfp_id> --save`.
HTML in an RFP is removed before cutting, and HTML tables are replaced by one line (`[Table omitted: N rows]`).

## Design decisions

- **Decimal for money.** No floating-point drift, so tests can compare exact amounts.
- **No AI in the pricing.** Margins must be reproducible and checkable.
- **Validate the model in our own code.** The schema alone cannot check that a cited clause exists in the RFP, so `validate_scope` does.
- **Hold out test projects.** The model never sees them, so the later accuracy check is honest.
- **Chroma for similar-project search.** A multilingual embedding model finds projects by meaning (and works for Arabic). Long RFPs are searched chunk by chunk, because small embedding models read only about 128 tokens. Test projects are never indexed.
- **Segments instead of trusting RFP numbering.** Real RFPs are messy, so every RFP is cut into segments with ids and the model must cite them.
- **Model and retriever behind interfaces.** Tests use a fake model and a fake embedding, and the demo can use saved scopes. If Chroma cannot start, keyword search is used and a warning is returned.

## Known limitations

- Live Gemini calls are **not covered by automated tests** (they use a fake). Run one real call and check the output.
- The Chroma path is tested with a fake word-hashing embedding. The real multilingual model is **not** covered by automated tests, so run `build_index` once and check the matches.
- Past projects and engineers are sample data. The effort numbers in public research datasets (Desharnais, China, Maxwell) have no descriptions or estimates, so they cannot replace them.
- Payroll is one base amount, not per-person salaries.
- Retention radar, front end connection and approval step are not built yet.

