---
name: powerbi-planning-memory
description: "Stores and reuses Power BI planning memory across cycles: forecast versions, assumptions, actions, overrides, actuals, error causes, and learning signals in append-only form. Use when someone asks to \"remember planning assumptions\", \"Planungsgedächtnis\", \"compare with last cycle\", or \"learn from past forecasts\"."
disable-model-invocation: true
---

# Power BI Planning Memory

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-planning-memory/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill when the planning engine needs memory across forecast cycles.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" memory --store "<memory folder>" --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --run-name 2026-06 --assumption target=budget
   ```
   Then, once actuals for earlier forecast months exist: `memory --store "<memory folder>" --learn --detail "<latest>/ai-forecast-detail.csv"` for segment lessons, and `memory --store "<memory folder>" --compare` for what changed between the last two runs. Ask where the memory folder should live; default to a `planning-memory` folder next to the forecast outputs.
3. **Read the outputs.** `planning-memory.jsonl` is append-only: one record per assumption, per segment forecast and per model-quality event, each with `memory_id`, `event_type`, `as_of_date`, `forecast_month`, `grain`, `entity_key`, `signal`, `impact`, `lesson` and `source_artifact`. `memory-lessons.csv` names segments that are consistently optimistic, pessimistic or calibrated.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Memory records

- forecast run
- scenario assumption
- generated action
- human override
- owner response
- actual outcome
- model quality event
- data quality issue
- segment lesson

## Method (what the engine computes; add the judgement)

1. Preserve every planning run with timestamp, as-of date, horizon, grain, and input paths.
2. Store assumptions separately from outputs.
3. Link actions and overrides to later actuals.
4. Generate lessons:
   - segment is consistently optimistic
   - customer converts late
   - product line is supply constrained
   - roll forecast is better than AI
   - human override improved the result
5. Feed lessons into trust, readiness, and scenario generation.

## Required outputs

- `memory_id`
- `event_type`
- `as_of_date`
- `forecast_month`
- `grain`
- `entity_key`
- `signal`
- `impact`
- `lesson`
- `source_artifact`

## Guardrails

- Keep planning memory local-first unless the user explicitly provides an approved storage path or governance workflow.
- Keep memory append-only unless the user explicitly asks to clean it.
- Store personal or owner-level data only when it is necessary and governance allows it.
- Do not write secrets, tokens, credentials, or private contact details into planning memory.
