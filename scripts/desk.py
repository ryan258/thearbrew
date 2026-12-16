"""Local decision views over the history archive. No feed requests or model calls."""
import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import health
import history
from models import FrontpagePayload

CENTRAL = ZoneInfo("America/Chicago")
PATHS = ("/desk", "/footprint", "/rules", "/distribution", "/opportunities", "/watch", "/week", "/week.txt")
CATEGORIES = ("Research", "Sales prospect", "Partnership", "Regulatory check", "Distribution", "Competitor")
MOVES = {"Opening": "Openings and expansions", "Expansion": "Openings and expansions",
         "Closure": "Closures", "Relocation": "Relocations", "Temporary pause": "Temporary pauses",
         "Ownership": "Ownership changes"}
SEARCH = ("organization", "aliases", "owner", "brands", "site", "city", "county", "jurisdiction",
          "document", "procedure", "activity", "distributor", "territory", "channel", "kind", "stage")


def day(value):
    return datetime.fromisoformat(value).astimezone(CENTRAL).date()


def clean(form, key, maximum=300):
    text = " ".join(form.get(key, "").split())
    if len(text) > maximum:
        raise ValueError(f"Keep {key} within {maximum} characters.")
    return text


def state(db):
    # Namespaced settings travel with history-only backups and need no schema migration.
    return (json.loads(history.setting(db, "desk.watch", "{}")),
            json.loads(history.setting(db, "desk.tasks", "{}")))


def act(root, form, now):
    if (root / history.PAUSE).exists():
        raise ValueError("History is paused. Run arb history-on.")
    today = now.astimezone(CENTRAL).date()
    action = form["action"]
    with history.database(root, write=True) as db:
        watches, tasks = state(db)
        if action in ("watch", "unwatch", "reinstate"):
            if action == "watch":
                mode = form.get("mode", "term")
                value = clean(form, "value", 120)
                if mode == "event":
                    value = history.find(db, form["id"])["id"]
                if mode not in ("event", "term", "organization", "place", "distributor") or not value:
                    raise ValueError("Choose an event or enter a name, place or subject.")
                ident = history.digest((mode + ":" + history.normalize(value)).encode())[:16]
                watches[ident] = dict(mode=mode, value=value, active=True)
            else:
                watches[form["watch_id"]]["active"] = action == "reinstate"
            history.put(db, "desk.watch", history.encode(watches))
            return "/watch"
        key = history.find(db, form["id"])["id"]
        previous = tasks.get(key, {})
        if str(previous.get("version", 0)) != form.get("version", "0"):
            raise ValueError("This follow-up changed. Reload the queue before editing.")
        task = previous.copy()
        if action == "quick" and not previous:
            event = history.find(db, key)
            task.update(category="Research", account=event["organization"],
                        reason=event["uncertainty"] or event["correction"] or event["title"],
                        step=event.get("next_check") or "Verify the development with the source",
                        due=(today+timedelta(days=1)).isoformat(), outcome="", status="Open")
        elif action == "plan":
            category = form.get("category", CATEGORIES[0])
            if category not in CATEGORIES:
                raise ValueError("Choose a listed category.")
            task.update(category=category, account=clean(form, "account", 120), reason=clean(form, "reason"),
                        step=clean(form, "step"), due=date.fromisoformat(form["due"]).isoformat(),
                        outcome=clean(form, "outcome"), status="Open")
            if not task["step"] or not task["reason"]:
                raise ValueError("Include a reason and next check.")
        elif previous and action == "done":
            task.update(status="Done", outcome=clean(form, "outcome") or task["outcome"])
        elif previous and action == "reopen":
            task.update(status="Open", due=today.isoformat())
        elif previous and action == "snooze":
            task.update(status="Snoozed", due=(max(today, date.fromisoformat(task["due"])) + timedelta(days=7)).isoformat())
        else:
            raise ValueError("Choose a valid follow-up action.")
        task.update(version=previous.get("version", 0) + 1, changed=now.isoformat())
        tasks[key] = task
        history.put(db, "desk.tasks", history.encode(tasks))
        history.put(db, "resume", key)
        return "/opportunities#task-" + key


def reason(watch, item):
    mode, value = watch["mode"], watch["value"]
    if mode == "event":
        return "Following event" if value in item["family"] else ""
    fields = {"organization": ("organization", "aliases", "owner"),
              "place": ("city", "county", "jurisdiction", "territory"),
              "distributor": ("distributor",), "term": SEARCH}[mode]
    words = re.compile(rf"(?<!\w){re.escape(history.normalize(value))}(?!\w)")
    for field in fields:
        if words.search(history.normalize(item.get(field, ""))):
            return f"{value} · {field}"
    if words.search(item["source_text"]):
        return f"{value} · source text"
    return ""


def territory(e, today):
    if e["stage"] in ("Disputed", "Withdrawn"):
        return e["stage"]
    if not (e["kind"] == "Distribution" and e["stage"] == "Confirmed" and all(e.get(k) for k in
            ("evidence", "brands", "distributor", "territory", "channel", "starts"))):
        return "Needs verification"
    if e["starts"] > today:
        return "Upcoming"
    if e.get("ends") and e["ends"] < today:
        return "Ended"
    return "Current"


def records(db, watches, today):
    index = {e["id"]: e for e in history.roots(db)}
    for e in index.values():
        e.update(label=e["correction"] or e["title"], family=[], links=[], sections=set(),
                 search="", source_text="", changes=[], matches=[], territory_state=territory(e, today))
    for e in index.values():
        main = index[e["parent"] or e["id"]]
        main["family"].append(e["id"])
        main["source_text"] += " " + history.normalize(e["label"] + " " + e["title"])
        main["search"] += " " + history.normalize(" ".join([e["label"], e["title"], *(e.get(k, "") for k in SEARCH)]))
    for r in db.execute("""SELECT r.*,o.record FROM reports r LEFT JOIN observations o ON o.seq=(
            SELECT max(seq) FROM observations WHERE report=r.id) ORDER BY r.first_seen DESC"""):
        e = index[r["event"]]
        main = index[e["parent"] or e["id"]]
        info = json.loads(r["record"] or "{}")
        main["sections"].add(info.get("section"))
        main["links"].append((r["publisher"], r["url"]))
        if info.get("published"):
            main.setdefault("published", day(info["published"]))
        source_text = history.normalize(info.get("headline", "") + " " + info.get("excerpt", ""))
        main["source_text"] += " " + source_text
        main["search"] += " " + source_text
    for change in db.execute("SELECT seq,event,at,action,prior,revised FROM changes ORDER BY seq DESC"):
        e = index[change["event"]]
        label = change["action"]
        if change["prior"] and change["revised"]:
            before, after = json.loads(change["prior"]), json.loads(change["revised"])
            if before.get("correction") != after.get("correction"):
                label = "Headline corrected" if after.get("correction") else "Headline correction removed"
            elif before.get("stage") != after.get("stage"):
                label = f"Stage changed from {before['stage']} to {after['stage']}"
        index[e["parent"] or e["id"]]["changes"].append((day(change["at"]), label))
    events = [e for e in index.values() if not e["parent"]]
    events.sort(key=lambda e: max(index[key]["updated"] for key in e["family"]), reverse=True)
    for e in events:
        e["rule"] = e["kind"] == "Rule" or ("rules" in e["sections"] and e["kind"] == "Unclassified")
        e["distribution"] = (e["kind"] == "Distribution" or e.get("distributor") or
                             (e["kind"] == "Unclassified" and re.search(r"\b(distribut\w+|wholesal\w+)\b", e["label"], re.I)))
        e["matches"] = [match for w in watches.values() if w["active"] and (match := reason(w, e))]
        e["following"] = any(w["active"] and w["mode"] == "event" and w["value"] in e["family"]
                             for w in watches.values())
        e["location"] = " · ".join(dict.fromkeys(v for v in (e["city"], e["county"], e["jurisdiction"]) if v))
        e["question"] = e["uncertainty"] or ("" if e["stage"] not in ("Unreviewed", "Disputed", "Pending", "Announced")
                                               else "Check the source and confirm the stage.")
        if e["rule"] and e["stage"] != "Withdrawn" and not e.get("official"):
            e["question"] = e["uncertainty"] or "Locate the official record and confirm its scope."
        if e["distribution"] and e["territory_state"] == "Needs verification":
            e["question"] = e["uncertainty"] or "Verify the distributor, territory, channel and dates."
    return events, index


def movement(events, start, end):
    prior = start - timedelta(days=(end-start).days + 1)
    groups = {label: [{}, {}] for label in dict.fromkeys(MOVES.values())}
    leads = []
    for e in events:
        kind = e["kind"]
        if kind not in MOVES and not (kind == "Unclassified" and "board" in e["sections"]):
            continue
        stage = {"Opening": "Operating", "Expansion": "Operating", "Closure": "Closed"}.get(kind, "Confirmed")
        if not (kind in MOVES and e["stage"] == stage and e["evidence"] and e["occurred"]
                and (e.get("site_id") or (kind == "Ownership" and e.get("organization_id")))):
            leads.append(e)
            continue
        when = date.fromisoformat(e["occurred"])
        if prior <= when <= end:
            bucket = groups[MOVES[kind]][int(when >= start)]
            identity = e["id"] if kind == "Ownership" else e["site_id"]
            bucket.setdefault(identity, []).append(e)
    return prior, groups, leads


def view(root, path, params, now):
    if (root / history.PAUSE).exists():
        return dict(paused=True)
    today = now.astimezone(CENTRAL).date()
    end = date.fromisoformat(params.get("end") or today.isoformat())
    start = date.fromisoformat(params.get("start") or (end - timedelta(days=6)).isoformat())
    if start > end or end > today or start.year < 1900 or (end-start).days > 3659:
        raise ValueError("Choose an ordered date range up to today, at most ten years.")
    with history.database(root) as db:
        watches, tasks = state(db)
        events, index = records(db, watches, today.isoformat())
        resume = index.get(history.setting(db, "resume"))
        editions = [day(r[0]) for r in db.execute("SELECT generated FROM editions")]
    filters = {k: clean(params, k, 120) for k in ("q", "place", "organization", "channel", "stage", "proof")}
    def matches(e, extra=""):
        return (history.normalize(filters["q"]) in (e["search"] + " " + history.normalize(extra))
                and history.normalize(filters["place"]) in history.normalize(e["location"] + " " + e.get("territory", ""))
                and history.normalize(filters["organization"]) in history.normalize(e["organization"] + " " + e["aliases"])
                and history.normalize(filters["channel"]) in history.normalize(e.get("channel", ""))
                and (not filters["stage"] or filters["stage"] == e["stage"])
                and (not filters["proof"] or filters["proof"] == ("cited" if e["evidence"] else "missing")))
    selected = [e for e in events if matches(e)]
    target = index.get(params.get("id"))
    if target and target["parent"] and target["id"] not in tasks:
        target = index[target["parent"]]
    rules = [e for e in selected if e["rule"]]
    distribution = [e for e in selected if e["distribution"]]
    watched = [e for e in selected if e["matches"]]
    queue = []
    for key, task in tasks.items():
        event = index[key]
        main = index[event["parent"] or key]
        if matches(main, task["account"] + " " + task["step"]):
            status = "Open" if task["status"] == "Snoozed" and task["due"] <= today.isoformat() else task["status"]
            queue.append(dict(task, id=key, event=main, status=status))
    queue.sort(key=lambda t: (t["status"] == "Done", t["due"], t["account"]))
    pending = [t for t in queue if t["status"] != "Done"]
    due = [t for t in pending if t["due"] <= today.isoformat()]
    deadlines = sorted([e for e in rules if e.get("deadline") and e["stage"] not in ("Withdrawn", "Closed")],
                       key=lambda e:e["deadline"])
    weekly = []
    for e in selected:
        actions = [(d,a) for d,a in e["changes"] if start <= d <= end]
        if actions:
            e["week_actions"] = list(dict.fromkeys(a for _,a in actions))
            e["changed"] = max(d for d,_ in actions)
            weekly.append(e)
    weekly.sort(key=lambda e:e["changed"], reverse=True)
    try:
        generated = FrontpagePayload.model_validate_json((root / "data/frontpage.json").read_bytes()).generated_at
    except (OSError, ValueError):
        generated = None
    comparison = movement(selected, start, end)
    covered = [sum(lo <= d <= hi for d in set(editions)) for lo,hi in
               ((comparison[0], start-timedelta(days=1)), (start, end))]
    return dict(path=path, target=target, covered=covered, today=today.isoformat(), start=start, end=end, filters=filters, events=selected,
                summary=health.summary(health.read(root), generated, now), editions=len(set(editions)),
                watches=watches, tasks=tasks, index=index, watched=watched, resume=resume,
                rules=rules, distribution=distribution, queue=queue, pending=pending, due=due, deadlines=deadlines,
                week=weekly, movement=comparison, previous_end=start-timedelta(days=1),
                categories=CATEGORIES, stages=history.STAGES, tomorrow=(today+timedelta(days=1)).isoformat())
