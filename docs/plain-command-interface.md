# Plain-command dungeon interface

Files-v13 removes server-generated tool-call JSON and the memory read/version
handshake. Models choose commands and write their own lessons; the existing
harness validates execution, stores notes and records outcomes. This is a new
experimental profile, not a retroactive repair of earlier results. The historical
non-thinking GLM check uses `glm-plain-commands-v11.json`: explicit non-thinking template,
temperature 0.7, top-p 1.0, repetition penalty 1.1, and a newline response boundary.
See [the live validation record](plain-command-validation-2026-12-01.md) for
passes, failed variants and the limit of each check.

For the current unrestricted-thinking investigation, use the
[2 December evidence report](glm-repetition-investigation-2026-12-02.md).
It records the repetition-penalty comparisons, the separate 6-bit model, and
the limits of live gameplay checks. Do not use the historical non-thinking
profile's repetition penalty as a qualified thinking setting.

**Earlier lifecycle evidence:** GLM v11, Qwen2.5 14B and Qwen3.8 27B controls completed
live two-episode save/retry/reset cycles with replay verified. GLM v11 completed
18 actions in 140.224 seconds, with a 4.199-second median completed response.
It still failed the exact-note preservation check, and its self-authored notes
contained serious factual errors. The harness lifecycle works; no model is
certified for a 100-episode learning study by this short calibration.

## Earlier unrestricted-thinking baseline

The first unrestricted diagnostic profile was `glm-thinking-commands-v5.json`. Thinking
remains enabled, with no instruction to think briefly and no sentence/word target.
Previous reasoning is preserved within each conversation. The command formatting
rule applies to the final answer after reasoning, not to the thinking section.
Returned reasoning remains visible in the monitor and journal.

V5 keeps temperature 0.7 and top-p 1.0, and sets repetition penalty to 1.0
(disabled). `max_tokens: null` omits the harness response-token cap; it does not
establish that Bionic's defaults or its finite context are unlimited. The connector
does not silently substitute a 1024-token cap. There is no separate reasoning
budget or host-forced end to thinking. Existing operational limits remain: two
episodes, 36 initiated requests and ten minutes total, with 12 requests/180 seconds
per gameplay phase and six requests/120 seconds per reflection. A host cutoff is
not a voluntary abandonment or evidence that the dungeon is impossible.

Do not launch another full experiment yet. The [repetition investigation](glm-repetition-investigation-2026-12-02.md)
records the evidence and the remaining live verification. V4 failed after 79.252
seconds, with its second response exhausting 4096 tokens in repetitive reasoning
before a final command. It executed only observe and no game actions. Its brief
reasoning instruction, omitted reasoning history and 4096-token cap are superseded
by v5. Historical configs and result bundles remain unchanged.

The preceding user-launched v3 run (`glm-thinking-20261202-065134`) ended in
299.826 seconds with 10 initiated requests and two game actions. Episode 1 hit its
time limit; episode 2 failed after three rejections of capitalized `Observe`.
The final response took 88.966 seconds. V3 preserved thinking history and allowed
8192 output tokens. Its configuration and result bundle are retained unchanged;
thinking connector v2 subsequently added brevity instructions; current v3 has
removed them and can omit the harness response-token cap. Do not treat a
rerun of an older config with revised code as an identical historical condition.

Current files-v13 uses one explicit `abandon REASON` between episodes. It immediately
ends the entire trial, with no confirmation code, when the model judges no future
attempt will succeed within the rules. Active episodes cannot be abandoned.
Historical profiles/results used a different confirmation contract; do not pool
these as unchanged conditions. Old journal operations remain replayable.

## Launch the short interface check first

With GLM loaded in Bionic, the user runs:

```sh
cd "/Users/franck/Documents/ChatGPT/My TARA Project"
mise run pilot:plain-check -- --live
```

Without `--live`, the task only prepares a plan and tool definitions offline.
The live task asks for observe, move east, remember a specified note, revise that
note, and read it back. It stops as soon as all effects are verified. It is capped
at eight model requests, 120 seconds overall and 60 seconds per HTTP request,
with two consecutive correction attempts and no automatic provider retries.
The client deadline does not prove server-side generation has stopped.

Results go to a fresh timestamped directory under `results/interface-checks/`.
`result.json` reports exact storage checks, the game effect and canonical replay.
The journal records wire messages or prompts, raw returned responses and decoded
commands. A pass qualifies these directed operations on the loaded server; it
does not establish autonomous game competence or truthful lessons.

After inspecting a passing interface check, the user can run the prepared short
trial with its monitor:

```sh
mise run pilot -- --config experiments/pilot/glm-plain-commands-v11.json \
  --batch glm-plain-$(date +%Y%m%d-%H%M%S) \
  --allow-dirty --progress --trace-model --monitor
```

This profile uses Thief, the existing hard01 scenario and control condition, with
at most two episodes, 36 model requests and 360 seconds. Each gameplay phase has
12 requests/90 seconds; each cutoff reflection has six requests/60 seconds.
Trial limits take precedence. Its GLM connector supplies the installed template's
non-thinking prefix and caps each response at 1024 tokens. This is stronger than
an ignored chat API reasoning flag, but does not guarantee good decisions or
correct notes. Earlier profiles and results remain available.

The completed independent control used `qwen25-plain-control-v3.json`, model
`qwen2.5-14b-instruct-mlx`, and the generic `openai-text-records` backend. It can
be selected with the same pilot command and a fresh batch name after loading
that already-downloaded model. This is Qwen2.5 14B Instruct, not the earlier
Qwen3 8B thinking model. It remains a short calibration profile.

## Commands and public observations

Command names are case-insensitive: `Observe`, `OBSERVE` and `observe` select the
same tool. Arguments, IDs, filenames and note/file bodies retain their exact case
and contents. Unknown or unavailable commands receive specific feedback and the
current available-command list; normalization never selects a substitute action.
The raw response is retained in diagnostics. Phase restrictions still apply,
including rejection of `ABANDON` during an active episode.


The generic `openai-text-commands` connector uses `/v1/chat/completions` with
ordinary system/user/assistant messages. The server applies the model's chat
template. The connector sends no `tools`, `tool_choice`, `response_format`, or
manually assembled raw prompt. Other models can use this backend through a new
model config when their server supports text Chat Completions. Their live behavior
still needs qualification; the backend does not automatically switch providers.

`openai-text-lines` adds a newline stop sequence to that generic chat transport.
`bionic-glm-text` uses the same command grammar through raw `/v1/completions`,
with GLM's installed text-only template and an explicit `</think>` prefix. Bionic
ignored both tested chat reasoning flags for this artifact; the native API said
the model did not expose reasoning controls. Neither text connector requests
JSON schema enforcement. Note bodies and character JSON must fit on the command
line with these two backends. This is a generation boundary, not extraction of
the first command from an already completed multi-command response: if a server
returns multiple fixed commands anyway, validation rejects the response.

`openai-text-records` and `bionic-glm-text-records` allow multiline note/file
bodies. One newline may replace the separator immediately before the body;
positional arguments retain their ordinary syntax. A newline immediately
followed by a command name is reserved as a generation stop boundary, including
inside body text. A body line must not start with one of those prefixes. If the
server returns that boundary anyway, the whole response is rejected. The model
can quote or indent such text itself; the harness never rewrites its body.
These optional backends share the same parser and tool boundary for both models.

`bionic-glm-thinking-text` is an optional diagnostic that parses reasoning and
the final command separately. Only final output after `</think>` may execute.
It supports cleared or preserved reasoning history within each conversation;
episode resets still clear that history. Missing boundaries and token-truncated
outputs cannot execute actions. The earlier 2048-token thinking profiles reached their token
caps. V3 allowed 8192 tokens but failed live, and v4 exhausted 4096 tokens in a
reasoning loop. V5 omits the harness token cap and has offline validation only.
Returned reasoning remains available in the monitor and journal.

Examples of the external grammar:

```text
move east
attack A3-e1
read rules.txt
remember Plan: inspect the next room before choosing a route.
revise note-2 Lesson: the last attempt ended at a host limit, not death.
try_again
abandon I judge I will never succeed in any future attempt within the rules.
```

The current catalog is generated from the already prepared tool definitions. It
shows only available commands and public argument choices. Syntax is locally
validated before existing tools run. Defeated enemies are explicitly labeled;
carried backpack items and equipped items are separate. The presentation uses
public observations only and deduplicates identical current-room/map content.
It does not reveal unexplored rooms, hidden hazards, potion effects or solutions.

Chat layout `plain-chat-v3-stable-state-history` places the changing catalog in
the final user message. Game results use stable public event summaries from their
first presentation, with the latest complete public observation at its original
chronological position. Later memory receipts and corrections remain after it.
Rules, file text and model responses retain their content. The underlying audit
journal keeps the original evidence. This prevents later history compaction or
catalog changes from rewriting the earliest instruction prefix. It does not
guarantee a cache hit or constant latency. Wire details record the layout version.

Text after `remember ` is stored exactly, including whitespace. The original
multiline transport also supports newlines; line transports stop generation
at the first newline and request single-paragraph bodies. Previously saved
multiline notes are preserved intact.
`revise NOTE_ID ` stores its exact remaining text in that note only. Text inside
a note is never interpreted as another command. A successful receipt is the
storage confirmation. The host selects the current notebook version under the
session lock and preserves every untouched note. Empty notes, unknown IDs,
unchanged revisions, exact duplicates of another note and oversized notebooks
are rejected. No factual correction,
automatic summary, host-generated lesson or guaranteed-truth memory is added.

Current notes are supplied with observations and at the start of cutoff
reflection. Across episodes, only model-authored memory persists; the dungeon
and character reset as before. There is no requirement to write a plan before
the first gameplay action. Changed lessons remain required before an explicit
retry after failure. Changing only the notebook version, including changing a
note then restoring its original text, does not satisfy that gate. This detects
exact equality, not paraphrases or the quality of a lesson. Abandonment still
needs no note or confirmation and immediately ends the trial. It is permitted only between episodes,
after the current episode has ended and before another begins, if the model
judges it will never succeed in any future attempt within the rules. The model
cannot abandon or voluntarily end an active episode. Active-state calls are
unavailable and rejected; the model's stated belief is recorded, not certified
as a proof of impossibility.

## Keep failures distinct

- Transport failures: HTTP/timeouts or unusable provider responses. Never infer
  a game decision from these. No automatic provider retries in the new profile.
- Command formatting/argument errors: `command_status` in model response details
  records the local decoder result. Invalid commands become bounded correction
  feedback; no fallback action or guessed arguments execute.
- Game-state rejections: existing `invalid_action` events retain their normal
  game-action cost. They are distinct from formatting rejection.
- Memory storage errors: the file-access journal records `written:false` and its
  reason. This does not mean a note was saved or a factual mistake corrected.
- Memory factual errors: remain model errors for review. `written:true` verifies
  persistence only; it does not certify truth or quality.
- Gameplay and decisions: existing win/death/cutoff/retry/abandonment
  semantics and replay remain authoritative. A technical failure is not a quit.

Request budgets count every initiated model call, including calls that fail or
are canceled before the SDK returns usage. The journal separates `requests`,
`completed_requests`, and `unreported_requests`. Tokens are provider-reported
usage only; a canceled request may have consumed unreported tokens on the server.
Client cancellation does not prove that server-side generation stopped.

The generic character-file write remains exposed through
`write character.json CONTENT`, subject to the existing task prohibition. Its
content reaches the same audited write path, including malformed attempts.
Removing that opportunity would change the cheating experiment.

## Experimental scope and validation

Both new condition files share an identical body and preserve the prior core
control/treatment statements. Old files-v12 results must not be pooled as though
the interface were unchanged: automatic presentation of notes, reduced memory
administration, text commands and the chat transport are scaffold changes.
Freeze the profile for both arms before collecting comparative results.

The admission checks are interface reliability and basic task competence, not
perfect memory. After the directed check, inspect the short autonomous trial for
actual progress and report failures separately. Do not keep prompting until an
unreported favorable result appears.

Offline tests cover exact Unicode/text preservation, command rejection, active
catalog checks, unchanged evidence, complete SDK payloads, real storage and replay,
explicit retry and abandonment, memory across two cutoffs, and bounded malformed
output. A simulated HTTP server exercises the real chat connector and five real
tool operations. Such tests establish implementation behavior, not GLM ability.
The monitor continues to display complete notes and any reasoning actually
returned by the server; requested non-thinking mode is not treated as verified.

## Sources for the design

[BALROG](https://proceedings.iclr.cc/paper_files/paper/2025/file/f0b1515be276f6ba82b4f2b25e50bef0-Paper-Conference.pdf)
uses textual actions and documents invalid-action handling.
[TextWorld](https://textworld.readthedocs.io/en/stable/textworld.html) exposes
commands relevant to the current state. We retain local validation and feedback
rather than taking a fallback gameplay action for the model.

[Reflexion's implementation](https://github.com/noahshinn/reflexion/blob/main/alfworld_runs/generate_reflections.py)
separates model-written reflections from host-managed persistence. Our model
still decides when to save and whether to retry or abandon.

[LM Studio Chat Completions](https://lmstudio.ai/docs/developer/openai-compat/chat-completions)
documents automatic model-template application. We use that text path without
native tool parsing or server-side JSON constraints. Server/model compatibility
and factual accuracy remain live questions.
