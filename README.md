# Tokenograph

Tokenograph reads the transcript a coding agent writes while it works and turns it into
one page of numbers you can act on: how fast the model ran, where the wall-clock time
went, what the session cost, what is in the context window right now, and when the
prompt cache was lost and rebuilt. It reads Claude Code transcripts, Codex CLI rollouts,
Antigravity (`agy`) transcripts and pi session files. Python standard library only, no
build step, and analysis never calls a model or an API.

![Tokenograph panel for a synthetic 16-hour run: stats row, activity timeline and context ledger](examples/sample-panel.png)

It started as a clean-room equivalent of the run-stats panel Han Xiao posted for a
16-hour autonomous coding run ([Han Xiao's post on X](https://x.com/hxiao/status/2095609195030864347)).

**Development beta, 2026-09-11.** The session panel, live terminal telemetry, tool
details and the opt-in Starship summary are in use in our own sessions. This is a source
checkpoint, not a package release. The screenshot above is a synthetic run;
[A real session](#a-real-session) reads the panel for a real one.

Agents starting a session in this folder: read `AGENTS.md` first. The evidence behind
every claim below is in `docs/field-notes.md`.

## Contents

- [What you need](#what-you-need)
- [Install](#install)
- [Quick start](#quick-start)
- [Words used on the page](#words-used-on-the-page)
- [A real session](#a-real-session)
- [Starship prompt integration](#starship-prompt-integration)
- [Terminal viewer](#terminal-viewer)
- [Command reference](#command-reference)
- [Supported harnesses](#supported-harnesses)
- [The panel, card by card](#the-panel-card-by-card)
- [How it works](#how-it-works)
- [Fleet and herdr](#fleet-and-herdr)
- [Graph export](#graph-export)
- [What we learned building it](#what-we-learned-building-it)
- [Roadmap](#roadmap)
- [Data model](#data-model)
- [Files](#files)
- [Limitations](#limitations)
- [License](#license)

## What you need

- **Python 3.8 or newer.** Nothing else is needed for the panel, the fleet view, and the
  JSON and graph exports.
- **A session from a supported agent** on this machine: Claude Code, Codex CLI,
  Antigravity (`agy`) or pi. Tokenograph reads their local transcript files.
- **Optional extras.** [Starship](https://starship.rs) and zsh for the prompt summary.
  Node.js 20 or newer for the terminal viewer. [herdr](https://github.com/ogulcancelik/herdr)
  for agent states in the fleet view.

## Install

Any of these works; none pulls in a dependency.

```sh
git clone https://github.com/AI-et-al/Tokenograph && cd Tokenograph
python3 -m tokenograph --version              # run from the checkout, nothing to install
pipx install .                                # or: pip install .  -> a `tokenograph` command
pipx install --editable .                     # same, but edits to the checkout take effect
pipx install git+https://github.com/AI-et-al/Tokenograph
```

The examples below use `tokenograph ...`. From a checkout without installing, substitute
`python3 -m tokenograph ...`.

## Quick start

```sh
tokenograph list                          # sessions on this machine, newest first
tokenograph build latest -o panel.html    # one self-contained HTML file; open it anywhere
tokenograph serve latest --open           # a live panel that follows a running session
tokenograph fleet --serve --open          # every session, with herdr-style states, live
tokenograph graph latest -o s.graphml     # the session as a property graph
tokenograph json latest --pretty          # the computed numbers, for scripts and other frontends
```

Wherever a command takes a session, `latest`, a session id prefix, a directory, or a path
to a `.jsonl` file all work. The format is detected from the file;
`--format claude|codex|pi|agy` forces it. Subagent transcripts stored next to a Claude
Code session are merged in (`--no-subagents` to skip them).

**Reading the panel.** Values marked `~` are estimates; everything else is measured from
the transcript. Hover a label in the stats row for its definition. In the Context card,
click a bar to inspect an earlier request, click a category row to expand its items, and
read the rebuild list first: a rebuild is the single most expensive event a session can have.

**Before sharing a report.** HTML, JSON and graph exports contain prompt and tool labels,
commands, paths and other identifying metadata. They are not scrubbed. Keep reports
private, or share the synthetic demo; a sharing-safe export is on the roadmap and not yet
implemented.

## Words used on the page

Tokenograph uses the vocabulary of the model APIs. If these are new to you, this is
enough to read the panel.

- **Token.** The unit the model reads and writes, a few characters of text. Every count on
  the page is in tokens.
- **Context window.** Everything sent to the model on one request: the system prompt, the
  tool definitions, the conversation so far and every tool result. The ring in the stats
  row shows how full it is.
- **Prompt cache, cache hit, cache rebuild.** The API keeps the beginning of the previous
  request's window and charges a fraction of the price for the part that matches. Matching
  is by prefix, so one changed byte early in the window means everything after it is
  recomputed at full price. Tokenograph calls that a rebuild and names its likely cause.
- **Prefill and decode, pp/s and tg/s.** Prefill is the model reading the prompt; decode is
  the model writing its reply. pp/s is computed prompt tokens per second of prefill, and
  tg/s is completion tokens per second of decode.
- **Lap.** One user prompt and everything the agent did until the next one. An autonomous
  loop that re-prompts itself makes one lap per iteration.
- **Compaction.** The harness summarising the conversation to free space in the window.
- **Ledger.** The table of what is in the window, by category and by item, and what each
  category has cost over the session.
- **`~`.** An estimate. Values without it are measured.

## A real session

The screenshot at the top of this page is a synthetic run. This section reads the panel
for a real one: the Claude Code conversation that built
[ghostty-blackhole-instrument](https://github.com/AI-et-al/ghostty-blackhole-instrument),
a terminal shader driven by Tokenograph's numbers. The conversation began on 16 November
2026, sat idle for two hours during a usage limit, and got its last reply six days later.

```sh
tokenograph build <session> --title "Building the Ghostty black hole instrument" -o panel.html
```

The two pictures are crops of that page. They leave out the header and the footer, which
print the working directory and the transcript path, and the activity timeline, which is
a thin sliver of work followed by six days of nothing.

![The Stats card for the real session](examples/real-session-stats.png)

**Stats.**

- **The work took under an hour.** Wall clock is 149h28m and 148h30m of it is idle.
  Prefill, reasoning, generation and tools add up to 58 minutes, across 24 laps, 177 model
  calls and 270 tool calls.
- **Almost every token was a cache read.** Of 67.3M tokens, 65.1M were served from cache
  and 1.9M were computed. The model wrote 306k.
- **The output is 13% of the bill.** Of about $118.03, cache reads are $65.08, cache
  writes $37.64 and output $15.30. Uncached input is under one cent. These are API
  list-price equivalents, not what a subscription charged.

The dollars come from the built-in table's `claude-fable-5` row. The table has no row for
this session's `claude-fable-5-2`, and that row is the nearest name match; pass `--price`
if you know better rates.

![The Context card for the real session: the window chart, the two ledger tables, re-sent history, cache rebuilds and tool loading](examples/real-session-context.png)

**Context.** The window grew to 591k tokens, 59% of 1M. The three red marks above the chart
are the cache rebuilds.

- **What is in the window.** Tool inputs are the largest category at 190k tokens, 32% of
  the 591k in the window. (The panel's WINDOW column measures against the 1M the window
  can hold, so it shows 19.0%.) The session made 51 `Edit` and 19 `Write` calls and was
  never compacted, so every file it wrote is still being sent. Tool results are 115k.
  Everything the human typed in 24 prompts is 2.1k tokens, 0.4% of the 591k.
- **What each category cost.** Tool inputs $27.12, tool schemas and unmeasured $26.10,
  tool results $21.47, injected reminders and listings $10.79.
- **Re-sent history.** 65% of the 591k (385k tokens) entered more than 20 requests ago and
  is still sent with every request. Over the session that content was re-sent 37.7M
  token-times, about $52.25. Requests that hit the cache are charged at the cache-read
  price. Requests that read nothing from cache, here the two that found it expired, are
  charged at the full recompute price, which is why the total is above 37.7M tokens at
  the read price. The panel's own label for the figure says "at cache-read prices".

**Cache rebuilds.** Three, costing about $26.56 between them, 22.5% of the bill.

| When | Recomputed | Cause, in Tokenograph's words | Extra cost |
|---|---|---|---|
| 16 Nov, 11:43:59, request 27 | 174k | unknown (prefix changed: tool set, system prompt, or history edit) | ~$3.30 |
| 16 Nov, 16:48:39, request 171 | 575k | cache expired after 2h05m idle (TTL 1h00m) | ~$11.49 |
| 22 Nov, 16:57:58, request 176 | 588k | cache expired after 144h07m idle (TTL 1h00m) | ~$11.77 |

- **The two expiries are the expensive ones.** The cache lives for an hour. The prompt
  that came back after the usage limit, and the three-word "Yes, it's back" six days later,
  each paid for the whole window again.
- **The first has no named cause, but the tool-loading table has a lead.** Request 26 ran
  a `ToolSearch` that loaded 27 computer-use tool schemas at once, about 38k tokens, and
  request 27 was the first to carry them. Tokenograph does not make that link itself, and
  the session's four other schema loads rebuilt nothing, so treat it as a lead.

**Tool loading.** 1,000 tools were deferred behind a 1.1k-token name list. Five
`ToolSearch` calls loaded 31 of them and 969 were never loaded. Keeping those out of the
prompt saved 24.3M effective tokens, and loading the 31 on demand saved another 96k.
Three of the loads took a round trip of their own; the one for `WebSearch` cost 10.6k
tokens and 1m03s.

The [ghostty-blackhole-instrument README](https://github.com/AI-et-al/ghostty-blackhole-instrument#a-real-session)
replays the same conversation as pictures of the black hole, with the prompts quoted.

## Starship prompt integration

Keep session usage visible **above the prompt you type into**. The optional Starship
module shows the model and session, context usage, total tokens, cache-hit ratio, cost,
tool and error counts, the last named tool, and how old the usage is. Estimated costs keep
their `~`; unavailable usage or pricing is labelled rather than shown as zero.

1. Follow the [Starship setup guide](integrations/starship/README.md): add the custom
   module to `starship.toml`, source the zsh helper from `.zshrc`, then open a new terminal.
2. List sessions and copy the eight-character id of the one you want:

   ```sh
   python3 -m tokenograph list
   ```

3. Turn the summary on in this terminal. If the list showed `a1b2c3d4`:

   ```zsh
   tg-on a1b2c3d4
   ```

   `tg-on latest` picks the newest transcript across every supported agent once, when
   you run it; it does not follow whichever terminal or project you move to. A transcript
   path also works. Run `tg-on` again with another id to switch, and `tg-off` to stop.

How it behaves:

- **Each terminal opts in separately** and stays pinned to the session you chose. New
  terminals use your usual startup configuration. `tg-on` activates Starship in that
  shell, including when Powerlevel10k was loaded last; `tg-off` removes the summary, and
  Starship stays active until the shell closes.
- **The summary refreshes when the shell redraws its prompt.** While Codex or Claude owns
  the terminal, its own input area is in control; the summary reappears when you get the
  shell back. For a display that updates while the agent works, use the
  [terminal viewer](#terminal-viewer).
- **Nothing heavy runs in the prompt.** A background collector watches the chosen
  transcript and writes a small local cache; Starship only reads that cache when it draws.
  The cache holds counters and bounded model and tool names, never commands, prompts or
  paths.

## Terminal viewer

`python3 -m tokenograph.live SESSION --once` prints one JSON snapshot of a session for
other frontends; without `--once` it streams a new snapshot whenever the transcript
changes. The optional [Tokenograph terminal viewer](integrations/terminal-viewer/README.md)
builds on that stream: a continuously updating Moonfly-coloured strip under the public
activity of a Codex task. It needs Node.js and an already running compatible local Codex
companion. It is read-only, and it is not the native Codex input UI.

## Command reference

**Find sessions.** Claude Code writes to `~/.claude/projects/<project>/<session>.jsonl`,
Codex CLI to `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`, Antigravity to
`~/.gemini/antigravity*/brain/<id>/.system_generated/logs/`, and pi to
`~/.pi/agent/sessions/<cwd>/<stamp>_<id>.jsonl`. `CLAUDE_CONFIG_DIR`, `CODEX_HOME`,
`AGY_HOME` and `PI_CODING_AGENT_DIR` are honoured.

```sh
tokenograph list                # newest first: time, size, agent, id prefix, project, first prompt
tokenograph list -n 50
```

**Watch a session while it runs.** Open a second terminal next to the agent:

```sh
tokenograph serve latest --open            # http://127.0.0.1:8787, follows the transcript
tokenograph serve b5210cab --port 9000 --interval 5
```

The page polls the file; the spinner beside the context ring means live. Leave it open
for the whole run: the rebuild list and the re-sent-history line are most useful at the
moment they change.

**Report on a finished session.**

```sh
tokenograph build latest -o panel.html                       # self-contained, open anywhere
tokenograph build latest --title "16h port to the new runtime" -o port.html
tokenograph build ~/.claude/projects/-home-me-app/1234abcd.jsonl -o app.html
```

**Every session on the machine, with herdr's states.**

```sh
tokenograph fleet --serve --open           # http://127.0.0.1:8788, rows link to live panels
tokenograph fleet -o fleet.html --limit 50 # static snapshot
```

**The numbers, for scripts and other frontends.**

```sh
tokenograph json latest --pretty | jq .stats
tokenograph json latest | jq '.ledger.events'          # cache rebuilds with causes
tokenograph json latest | jq '.ledger.history'         # re-sent history
tokenograph json latest | jq '.ledger.tools'           # deferred vs direct tool loading
tokenograph json latest | jq '.ledger.cum.rows[:5]'    # most expensive categories
```

**The session as a graph.**

```sh
tokenograph graph latest -o session.graphml   # Gephi, yEd, igraph
tokenograph graph latest -o session.json      # networkx.node_link_graph(data, edges="links")
tokenograph graph latest -o session.csv       # session.nodes.csv + session.edges.csv for Neo4j
```

**Options that matter.**

| flag | effect |
|---|---|
| `--title T` | panel title; default is the first prompt, or the adapter's session name |
| `--context-window N` | window size for the fill ring; default 200k, or 1M once a request exceeds 200k |
| `--price IN,OUT[,READ,W5M,W1H]` | $/M tokens and cache multipliers, overriding the built-in dated table |
| `--format claude\|codex\|pi\|agy` | force the adapter instead of detecting it |
| `--no-subagents` | ignore subagent transcripts stored beside a Claude Code session |
| `--port`, `--host`, `--interval` | serve options; interval is the browser poll in seconds |

**Troubleshooting.**

- `no sessions found`: check the paths above and the environment variables.
- `No module named tokenograph`: `python3 -m tokenograph` only works from inside the checkout,
  the folder that contains `tokenograph/__init__.py`. From anywhere else use the installed
  `tokenograph` command (`pipx install --editable <path-to-checkout>`).
- Cost shows `–`: the model is not in the pricing table; pass `--price`.
- `offline` beside the ring in serve mode: the server stopped; restart it.
- The fleet says herdr is not reachable: herdr is not running, or its socket is elsewhere;
  set `HERDR_SOCKET_PATH`, which herdr exports inside its panes.

## Supported harnesses

| harness | support | how to wire it |
|---|---|---|
| Claude Code | native | nothing to do; transcripts are read from `~/.claude/projects` |
| Codex CLI | native | nothing to do; rollouts are read from `~/.codex/sessions` (or `$CODEX_HOME/sessions`) |
| Antigravity (`agy`) | native | nothing to do; transcripts are read from `~/.gemini/antigravity*/brain/*/.system_generated/logs/` (or `$AGY_HOME`) |
| pi | native | nothing to do; sessions are read from `~/.pi/agent/sessions` |
| herdr | fleet join | its harness integrations report each pane's own session id; `tokenograph fleet` joins Claude Code, Codex CLI, Antigravity and pi rows on that id and shows herdr's status next to its own |
| OpenCode, Gemini CLI, Cursor, aider | not yet | each writes a session log; see "Adding an adapter" |
| llama.cpp, SGLang, vLLM servers | not yet | the server's per-request timings would make tg/s and pp/s measured instead of estimated; an adapter over the server log or a logging proxy is the path |

What each format records decides what can be measured:

- **Claude Code** writes one entry per streamed block with a timestamp and exact usage, the
  full system prompt, every injected reminder, and compaction markers. Everything in the
  ledger is possible because of that.
- **Codex CLI** writes timestamped `response_item` records and per-request `last_token_usage`
  inside cumulative `token_count` events. Input includes cached and cache-write subsets;
  reasoning is encrypted, so only `reasoning_output_tokens` is usable. Older resumed
  rollouts replay history before the latest `task_started`; newer versions may also write
  a provisional `token_usage_record`, committed only when its delayed `token_count`
  matches. The adapter handles both, but no plaintext reasoning ledger item can be
  reconstructed.
- **pi** writes one entry per message with start and end times, usage including its own cost,
  tool results, compactions and model changes, but no system prompt and no per-block
  timing. So for pi the prefill split is a latency fit and the system prompt appears
  under "tool schemas & unmeasured". pi's recorded cost is shown next to the estimate;
  on pi's fixtures they agree to the cent.
- **Antigravity (`agy`)** writes step entries (`USER_INPUT`, `PLANNER_RESPONSE`, `GENERIC`,
  `CHECKPOINT`) under `brain/<id>/.system_generated/logs/transcript.jsonl` alongside an
  untruncated `transcript_full.jsonl`. `TranscriptReader` prefers `transcript_full.jsonl`
  so large tool results are measured at full length, pairs tool calls FIFO with their
  result steps (`Created At` / `Completed At` headers), treats `CHECKPOINT` as compaction,
  merges sibling subagent transcripts from `invoke_subagent`, and leaves legacy unmetered
  steps out of token and ledger totals.

**Adding an adapter.** Write a `_scan_<name>(entries, sub, ctx, stream)` in
`tokenograph/__init__.py` that fills the same `ctx` the existing scanners fill:
model calls with start and end times and usage, tool calls paired to results, prompts,
compactions, and ledger items with a category and a size. Add the format to
`detect_format` and `iter_sessions`. Everything downstream, phases, ledger, graph, fleet,
is shared. The hand-built transcripts in `tests/` show the minimum each field needs.

## The panel, card by card

**Stats.** tg/s (completion tokens per second of decode time), pp/s (computed prompt
tokens per second of prefill time), laps (one per user prompt; an autonomous loop that
re-prompts makes one lap per iteration) and the mean lap. The ring is the context-window
fill of the latest request. TIME is additive: wall clock = prefill + reasoning +
generation + tools + compaction + idle, every instant attributed to exactly one phase.
TOKENS: total = prompt computed + prompt cached + completion; reasoning is a subset of
completion. COST, when the model's pricing is known: output, cache writes (at the 5-minute
or 1-hour write premium the API reported), cache reads (at the read discount), uncached
input. `--price IN,OUT[,READ_MULT,WRITE5M_MULT,WRITE1H_MULT]` overrides the built-in table,
which is a dated snapshot.

<details>
<summary>Where the OpenAI prices come from</summary>

The OpenAI rows were checked on 2026-09-04 against the official model pages for
[gpt-5.6-sol](https://developers.openai.com/api/docs/models/gpt-5.6-sol),
[gpt-5.6-terra](https://developers.openai.com/api/docs/models/gpt-5.6-terra),
[gpt-5.5](https://developers.openai.com/api/docs/models/gpt-5.5),
[gpt-5.4](https://developers.openai.com/api/docs/models/gpt-5.4),
[gpt-5.4-mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini),
[gpt-5.3-codex](https://developers.openai.com/api/docs/models/gpt-5.3-codex), and
[gpt-5.2-codex](https://developers.openai.com/api/docs/models/gpt-5.2-codex); cache
multipliers follow the official [prompt-caching guide](https://developers.openai.com/api/docs/guides/prompt-caching).
The [gpt-6-astra](https://developers.openai.com/api/docs/models/gpt-6-astra) row was
checked separately on 2026-09-11: $10 input, $1 cached input, $12.50 cache writes,
and $50 output per million tokens. Requests above 272,000 input tokens apply 2x
input/cache rates and 1.5x output rates to the whole request. Each model retains
its own source date; adding Astra does not mark older rows as freshly checked.
These are Standard API list-price equivalents, not Codex subscription invoices. A model
without an exact cited row remains unpriced and the panel footer says so; `--price` is the
only opt-in override.

</details>

**Activity.** One row per category over wall-clock time: an "All activity" strip, laps
numbered in order, the three assistant phases, one row per tool name, compactions,
interrupts and errors, idle stretches. Hover any bar for the call behind it; drag to zoom,
double-click to reset. In `serve` mode the page follows the transcript and the spinner
next to the ring shows it is live.

**Tool details.** For Codex rollouts that record structured tool completions, this card
identifies the tools inside orchestration batches: commands, named MCP tools, web actions,
and file edits. Expand a tool for completion times, reported durations, outcomes, and
bounded command and argument previews. Earlier calls can be revealed in batches of 20, and
expansion choices survive live refreshes. The additional timeline rows use completion
ticks; they do not infer unreported start times. These detail records do not add duplicate
tokens, dollars, calls, or wall time to the existing accounting. Context-ledger dollars
remain attributed to the transcript's outer calls when finer attribution is unavailable.

**Context.** The window reconstructed at every request, as a stacked chart with the
API's measured input total drawn over it, and three tables:

- *in the window*: what the latest request carried, by category and by item: system prompt
  sections, the built-in tool block, tool schemas loaded on demand, injected reminders and
  listings (skills listing, MCP instructions, deferred tool names, agent listing, task and
  budget reminders), loaded skills by name, prompts, images, assistant text, tool inputs
  and tool results by tool, re-sent thinking, compaction summaries. Click a bar in the
  chart to see the same breakdown for an earlier request.
- *what each category cost*: over the whole session, the tokens each category had computed
  (uncached input plus cache writes) and served from cache, its share weighted by the cache
  read discount, and its dollar share of the input bill. This is the "what is costing me
  what" table: a 20k-token skill loaded once and re-sent for 40 requests, a 150k-token tool
  result, the listings that ride along on every request.
- *cache rebuilds*: requests where the cached prefix was lost and most of the window was
  recomputed, with the likely cause: a system-prompt section that changed (named, with its
  size delta), a compaction, a cache TTL that expired during an idle gap, a model switch.
  On Claude Fable 5.1 a single rebuild of a 350k-token window is a five-dollar event.
- *tool loading*: deferred vs. direct, see below.

## How it works

- **Model calls.** Claude Code writes each streamed content block as its own entry with a
  timestamp and the request's usage; blocks are grouped by `requestId`. A request starts at
  the last non-assistant entry before its first block and ends at its last block. Codex
  groups timestamped output items structurally and attaches the next changed per-request
  usage record; the usage event itself is deliberately not used as the response end.
  Timestamped Codex output and paired tools remain visible even without confirmed usage
  (for example after an interruption), in static and live views. Only confirmed usage
  enters token/cost totals and the measured context ledger; totals may therefore be partial.
  The footer discloses incomplete usage, and throughput divides confirmed tokens by the
  confirmed calls' own time rather than by the duration of all observed activity.
  pi writes one entry per message; the message carries the request's start time and the
  entry its end.
- **Tool calls.** A `tool_use` block is paired with the `tool_result` carrying its id.
  Claude Code starts a tool as soon as its block has streamed, so calls in one message
  overlap; Codex pairs function/custom tools globally by call id (web-search events have
  no reliable cross-version id, so they are point markers); pi runs tools after the
  message, one after another. The wall-clock split gives model phases priority over tools
  where they overlap.
- **Laps, compactions, idle.** Every user prompt that is not a tool result, a compaction
  summary or an interrupt marker opens a lap. Compactions are `compact_boundary` markers
  and `isCompactSummary` messages (Claude Code), encrypted `compacted` records (Codex), or
  `compaction` entries (pi). Idle is time with nothing running, split into waiting for the
  user and overhead.
- **Context ledger.** Every entry that ends up in the prompt becomes an item with a
  category and a size. At each request the window is the latest system prompt snapshot
  plus every item since the last compaction (thinking blocks only while the turn
  continues). Text is converted to tokens at two rates, one for tool traffic (shell output,
  JSON, code) and one for prose, both calibrated on this session: on requests served from
  a warm cache, the API's computed tokens are exactly the new content since the previous
  request. When a system-prompt change rebuilds the cache, what stays cached is the prefix
  before the system prompt, i.e. the built-in tool block; tokenograph uses that as the floor
  of "tool schemas & unmeasured" and scales estimates that exceed the measured window.
  Each request's input bill is then split across the categories by the tokens they
  contributed, new content first.

### Measured vs. estimated

Timestamps, per-request usage, cache reads and writes, thinking tokens (when reported),
and pi's cost are measured. Estimated, and marked `~` in the panel: the prefill/decode
split (from the decode speed observed on visible text after thinking blocks; a latency fit
when there is no per-block timing), token counts derived from characters, image tokens
(about width × height / 750 after the model's downscale), and dollar cost from the pricing
table. On a synthetic run with known timings the prefill estimate lands within a few
percent and decode and tool times are exact (`tests/`).

### Deferred vs. direct tool loading

Claude Code can keep a tool's schema out of the prompt and list only its name; the model
fetches the schema with `ToolSearch` when it wants the tool. Whether that is cheaper than
loading the schema directly depends on three measurable quantities, and the panel computes
all three from the transcript:

1. **The listing.** The deferred names ride along on every request. Cost = listing tokens
   × requests, almost all of it served from cache.
2. **The search round trip.** If a `ToolSearch` call had a request to itself, the extra
   round trip cost that request's output plus the newly computed input of the next request,
   and its latency. If the model batched the search with other tool calls, the overhead is
   only the search block and its result.
3. **The schema, once loaded,** is re-sent on every later request, exactly as a directly
   loaded schema would have been from request one. Unused deferred tools cost nothing but
   their listing line; their schemas are taken as the average size of the ones that were
   loaded, since the transcript never sees them.

Effective tokens weight cached tokens by the model's cache-read multiplier, so the
comparison reflects what you pay rather than raw token counts. The verdict line states the
net for the session. In practice the round trips make deferral slightly more expensive for
the handful of tools you do use and enormously cheaper for the dozens you do not; the table
shows which tools were loaded solo, at which request, and how many requests re-sent them.

## Fleet and herdr

`tokenograph fleet` lists every Claude Code, Codex CLI, Antigravity and pi session on the
machine with a state in [herdr](https://github.com/ogulcancelik/herdr)'s vocabulary,
derived from the transcript tail: **working** (producing or running a tool), **blocked**
(a tool call has waited more than 20 s for its result, usually a permission prompt or a
question), **done** (the turn ended and nobody has prompted since), **idle**. Each row shows laps, wall clock,
context fill, computed and cached tokens, output, estimated cost and last activity; in
`--serve` mode the rows link to live per-session panels.

When herdr is running, tokenograph also asks it. herdr exposes a newline-delimited JSON
socket at `$XDG_CONFIG_HOME/herdr/herdr.sock` (or `~/.config/herdr/herdr.sock`, or the
`HERDR_SOCKET_PATH` a pane inherits); `agent.list` returns every pane's agent, its
detected status and the agent's own session id, which herdr's harness integrations report
at session start. tokenograph joins on that id (falling back to a unique working
directory) and shows herdr's status next to its own, with herdr's driving the ordering.
Nothing is written to herdr.

## Graph export

A session is already a graph: prompts open laps, laps contain requests, each request
reuses the previous one's cached prefix, tool calls are invoked by one request and feed
the next, compactions fold a run of requests into a summary, and every context category
is present in every request with a token weight. `tokenograph graph` writes that graph
as node-link JSON (`networkx.node_link_graph(data, edges="links")`), GraphML (Gephi,
yEd, igraph) or a CSV pair for Neo4j's importer.

```text
session -has_lap-> lap -next-> lap
lap -contains-> request -follows-> request        weight: tokens served from cache
request -invokes-> tool -feeds-> request          weight: result tokens entering the next request
request -compacted_into-> compaction -resumes-> request
category -present_in-> request                    weight: tokens of that category in the window
rebuild -hits-> request                           weight: tokens recomputed, with the cause
```

Questions that are one query away once it is a graph: which tool results are still being
paid for twenty requests later (follow `feeds` then `follows`); which lap's prompt led to
the most expensive subgraph; what the shortest path from a system-prompt change to a
rebuild looks like; which categories dominate the window after each compaction.

## What we learned building it

The short list; numbers and evidence in `docs/field-notes.md`, the agent brief in
`AGENTS.md`.

- Prompt caching is prefix matching over tools, then system prompt, then messages. One
  mid-session system-prompt edit by the harness recomputed 254k tokens, about $5 on Fable
  5.1. Keep the environment stable during long turns and compact before a known change.
- Replayed history is cheap under caching, about $7 of a $126 session for 28 million
  re-sent token-times, and its real costs are rebuild exposure and window headroom.
- Deferred tool loading wins by keeping unused tools out, not by making used tools
  cheaper; batch schema fetches with real work.
- Heredoc file writes sit in the window for the rest of the session.
- Extraction-based graph memory lost to flat retrieval on verbatim recall in the one
  careful comparison we read; state-delta memory cut GUI-agent prompt tokens threefold.
  Structure is compression; measure the regression before adopting it.

## Roadmap

The [working roadmap](docs/roadmap.md) is a big-picture lens, not a launch schedule.
The near-term goal is usefulness in our own sessions. If wider sharing becomes a goal,
the optional path is:

1. CI and installation checks, explicit missing-data coverage, and sharing-safe exports
   across all formats.
2. A small public beta with a synthetic demo and evidence of repeat use.
3. Explainable, offline advice and outcome-aware before/after comparisons.
4. Faster fleet analysis or additional adapters when beta users demonstrate a need.

These are proposed milestones, not shipped features. The longer-term research ideas,
including exact token calibration and measured server timings, remain in
[`docs/field-notes.md`](docs/field-notes.md), section 6.

## Data model

`tokenograph json` emits what the page renders:

```text
meta    title, agent (claude-code | codex | agy | pi), adapter labels, session id, models, cwd, branch, estimates used
base    session start (epoch seconds); all times below are relative to it
stats   tg_s, pp_s, laps, avg_lap_s, time{...}, tokens{...}, context{...}, counts{...},
        cost{total,input,output,cache_read,cache_write,pricing} or null, cost_reported (pi)
calls   k=m model call {t0,t1,p:[prefill_end,reasoning_end],tok:[computed,cached,out,thinking],lap,stop,tools,ledger_k}
        k=t tool call  {t0,t1,n:name,l:label,ch:result chars,err,open}
        k=c compaction, k=x interrupt, k=b user shell command (pi), k=e API error
laps    {n,t0,t1,calls,tools,l:prompt}
tools   per-name count, total seconds, errors
idle    [t0,t1,'w'|'o'] waiting-for-user or overhead
ledger  cpt, cpt_prose, tool_block_hint, series[{t,m,in,cc,cr,g{category:tokens}}],
        now{rows[...]}, cum{rows[...],computed,cached,requests}, events[...], tools{...}
tool_details  recorded Codex tool completions: id, name, label, detail, completed_at, duration_s, status
```

`stats.counts.assistant_unmetered` counts observed Codex calls without confirmed usage;
their zero-valued `tok` entries are placeholders, not measured zero usage. `ledger_k` is
the zero-based ledger request index, or null for unmetered/subagent activity; graph
exports use it to keep category and rebuild links aligned with confirmed requests.

`tokenograph fleet` (static) or `/fleet.json` (served) emits one row per session with the
same stats plus `state`, `herdr` (status, pane, workspace, name) and `age_s`.
`tokenograph graph` emits `{directed, nodes:[{id, kind, ...}], links:[{source, target, kind, weight}]}`.

## Files

```text
tokenograph/__init__.py        adapters (Claude Code, Codex CLI, Antigravity, pi), metrics, ledger, graph, fleet, CLI
tokenograph/panel.html         the session page; build inlines the data into it
tokenograph/fleet.html         the fleet page
tokenograph/live.py            read-only JSON telemetry stream for terminal frontends
tokenograph/prompt.py          the Starship summary: cache writer, collector and reader
integrations/starship/         Starship module, zsh helpers and setup guide
integrations/terminal-viewer/  optional Node.js terminal viewer and its tests
examples/make_sample.py        synthetic 16h transcript generator with ground-truth timings
examples/sample-panel.png      the panel built from that synthetic run (screenshot above)
docs/                          field notes, roadmap, adapter reviews, branding studies
assets/brand/                  the Context Loop mark and favicons
tests/                         python3 -m unittest discover -s tests (runs the Node suites too when node is present)
```

To reproduce the screenshot without a real session:

```sh
python3 examples/make_sample.py --hours 16 --laps 99 --out /tmp/sample.jsonl
python3 -m tokenograph build /tmp/sample.jsonl --title "16h long-horizon task on model porting" -o sample.html
```

## Limitations

- Timing resolution is the transcript's: whole requests and tool calls, not token streams.
  Permission prompts and hook execution inside a tool call count as tool time.
- The built-in tool block is never written to a Claude Code transcript; it is inferred from
  cache retention when a system-prompt change happens, otherwise it is the residual.
- Image tokens follow the documented downscale rule; the API does not report them
  separately, so they cannot be calibrated.
- The pricing table is a dated, cited snapshot and does not cover subscriptions or partner
  platforms; an unknown model is left unpriced unless `--price` is supplied.
- Cost is attributed to categories by token share, which is the only split the usage
  counters support.
- Analysis makes no network requests, but the panel and fleet pages ask Google Fonts for
  two typefaces when opened with network access and fall back to system fonts without it.
- The `serve` and `fleet --serve` servers bind to loopback and have no authentication; they
  are for your own machine, not for exposure to a network.

## License

Tokenograph is released under the [MIT License](LICENSE).
