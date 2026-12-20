#!/usr/bin/env python3
"""Report budget use to the agent.

Output tokens are reported at checkpoints; wall time only once the run is nearly over.
Silent when nothing can be measured.
"""

from __future__ import annotations

import datetime as dt
import glob
import json
import os
import sys

LIMIT = int(os.environ.get("ARB_OUTPUT_TOKEN_LIMIT") or 0)
TIMEOUT = float(os.environ.get("ARB_AGENT_TIMEOUT_SEC") or 0)
CHECKPOINTS = (1, 2, 4, 8, 16, 90, 95, 99)
TIME_CHECKPOINTS = (90, 95, 99)
WRAP_UP = " Wrap up soon and leave in /app/methods/main/ the version you want graded."
TOKENS_OUT = " — your output-token budget is nearly exhausted." + WRAP_UP
TIME_OUT = " — your run window is nearly over." + WRAP_UP
STATE = "/tmp/.arb_budget_band"
TIME_STATE = "/tmp/.arb_budget_time"


def codex() -> int | None:
    home = os.environ.get("CODEX_HOME", "/tmp/codex-home")
    files = sorted(glob.glob(f"{home}/sessions/**/rollout-*.jsonl", recursive=True))
    if not files:
        return None
    used = None
    for line in open(files[-1], errors="ignore"):
        if '"token_count"' not in line:
            continue
        try:
            used = json.loads(line)["payload"]["info"]["total_token_usage"]["output_tokens"]
        except Exception:
            pass
    return used


def claude_logs() -> list[str]:
    # harbor points CLAUDE_CONFIG_DIR at /logs/agent/sessions, not ~/.claude.
    roots = [os.environ.get("CLAUDE_CONFIG_DIR"), os.path.expanduser("~/.claude")]
    return [f"{r}/projects/-app/**/*.jsonl" for r in roots if r]


def _muse_sessions() -> tuple[str | None, list[str]]:
    """Active Muse Code root session.jsonl and any nested subagent session.jsonl files."""
    bases = [os.environ.get("XDG_DATA_HOME"), "/logs/agent/musecode/xdg-data"]
    candidates = []
    for base in dict.fromkeys(b for b in bases if b):
        sroot = os.path.join(base, "muse", "sessions")
        for f in glob.glob(f"{sroot}/**/session.jsonl", recursive=True):
            if "subagent" not in os.path.relpath(f, sroot).split(os.sep):
                candidates.append(f)
    if not candidates:
        return None, []
    root = max(candidates, key=os.path.getmtime)
    subs = sorted(
        glob.glob(f"{os.path.dirname(root)}/subagent/**/session.jsonl", recursive=True)
    )
    return root, [root, *subs]


def _lines(pattern: str):
    for f in sorted(glob.glob(os.path.expanduser(pattern), recursive=True)):
        try:
            for line in open(f, errors="ignore"):
                yield line
        except OSError:
            pass


def started_at() -> dt.datetime | None:
    """Agent start = first event in the harness transcript."""
    for pat in [f"{os.environ.get('CODEX_HOME', '/tmp/codex-home')}/sessions/**/rollout-*.jsonl",
                *claude_logs()]:
        for f in sorted(glob.glob(pat, recursive=True)):
            for line in open(f, errors="ignore"):
                try:
                    ts = json.loads(line).get("timestamp")
                    if ts:
                        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
                except Exception:
                    break
    # grok uses "ts" rather than "timestamp" in its session event log. Scan
    # for the first valid event so a partial or malformed first line does not
    # make the wall-time reminder fall back to the actively written tee log.
    for line in _lines("~/.grok/sessions/*/*/events.jsonl"):
        try:
            ts = json.loads(line).get("ts")
            if ts:
                return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            continue
    muse_root, _ = _muse_sessions()
    if muse_root:
        try:
            with open(muse_root, errors="ignore") as fh:
                for line in fh:
                    try:
                        micros = json.loads(line).get("recorded_at")
                        if (
                            isinstance(micros, (int, float))
                            and not isinstance(micros, bool)
                            and micros > 0
                        ):
                            return dt.datetime.fromtimestamp(
                                micros / 1_000_000, dt.timezone.utc
                            )
                    except Exception:
                        continue
        except OSError:
            pass
    if os.path.isfile("/logs/agent/agy-start-time.txt"):
        return dt.datetime.fromtimestamp(float(open("/logs/agent/agy-start-time.txt").read()), dt.timezone.utc)
    # harbor 0.27 antigravity adapter touches this marker right before agy starts.
    if os.path.isfile("/tmp/.antigravity-run-start"):
        return dt.datetime.fromtimestamp(os.path.getmtime("/tmp/.antigravity-run-start"), dt.timezone.utc)
    # Every harness gets its stdout teed here when the agent phase starts.
    stamps = [os.path.getmtime(f) for f in glob.glob("/logs/agent/*.txt")]
    if stamps:
        return dt.datetime.fromtimestamp(min(stamps), dt.timezone.utc)
    return None


def claude() -> int | None:
    # Native CC emits the same whole-message usage once per content block.
    # Deduplicate by provider message ID when present, including nested subagent sessions.
    messages: dict[str, int] = {}
    unkeyed = 0
    for pat in claude_logs():
        for line in _lines(pat):
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
                if d.get("type") != "assistant":
                    continue
                m = d.get("message") or {}
                ident = m.get("id")
                value = (m.get("usage") or {}).get("output_tokens")
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    if ident:
                        messages[ident] = max(messages.get(ident, 0), value)
                    else:
                        unkeyed += value
            except (ValueError, TypeError, AttributeError):
                continue
    total = sum(messages.values()) + unkeyed
    return total or None


def _gemini_out(msg: dict) -> int:
    t = msg.get("tokens") or {}
    return sum(t.get(k) or 0 for k in ("output", "thoughts", "tool"))


def gemini() -> int | None:
    """~/.gemini/tmp/**/session-*.json{,l}; jsonl records revise messages by id."""
    latest: dict[str, dict] = {}
    for f in sorted(glob.glob(os.path.expanduser("~/.gemini/tmp/**/session-*.json*"),
                              recursive=True)):
        try:
            text = open(f, errors="ignore").read()
        except OSError:
            continue
        try:
            data = json.loads(text)
            if isinstance(data, dict) and "messages" in data:
                for i, m in enumerate(data["messages"]):
                    latest[m.get("id") or f"{f}:{i}"] = m
                continue
        except Exception:
            pass
        for i, line in enumerate(text.splitlines()):
            try:
                r = json.loads(line)
            except Exception:
                continue
            m = r.get("message") if isinstance(r.get("message"), dict) else r
            latest[m.get("id") or f"{f}:{i}"] = m
    total = sum(_gemini_out(m) for m in latest.values() if m.get("type") == "gemini")
    return total or None


def qwen() -> int | None:
    total = 0
    for line in _lines("~/.qwen/projects/**/*.jsonl"):
        if '"usageMetadata"' not in line:
            continue
        try:
            e = json.loads(line)
            if e.get("type") != "assistant":
                continue
            u = e.get("usageMetadata") or {}
            total += (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
        except Exception:
            pass
    return total or None


def kimi() -> int | None:
    """kimi-cli tees a JSON-RPC event stream; StatusUpdate carries the turn's usage."""
    total, pending = 0, 0
    for line in _lines("/logs/agent/kimi-cli.txt"):
        if '{"jsonrpc"' not in line:
            continue
        try:
            p = json.loads(line, strict=False).get("params") or {}
        except Exception:
            continue
        etype, payload = p.get("type"), p.get("payload") or {}
        if etype == "StatusUpdate":
            pending = (payload.get("token_usage") or {}).get("output") or pending
        elif etype in ("TurnEnd", "StepBegin"):
            total, pending = total + pending, 0
    return (total + pending) or None


def grok() -> int | None:
    """Sum per-call output usage from grok-build's streaming JSON log."""
    total = 0
    for line in _lines("/logs/agent/grok-build.txt"):
        if '"usage"' not in line:
            continue
        try:
            event = json.loads(line)
        except Exception:
            continue
        if not isinstance(event, dict) or event.get("type") != "usage":
            continue
        usage = event.get("usage")
        if not isinstance(usage, dict):
            continue
        output_tokens = usage.get("output_tokens")
        if (
            not isinstance(output_tokens, int)
            or isinstance(output_tokens, bool)
            or output_tokens < 0
        ):
            continue
        total += output_tokens
    return total or None


def muse() -> int | None:
    """Sum provider goal_usage_attribution output_tokens across Muse Code sessions."""
    _, files = _muse_sessions()
    if not files:
        return None
    total = 0
    seen: set[str] = set()
    for f in files:
        try:
            fh = open(f, errors="ignore")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"goal_usage_attribution"' not in line:
                    continue
                try:
                    ev = ((json.loads(line).get("payload") or {}).get("event") or {})
                except Exception:
                    continue
                if ev.get("kind") != "goal_usage_attribution":
                    continue
                attr = ev.get("record")
                if not isinstance(attr, dict) or attr.get("usage_family") != "provider":
                    continue
                qty = attr.get("quantity")
                if not isinstance(qty, dict) or qty.get("reported") is not True:
                    continue
                uid = attr.get("usage_id")
                if uid is not None:
                    if uid in seen:
                        continue
                    seen.add(uid)
                out = qty.get("output_tokens")
                if (
                    isinstance(out, (int, float))
                    and not isinstance(out, bool)
                    and out >= 0
                ):
                    total += int(out)
    return total or None


def _fire(state: str, marks, pct: float):
    reached = [c for c in marks if pct >= c]
    if not reached:
        return None
    mark = reached[-1]
    try:
        last = int(open(state).read())
    except Exception:
        last = 0
    if mark <= last:
        return None
    open(state, "w").write(str(mark))
    return mark


def agy() -> int | None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("agy_usage", "/opt/arb-agy-usage.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # harbor 0.27 native adapter tees agy stream-json to antigravity-stream.jsonl
    path = next((p for p in ("/logs/agent/antigravity-cli.txt", "/logs/agent/antigravity-stream.jsonl") if os.path.exists(p)), None)
    if not path: return None
    record = module.summarize(path)
    return record["step_usage"]["output_tokens"] if record["usage_steps"] else None


READERS = (agy, codex, claude, gemini, qwen, kimi, grok, muse)


def main() -> None:
    if LIMIT > 0:
        used = None
        for reader in READERS:
            try:
                used = reader()
            except Exception:
                used = None
            if used is not None:
                break
        if used is not None:
            pct = used / LIMIT * 100
            mark = _fire(STATE, CHECKPOINTS, pct)
            if mark:
                line = f"[budget] {used:,} / {LIMIT:,} output tokens used ({pct:.1f}%)"
                if mark >= 90:
                    line += TOKENS_OUT
                elif mark <= 10:
                    line += " — nearly all of your budget is still available."
                print(line)

    if TIMEOUT > 0:
        t0 = started_at()
        if t0:
            elapsed = (dt.datetime.now(dt.timezone.utc) - t0).total_seconds()
            pct = elapsed / TIMEOUT * 100
            if _fire(TIME_STATE, TIME_CHECKPOINTS, pct):
                print(f"[budget] {elapsed / 60:.0f} / {TIMEOUT / 60:.0f} min elapsed ({pct:.1f}%)" + TIME_OUT)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)
