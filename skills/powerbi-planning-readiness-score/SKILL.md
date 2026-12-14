---
name: powerbi-planning-readiness-score
description: "Scores whether a Power BI model and forecast pipeline are ready for autonomous planning: data quality, backlog snapshots, order-to-invoice matching, accuracy, bias, granularity, constraints, overrides, and action tracking. Use when someone asks \"are we ready for AI planning\", \"Planungsreife\", or \"readiness score\"."
disable-model-invocation: true
---

# Power BI Planning Readiness Score

> **Plugin folder:** this skill sits in `<plugin>/skills/powerbi-planning-readiness-score/`. Commands below use `$PLUGIN_ROOT`: the plugin folder two levels above this skill's folder. Set it at the start of every shell command, for example `PLUGIN_ROOT="$(cd "<this skill's folder>/../.." && pwd)"; python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" …`.

Use this skill before allowing autonomous planning to drive decisions.

## Run the engine

Compute every number with the planning engine; do not estimate figures by hand.

1. **Forecast first.** The engine reads `ai-forecast-detail.csv` and `ai-forecast-model-quality.csv` from a `powerbi-forecast` run. If the user has none yet, run the forecast as described in `$PLUGIN_ROOT/skills/powerbi-forecast/SKILL.md` (with `--backtest`, so model quality exists), then continue.
2. **Run:**
   ```bash
   python3 -I "$PLUGIN_ROOT/scripts/support/powerbi_planning.py" readiness --input "<rows.json>" --detail "<forecast>/ai-forecast-detail.csv" --quality "<forecast>/ai-forecast-model-quality.csv" --output-directory "<out>"
   ```
   Add `--constraints <json>`, `--overrides <csv>`, `--actions <csv>` and `--store <memory folder>` when the user has them: each one raises its dimension.
3. **Read the outputs.** `readiness.csv` scores the ten dimensions 0-100 with `status`, `evidence`, `blocker` and `recommended_next_step`; the JSON summary has `readinessScore`, `level` (`manual_only`, `assisted`, `controlled_autonomy`, `autonomous_ready`), `blockers` and `nextBestImprovement`. The engine never returns `autonomous_ready` without backtests and backlog snapshots.
4. **Report** in the user's language with the fields listed under the required outputs below, and add the judgement the engine cannot make (context, plausibility, what the user knows that the data does not). Keep engine numbers and your own assumptions apart.

## Score dimensions

- data completeness
- order-to-invoice matching
- backlog snapshot availability
- forecast backtest quality
- bias control
- grain coverage
- constraint coverage
- human override tracking
- action tracking
- planning memory

## Method (what the engine computes; add the judgement)

1. Inspect available model fields, forecast CSVs, quality outputs, and memory/action files.
2. Score each dimension from 0 to 100.
3. Assign overall readiness:
   - `manual_only`: 0-39
   - `assisted`: 40-59
   - `controlled_autonomy`: 60-79
   - `autonomous_ready`: 80-100
4. List blockers and the next highest-leverage improvement.

## Required outputs

- `dimension`
- `score`
- `status`
- `evidence`
- `blocker`
- `recommended_next_step`

## Guardrails

- Do not mark autonomous-ready without historical backtests and snapshot coverage.
- Penalize missing constraints even when the revenue forecast looks accurate.
