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
