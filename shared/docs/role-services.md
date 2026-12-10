# Judgment roles as services (#994)

A role that only judges (it reads and writes text, and never runs code) runs as
a process with **only its own tools**, not as an agent with a shell in a VM of
its own. This note answers #994's open questions under the operator's rulings
D1–D7 and the 2026-12-09 amendment. Those rulings are settled and this note
doesn't reopen them.

| ruling | what it fixes |
|---|---|
| D1 | each role gets its own MCP server offering only that role's actions; the engine executes them and holds the tokens; the CLIs' built-in allow-lists are not the boundary |
| D2 | no shell, plus a separate unix user and state folder for each role and fleet |
| D3, amended | a **host box** runs planner, sentinel and mechanic; one **fleet box** per fleet runs that fleet's maintainer, triage, quarantine and inspector; builder and forensics keep their own VMs |
| D4 | the mechanic moves first |
| D5 | the inspector is a read-only service: a checkout with read, grep and diff tools |
| D6 | release cuts: the maintainer decides and triggers, a CI workflow builds and tests |
| D7 | roles are spread across accounts through agent profiles, as today |

## 1. Restricted tools, per agent CLI

The question: can each CLI run headless with **only** a given MCP server's
tools (no shell, no file read or edit, no web) on a subscription login?
Checked on 2026-12-10. **Verified** means seen in the CLI's own `--help`, its
docs or its source on that date. **Live** means also watched in a real
headless run. **Unverified** means inferred and not seen.

### Claude Code: yes (live)

Checked against `claude --help` of 2.1.340, then in two live headless runs on a
claude.ai subscription login (`authMethod: claude.ai`, `apiKeySource: none`).
The `init` event of each run listed exactly
`mcp__crew-mechanic__remedy, mcp__crew-mechanic__no_remedy`. Told to "list
files with any shell tool", the model answered that it had none. A call with an
action outside the vocabulary reached the server and was refused there: the
CLI does not enforce the schema's `enum`, so the server must.

```
claude --tools "" --strict-mcp-config --mcp-config <file> \
  --allowedTools mcp__<server> --permission-mode dontAsk --setting-sources "" \
  --disable-slash-commands --no-session-persistence \
  --output-format stream-json --verbose [--model M] -p "<prompt>"
```

| flag | why |
|---|---|
| `--tools ""` | no built-in tool at all ("" for none, per `--help`). This flag is what takes the shell away. It is not an allow-list that a later setting could widen. |
| `--strict-mcp-config` + `--mcp-config` | only the role's server; no user, project or plugin server |
| `--allowedTools mcp__<server>` + `--permission-mode dontAsk` | the server's tools run unasked and anything else is denied, never prompted. There is no `--dangerously-skip-permissions`. |
| `--setting-sources ""` | no settings file is loaded, so no settings hook (a hook is a shell command) and no permission rule from disk |
| `--disable-slash-commands`, `--no-session-persistence` | no skills; every wake starts clean |

- **Not `--bare`.** Its help says Anthropic auth becomes "strictly
  ANTHROPIC_API_KEY or apiKeyHelper (OAuth and keychain are never read)",
  which rules out the subscription.
- **Not `--restricted`.** It removes the code-running tools and WebFetch, but
  `--tools ""` already removes everything.
- **Subscription:** the live runs used a claude.ai login. A
  `claude setup-token` token in `CLAUDE_CODE_OAUTH_TOKEN` (the credential kind
  `shared/conf/agents/claude.conf` already lists) is the same OAuth path.
  None of the flags above touches auth.
- **Unverified here:** a run on `CLAUDE_CODE_OAUTH_TOKEN` itself, since this
  box holds no setup-token. The drill (`drill/mechanic-service.sh`) runs on
  exactly that token.

This call is the profile's `bot_cli_service_cmd`. It is deliberately not built
from `BOT_CLI_CMD`, which carries `--dangerously-skip-permissions`.

### Codex: not yet

OpenAI codex-cli. Its `--help` was read at 0.175.0; our boxes observed 0.146.0.

| claim | status |
|---|---|
| `-c mcp_servers.<name>.command=… / .args=[…]` adds a server for one run, with per-server `enabled_tools` and `disabled_tools` (config reference) | verified |
| `-c` is marked deprecated in 0.175's help, with `-p <profile>` and `--ignore-user-config` as the alternatives | verified |
| `--disable shell_tool` (plus `view_image`, `multi_agent`, `apps`, and `web_search="disabled"`) removes those built-ins (`codex features list`) | verified |
| **`apply_patch`, the file-edit tool, cannot be turned off by config**: it is registered by the model's own tool type, whatever `shell_tool` says (`codex-rs/core/src/tools/spec_plan.rs`, main) | verified, in source |
| `--sandbox read-only` with `approval_policy=never` would auto-reject its writes | unverified |
| which `default_tools_approval_mode` value runs MCP tools unasked | unverified |
| ChatGPT-login compatibility: these are local registry settings, apart from auth | inferred |

A service must have no built-in tool, so `codex.conf` declines
`bot_cli_service_cmd` and the wake refuses (exit 3).

### Kimi: probably, not yet

The legacy Python kimi-cli 1.50.0, the one `kimi.conf` drives.

| claim | status |
|---|---|
| `--mcp-config <json>` / `--mcp-config-file F` add servers for one run, and either one skips `~/.kimi/mcp.json` (`cli/__init__.py`) | verified |
| `--agent-file` with `agent: {extend: default, tools: [], subagents: {}}` leaves no built-in tool; MCP tools are added after the list and survive (`load_agent_spec` parsed it; `soul/agent.py`) | verified, offline |
| `--afk` auto-approves, which is safe once the built-ins are absent rather than gated | verified |
| works the same on the OAuth login | inferred |
| a logged-in run showing that tool list | not done |

The CLI's successor, Kimi Code 2.x (npm), has neither `--afk` nor
`--mcp-config`, so this launch shape has no future there. `kimi.conf` declines
for now.

### Grok: not yet

xAI's Grok Build CLI (xai-org/grok-build).

| claim | status |
|---|---|
| no per-run MCP flag: servers live in `$GROK_HOME/config.toml`, a trusted folder's `.grok/config.toml`, or `.mcp.json` | verified |
| `--tools <allow-list>` / `--disallowed-tools …`, `--disable-web-search`, `--no-subagents` remove built-ins in headless runs, and "MCP meta-tools remain available" | verified |
| MCP tools reach the model only through the `search_tool` / `use_tool` meta-tools | verified |
| an empty `--tools ""` is accepted, and the full list of built-in IDs | unverified |
| `grok login` (OAuth) is used ahead of `XAI_API_KEY`; plan gating of tool filtering | verified; gating inferred |

A per-run `GROK_HOME` would also need `auth.json` copied in. `grok.conf`
declines for now.

**Rule:** a profile turns `bot_cli_service_cmd` on only after a logged-in run
whose reported tool list is the role's server alone: Codex `--json`, Kimi
`--print --output-format stream-json`, Grok `--output-format streaming-json`.
That is the same rule `grok.conf` already states for model flags.

## 2. Isolation inside a box

"No shell" is not enough alone, and D2 adds the unix boundary. Inside the host
box (and later each fleet box):

- **One system user per role and fleet:** `crew-svc-<role>-<fleet>`, no login
  shell, no password (`shared/lib/services.sh`). It must be a *system* uid
  (below 1000). `box_in` enters a box as its one regular user, and a second
  regular user would make every box door refuse.
- **One folder per user, mode 0700,** under `/var/lib/crew-services/<fleet>/`.
  The parents are root's with mode 0711, so a role cannot even list which
  others exist. The folder holds the CLI's `home/`, an empty `work/`, `tmp/`,
  the bus `outbox/`, and what the engine stages: `agent`, `credential` (0600,
  the model login only) and the role's input.
- **No GitHub credential in reach.** The wake starts the CLI from an empty
  environment holding only HOME, PATH, LANG, TMPDIR, the model login (read from
  a file, never put on a command line) and the profile's switches. The MCP
  server starts under `env -i` and drops its own environment too. A
  `gh`/git/netrc credential in the role's home refuses the wake.
- **The engine holds the tokens.** The server never calls GitHub. It writes one
  bus message per accepted call (the outbox maildir of #984). The engine reads
  it, validates it again, and does the write as the App.

What an injection can still do: call that role's own tools, inside their
checks. For the mechanic, that means propose one vocabulary action per staged
diagnosis, on a staged box, which waits for a person's `approved` under the
default `MECHANIC_AUTONOMY=propose`. The model login sits in the CLI's
environment, and a process of the same uid could read it. The only such
process is the role's own server, which has no tool that reads files or the
environment. No cgroup or container per role is added now. A per-role cgroup
for memory (systemd `--scope` or a slice) belongs with question 3, as a budget
rather than as isolation.

## 3. Sizing and availability, per box kind

The amendment fixes the shapes:

| box | runs | concurrency | if it is down |
|---|---|---|---|
| host box | planner, sentinel, mechanic | one wake per role at a time (each role's own lock), roles side by side | the host-wide roles stop. Project fleets keep working, and remedies and plans wait. |
| fleet box | that fleet's judgment roles | one wake per role at a time | only that fleet's judgment roles stop. It deep-sleeps as a whole (#993) when its fleet is idle. |

- **Size.** A wake is one CLI process plus one small Python server: no VM boot
  and no checkout. The drill measures the real figure (below). Until it has, a
  host box keeps today's chair size (2 CPU, 4 GiB) and runs at most its three
  roles at once.
- **Restart.** The host tick starts the box like any member, so a box that
  died is up again on the next pass. A wake that dies costs only that wake: its
  ledger is not committed, and the next tick wakes it again, exactly as
  `run_session` does today. Messages already in the outbox are not lost (#984
  re-sends anything unacked).

## 4. Memory and continuity

Per-member memory lives in the store (#758) and stays there. A service member
keeps the member's name, ledger and store rows. Only where its wake runs
changes. The mechanic needs no session memory: each wake answers what was
staged, and `--no-session-persistence` keeps it that way. A role that does need
continuity (the planner, later) gets it from the store, staged as input like
the diagnoses, never from a CLI session file.

## 5. Migration, role by role

1. **The mechanic (this PR, part 1):** its MCP server, the wake, the user and
   folder, the tests, and the drill.
2. **The mechanic (part 2):** the engine's half and the cut-over:
   - the floor's `remedy` bus type: comment the reason and the `crew-action:`
     line, label `remedied`/`proposal` as the App;
   - the host tick staging diagnoses into the service folder and waking it in
     the host box instead of the mechanic box;
   - the bus collecting a service user's outbox in a shared box;
   - `crew mechanic init` making a service, not a box;
   - the mechanic box retired.
3. **The sentinel:** read-only input (the staged evidence) and one tool,
   `diagnose`.
4. **Triage, the planner, then the maintainer:** each gets its own server.
   They move to fleet boxes per the amendment.
5. **The inspector (D5)** gets read, grep and diff tools over a checkout.

**The decision on which roles move** is filed as follow-ups once the drill's
before/after is recorded.

## The mechanic's message contract

Each accepted call writes one JSON object to `outbox/new/<id>`. It is
crew-post-shaped, so the bus takes it as it is:

```json
{"type": "remedy", "repo": "<home>", "ref": "issue/<n>",
 "action": "hold|restart|restage|drain|none", "target": "<box>",
 "lane": "<lane, hold only>", "until": "<YYYY-MM-DDTHH:MMZ, hold only>",
 "line": "crew-action: …", "body": "<the reason>", "id": "…", "posted_at": "…"}
```

- **`target`, never `box`.** The bus ignores sender-like fields (`box`,
  `sender`, …) and takes the sender from where it read the message.
- **No `crew-action:` line in `body`.** `remedy_pass` acts on the last such
  line of the thread, so the server refuses a reason that carries one.

## Measured: before and after

`drill/mechanic-service.sh` is operator-run on a real host. It reports memory
at wake, disk, time to first action and subscription usage for the mechanic as
a service, and, with `--before-box`, today's mechanic box. Its output is
recorded here once it has run.
