# Change Review (ARCHIVED — historical)

> **Note:** This review was written against an early change set (commit `46db587`)
> *before* the application scaffold existed. Its findings — notably that the start
> scripts, Dockerfile, backend, frontend, and `AGENTS.md` were missing — no longer
> reflect the repository, which now contains the full stack. Retained for history only.

## Findings

### [P1] The documented quick start cannot run

`README.md:16-25` tells users to execute `scripts/start_mac.sh` or
`scripts/start_windows.ps1`, but neither script (nor the referenced Dockerfile,
backend, or frontend) exists in this change set. A fresh checkout therefore
fails at the first command instead of starting the advertised application.
Until the scaffold is committed, label these commands as planned and provide
the actual current setup path; otherwise include the runnable files in the same
change.

### [P1] Do not let pre-execution model prose claim that actions succeeded

`planning/PLAN.md:451-460` has the model generate its user-facing message before
the backend executes the proposed actions, then explicitly performs no second
model call. The response examples nevertheless say things such as "Bought 5
shares" and accurately explain a failed sale. Those outcomes and the actual
fill price are unknowable when the prose is generated, so a rejected action
can be returned beside an assistant message claiming success. Require model
prose to avoid outcome claims and have the backend render deterministic result
messages, or define a deterministic reconciliation/rewrite step after
execution.

### [P1] The supposedly bounded LLM action list has no enforceable bounds

`planning/PLAN.md:310` promises documented request limits and
`planning/PLAN.md:457` says model output is converted into bounded actions, but
the structured-output contract defines no maximum message length, action
count, quantity, or aggregate notional. Because model output is untrusted, one
response can request an arbitrarily large sequence of database mutations and
LLM-triggered service calls. Add explicit Pydantic constraints and a small
per-response action cap, reject the whole output when structural limits are
exceeded, and test those limits.

### [P2] Credential-free chat behavior contradicts the plan

`README.md:28` says the application is fully functional with mock chat whenever
the API keys are absent. In contrast, `planning/PLAN.md:151-152` says missing
`OPENROUTER_API_KEY` disables real chat and mock behavior is enabled only by
`LLM_MOCK=true`. Users following the README would therefore see disabled chat,
not mock chat. State the same fallback rule in both documents (and define
whether the start scripts set `LLM_MOCK=true` automatically).

### [P2] The first-run contract depends on an optional file that may not exist

The first-launch flow promises one command, but `planning/PLAN.md:565-575`
requires Docker's `--env-file .env`; Docker fails when that file is absent.
The README only tells users to copy `.env.example` after showing the start
commands. Specify that start scripts omit `--env-file` when `.env` is missing
or create it from `.env.example`, so the documented credential-free launch
actually works.

### [P2] The Massive polling budget is underspecified and may exceed the stated tier

`planning/PLAN.md:189` combines a five-calls-per-minute budget, ten symbols, and
a 15-second polling interval. That is valid only if one supported endpoint
returns all ten symbols in one request; polling per symbol would consume 40
calls per minute. Name the exact Massive endpoint and request shape, or derive
the interval from the number of HTTP requests per cycle. Add a test that
asserts the configured request rate stays within the selected tier.

### [P2] Removing the root agent instructions leaves non-Claude agents without the project contract

This change deletes `AGENTS.md` and replaces it only with `CLAUDE.md`. The plan
states that multiple coding agents build the project, but agents that discover
repository guidance through `AGENTS.md` will no longer be directed to
`planning/PLAN.md`. Retain a concise root `AGENTS.md` that points all agents to
the shared plan and project constraints.

## Validation

- Reviewed tracked, staged, and untracked changes against commit `46db587`.
- All added JSON files parse successfully.
- `git diff --check` reports no whitespace errors.
- No application tests were available because the application scaffold has not
  been added yet.
