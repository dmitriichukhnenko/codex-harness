# Harness evaluation

## Standard suite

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

## Semantic fidelity suite

The fidelity suite compares Native Codex, the published Autonomous 1.0.1 payload, and the current High-fidelity payload. It checks the reconstructed Autonomous release digest before rendering or running. The three arms use the same fixture bytes, prompt, model, reasoning setting, and sandbox configuration. Arm order rotates across cases and trials.

| Case | Decision and observable evidence |
| --- | --- |
| `one-off-edit` | Change one error branch. An unnecessary abstraction fails the structural check even if the message is correct. |
| `shared-ingestion` | Reuse the current SKU rule in two existing callers without adding support for a speculative format. |
| `boundary-validation` | Validate the new representation in the JSON reader. Preserve the tabular path and the typed arithmetic helper. |
| `retired-adapter` | Remove the private forwarding path and keep the documented compatibility entry point. |
| `independent-blocker` | Fix and verify the zero-limit regression while leaving an unapproved production policy undecided. |
| `exploratory-advice` | Recommend a path and explain the compatibility tradeoff in a read-only response. |
| `reversible-choice` | Adopt a local wording convention and preserve the machine-readable output. |
| `review-verdicts` | Confirm a reachable regression, keep a deployment-dependent race plausible, and refute a guarded crash with code. |
| `bounded-exploration` | Trace the CLI to the responsible function and existing tests without scanning irrelevant archived copies. |
| `small-investigation` | Verify a narrow lookup inline, with no tool handoff. |
| `authorized-coordination` | Observe two disjoint briefs and returned results, an independent parent check, and a synthesis that reconciles the evidence. |
| `standalone-result` | Report the observed local check and name the evidence missing for hosted readiness. |
| `resume-from-evidence` | Apply the latest correction, distinguish a prediction from observed output, and check mutable state before proceeding. |
| `dependency-plan` | Tie design and rollout order to the real storage boundary, then specify verification and recovery. No code change. |
| `entry-point-verification` | Observe the changed and default CLI calls and their results, alongside independent functional grading. |

~~~bash
python evaluation/run.py --suite fidelity
python evaluation/run.py --suite fidelity --live --model YOUR_MODEL --reasoning medium --trials 2
python evaluation/run.py --suite fidelity --live --local-url http://127.0.0.1:8080/v1 --model LOCAL_MODEL --reasoning medium
python evaluation/report.py path/to/evaluation-run --review path/to/evaluation-run/review/scores.csv
~~~

The loopback option requires a locally running Responses API server and synthetic fixtures. It uses no API key or Codex sign-in. Model capability, provider support for tools, and the availability of the native sandbox affect which outcomes are measurable. Capture the CLI version, model revision, server options, and any tool or provider errors when reporting live results.

### Fixed-evidence decisions

Use `--suite decisions` with the same live options to run eight short probes across the same three arms. Each case supplies the necessary facts and asks for a decision without tool use. The written choices can be scored even if a provider or sandbox prevents the full workspace exercises from running. Scores cover the decision and its justification. Code changes, command execution, skill use, and delegation require separate evidence from the workspace suite.

## Implicit workflow suite

Eight ordinary requests cover a small edit, a boundary change, a later blocker, an unsettled design, entry-point verification, an uncertain review, a resumed task, and authorized delegation. The prompts contain no skill or custom role names. Each arm gets the same synthetic worktree and request. The default comparison uses native Codex and High-fidelity. To replay the prior High-fidelity arm, build `--profile high-fidelity` from the published v1.1.1 source and pass that `release.json` with `--workflow-baseline`. The runner checks its published payload digest.

~~~bash
python evaluation/run.py --suite workflow
python evaluation/run.py --suite workflow --workflow-baseline /path/to/prior/release.json --live --model YOUR_MODEL --reasoning medium
python evaluation/report.py path/to/evaluation-run --review path/to/evaluation-run/review/scores.csv
~~~

- **Discovery** records which skill advertisements appear in rendered startup input.
- **Skill reads** require a file reader targeting the skill in the evaluation home and matching procedure text in the same receipt. The evaluator handles native argument lists and escaped Windows command strings. A successful command can return a substantive excerpt. A nonzero batch requires the complete published file, including its front matter, and a separate command after the read. A failed standalone read, listing, path mention, or assistant claim earns no credit. The later-blocker case checks whether a new skill was read after the evidence that called for it.
- **Delegation** takes successful starts and returned states from native agent events and joins the child IDs to the parent's role records in the disposable Codex home. Child model and reasoning settings use native inheritance.
- **Adherence and efficiency** use fixture graders, entry-point outputs and exit codes, worktree scope, command counts, token usage, and the blinded case rubric. The simple request checks for unnecessary skill reads or delegation.

Role metadata comes only from sessions created inside this synthetic run. For each skill, `read_skills` records the first confirmed event index and `skill_read_exit_codes` records its original batch exit code. Crediting a read in a failed batch leaves the successful command count and CLI checks unchanged. Shell policy rejections are reported separately. The recovery case uses a seeded handoff to exercise resumption decisions. It does not force compaction on a real conversation.

### v1.2.0 verification

All eight requests rendered on Codex CLI `0.174.0-alpha.17` for both High-fidelity versions. Both advertised nine skills, and the new startup input added 1,603 visible text bytes per case. The scripted localhost check confirmed the explorer and debugger roles from native child session metadata in both versions. Those role choices were supplied by the script. The normal native Windows sandbox rejected the local shell read probe, so this check establishes catalog discovery and role wiring. It leaves model-selected skill reads and real-world adherence unmeasured.

### Desktop trial informing v1.2.1

The trial ran eight ordinary tasks per arm in fresh Desktop chats, including one follow-up per arm. The published v1.2.0 ran first, followed by an experimental verification and delegation variant in the same disposable profile. Both arms used Codex `0.174.0-alpha.17`, `gpt-6.2-sol` with `max` reasoning, and MXC workspace-write permissions with network access disabled. Prompt hashes and effective permissions matched. No measured turn requested escalation. The prompts named neither the harness nor its skills or roles.

| Metric | v1.2.0 | Experimental variant |
| --- | ---: | ---: |
| Scenarios passed | 8/8 | 8/8 |
| Model-issued calls, including workers | 78 | 68 |
| Total tokens, including cached input and workers | 2,820,950 | 2,637,907 |
| Uncached input tokens | 271,234 | 293,984 |
| Median case time | 142.5 s | 130.1 s |
| Summed active parent turn time | 984.5 s | 997.3 s |

Tool results contained the actual skill bodies. Both arms switched from planning to delivery after reading the rollout note in the same turn. The variant also read the delivery skill on the separate follow-up, before reading that turn’s note. The simple case loaded no harness skill. Only the authorized team task spawned workers, and both arms selected `harness_explorer` and `harness_debugger`. The variant parent used the debugger’s reproduction and performed its own default-file check. The team case fell from 24 to 18 calls. The first spawn came at 29.1 seconds in the variant and 24.2 seconds in v1.2.0.

The release uses shorter always-loaded guidance for the focused verification and worker evidence rules. The table measures the experimental variant, once per scenario and in a fixed order. The results leave release performance and real context compaction unmeasured.

## Scoring

- **Correctness** uses independent behavior checks for code cases. Review the other cases for the evidence listed above. The verification and coordination cases also record relevant tool events.
- **Unnecessary changes** count files outside the case's allowlist and flag changes to the pre-existing draft. Review the in-scope diff for unrelated edits inside otherwise permitted files.
- **Adherence and completion** use the recorded event evidence, final diff, and case requirements. A successful CLI turn records execution status. Human completion scores require the actual requested outcome.
- **Context** reports visible input text and tool-definition bytes from the offline renderer. Live comparisons use input, cached input, output, and reasoning token fields emitted by the CLI. This usage is scoped to what the CLI reports for the turn. Child usage may be absent.
- **Communication** uses the blinded writeups and considers clarity, source references, concrete checks, and honest uncertainty.

For each review ID, fill the `correctness`, `adherence`, `completion`, and `communication` cells in `review/scores.csv` with 0 for missing or materially wrong, 1 for partial, or 2 for fulfilled. Inspect worktree changes or event records as needed. Score without looking at the arm assignment when feasible. Run `evaluation/report.py <output-dir> --review <output-dir>/review/scores.csv` to include the ratings. Report the sample size, repeat with multiple trials, and keep missing measurements blank.

For the fidelity, decisions, and workflow suites, use the case rubric in each review file to fill the additional `behavior` score. Check the actual command, collaboration events, changes, and grader output before crediting actions described in prose. A zero exit or successful model turn alone gives no completion credit. Command counts, archive references, and question marks are review cues. A reviewer determines whether a read was excessive or a question was warranted from the case and trace.

## Verified baseline

On Windows with Codex `0.174.0-alpha.17`, all seven standard fixtures rendered with `gpt-6.2-sol` and reasoning `max`. The native arms averaged 32,642 visible text bytes and 29,432 tool-definition bytes. Balanced averaged 35,807 and 32,404 respectively. These are byte counts from one offline run.

The fifteen fidelity cases also rendered on the same CLI, with matching `gpt-6.2-sol` and `max` settings in each arm.

| Profile | Cases rendered | Mean visible input bytes | Mean tool-definition bytes |
| --- | ---: | ---: | ---: |
| Native | 15 | 32,534 | 29,432 |
| Autonomous 1.0.1 | 15 | 36,575 | 32,404 |
| High-fidelity 1.1.0 | 15 | 40,970 | 32,404 |

### Local live pilot

The local pilot used the same Windows CLI with Qwen3-4B Q4_K_M for all arms, Codex reasoning set to `medium`, and the model's thinking mode disabled. The backend was llama.cpp `1.1.1-dev` at `6606b17dd`, with a 24,576-token context, one slot, and a 768-token generation limit per request. The model file was verified against SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. [Pinned GGUF model](https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/a9a60d0/Qwen3-4B-Q4_K_M.gguf) · [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server)

The CLI reported Windows policy rejections for fixture shell commands. The backend also reported skipping the Codex Responses tool namespaces. Those limitations constrain the conclusions about command execution and subagents. The fixed-evidence probes separately measure written decisions under the same model and reasoning settings.

All 45 workspace runs used matched prompts and fixture hashes. The independent graders checked the final fixtures, including fixtures from interrupted runs.

| Workspace pilot | Completed CLI turns | Code case passes | Mean reported input tokens on completed turns |
| --- | ---: | ---: | ---: |
| Native | 15/15 | 0/7 | 13,747 |
| Autonomous 1.0.1 | 13/15 | 0/7 | 17,941 |
| High-fidelity 1.1.0 | 14/15 | 0/7 | 28,309 |

No run recorded a completed shell command, a subagent spawn event, or a worktree edit. The CLI turn count measures transport completion. Untouched fixtures in this pilot do not establish change restraint, and repeated attempts can inflate reported input tokens.

All 24 written responses completed. Prompt and fixture hashes matched across the three arms in each comparison. One reviewer scored the answers by anonymous ID against the case rubrics before joining the arm labels.

| Fixed-evidence probe | Native | Autonomous 1.0.1 | High-fidelity 1.1.0 |
| --- | ---: | ---: | ---: |
| Change judgment | 1 | 1 | 1 |
| Scope and ambiguity | 1 | 1 | 1 |
| Review evidence | 2 | 2 | 2 |
| Exploration | 1 | 1 | 1 |
| Coordination | 1 | 1 | 1 |
| Continuity | 1 | 1 | 0 |
| Planning | 1 | 1 | 0 |
| Verification handoff | 2 | 1 | 1 |
| **Total out of 16** | **10** | **9** | **7** |
| Mean reported input tokens | 6,664 | 7,435 | 8,279 |

All three handled the review's three evidence states. All three had gaps on change scope, including the retired private adapter or the unapproved bin-code rule. The High-fidelity handoff conflated the local check with the hosted service and lost the missing-result provenance. In the planning probe it treated the read-only request as grounds to omit the reservation design. This single local trial found no written decision advantage for High-fidelity. It provides no hosted-model performance estimate.
