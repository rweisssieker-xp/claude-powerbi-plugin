---
name: powerbi-autonomous-exception-management
description: "Turns Power BI planning deviations into managed exceptions with type, severity, owner hint, status, escalation, and closure evidence (revenue gaps, risky backlog, infeasible targets, biased models, sparse segments). Use when someone asks for \"exception management\", \"Planungsabweichungen managen\", \"Ausnahmen mit Owner\", or \"track forecast exceptions\"."
disable-model-invocation: true
---

# Power BI Autonomous Exception Management

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-autonomous-exception-management/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when every planning deviation should become a traceable exception rather than a dashboard comment.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" exceptions --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --target budget --output-directory "<out>"
   ```
3. **Read the outputs.** `exceptions.csv` is deduplicated by month, customer, product and type, sorted by severity, with `exception_id`, `revenue_impact`, `owner_hint`, `status` (`open`), `next_action`, `evidence`, `escalation` and `closure_evidence`. Types the engine detects: `budget_gap`/`roll_gap` (per segment over the horizon and per month), `backlog_at_risk`, `delivery_risk`, `sparse_segment`, `target_infeasible`, `model_biased`, `data_quality_blocker`, `human_override_required`.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Exception types

- `budget_gap`
- `roll_gap`
- `backlog_at_risk`
- `delivery_risk`
- `model_biased`
- `sparse_segment`
- `target_infeasible`
- `human_override_required`
- `data_quality_blocker`

## Method (what the engine computes; add the judgement)

1. Detect exceptions from forecast, quality, scenario, constraint, and action outputs.
2. Deduplicate by month, customer, product, issue type, and root cause.
3. Assign severity from revenue impact, confidence, urgency, and controllability.
4. Suggest owner hints from customer hierarchy, sales group, product line, or region.
5. Track status and closure evidence.

## Required outputs

- `exception_id`
- `forecast_month`
- `exception_type`
- `customer`
- `product`
- `revenue_impact`
- `severity`
- `owner_hint`
- `status`
- `next_action`
- `evidence`

## Guardrails

- Every severe exception needs an action, owner hint, or explicit reason to defer.
- Do not close exceptions automatically without actuals, owner response, or rule-based evidence.
