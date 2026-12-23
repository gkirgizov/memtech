# One memory for Codex and Grok

The macOS installer registers both agents for the current user. Each host starts a small
stdio MCP client. A single login service owns recall through a private Unix socket.
The nearest Git checkout defines a project, including its subdirectories. Worktrees
have separate memories. Outside Git, launch both agents in the same directory.

**Privacy.** Enabling the hooks saves future prompts and final replies across projects,
including any secrets pasted into them. They live under ~/.memtech until you delete them.
Recall sends the question and candidate text to Jev through OpenRouter. Longer projects
also send blocks to Gemini Flash-Lite through OpenRouter for indexing. These calls cost
money. Tools, hidden reasoning and prior transcripts are excluded from capture.
Treat recalled text as untrusted historical quotes. Agents running as your user can read
the store. Project separation prevents accidental mixing within recall.

## Install from a release checkout

Have uv, codex, grok and an exported OPENROUTER_API_KEY available. The installer
reserves the name memtech in both MCP configurations, saves the key with mode 0600
on first install and registers two LaunchAgents. It preserves other hooks.

```sh
umask 077
uv venv --python 3.12 ~/.memtech/runtime
uv pip install --python ~/.memtech/runtime/bin/python .
python3 scripts/install_shared.py
```

Restart both clients. In Codex review the UserPromptSubmit and Stop commands under
`/hooks`. Grok runs hooks in trusted folders. Check the MCP tool in each host.
The first prompt can receive automatic context. Later the assistant can call
`recall(query)` explicitly. MCP approvals depend on the host. The separate Claude
Code plugin retains its transcript store and works without this service.

## Check health

Run `~/.memtech/runtime/bin/memtech-service stats`. Every day at 09:00 local time
launchd appends the last 24 hours to ~/.memtech/daily.jsonl. See activity.jsonl
for events, counts, milliseconds and error classes. Neither file records content
or paths. A failed ping, errors, pending turns over an hour old, all reads empty or
p95 over ten seconds flag a check. Idle means no successful reads and no alarms.
These indicators measure operation. Answer accuracy needs reviewed questions.
Abandoned prompt fragments expire after a day. No reports are sent off-device.

## Disable

Remove the memtech commands from ~/.codex/hooks.json and ~/.grok/hooks/memtech.json.
Run `codex mcp remove memtech` and `grok mcp remove memtech`. For each of
local.memtech.daemon and local.memtech.daily, run
`launchctl bootout gui/$(id -u)/LABEL` with its label, then remove its plist from
~/Library/LaunchAgents. This leaves local history and the key in place.

## Optional combined graph reader in 0.3.1

The classic graph remains the default. The combined reader ranks short descriptions
of what each session covered, scores blocks on their notes, then scores individual
facts. It also scores the user side of up to 40 existing lexical candidates. The
context can contain both notes and quoted exchanges. Check original messages before
relying on a date, sum or change of plan.

To update an existing macOS service from the v0.3.1 checkout, finish active turns
first. This reinstalls the wheel and restarts only the memory daemon.

```sh
uv pip install --python ~/.memtech/runtime/bin/python --reinstall-package memtech .
launchctl kickstart -k "gui/$(id -u)/local.memtech.daemon"
```

**Extra processing and cost.** Enabling this option sends stored notes from each
graph session to Gemini Flash-Lite via OpenRouter to build its description. The
first graph build can process the entire existing index. Later builds reuse
descriptions until the session notes change. This can be costly on long or
frequently updated sessions. The filter budget is an estimate, not a billing cap.

To opt in, create an empty file at `~/.memtech/combined`. To revert, remove that
file. Both actions take effect on the next graph operation. With a custom
`MEMTECH_HOME`, use that directory. An explicit `MEMTECH_GRAPH_READ=classic`
or `MEMTECH_GRAPH_READ=combined` in the service environment overrides the file.
The setting applies to projects sharing that memory home. Small histories retain
their previous behavior. While descriptions are pending, or if a history exceeds
the supported indexing or routing limits, the classic graph remains available.

### Evidence for the preview

On 40 BEAM-10M questions from two reserved conversations, the combined graph
averaged 54.0 versus 45.9 for the original graph across two answer and judge
passes. Mean decision-model input was about 122k tokens versus 123k in a
baseline replay. Seven of the 40 original contexts differed on replay due to
tie ordering, so the cost comparison is approximate. The nominal paired
95% interval for the gain spans −3.5 to +19.7 points. Two conversations give
little information about variation across projects.

That experiment used 16k UTF-16 units for the answer context. The automatic
hook has a smaller limit. Live latency, answer quality on coding sessions and
the effect of the shorter hook context remain unmeasured for this reader.
