---
name: powerbi-revenue-rescue-mode
description: "Turns Power BI forecast gaps into ranked rescue actions: backlog acceleration, customer activation, product substitution, delivery escalation, with impact, probability, owner, and deadline. Use when someone asks for \"revenue rescue\", \"Umsatzlücke schließen\", \"Maßnahmen gegen den Gap\", or \"rescue board\"."
disable-model-invocation: true
---

# Power BI Revenue Rescue Mode

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-revenue-rescue-mode/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the user asks how to close a forecast gap, secure the month, rescue revenue, or convert forecast findings into actions.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" rescue --detail "<forecast>/ai-forecast-detail.csv" --target budget --top 15 --output-directory "<out>"
   ```
   Use `--target roll` to close the gap to the roll forecast.
3. **Read the outputs.** `rescue.csv` ranks actions (`accelerate`, `validate`, `recover`, `substitute`, `de-risk`) by `impact_score` = expected revenue x probability x confidence weight x urgency weight, with `revenue_source` (`pull_forward` vs `new_demand`), `deadline`, `owner_hint`, `reason`, `next_action`, `risk_flag` (`exploratory` for sparse segments) and `side_effect_warning` (margin, delivery). The JSON summary gives the gap, the expected recovery and its coverage of the gap.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Method (what the engine computes; add the judgement)

1. Identify the gap by month:
   - budget gap
   - roll gap
   - prior-year gap
   - AI forecast confidence
2. Split the gap into action classes:
   - **accelerate**: open backlog likely billable if delivery or admin blockers are solved
   - **validate**: material customer/product deltas where human sales input is needed
   - **recover**: segments below seasonal or roll expectation with enough history
   - **substitute**: alternative products or customers can offset risk
   - **de-risk**: low-confidence, biased, or sparse segments should not carry the plan
3. Rank actions by expected impact, probability, owner, and deadline.
4. Produce a rescue board that can be imported into Power BI or used as a sales operations action list.

## Action scoring

Use a simple score unless a better calibrated model exists:

`impact_score = expected_revenue * confidence_weight * urgency_weight`

Confidence weights:

- high: 1.00
- medium: 0.70
- low: 0.35

Urgency weights:

- current month: 1.25
- next month: 1.00
- month +2: 0.80

## Required outputs

- `forecast_month`
- `action_type`
- `customer`
- `product`
- `expected_revenue_impact`
- `probability`
- `deadline`
- `owner_hint`
- `reason`
- `next_action`
- `risk_flag`

## Guardrails

- Never recommend actions on segments with no evidence unless marked as `exploratory`.
- Distinguish revenue that can be pulled forward from revenue that requires new demand.
- Flag actions that may improve revenue but harm margin, cash, or delivery reliability.
