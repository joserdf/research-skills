#!/usr/bin/env python3
"""A Claude Code Stop hook: remind the agent of open waves before it ends its turn.

setup_project.py installs it in the project's committed .claude/settings.json:

    {"hooks": {"Stop": [{"hooks": [{"type": "command",
        "command": "python3 \\"$CLAUDE_PROJECT_DIR/.agents/skills/harness/stop_gate.py\\""}]}]}}

Claude Code runs it, with a JSON object on stdin, when the agent is about to
end its turn. It looks at the experiments of the checkout the session works in
(the session's cwd, or a folder above it, that holds experiments/): each one
whose README.md status is active and whose STATE.md phase is executing or
verifying. A wave of such an experiment is open while it is not accepted
(waves.py). With an open wave the hook blocks the stop once, and tells the
agent which waves are open and why: runs waiting or running, or runs finished
and the acceptance missing.

It is a reminder, not a lock. When the agent tries to stop again after the
reminder (stop_hook_active is true) the stop goes through, so an agent that
waits for background runs can still end its turn. RESEARCH_STOP_GATE=off in the
environment turns it off. Anything it cannot read lets the stop through.
"""

import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waves  # noqa: E402

COMMAND = 'python3 "$CLAUDE_PROJECT_DIR/.agents/skills/harness/stop_gate.py"'
SWITCH = "RESEARCH_STOP_GATE"
STATUS = re.compile(r"^\*\*Status:\*\* `(\w+)`", flags=re.MULTILINE)
PHASE = re.compile(r"^\*\*Phase:\*\* `(\w+)`", flags=re.MULTILINE)
RUNNING_PHASES = ("executing", "verifying")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def checkout_of(folder):
    """The folder at or above this one that holds experiments/, or None."""
    folder = os.path.realpath(folder)
    while True:
        if os.path.isdir(os.path.join(folder, "experiments")):
            return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return None
        folder = parent


def open_waves(experiment):
    """What is open in the waves of one experiment folder, as short lines."""
    try:
        readme, state = read(os.path.join(experiment, "README.md")), read(os.path.join(experiment, "STATE.md"))
    except OSError:
        return []
    status, phase = STATUS.search(readme), PHASE.search(state)
    if not status or status.group(1) != "active" or not phase or phase.group(1) not in RUNNING_PHASES:
        return []
    found = []
    for wave in waves.parse(state)[0]:
        if wave["accepted"]:
            continue
        unfinished = [label for label, said in wave["runs"] if said in ("waiting", "running", "failed")]
        if unfinished:
            found.append("{}: runs not finished: {}".format(wave["name"], ", ".join(unfinished)))
        else:
            found.append("{}: every run finished, not accepted yet".format(wave["name"]))
    return found


def reason(checkout):
    lines = []
    root = os.path.join(checkout, "experiments")
    for name in sorted(os.listdir(root)):
        for line in open_waves(os.path.join(root, name)):
            lines.append("- experiments/{}: {}".format(name, line))
    if not lines:
        return None
    return ("Waves are open:\n{}\n"
            "Go on with what does not wait on them: start the runs that can start, bring finished runs back, "
            "update Waves in STATE.md from `waves.py show`, and ask the user to accept a finished wave (the execute "
            "skill, Acceptance). If only background runs are left, say so and which ones, then stop: you are woken "
            "when they end. {}=off turns this reminder off.").format("\n".join(lines), SWITCH)


def main():
    if os.environ.get(SWITCH, "").lower() in ("off", "0", "false", "no"):
        return 0
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict) or event.get("stop_hook_active"):
            return 0
        checkout = checkout_of(event.get("cwd") or os.getcwd())
        said = reason(checkout) if checkout else None
    except Exception:
        return 0
    if said:
        print(json.dumps({"decision": "block", "reason": said}))
    return 0


def installed(settings):
    """The Claude Code settings with the hook added, and whether it was there already."""
    stops = settings.setdefault("hooks", {}).setdefault("Stop", [])
    for group in stops:
        for hook in group.get("hooks", []) if isinstance(group, dict) else []:
            if isinstance(hook, dict) and "stop_gate.py" in str(hook.get("command", "")):
                return settings, True
    stops.append({"hooks": [{"type": "command", "command": COMMAND}]})
    return settings, False


if __name__ == "__main__":
    sys.exit(main())
