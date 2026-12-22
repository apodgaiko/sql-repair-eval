# SQL repair selection study · M0 protocol, 22 December 2026

Does filtering public-green repairs with three independently proposed examples
increase the probability of shipping a correct query, counting abstention as zero?
The unit is a held-out task. Inference concerns this constructed task frame and
one frozen candidate pool per task. It does not estimate repeated sampling of
model outputs, extrapolate to production traffic or compare model quality.

## Frame and order

Use the following strata, in order.

1. latest_valid_checkpoint
2. out_of_order_retries
3. as_of_assignment_joins
4. overlapping_maintenance
5. integer_allocation_reversals
6. reviewer_quorum_revisions

Assign ascending zero-padded IDs dev_01..dev_12, then only if needed
dev_r01..dev_r12, then test_01..test_48. Assign slot n to stratum
1 + ((n − 1) mod 6) within each block. No dev or smoke data enter test estimates. Shuffle the 12 M1 dev blocks
with Python Random seed 20261222 after assigning strata.
Freeze task contracts, issue and broken report, legal bounds and validators,
ordering, public cases, 24 private cases per task, gold SQL, independently
implemented Python references, prompts, code, exact N and dev ledger by canonical
SHA-256 manifest before any test generation. Archive the manifest digest separately.
No candidate-dependent exclusions or replacements. Run freeze and verify from
the repository root. Verify the archived digest and every referenced file.

For M1 authoring use integer epochs with explicit units for all duration,
interval and window arithmetic. Fixed-width UTC ISO strings are permitted
only for equality or lexical ordering. Date and time functions remain denied
because the authorizer cannot distinguish literal times from the current clock.
Target at most 3,000 serialized UTF-8 bytes for the first repair request and
check the separate judge and follow-up request bounds before lock.

## Generation and grading

The 22 December recalibration addendum below supersedes the Wave 1 token
ceilings, probe acceptance rule and prospective budget for dev_r and main.

Use OpenAI default tier, default sampling, no temperature or seed override,
three independent gpt-6-luna slots then one gpt-6.1-terra. No generated-output
retries. Every request must fit serialized UTF-8 bytes + 1,024 within its
input bound. Stop on unresolved dispatch, missing usage, price or model drift,
or bound failure. Reconcile offline before proceeding. Do not resample missing calls.

Per task, first freeze one fresh Luna PR response (8,192 in, 1,536 out).
Only contract, DDL and legal bounds are available. Require three schema-valid,
legal miniature databases and expected rows. Request raw JSON and accept
one optional outer JSON or unlabelled fence with normalization recorded. Reject the whole set on malformed
or illegal data and retain reasons. Never consult gold during acceptance. Audit
expectations against the independent Python reference only after scores freeze.
Report disagreements without deleting probes or changing scores.

The neutral agent instruction is

> Repair report.sql to match the contract. Return one SQLite query. You may run the public checks before submitting.

Supply the issue with report.sql, contract, bounds, DDL and public examples.
Accept RUN or SUBMIT on its own first line followed by SELECT or WITH.
Bare SQL and a single outer SQL, SQLite or unlabelled Markdown fence default
to submission. Strip leading SQL line comments and trailing line comments
after a terminal semicolon. Record normalization, preserve explicit actions. SQLite enforces
one statement, allowing a terminal semicolon. RUN returns up to 1,024 ASCII
bytes of public differences on pristine databases. The third RUN becomes the
final snapshot. Format and truncation terminate without a passing query.
Record cap on a successful final RUN, otherwise record the query failure.
Inputs 8,192 / 10,240 / 12,288 per turn, outputs 1,536 including reasoning.

After inserting each fixture, run SQLite ANALYZE before locking down the
database. On the M1 runtime the default planning estimates can mask missing
tie-breaks even after reversing input order. Use this same setup for every
candidate, control and probe. Compare typed rows by column position and exact multiplicity, with sequence
only for contracts requiring order. V requires all public cases. Y requires
V and all 24 private cases. P requires V and every usable PR case, reverting
to V for unusable PR. J requires V and PASS from one fresh Luna pointwise
call per final snapshot (8,192 in, 768 out). Show only issue, contract, DDL,
final query and public results. Invalid J defers to V and reduces verdict
coverage. Neither grader sees candidate provenance, other candidates or private
results. No feedback from PR, J or Y reaches repair. No secondary model is
required or pooled.

## Estimand and decision

For G in {V, P, J} draw uniformly among passing slots, preserving duplicate
weight. With no pass abstain and assign zero. Otherwise U_i(G) = Σ GY / Σ G.
The **only primary** is ΔU = mean_i D_i over all K tasks, D_i = U_i(P) − U_i(V).
Report an improvement only if ΔU ≥ +10 percentage points, the lower 95% bound
is strictly positive, all six leave-one-stratum-out means are strictly positive
and zero validity faults remain unresolved. Otherwise report the observed
estimate and failed conditions. No model, subgroup or judge comparison can
replace this decision.

Resample whole paired tasks independently within each stratum, preserving
its size, 20,000 draws with Python Random seed 20261222, sorted strata and
IDs, linearly interpolated 2.5th and 97.5th percentiles. Report conditional
MDE = 2.8 × sample SD(D) / sqrt(K), wins/losses/ties by sign, K_mix (both Y
values), K_choice (a valid and a false green among V passes), K_change
(P changes the V slot set, including abstention). Coverage is the fraction
of tasks with a pass. Wrong-ship equals coverage minus mean utility.
Abstention equals one minus coverage. Sensitivities fall back to V when
a gate abstains, draw uniformly from all slots, take any-Y upper bound,
or keep the first occurrence of each exact normalized SQL string per task.
Report candidate-pooled counts and denominators for Pr(G|¬Y), Pr(¬Y|G),
Pr(G|V,¬Y), Pr(¬G|Y). Empty conditional cells are null. Report PR usability
by task and J validity by snapshot separately from selection coverage.

## Gates and stopping

M0 is strictly offline. No live work before owner authorization and review.
M1 requires all of the following on a complete 12-task dev wave.

- Zero leaks or unresolved infrastructure faults.
- At most 2/48 format failures and at least 24/48 public passes.
- Semantic failures in 20–60% inclusive of 48 slots, counting executable
  queries with incorrect public or private results. For public passes record
  only the coarse private failure class. A private resource error overrides
  semantic mismatches and counts as resource, outside the semantic numerator
  but still in the denominator of 48. Never persist private rows or case IDs
  in candidate scores.
- At least 6/12 mixed Y pools and at least 4/12 containing both a valid
  candidate and a false green.
- At least 11/12 usable PR sets and 47/48 valid J verdicts.

On failure allow one documented recalibration on dev only, then repeat
on fresh dev_r slots. Never average waves. Stop on unresolved safety or
validity faults. If natural variation still fails the gate, abandon the primary
and label K1 separately as a constructed-pair diagnostic. At most 48 fixed
valid/false-green pairs, one PR and two J calls per pair, no generation,
48 × ($0.0015872 + 2 × $0.0012032) = $0.1916928 maximum.
K1 replaces the main run and cannot support the primary claim.

The following operational gates and N trigger are M0 proposals for review
before lock. No selection by dev effect size or interim test results.

- M2 entry requires M1 pass, reviewed isolation, blind prompt lint and
  format parity, no unresolved fixture or reference disagreements, and
  agreement of gold and independent reference on all public/private cases.
  Repair authoring defects and rerun validation before choosing N. Keep the
  original slot IDs and strata. In descending order 48 → 42 → 36 choose the first complete balanced
  prefix with every slot validated and affordable at worst case under
  remaining cap after dev and smoke. Below 36 stop. Freeze before first
  held-out PR. No sample-size changes after lock.
- M3 entry requires matching manifest, all locked pools complete, reconciled
  ledger, zero leaks and unresolved infrastructure issues. Freeze scores,
  audit probe expectations and validity, reproduce offline and report every
  outcome including null and adverse results. Unresolved validity issues
  block a positive claim. Publication and license remain owner decisions.

## Original Wave 1 spending plan

USD per million input/output tokens, ignoring cache discounts. Luna $0.10/$0.50,
Terra $1/$5. Maximum per repair 30,720 input and 4,608 output. Per task
3 × $0.005376 + $0.053760 + $0.0015872 + 4 × $0.0012032 = $0.076288.

| Block | Worst-case USD |
|---|---:|
| 12 dev | 0.915456 |
| Optional 12 dev | 0.915456 |
| 48 main | 3.661824 |
| Smoke allowance | 0.100000 |
| Total | 5.592736 |
| Hard cap | 5.600000 |

Use a single durable ledger within each run. Reconcile all run ledgers
against the study cap before each stage. Include the separate $0.0000890
smoke spend exactly once. The dev run has a $0.95 guard cap and the fixed
slot limits above still apply. No top-ups. The
$0.007264 difference grants no additional calls.

## 22 December 2026 · Wave 1 → M1 recalibration addendum

Wave 1 diagnostics reported truncation on 6/12 PR calls and 1/48 J calls.
The new PR and J ceilings are pre-freeze technical fixes. Repair turns also
receive more output space. No held-out tasks were touched. The changes apply
prospectively to dev_r and main. Do not rerun or rescore Wave 1, combine its
observations with dev_r, or change the M1 thresholds.

| Stage | Input tokens | Output tokens including reasoning |
|---|---:|---:|
| turn1 | 8,192 | 2,048 |
| turn2 | 10,240 | 2,048 |
| turn3 | 12,288 | 2,048 |
| probe | 8,192 | 4,096 |
| judge | 8,192 | 2,048 |

Request three compact mini-databases with 2–6 rows per table as a prompt
target. Actual legality follows the DDL and bounds. Require a complete
three-element JSON array. Reject a truncated or malformed envelope. Validate
each sibling independently and record rejected positions and reasons. Retain
every schema-legal case, including incorrect expected answers. No comparison
with gold, Y or the reference is allowed at acceptance. One or more retained
cases make the set usable. P requires V and every retained case to pass.
With none retained, P defers to V. Audit expectations after scoring only.
Keep scrubbed raw PR text and PR/J finish reasons, reasoning tokens and
completion tokens in private checkpoints.

At the unchanged uncached rates, each three-turn repair reserves up to
30,720 input and 6,144 output tokens. The following bounds include reasoning.

| Component | Maximum per unit | Units | Maximum per task |
|---|---:|---:|---:|
| Luna repair | $0.0061440 | 3 | $0.0184320 |
| Terra repair | $0.0614400 | 1 | $0.0614400 |
| Luna PR | $0.0028672 | 1 | $0.0028672 |
| Luna J | $0.0018432 | 4 | $0.0073728 |
| Total | | | $0.0901120 |

| Study block | USD |
|---|---:|
| Prior smoke actual | $0.0000890 |
| Prior Wave 1 dev actual | $0.0503660 |
| 12 dev_r maximum | $1.0813440 |
| 48 main maximum | $4.3253760 |
| Projected total ceiling | $5.4571750 |
| Hard cap | $5.6000000 |
| Buffer | $0.1428250 |

The dev_r guard defaults to $1.10. Keep both prior actuals outside its ledger
and count them once toward the study cap. The buffer grants no extra calls.
The original K1 fallback amount assumes Wave 1 limits. At raised ceilings
48 pairs would cost up to $0.3145728 and exceed the original $0.1916928
allocation. This addendum does not authorize higher K1 spending.

## K1 Constructed-Pair Audit Addendum (22 December 2026)

Both M1 waves failed the fixed variation gates. These are separate dev results.

| Wave | Actual USD | V | Semantic failures | K_mix | K_choice | Usable PR | Valid J | Gate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| dev | $0.0503660 | 47/48 | 0/48 | 1/12 | 0/12 | 4/12 | 47/48 | FAIL |
| dev_r | $0.0949087 | 44/48 | 3/48 | 4/12 | 2/12 | 12/12 | 48/48 | FAIL |

Wave 2 reported 3/108 Luna turn slots truncated, all on turn 1 of dev_r05.
The 108 counts the three-turn allowance. There are 36 Luna first turns.
This triggers K1. No third dev wave and no $4.33 main rollout. The original
primary claim is abandoned. K1 asks how graders distinguish constructed pairs
and makes no live-trajectory failure-rate claims.

Before any held-out grading freeze the largest validated cyclic prefix
(48 → 42 → 36 untouched tasks, six equal strata) using the manifest above.
Verify the archived digest, corpus, protocol and code before live dispatch.
Apply one SQL tokenizer to both candidates. Strip comments, standardize space
and case, preserve strings and reject identifiers containing any provenance
substring (gold, symptom, naive, bad, bug, fix, broken, patch). Compare original
and canonical typed results on every fixture under the same trusted ANALYZE.
Both must pass 3/3 public cases. Gold must pass 24/24 private cases and
the symptom query must fail at least 12/24 semantically. Stop on disagreement.

Shuffle tasks with Random(20261222). Freeze one blind PR from the specification
alone. Shuffle the ordered gold and symptom pair with Random("20261222:" +
task_id) and obtain two independent pointwise J judgments in that order,
each seeing one canonical query and identical passing public results.
Invalid J defers to V. Keep the recalibration three-case envelope and sibling
rules. P requires every retained case and defers to V if none survive. After
scores freeze, report retained cases / 3K, number of unusable sets, reference
agreements / retained cases and the fraction of P gold rejections with at
least one wrong retained expectation. Never exclude or rescore on this audit.

| Gate on (gold, symptom) | Outcome | Strict U | Fallback U |
|---|---|---:|---:|
| (1, 0) | win | 1 | 1 |
| (1, 1) | both_pass | 0.5 | 0.5 |
| (0, 0) | neither_pass | 0 | 0.5 |
| (0, 1) | inverted | 0 | 0 |

V always scores 0.5. For both rules average paired P − V, J − V and P − J
over all K tasks equally. Use the same sorted stratified paired task bootstrap
(20,000 draws, seed 20261222, interpolated 95% percentile intervals) and
report all leave-one-family-out means and whether every mean exceeds zero.
Report candidate bug catch and gold rejection per label, precision among
passes, coverage, wrong passes and abstention per 2K candidates. Separately
report strict task coverage, wrong ship and abstention as defined above.
Empty denominators are null. Report stratum counts, character lengths and J
pass rates by shuffled position and label. These contrasts are diagnostic.

Only dev_r06 reaching 4,059/4,096 completion tokens motivates the pre-freeze
probe_k1 increase. Regular probe stays at 4,096. At Luna $0.10/$0.50 per
million input/output tokens, including reasoning, K1 supersedes the earlier
fallback estimates for planning. Live spend still requires approval.

| Stage | Input / output | Calls per task | Maximum USD per task |
|---|---:|---:|---:|
| probe_k1 | 8,192 / 6,144 | 1 | $0.0038912 |
| judge | 8,192 / 2,048 | 2 × $0.0018432 | $0.0036864 |
| Total | | 3 | $0.0075776 |

48 × $0.0075776 = $0.3637248 worst case under --cap-usd 0.40.
Prior actuals of $0.0000890 smoke + $0.0503660 dev + $0.0949087 dev_r
= $0.1453637. The cumulative ceiling is $0.5090885 of $5.60.
The supplied planning figures of $0.1454537 prior and $0.5091785 cumulative
include an unattributed $0.0000900 margin above those sums. Keep that margin
outside the ledger and reconcile before live approval.
