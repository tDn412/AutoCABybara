# Contextual evaluation of checklist results

## Goal and completion criteria

For each executed checklist step, compare the creator's expected result with captured
observations using its action, command, target and context. Preserve source and
execution provenance. Return `PASS`, `FAIL`, or `INCONCLUSIVE` with cited captured
text. A missing result, incomplete capture, wrong target, invalid model response,
or provider error cannot become `PASS` or `FAIL`.

The LLM interprets each step in context; this contract does not define a fixed
vocabulary of expected network states. Its response format and evidence checks are
fixed. A step verdict is evidence for an engineer, not CAB approval.

## Current interface

- `app/parsers/manual_contract.py` extracts checklist action, step, command,
  expected result and duration with cell references. Template placeholders are
  flagged as unknown.
- `app/advisor/test_evaluation.py` accepts an `EvaluationInput` containing CR and
  revision IDs, step UID, source cell, contextual text and zero or more
  `EvidenceCapture` records. Captures include their source reference, target,
  command, timestamp, exit code and completeness marker.
- `evaluate_test` sends the contextual input to the configured LLM. It validates
  cited capture IDs and exact quotes, and returns a separate transport/validation
  status alongside the test verdict. This boundary cannot prove the semantic
  correctness of the LLM's explanation.
- `app/advisor/test_evaluation_store.py` stores immutable local assessment
  history by CR, revision and step. It retains capture references and hashes,
  without storing full raw command output in this table.
- `app/advisor/test_capture.py` accepts results from an approved SSH runner and
  marks transport errors, empty or truncated output separately. A completed
  command with a nonzero exit code remains evidence for comparison. It does not
  connect to devices or execute workbook commands.
- `scripts/evaluate_checklist_replay.py` reads a workbook and a local capture
  manifest. It checks the workbook SHA-256, row source, target and command before
  an optional `--evaluate` call. Without that flag it validates the replay only.
- `scripts/inventory_checklist_expectations.py` inventories concrete expected
  results and source cells for local capture collection. A scan of four real
  checklist workbooks found 27 candidate rows on 2026-10-07; every actual-result
  cell was still unknown or a placeholder. The local output is
  `outputs/contextual_eval_candidates.json`.
- `app/api/test_evaluations.py` provides authenticated create and read endpoints
  under `/api/v1/test-evaluations` in both app entrypoints. Creation accepts a
  snapshot ID, source revision, checklist step UID and captures; it reads the
  expected text from the stored snapshot, then returns a stored assessment.
- CAB Studio adds the current-revision assessment inside the existing test-result
  cell. Engineers can inspect cited output and append a separate accept/reject
  review through `/api/crs/{cr_id}/test-evaluation-reviews`. Reviews never
  overwrite the LLM result. The UI remains a shadow review: its verdict does
  not alter the deterministic CAB decision.
- `scripts/evaluate_contextual_tests.py` reports verdicts, false passes and
  decided coverage for a labeled JSON case set. Its `--repeats` option reports
  changes in verdict across repeated runs. The included cases are synthetic
  smoke examples only. On 2026-10-07, the configured model matched seven
  synthetic labels in two runs each (14/14); no verdict changed between runs.
  An eighth case with a completed ping command and nonzero exit code also
  returned the expected `FAIL` verdict in a later smoke run (8/8).
  This is a transport/prompt check, not a measure of real CR accuracy.

## Remaining acceptance gates

1. Collect a reviewed set of real CR rows and captured outputs, including success,
   failure and genuinely undecidable cases. Keep whole CRs or templates separated
   between development and held-out evaluation. Label disagreements explicitly.
2. Run the exact configured model and prompt on held-out real cases. Examine every
   false pass, missing evidence claim, wrong citation and repeatability failure.
   Report both agreement and decided coverage. Do not claim production accuracy
   from synthetic examples or schema validity alone.
3. Validate CAB Studio display and review submission with real captured results;
   verify stale revision behavior under actual CR updates.
4. Connect authorized automatic collection to the replay/evidence contract.
   Capture SSH transport failures, pagination and partial output explicitly; support
   application/manual observations for steps SSH cannot verify.
5. Integrate the assessment as an identifiable test result in CAB review. Run in
   shadow mode before relying on it operationally. Preserve separate handling for
   `FAIL`, `INCONCLUSIVE`, and evaluator `FAILED`/`UNAVAILABLE`.

## Verification

Run focused tests with:

```bash
.venv/bin/pytest tests/test_manual_contract.py tests/test_contextual_test_evaluation.py -q
```

Run the full required suite with `.venv/bin/pytest tests/ -q` after changes.
Use `.venv/bin/python scripts/evaluate_contextual_tests.py <reviewed-cases.json>`
for model evaluation. Keep sensitive captures in the approved local data area;
do not add them to repository fixtures.

For a local replay, use:

```bash
.venv/bin/python scripts/evaluate_checklist_replay.py /path/to/Checklist.xlsx /path/to/captures.json --cr-id CR_ID
```

The capture JSON has `source_sha256` and a `rows` list. Each row contains its
`source` (for example `Sheet1!5`) and one or more `EvidenceCapture` objects.
After validation, add `--evaluate` to call the configured LLM and store results
in `data/test_evaluations.db`; `--db` selects a different local database.
