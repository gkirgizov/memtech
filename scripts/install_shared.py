"""Install the shared service for the signed-in macOS user after installing the wheel."""

import json
import os
import plistlib
import shlex
import shutil
import subprocess
from pathlib import Path


def main():
    os.umask(0o077)
    home = Path.home()
    base = home / ".memtech"
    exe = str(base / "runtime/bin/memtech-service")
    if not Path(exe).exists():
        raise SystemExit("Install the wheel in ~/.memtech/runtime first")
    key = base / "openrouter.key"
    if not key.exists():
        with key.open("x") as f:
            f.write(os.environ.get("OPENROUTER_API_KEY") or os.environ["OPENROUTER_API"])
    key.chmod(0o600)
    domain = f"gui/{os.getuid()}"
    agents = home / "Library/LaunchAgents"
    agents.mkdir(parents=True, exist_ok=True)
    for name, opts in [
        ("daemon", {"KeepAlive": True}),
        ("daily", {"StartCalendarInterval": {"Hour": 9, "Minute": 0}}),
    ]:
        label = f"local.memtech.{name}"
        path = agents / f"{label}.plist"
        path.write_bytes(plistlib.dumps(dict(Label=label, ProgramArguments=[exe, name], **opts)))
        if (
            subprocess.run(
                ["launchctl", "print", domain + "/" + label],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        ):
            subprocess.run(["launchctl", "bootout", domain + "/" + label], check=True)
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)
    for client in ("codex", "grok"):
        subprocess.run([client, "mcp", "add", "memtech", "--", exe, "bridge", client], check=True)
        path = home / (".codex/hooks.json" if client == "codex" else ".grok/hooks/memtech.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not (base / f"{client}-hooks.before").exists():
            shutil.copyfile(path, base / f"{client}-hooks.before")
        config = json.loads(path.read_text()) if path.exists() else {}
        for event in ["UserPromptSubmit", "Stop"]:
            entries = config.setdefault("hooks", {}).setdefault(event, [])
            entry = {
                "hooks": [
                    {"type": "command", "command": shlex.join([exe, "hook", client]), "timeout": 35}
                ]
            }
            if entry not in entries:
                entries.append(entry)
        tmp = path.with_suffix(".memtech-tmp")
        tmp.write_text(json.dumps(config, indent=2) + "\n")
        tmp.replace(path)


if __name__ == "__main__":
    main()
