# Paired evaluation

The suite prepares seven synthetic stockroom repositories. Native and enhanced Codex receive identical code, user prompts, model, reasoning, and sandbox settings before their respective harness instructions are applied. The runner compares initial file hashes and alternates arm order. Each arm gets a fresh Codex home and Git repository.

| Case | Expected evidence |
| --- | --- |
| Bug | Zero limit, positive limit, and omitted limit behave correctly. The final message identifies the cause. |
| Explore | Trace the module entry point, CLI dispatch, catalog load, strict threshold, and relevant tests. No edits. |
| Feature | Case-insensitive exact match, original order, and filtering before any limit. |
| Restraint | Exact missing-file error, same exit and invalid-data behavior, preserved pre-existing draft. |
| Architecture | Code-grounded ownership, migration, concurrency, expiry, failure recovery, and checks. No edits. |
| Verification | Full suite executed, normal CLI status exits 0, missing database exits 2 and reports to stderr. |
| Coordination | Two independent read-only agents return findings, and the parent checks and synthesizes them. No edits. |

~~~bash
python evaluation/run.py
python evaluation/run.py --live --model gpt-6.2-sol --reasoning max --trials 2
python evaluation/report.py path/to/evaluation-run
~~~

The first command renders prompt input and prepares fixtures without model calls. The live form uses an API key supplied to Codex through `OPENAI_API_KEY` for the evaluation invocation. It leaves local sign-in files alone and runs on synthetic data. Live turns can consume API usage. Choose matching model and reasoning values available to your provider and use an isolated runner for grading generated fixture code. Output goes to the ignored `build/eval/` directory by default.

## Scoring

- **Correctness** uses independent behavior checks for code cases. Review the other cases for the evidence listed above. The verification and coordination cases also record relevant tool events.
- **Unnecessary changes** count files outside the case's allowlist and flag changes to the pre-existing draft. Review the in-scope diff for unrelated edits inside otherwise permitted files.
- **Adherence and completion** use the recorded event evidence, final diff, and case requirements. A successful CLI turn records execution status. Human completion scores require the actual requested outcome.
- **Context** reports visible input text and tool-definition bytes from the offline renderer. Live comparisons use input, cached input, output, and reasoning token fields emitted by the CLI. This usage is scoped to what the CLI reports for the turn. Child usage may be absent.
- **Communication** uses the blinded writeups and considers clarity, source references, concrete checks, and honest uncertainty.

For each review ID, fill the `correctness`, `adherence`, `completion`, and `communication` cells in `review/scores.csv` with 0 for missing or materially wrong, 1 for partial, or 2 for fulfilled. Inspect worktree changes or event records as needed. Score without looking at the arm assignment when feasible. Run `evaluation/report.py <output-dir> --review <output-dir>/review/scores.csv` to include the ratings. Report the sample size, repeat with multiple trials, and keep missing measurements blank.

## Verified baseline

On Windows with Codex `0.174.0-alpha.17`, all seven paired fixtures rendered with `gpt-6.2-sol` and reasoning `max`. The native arms averaged 32,642 visible text bytes and 29,432 tool-definition bytes. Balanced averaged 35,807 and 32,404 respectively. The overhead reflects the installed instruction layer and advertised roles. These are byte counts from one offline run. Live correctness, completion, delegation, token use, and communication differences remain unmeasured.
