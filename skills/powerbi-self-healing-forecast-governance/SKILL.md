---
name: powerbi-self-healing-forecast-governance
description: "Applies self-healing governance to Power BI forecasts: demotes biased models, routes to safer baselines, raises data-quality blockers, and blocks low-quality autonomous recommendations. Use when someone asks for \"forecast governance\", \"Modell automatisch herabstufen\", \"bias guardrails\", or \"safe baseline\"."
disable-model-invocation: true
---

# Power BI Self-Healing Forecast Governance

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-self-healing-forecast-governance/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the planning engine must know when not to trust itself.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" governance --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --output-directory "<out>"
   ```
3. **Read the outputs.** `governance.csv` has one row per horizon and segment with `ai_wape`, `baseline_wape`, `bias`, `trust_state` (`trusted`, `challenge`, `advisory_only`, `biased`, `blocked`, `needs_snapshot_data`), `governance_action` and `reason`. The JSON summary says whether autonomous recommendations are `allowed`, need `human_review` or are `blocked`, and which baseline is safe.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Trust states

- `trusted`: model can drive planning.
- `challenge`: model can challenge roll or budget but needs review.
- `advisory_only`: model is informative but should not replace baseline.
- `blocked`: data or quality issue prevents autonomous recommendation.
- `needs_snapshot_data`: historical as-of state is missing.
- `biased`: backtest bias exceeds tolerance.

## Method (what the engine computes; add the judgement)

1. Read quality metrics by horizon and segment.
2. Compare AI WAPE and bias against roll forecast and accepted tolerances.
3. Assign trust state by horizon, segment, customer, and product where possible.
4. Route planning:
   - trusted: use AI as primary input
   - challenge: show AI and baseline side by side
   - advisory_only: annotate only
   - blocked: require data fix or human review
5. Emit governance events so later runs can learn from demotions.

## Required outputs

- `forecast_month`
- `horizon_months`
- `segment`
- `ai_wape`
- `baseline_wape`
- `bias`
- `trust_state`
- `governance_action`
- `reason`

## Guardrails

- Do not improve apparent accuracy by hiding hard segments.
- Prefer a safer baseline when AI is worse than roll forecast.
