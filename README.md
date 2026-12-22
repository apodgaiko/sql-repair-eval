# Which passing SQL repair would you ship?

Two repairs pass every public test. Should a model write more tests or judge each query?

**The answer depends on what happens when both queries fail review.** On 48 constructed pairs, generated tests gave a 76.0% chance of shipping the valid query when abstention earned zero. The pointwise judge gave 67.7%. If the system instead picked randomly after rejecting both, the judge edged ahead, 83.3% to 81.3%. Neither comparison established a winner.

## The decision

Each held-out task pairs a valid query (gold) with a deliberately flawed one (symptom). Both pass three public cases. Only gold passes all 24 hidden cases. The protocol, tasks, queries and reference implementations were [frozen](manifest.json) before grading.

- **V** keeps both public passes.
- **P** asks a model for three small databases and expected rows from the specification alone. It runs both queries on every legal example. With none usable it keeps both.
- **J** asks a model to grade one query at a time. It sees the issue, contract, schema and passing public results. It never sees the other query.

Choose uniformly among passing queries. A win keeps only gold. An inversion keeps only the flawed query. Strict utility U counts abstention as zero. Fallback utility U_fb gives it the public baseline of ½.

| Gate | Win / both / neither / inverted | U | U_fb | Strict ΔU vs V, pp [95% CI] | Bugs caught | Gold rejected |
|---|---:|---:|---:|---:|---:|---:|
| V | 0 / 48 / 0 / 0 | 50.00% | 50.00% | 0 [0, 0] | 0/48 | 0/48 |
| P | 30 / 13 / 5 / 0 | 76.04% | 81.25% | +26.04 [16.67, 34.38] | 35/48 | 5/48 |
| J | 32 / 1 / 15 / 0 | 67.71% | 83.33% | +17.71 [5.21, 30.21] | 47/48 | 15/48 |

![K1 paired decisions](figures/k1_paired_decisions.svg)

P minus J changed sign from +8.3 percentage points under strict scoring to −2.1 with fallback. Both paired bootstrap intervals include zero. J gave no explanation for its 15 gold rejections. All five P gold rejections traced to incorrect expected rows.

## When the test is wrong

In [test_09, retained probe 2](REPORT.md#the-boundary-error-in-test_09), responder 3 starts a shift at `ts=8`. An override for responder 9 covers **[6, 9)** and still takes precedence. The generated test expected `[3,3,1]` for team 3, responder 3, one incident. Both gold and the Python reference assign all three incidents at times 6, 7 and 8 to responder 9. The test rejected gold. On `test_30`, P caught a query that counted the author’s organization. J rejected both queries.

## Why constructed pairs?

The original repair pilots produced too few meaningful choices. In wave one, 47/48 repairs passed public checks and 0/48 failed semantically. After one recalibration, 41/48 passed the full suite on turn one. Three failed semantically and three Luna responses truncated on that turn.

Both waves missed the [preregistered variation gates](PREREG.md). We stopped before a third wave or the $4.33 rollout. The K1 diagnostic cost $0.0716, bringing recorded study spend to $0.2170 of $5.60.

These pairs cannot estimate live repair failure rates. Both graders used `gpt-6-luna`. Four Wave B tasks retain possible style cues. See the [technical report](REPORT.md) and [earlier harness lessons](docs/harness-lessons.md).

## Reproduce offline

Python 3.11+ needs no packages. Local replay regenerated all three reports byte-for-byte in under two seconds.

```sh
./reproduce results/k1_live/k1_results.json /path/to/out
export PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
python3 -c 'from sql_repair_eval import manifest; assert manifest.verify("manifest.json", "aeafb022dc3e918eaa573f3766f31e1ac3a8769b1c6f8c9558aa34d7be4e0698")'
python3 scripts/make_figure.py
```

Full containment tests require macOS Seatbelt and the Homebrew Python and SQLite layout.

```sh
python3 -W error -m unittest discover -s tests -v
python3 tests/audited.py
```

Aleksandr Podgaiko designed the problem framing, scope, preregistered gates and review decisions. Multi-model AI agents assisted with implementation, task authoring and independent audits under deterministic Seatbelt and Python verification.
