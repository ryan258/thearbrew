"""Durable refresh diagnostics shared by launchd, CLI and web."""
import json
import os
from contextvars import ContextVar
from datetime import datetime, timedelta
from decimal import Decimal

import storage

current = ContextVar("attempt", default=None)


def limit():
    try:
        return max(0, min(100, int(os.getenv("ARB_MAX_CALLS", "12"))))
    except ValueError:
        return 0


def save(root, report):
    storage.atomic(root / "data/health.json", json.dumps(report).encode())


def read(root):
    try:
        data = json.loads((root / "data/health.json").read_text())
        if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
            return {}
        datetime.fromisoformat(data["at"])
        if not (isinstance(data["pid"], int) and 0 < data["pid"] < 2**31
                and isinstance(data["mode"], str) and isinstance(data["state"], str)
                and isinstance(data.get("error", ""), str) and isinstance(data["calls"], int)
                and all(isinstance(c, str) and 0 <= float(c) < 1e6 for c in data["costs"])
                and all(isinstance(s, dict) and isinstance(s["name"], str)
                        and isinstance(s["ok"], bool) and isinstance(s["entries"], int)
                        and isinstance(s["skipped"], int) for s in data["sources"])):
            return {}
        return data
    except (KeyError, TypeError, ValueError, OSError):
        pass
    return {}


def begin(root, now, model, rerate):
    last = read(root)
    previous = {s["name"]: s.get("last_success") for s in last.get("sources", [])}
    if not previous and isinstance(last.get("previous"), dict):
        previous = last["previous"]
    streaks = dict(last["streaks"]) if isinstance(last.get("streaks"), dict) else {}
    streaks.update({s["name"]: s.get("failures", 0) for s in last.get("sources", [])})
    streaks = {k: v for k, v in streaks.items() if type(v) is int}
    report = dict(previous=previous, streaks=streaks, at=now.isoformat(), state="running", model=model, calls=0, costs=[],
                  mode="re-rate" if rerate else "refresh", sources=[], unanswered=0,
                  limited=False, rejected=0, pid=os.getpid())
    save(root, report)
    return report


def usage(report):
    calls = report.get("calls", 0)
    costs = report.get("costs", [])
    if not calls:
        return "0 model calls"
    cost = f"${sum(Decimal(c) for c in costs):.6f}" if len(costs) == calls else "cost unavailable"
    return f"{calls} model calls · {cost}"


def summary(report, generated, now):
    edition = "No saved edition" if not generated else (
        "Stale edition" if now - generated > timedelta(hours=24) else "Saved edition")
    if not report:
        return edition + " · Coverage unknown"
    sources = report["sources"]
    ok = sum(s["ok"] for s in sources)
    state = report["state"]
    if state == "running":
        try:
            os.kill(report["pid"], 0)
        except ProcessLookupError:
            state = "interrupted"
        except PermissionError:
            pass
    detail = report.get("error", "")
    if report.get("limited"):
        detail += " · call limit reached"
    if report.get("unanswered"):
        detail += f" · {report['unanswered']} unanswered"
    if report.get("rejected"):
        detail += f" · {report['rejected']} invalid"
    failing = [s["name"] for s in sources
               if not s["ok"] and type(s.get("failures")) is int and s["failures"] >= 3]
    if failing:
        detail += " · Failing 3+ runs: " + ", ".join(failing)
    stamp = datetime.fromisoformat(report["at"]).astimezone().strftime("%b %d %H:%M %Z")
    return f"{edition} · {report['mode']} {stamp} {state} · {ok}/{len(sources)} feeds checked · {usage(report)} {detail}"
