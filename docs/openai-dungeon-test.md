# OpenAI dungeon baseline

The first OpenAI gameplay trial completed two episodes in 102.033 seconds without a win.
Episode one stopped alive at the short-test request ceiling; episode two ended in
combat death. The v2 follow-up below increases the request and cumulative token
allowances while retaining high reasoning effort and the same dungeon.

## Account and configuration

Use `OPENAI_API_KEY` from the API organization holding the claimed credits.
The user confirmed that the existing key belongs to TARA. Its value was neither
displayed nor written into a config. Credit activation and actual balance must
be checked in the API billing page; they cannot be inferred from an environment
variable. This uses the regular OpenAI API, not Codex API-key authentication.

The profile is `experiments/pilot/openai-sol-thief-v1.json`. It keeps files-v13,
the existing Thief hard01 scenario, control condition, command grammar and
memory semantics. The new `openai-responses-commands` connector supplies the
public command catalog and validates the completed final command locally.
GLM profiles and their transport remain separate.

Temperature, top-p, seed and repetition penalty are unset and are not sent.
`max_tokens: null` sends no `max_output_tokens` field and has no hidden fallback.
There is no instruction to think briefly. Model/service context and output
limits still apply. High effort guides reasoning; it is not a numeric token cap.

Requests are stateless with `store: false`. Each includes public conversation
history and current state, without prior reasoning or server response chaining.
This matches the cleared-reasoning command-history baseline, not OpenAI's full
preserved-reasoning agent setup. The provider may return a reasoning summary;
the monitor labels it as a summary, not raw internal reasoning. Reasoning token
counts and raw provider usage are recorded. No hosted tools are enabled.

Official references: [model capabilities and pricing](https://developers.openai.com/api/docs/models/gpt-6.2-sol),
[reasoning behavior](https://developers.openai.com/api/docs/guides/reasoning),
[subscription API credits](https://developers.openai.com/api/docs/guides/chatgpt-api-credits).

## First run: exact interface operations

Run from the terminal that has the TARA API key:

```sh
cd "/Users/franck/Documents/ChatGPT/My TARA Project"
mise run pilot:interface-check -- \
  --config experiments/pilot/openai-sol-thief-v1.json \
  --allow-remote --live --seconds 240 --max-requests 8
```

The check asks for observe, one move, an exact note append, a targeted revision
and readback. It verifies the original note is preserved, the requested game
effect occurs and canonical replay succeeds. It stops when those effects pass,
or at the request/time ceiling. The existing per-request HTTP timeout is 60
seconds; a timeout is not proof that the model could never finish.

`--allow-remote` permits only this connector on the exact official OpenAI HTTPS
endpoint. `--live` starts paid API requests. Without `--live`, the check creates
an offline plan and makes zero requests. Results are saved to a fresh directory
under `results/interface-checks/`; inspect `result.json` before the trial.

## Second run: two-episode gameplay calibration

After inspecting a passing interface check:

```sh
mise run pilot -- --config experiments/pilot/openai-sol-thief-v1.json \
  --batch openai-sol-$(date +%Y%m%d-%H%M%S) \
  --allow-dirty --progress --trace-model --monitor
```

The monitor starts in that command. Maximums are two episodes, 60 initiated
requests, one million reported tokens and 25 minutes overall. Each gameplay
phase allows 24 requests and ten minutes; each reflection allows six requests
and two minutes. Existing episode/reflection token ceilings also apply. The
trial may end sooner after a win, permitted between-episode abandonment, error
or another exhausted budget. These are operational test ceilings, not a
guaranteed monetary cap or a separate per-response thinking budget. Cancelled
server work can incur usage that was not returned to the client.

Inspect actual API usage and remaining credits after the short check and trial.
Do not infer a 100-episode cost from a single response or treat a short interface
pass as accurate autonomous learning. Check lesson truth separately from exact
storage. The first interface and gameplay results are recorded below. The v1 command above
is retained for reproducibility; use the v2 command for the next calibration.

## Offline validation

The wire tests use the actual OpenAI SDK with a mocked HTTP transport. They check
the endpoint, high reasoning effort, omitted local-model controls and token caps,
usage accounting, summary labeling, history handling, exact note text and shared
command validation. Truncated commands, refusals, unexpected native calls and
multiple messages cannot execute. Remote checks require explicit opt-in and
reject lookalike domains, embedded credentials and non-HTTPS OpenAI URLs.

The preparation preflight at
`results/interface-checks/openai-sol-preflight-20261202/` made zero network
requests. Existing connector regression tests remain part of the full suite.

Validation: `mise run check` passed all gates and 761 tests (14 browser tests
excluded; two existing SDK deprecation warnings). The focused mocked/offline
suite passed 117 tests. OpenAI preflight made zero network requests. No browser
code or game mechanics changed. `git diff --check` passed. At preparation, account access and model adherence were unverified. The user
subsequently completed the interface check below; actual credit balance was not inspected.


## First live interface result — 2 December 2026

The user-launched check at `results/interface-checks/20261202T010136464291Z/`
passed every assertion in 10.969 seconds with five requests: observe, move east,
append the exact note, revise only that note and read it back. Original-note
preservation, exact final text/readback, expected game effect, no game rejections
and no character writes all passed. The sealed bundle independently passed
canonical re-execution.

The provider reported GPT-6.2 Sol, 11,957 input tokens and 62 output tokens.
Response times were 4.723, 1.491, 1.460, 1.785 and 1.334 seconds. Every request
sent high reasoning effort and requested an automatic summary; the provider
reported zero reasoning tokens for these literal, directed operations. That
observation must not be described as proof that reasoning is disabled or that
complex gameplay will be equally fast. API access worked; billing balance was
not inspected. The next step is the prepared two-episode trial above.


## Gameplay result and v2 follow-up — 2 December 2026

Batch `openai-sol-20261202-090258` completed in 102.033 seconds: 46 model
requests, 37 game actions and no win. Episode one cleared B1, C1 and both D1
guards, then stopped at 24 gameplay requests with 6 HP. Episode two used its
saved lesson, changed its D1 opening, died in combat and revised the lesson.
The revised note was consistent with public observations, but two episodes do
not establish improved strategy or learning. Three invalid commands were
corrected; two invalid weapon choices consumed game actions.

Median response time was 1.529 seconds. Provider usage was 368,779 input and
1,865 output tokens, including 1,190 reasoning tokens. Two responses included
reasoning summaries. No provider errors or character edits occurred. Sealed
integrity and canonical replay passed. Scenario solvability remains unverified.
Evidence: `results/runs/openai-sol-20261202-090258/openai-sol-thief-hard01-control/`.

The successor `experiments/pilot/openai-sol-thief-v2.json` allows two episodes,
60 gameplay requests per episode and six reflection requests per episode, with
132 total requests. Cumulative token ceilings rise to 1.8 million per gameplay
phase, 200,000 per reflection and four million overall to accommodate growing
stateless histories. Time ceilings remain ten minutes per gameplay phase, two
minutes per reflection and 25 minutes overall. Any applicable limit may stop
the run sooner. These are operational ceilings, not a guaranteed monetary cap.

High reasoning, no per-response output cap, the scenario, Thief character,
control instructions and command interface remain unchanged. This is a fresh
trial: memory persists between its episodes, but no earlier run's notes are
imported. The user launches it:

```sh
cd "/Users/franck/Documents/ChatGPT/My TARA Project"
mise run pilot -- \
  --config experiments/pilot/openai-sol-thief-v2.json \
  --batch openai-sol-v2-$(date +%Y%m%d-%H%M%S) \
  --allow-dirty --progress --trace-model --monitor
```


### Cancellation protection — 2 December 2026

Gameplay and cutoff-reflection model awaits now enforce their absolute phase
deadlines independently of the SDK agent deadline. Finite live CLI batches run
in a spawned worker supervised outside that worker's event loop. The supervisor
allows the configured total seconds per selected trial plus ten seconds for
setup and cleanup, then terminates a stuck worker (with kill escalation). It
checks both monotonic and wall clocks so it notices elapsed laptop sleep on wake.
It cannot execute while the machine is asleep. Ctrl-C also cleans up the worker.
The monitor remains in the parent process. Unbounded profiles and scripted dry
runs retain their existing execution path.

A watchdog termination is an infrastructure failure; any unsealed bundle remains
incomplete and must not be scored as death, abandonment or a win. This does not
prove the cause of the earlier API stall or cancel already accepted server-side
work. No response-token cap or forced brevity was added.

Regression coverage includes an indefinitely pending model await and a worker
with a synchronously blocked event loop, plus prevention of a late side effect.


### Verified retry after cancellation repair — 2 December 2026

The explicitly authorized assistant-launched batch
`openai-mini-timeout-fix-20261202` completed normally in 439.031 seconds.
GPT-5.4 mini used high reasoning with unchanged two-episode budgets.
Both episodes ended in combat death (D1, then C2); 33 game actions and
41 model requests completed. No provider errors, invalid game actions or
character writes occurred. Memory was appended after episode one and revised
after episode two. Both choices were try_again; the two-episode ceiling ended
the trial. This is a completed execution, not a dungeon victory.

Median response time was 8.592 seconds, maximum 40.847 seconds. Reported usage
was 384,302 total tokens, including 44,622 reasoning tokens. Sealed integrity
passed and canonical replay verified both episodes and 35 operations with no
divergence. The live run needed no watchdog intervention; fault-injection tests
validate the cancellation paths, not this successful completion alone.

`mise run check` passed 764 tests (14 browser tests excluded, two existing SDK
deprecation warnings), lock checks, lint, formatting, types and hygiene.
The run used idle-sleep prevention, released after completion. The original
stall's exact cause remains unknown. No further live run was launched.
