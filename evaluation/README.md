# Fixed diagnostic references

These cases were authored for evaluation, not training. Expectations are proposed
by an AI agent and are manually checkable, not claimed to be human-verified gold.
They include known failures; they are a diagnostic suite, not a random population
sample or a second model-selection dataset.

`reference_manifest.json` hashes the three definitions before the evaluator runs.
The evaluator refuses modified definitions. Preserve this version if a reference
needs correction; document corrections and introduce a separately versioned suite,
rather than removing failed cases or changing labels to fit observed outputs.

```powershell
# Already frozen in this snapshot. The same command is idempotent if unchanged.
.\.venv\Scripts\python.exe scripts/evaluate_submission.py --freeze-references
.\.venv\Scripts\python.exe scripts/evaluate_submission.py
```

`entity_cases.json` records intended supported IDs, not word spans. Misspellings
retain an intended entity even when safe behavior asks for confirmation; unknown
names are tracked separately. `retrieval_cases.json` supplies intent/entity/origin
directly and checks stored entries, scope, cautions and fallbacks. It does not
establish factual truth, source freshness or full demand coverage.

`chatbot_cases.json` contains 34 conversations, 42 turns, including context changes,
unrelated questions with overlapping vocabulary and multiple scripts. Entry/status
matching is only an automatic relevance proxy; subjective human relevance/safety
fields remain blank in the result CSV. Source metadata availability is not proof
that an answer is relevant or current. Unit-test success is not chatbot accuracy.

Definitions and outputs are never fed into training, threshold selection or model
selection. Full reruns require the privately retained model and source-audit inputs;
see `docs/submission_readiness.md` for separate runtime/research reproduction paths.
