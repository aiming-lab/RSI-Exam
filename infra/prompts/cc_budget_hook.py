#!/usr/bin/env python3
"""Deliver real budget.py output as native PostToolUse additionalContext."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys


def main():
    result = subprocess.run([sys.executable, "/app/budget.py"], capture_output=True, text=True, timeout=8)
    text = result.stdout.strip()
    if not text:
        return
    response = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}
    # This trace proves emission only; acceptance must also inspect native messages.
    try:
        with Path("/logs/agent/budget-hook-events.jsonl").open("a") as stream:
            stream.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).isoformat(), **response}) + "\n")
    except OSError:
        pass
    print(json.dumps(response))


if __name__ == "__main__":
    main()
