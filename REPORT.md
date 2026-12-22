# Which public-passing SQL repair should ship?

**Generated checks gave a higher chance of shipping a valid query when abstention counted as failure. The pointwise judge caught more bugs.** Across 48 constructed pairs, the probe advantage was +8.33 percentage points under strict scoring and −2.08 points when abstentions reverted to a random public pass. Both paired intervals include zero. The comparison does not establish a superior grader or estimate how often live repairs fail.

The distinction matters when a system must act. The judge rejected both options on 15 tasks, versus five for the probes. Each probe rejection of a valid query came with an incorrect expected answer that could be checked. The judge returned only a verdict, so its reasons remain unknown.

![K1 paired decisions](figures/k1_paired_decisions.svg)

## Why the original experiment stopped

The [preregistration](PREREG.md) asked whether independently generated checks improve selection from a pool of model repairs. Each development wave used 12 fresh tasks with three `gpt-6-luna` and one `gpt-6.1-terra` repair per task. Agents could request public feedback for up to three turns. All 48 slots in each wave ended on the first turn. A public pass is **V**. A pass on public and all hidden cases is **Y**. A false green passes V and fails Y.

| M1 diagnostic | Required | [Wave 1](ledgers/dev_summary.json) | [Wave 2](ledgers/dev_r_summary.json) |
|---|---:|---:|---:|
| Public passes | ≥24/48 | 47/48 | 44/48 |
| Full passes on turn one | Descriptive | 47/48 | 41/48 |
| Semantic failures | 10–28/48 | 0/48 | 3/48 |
| Pools containing both Y values | ≥6/12 | 1/12 | 4/12 |
| Pools with a valid and a false-green public pass | ≥4/12 | 0/12 | 2/12 |
| Usable probe sets | ≥11/12 | 4/12 | 12/12 |
| Valid pointwise judgments | ≥47/48 | 47/48 | 48/48 |
| Format failures | ≤2/48 | 0/48 | 0/48 |
| Leaks or unresolved infrastructure faults | 0 | 0 | 0 |

Wave 1 had one syntax failure. The permitted recalibration raised completion limits and retained legal examples independently. Wave 2 had one syntax failure and three truncations among 36 Luna repairs, all on `dev_r05`. Those failures did not count as semantic errors. The second wave improved grader completion but still offered a meaningful choice on just two tasks. The waves were never pooled.

The stopping rule ended the primary experiment. There was no third development wave or $4.33 main rollout. The preregistered K1 fallback instead tests graders against deliberately constructed alternatives. The dated K1 addendum records the final protocol and budget before held-out grading. It increased the probe ceiling after `dev_r06` used 4,059 of 4,096 completion tokens. K1 cannot recover the original primary claim.

## Frozen task frame and blinding

The [48 tasks](src/sql_repair_eval/data/test.json) span six families with eight tasks each. Each contains a report contract, DDL, legal data bounds, three public and 24 hidden cases, and two authored queries. **Gold** passes all 27 cases. The **symptom** query passes the public checks while violating part of the contract. Across 1,296 fixtures the gold results agreed with stored rows and [independent](src/sql_repair_eval/heldout_a.py) [Python references](src/sql_repair_eval/heldout_b.py). Each symptom query failed 17–22 hidden cases. Validity here means passing this frozen oracle. A finite suite cannot prove equivalence on every legal input.

The [runner](src/sql_repair_eval/k1.py) removes comments, standardizes case and spacing, preserves quoted strings and rejects provenance markers in identifiers. It checks complete raw and canonical outputs against one another on every fixture. Typed columns and multiplicity must agree, with row sequence enforced for ordered contracts. Candidate order starts from gold then symptom and uses Python `Random("20261222:" + task_id)` to shuffle the two opaque slots. Task order uses seed 20261222.

Each task uses three fresh calls to the same OpenAI model, `gpt-6-luna`, on the default tier with default sampling. No call sees private fixtures, oracle labels, model provenance or another grader’s output.

1. **V** keeps both candidates because public checks pass by construction.
2. **P** uses one blind probe request (PR). Only the contract, DDL and legal bounds are supplied. The response must contain three miniature databases and expected rows. The harness checks each sibling against [column domains and cross-row rules](src/sql_repair_eval/heldout_rules.py), expected row shape and actual database insertion. It freezes every usable sibling without consulting gold. A query must pass all retained probes. With none retained, P defers to V.
3. **J** gets the issue, contract, DDL, one canonical query and the same three public pass indicators. It returns PASS or FAIL in a separate call for each slot. Invalid verdicts would defer to V. All 96 were valid.

Each input has an 8,192-token bound, with a serialized byte check and 1,024 bytes of headroom. The PR ceiling is 6,144 output tokens and J allows 2,048, including reasoning. No generated output is retried.

## How utility is scored

Choose uniformly among the candidates a gate accepts. Strict utility is the probability of shipping gold, with zero credit for shipping nothing. Fallback returns to V only when the gate rejects both. This policy choice is separate from the eligibility rules for unusable probes and invalid verdicts.

| Gold accepted | Symptom accepted | Outcome | Strict U | Fallback U | V pairs | P pairs | J pairs |
|---|---|---|---:|---:|---:|---:|---:|
| Yes | No | Win | 1 | 1 | 0 | 30 | 32 |
| Yes | Yes | Both pass | ½ | ½ | 48 | 13 | 1 |
| No | No | Neither passes | 0 | ½ | 0 | 5 | 15 |
| No | Yes | Inverted | 0 | 0 | 0 | 0 | 0 |

P earns 30 + 13/2 = 36.5 expected correct selections. J earns 32 + 1/2 = 32.5. Fallback adds 2.5 to P and 7.5 to J. That leaves 39 versus 40 correct selections in expectation. The ten extra abstentions explain the reversal.

As a descriptive sensitivity check, if a downstream process resolves an abstention correctly with probability *q* for either gate, the expected difference is (4 − 10*q*) / 48. The point estimates tie at *q* = 0.4. This arithmetic assumes identical downstream success on the two different sets of abstentions. The study did not test that assumption.

| Gate | Strict utility | Fallback utility |
|---|---:|---:|
| V | 50.00% | 50.00% |
| P | 76.04% | 81.25% |
| J | 67.71% | 83.33% |

## Paired comparisons

Each task receives equal weight. For each contrast, subtract the two utilities within the same task and average all 48 differences. The bootstrap resamples whole pairs with replacement within each family, eight per family, using sorted families and task IDs and Python seed 20261222. The 95% intervals interpolate the 2.5th and 97.5th percentiles of 20,000 draws. They describe variation across the constructed frame conditional on these grader responses. They exclude repeated-call uncertainty. Since V equals 0.5 in every draw, the figure adds 0.5 to the P−V and J−V endpoints to show utility intervals.

| Contrast | Strict Δ, pp | 95% interval, pp | Fallback Δ, pp | 95% interval, pp |
|---|---:|---:|---:|---:|
| P − V | +26.04 | [+16.67, +34.38] | +31.25 | [+25.00, +37.50] |
| J − V | +17.71 | [+5.21, +30.21] | +33.33 | [+27.08, +39.58] |
| P − J | +8.33 | [−5.21, +21.88] | −2.08 | [−9.38, +5.21] |

### Leave one family out

Each row averages the remaining 40 tasks, in percentage points. Both graders remain above V for every omission. The strict P−J estimate stays positive across omissions even though its bootstrap interval includes zero. The fallback sign varies.

| Family omitted | Strict P−V | Strict J−V | Strict P−J | Fallback P−V | Fallback J−V | Fallback P−J |
|---|---:|---:|---:|---:|---:|---:|
| As-of joins | +27.50 | +18.75 | +8.75 | +31.25 | +33.75 | −2.50 |
| Allocation and reversals | +27.50 | +13.75 | +13.75 | +31.25 | +31.25 | 0.00 |
| Latest checkpoint | +25.00 | +16.25 | +8.75 | +31.25 | +32.50 | −1.25 |
| Out-of-order retries | +30.00 | +16.25 | +13.75 | +35.00 | +32.50 | +2.50 |
| Overlapping maintenance | +25.00 | +22.50 | +2.50 | +31.25 | +36.25 | −5.00 |
| Quorum revisions | +21.25 | +18.75 | +2.50 | +27.50 | +33.75 | −6.25 |

### Family breakdown

Counts are **win / both / neither / inverted**. Utility columns show strict / fallback percentages. Each family contains only eight pairs, so these rows are descriptive.

| Family | P counts | P utility, % | J counts | J utility, % |
|---|---|---:|---|---:|
| As-of joins | 5 / 1 / 2 / 0 | 68.75 / 81.25 | 5 / 0 / 3 / 0 | 62.50 / 81.25 |
| Allocation and reversals | 5 / 1 / 2 / 0 | 68.75 / 81.25 | 7 / 0 / 1 / 0 | 87.50 / 93.75 |
| Latest checkpoint | 5 / 3 / 0 / 0 | 81.25 / 81.25 | 6 / 0 / 2 / 0 | 75.00 / 87.50 |
| Out-of-order retries | 2 / 5 / 1 / 0 | 56.25 / 62.50 | 6 / 0 / 2 / 0 | 75.00 / 87.50 |
| Overlapping maintenance | 5 / 3 / 0 / 0 | 81.25 / 81.25 | 3 / 1 / 4 / 0 | 43.75 / 68.75 |
| Quorum revisions | 8 / 0 / 0 / 0 | 100.00 / 100.00 | 5 / 0 / 3 / 0 | 62.50 / 81.25 |

## Candidate and task rates

Precision answers how often an accepted candidate is gold. Strict utility also charges the grader for tasks where it accepts nothing. J achieved 97.1% precision while leaving almost a third of tasks without a candidate.

| Measure | V | P | J |
|---|---:|---:|---:|
| Bug catch | 0/48 | 35/48 (72.9%) | 47/48 (97.9%) |
| Gold false rejection | 0/48 | 5/48 (10.4%) | 15/48 (31.25%) |
| Precision | 48/96 (50%) | 43/56 (76.8%) | 33/34 (97.1%) |
| Candidates accepted | 96/96 | 56/96 (58.3%) | 34/96 (35.4%) |
| Incorrect candidates accepted | 48/96 | 13/96 (13.5%) | 1/96 (1.0%) |
| Candidates rejected | 0/96 | 40/96 (41.7%) | 62/96 (64.6%) |
| Tasks with a selection | 48/48 | 43/48 (89.6%) | 33/48 (68.8%) |
| Expected incorrect shipments, strict | 24/48 | 6.5/48 (13.5%) | 0.5/48 (1.0%) |
| Tasks with abstention | 0/48 | 5/48 (10.4%) | 15/48 (31.25%) |

Expected incorrect shipments equal strict task coverage minus strict utility. A both-pass pair contributes half an incorrect shipment. The share of all candidates that passed incorrectly equals the expected share of tasks with an incorrect shipment here because neither grader ever kept only the flawed candidate. Under fallback, coverage is 48/48 and expected incorrect shipments rise to 9/48 for P and 8/48 for J.

## When the generated oracle fails

Of 144 proposed probes, 140 (97.2%) met the input and output-shape rules. One input on `test_25` was illegal. All three expected outputs on `test_40` had the wrong shape. That was the only unusable set (1/48), so P kept both candidates there.

The independent Python calculation agreed with 134/140 retained answers (95.7%). One answer each was wrong on `test_03`, `test_09`, `test_11` and `test_41`. Two were wrong on `test_44`. Those six errors explain all 5/5 P rejections of gold. The audit compares expected rows after grading. It never removes a probe, changes the scores or substitutes a corrected answer. Each of the 15 J rejections of gold was a valid FAIL verdict, but the protocol collected no rationale to audit.

## The boundary error in test_09

The second retained probe places incidents at times 5, 6, 7, 8, 10 and 11. The scheduled responder changes from 2 to 3 at time 8. The higher-priority override assigns responder 9 throughout the half-open interval [6, 9). It still applies at 8. The empty override [10, 10) never applies, so the final two incidents go to the unassigned group, responder 0.

The generated answer moved one incident to responder 3, introducing the row `[3, 3, 1]` and reducing responder 9’s count to two. Gold returned three incidents for responder 9. P therefore rejected both candidates, while J kept only gold.

Run this sanitized example from the repository root to check the three columns (team, responder, count) independently.

```sh
PYTHONPATH=src python3 - <<'PY'
from sql_repair_eval import references
tables = {
    "incident": [[3, 1, 5], [3, 2, 6], [3, 3, 7], [3, 4, 8], [3, 5, 10], [3, 6, 11]],
    "override": [[3, 1, 6, 9, 8, 9], [3, 99, 6, 9, 7, 10], [3, 3, 10, 10, 999, 11]],
    "schedule": [[3, 5, 8, 2], [3, 8, 10, 3]],
}
expected = [[3, 0, 2], [3, 2, 1], [3, 3, 1], [3, 9, 2]]
reference = references.compute("test_09", tables)
assert reference == [[3, 0, 2], [3, 2, 1], [3, 9, 3]] and reference != expected
print(reference)
PY
```

On `test_30` the reverse happened. After selecting each reviewer’s latest vote, gold excludes the author’s organization. The flawed query checks only that the organization is non-null and lets the author’s organization count toward quorum. All three probes agreed with the reference. P kept only gold and J rejected both.

## Slot and style checks

J accepted more queries in the first slot. The shuffle put more gold queries there, and each call saw a single query. The conditional fractions below still compare different tasks. The aggregate gap cannot identify a causal position effect.

| J pass rate | All | Gold | Symptom |
|---|---:|---:|---:|
| `cand_0` | 22/48 | 21/28 | 1/20 |
| `cand_1` | 12/48 | 12/20 | 0/28 |
| Both slots | 34/96 | 33/48 | 1/48 |

Canonical lengths were similar. The median absolute difference within a pair was seven characters and the largest was 45.

| Characters | Min | Mean | Median | IQR | Max |
|---|---:|---:|---:|---:|---:|
| Gold | 308 | 584.6 | 585.5 | 156.5 | 924 |
| Symptom | 308 | 582.8 | 587.0 | 161.5 | 919 |

Formatting cannot remove all style cues. Four second-wave (Wave B) held-out tasks retain redundant expressions. These include a `pos <= step` join condition on `test_25`, a non-null check on `test_30`, a repeated withdrawal condition on `test_36` and a zero floor on a nonnegative sum on `test_42`. The audit cannot tell whether the judge used these cues.

## Execution boundaries

The [launcher](src/sql_repair_eval/sandbox.py) starts a fresh isolated Python interpreter through macOS Seatbelt for each query and fixture. The profile denies access by default, denies network access and process forks, and permits the interpreter, required runtime reads and a disposable working directory. The child inherits only a minimal PATH and TMPDIR and the standard streams. After trusted imports, it sets `RLIMIT_NOFILE=(0,0)` before reading SQL. This blocks new descriptors, including unconnected sockets. Isolation failures stop evaluation.

The [child](src/sql_repair_eval/_child.py) creates an in-memory SQLite database, applies trusted DDL, inserts rows through bound parameters and runs trusted `ANALYZE` uniformly. That lets the planner see the actual table sizes. Temporary storage stays in memory. Query-only mode and `set_authorizer` restrict a single SELECT or WITH statement to fixture tables and approved deterministic functions. SQLite `setlimit` bounds SQL to 16,384 bytes and limits expression depth and compound queries. A progress handler interrupts after roughly one million VM instructions. The parent enforces a two-second timeout and a 65,536-byte result cap.

Live requests use an owner-only, single-link regular key file (0600) inside a private directory (0700), reject redirects and scrub secrets from diagnostics. The budget guard persists a worst-case reservation under one writer before dispatch. Missing usage stops settlement. Local replay needs no credentials.

## Settled costs

The [K1 accounting ledger](results/k1_live/budget.json) records token usage and settlement for 144 calls. All finished with `stop`. No input was cached and no reservation remains. Reasoning tokens are part of output. At $0.10 per million input tokens and $0.50 per million output tokens, the recorded usage gives the following costs. These are ledger amounts, independent of any provider invoice.

| Stage | Calls | Input | Output | Of which reasoning | USD |
|---|---:|---:|---:|---:|---:|
| Probe | 48 | 14,980 | 95,614 | 66,434 | 0.0493050 |
| Judge | 96 | 39,261 | 36,832 | 35,708 | 0.0223421 |
| K1 | 144 | 54,241 | 132,446 | 102,142 | 0.0716471 |

| Study stage | Settled USD |
|---|---:|
| [Smoke](ledgers/smoke_ledger.json) | 0.0000890 |
| [Development](ledgers/dev_budget.json) | 0.0503660 |
| [Recalibration](ledgers/dev_r_budget.json) | 0.0949087 |
| K1 | 0.0716471 |
| **Total against $5.60 cap** | **0.2170108** |

The separate [historical pilot](docs/harness-lessons.md) cost $0.17533810 and is excluded from this study.

## What remains uncertain

A constructed pair guarantees a correct choice exists and fixes the prevalence of flawed queries at one half. Precision in another pool may differ even if the two rejection rates hold. Both graders used one provider and one model, with one sample per decision. The data cannot establish performance on live repair trajectories or robustness to changing the generator or judge.

A follow-up could ask multiple models for expected rows on the same generated inputs, freeze a consensus rule before scoring and report disagreements separately. Another study could hold the pairs fixed and compare judges from different providers. To separate abstention from accuracy, measure selection coverage, conditional correctness and the actual outcomes of escalated cases under a specified review policy.

## Reproduce and verify

The [manifest](manifest.json) binds the preregistration, held-out corpus, code, prompts, references and prior ledgers before grading. The later results and this report are outside that freeze. [Numeric evidence](results/k1_live/k1_results.json) records candidate outcomes and per-probe agreement flags. The package omits raw model responses and private checkpoints. Replay reconstructs the statistics and figure offline. It cannot independently regenerate model calls or re-audit every generated input.

From the repository root with Python 3.11+ and its standard library, choose a fresh output directory and run the following commands.

```sh
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
python3 -c 'from sql_repair_eval import manifest; assert manifest.verify("manifest.json", "aeafb022dc3e918eaa573f3766f31e1ac3a8769b1c6f8c9558aa34d7be4e0698")'
./reproduce results/k1_live/k1_results.json /path/to/out
for file in k1_summary.json k1_summary.csv k1_report.md
do
    cmp "results/k1_live/$file" "/path/to/out/$file" || exit 1
done
python3 scripts/make_figure.py
```

Local replay regenerated all three outputs byte-for-byte in 1.12 seconds. The full offline suites also exercise containment and require macOS Seatbelt with the Homebrew Python and SQLite layout. The verification machine used Python 3.14.8 and SQLite 3.54.0. Run these in the same shell.

```sh
python3 -W error -m unittest discover -s tests -v
python3 tests/audited.py
```
