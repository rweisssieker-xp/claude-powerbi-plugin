# Planning engine

`scripts/support/powerbi_planning.py` turns the output of the AI forecast (`powerbi_ai_forecast.py` or `Invoke-PowerBIAIForecast.ps1`) into planning answers. Twelve planning skills call it, so every figure they report is computed, not estimated. It uses the Python standard library only.

```bash
python3 -I scripts/support/powerbi_ai_forecast.py --input examples/planning/sales-history.json \
  --output-directory out/fc --as-of-date 2026-05-31 --forecast-year 2026 --start-month 5 --end-month 12 --backtest
python3 -I scripts/support/powerbi_planning.py war-room --detail out/fc/ai-forecast-detail.csv \
  --quality out/fc/ai-forecast-model-quality.csv --output-directory out/plan
```

Every command writes `<command>.csv` (semicolon, UTF-8 with BOM, opens in German Excel) and `<command>.json` and prints a JSON summary.

| Command | Skill | What it computes |
|---|---|---|
| `goal-seek` | powerbi-goal-seeking-planning | gap to budget, roll or a fixed target per month; split into backlog not yet expected to convert and new demand; required conversion and demand uplift; feasibility `achievable`, `stretch`, `unlikely`, `not_supported_by_data` |
| `constraints` | powerbi-constraint-aware-planning | unconstrained vs constrained forecast; revenue blocked per customer/product/month; binding constraints; constraint classes still `unknown` |
| `counterfactual` | powerbi-causal-counterfactual-forecasting | six standard drivers or your own scenarios (conversion, demand, price, delivery slip, prior-year demand, excluding low-confidence segments), each with revenue impact per month; confidence `hypothesis` |
| `rescue` | powerbi-revenue-rescue-mode | ranked actions `accelerate`, `validate`, `recover`, `substitute`, `de-risk` with impact score = revenue x probability x confidence weight x urgency weight; pull-forward vs new demand |
| `exceptions` | powerbi-autonomous-exception-management | deduplicated exceptions with severity, owner hint, escalation, next action and closure evidence |
| `trust` | powerbi-forecast-trust-market | WAPE, bias, hit rate, lift vs AI and roll, directional accuracy, confidence calibration and trust score per source |
| `readiness` | powerbi-planning-readiness-score | ten readiness dimensions, level `manual_only` to `autonomous_ready`, blockers and next best improvement |
| `memory` | powerbi-planning-memory | append-only planning memory (`--compare` two runs, `--learn` segment lessons from actuals) |
| `council` | powerbi-autonomous-forecast-agents | five rule-based agents and an arbitrator: consensus, dissent, decision `replace_roll`, `confirm_roll`, `challenge_roll`, `annotate_only` |
| `governance` | powerbi-self-healing-forecast-governance | trust state per horizon (`trusted`, `challenge`, `advisory_only`, `biased`, `blocked`, `needs_snapshot_data`) and the safe baseline |
| `war-room` | powerbi-forecast-war-room | action list plus executive views: headline, month status, deltas, backlog at risk, rescue board, dissent, model quality, scenarios |
| `loop` | powerbi-autonomous-planning-loop | one immutable run folder per cycle: readiness gate, governance, gap detection, simulation, decisions, actions, exceptions, learning; appends to `planning-run-log.csv` |

## Input files

- **Forecast detail** (`ai-forecast-detail.csv`): one row per customer/product/month from the forecast engine.
- **Model quality** (`ai-forecast-model-quality.csv`): from a `--backtest` run. The backtest hides every actual after the simulated as-of month and only scores closed months.
- **Constraints** (JSON list): `{"name", "type": delivery|inventory|capacity|commercial|customer|sales, "dimension": total|month|customer|product|segment, "key", "month", "max_revenue", "resolution"}`.
- **Scenarios** (JSON list): `{"name", "driver_type", "backlog_conversion_delta", "demand_pct", "price_pct", "delivery_slip_months", "demand_from_history", "exclude_confidence", "filter": {"customer": "..."}}`.
- **Overrides** (CSV/JSON): `source` or `role`, `forecast`, `actual`, optional `ai_forecast`, `roll_forecast`, `confidence`, `reason_code`, `segment`, `forecast_month`.

## Limits

- Driver impacts are sensitivities of the forecast engine, not proven causal effects.
- Rescue probabilities are planning defaults; replace them with your own win rates when you have them.
- The council agents are fixed rules over the forecast, not separate models; their value is that dissent stays visible.
- The engine never writes to a Power BI model or a PBIX file.

`examples/planning/sales-history.json` is a synthetic three-year history (4 customer groups x 3 product lines, budget, roll forecast and open backlog) for trying every command.
