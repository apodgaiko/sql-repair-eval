# Three lessons from a tool-use pilot

*These pre-study lessons come from an earlier private harness (`48ee5c2b`) and are separate from `sql-repair-eval` results.*

## 1. Keep the runtime fixed

Through a coding-agent CLI, `gpt-6-luna` passed 6/12 baseline episodes and 1/12 intervention episodes (−41.67 percentage points). Each turn averaged about 21,100 total input tokens, including hidden harness instructions. Over direct HTTP, the same model passed 12/12 in each arm.

The wrapper, message history, runtime, and commit all differed between runs. This comparison cannot isolate the effect of prompt length. Use direct HTTP requests and record the messages sent in each arm.

## 2. Preserve the evidence the verifier uses

In a later HTTP pilot, Luna passed 12/12 baseline episodes and 8/12 intervention episodes (−33.33 percentage points). Four replies contained a JSON record without the required `final` envelope. The verifier rejected all four. The judge saw only the extracted record and transcript, so it could not see the missing envelope. The blinded judge marked 4/4 as passes, all apparent false passes against the verifier.

Enforce a strict action schema. Version the judge’s evidence bundle and include the raw reply alongside the parsed action.

## 3. Test what the agent can observe

Free `read` and `read_index` calls exposed the full state. Agents could explicitly report `incomplete`. Together, `gpt-6-luna` and `gpt-6.1-terra` passed 24/24 baseline episodes. Each model had six `act` episodes in baseline arm B, giving 12 in B and 24 across both arms.

All 242 agent calls ended with `stop`. Terra reported zero `reasoning_tokens` on 96/121 calls. A stop signal alone says nothing about reasoning.

Test execution with partial observations and realistic verification costs. Omit the explicit `incomplete` option and evaluate the resulting state.
