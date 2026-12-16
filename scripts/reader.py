"""What Ryan has told the tool about himself (spec.md section 6.2).

config/me.yaml       interests and source on/off
data/feedback.json   Less / More taps, oldest first
data/hidden.json     stories taken off the page, so Undo can put them back

Every write helper assumes the caller holds locked(root). A missing or broken
file reads as empty, with a warning: it never fails a build or the server.
"""

import fcntl
import json
import logging
import os
import secrets
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import yaml
import storage
from pydantic import ValidationError

from models import TopLead

PROFILE_VOTES = 40
ME_HEADER = "# Written by the Settings page. Safe to edit by hand.\n"

log = logging.getLogger("reader")


def _me(root: Path) -> Path:
    return root / "config" / "me.yaml"


def _feedback(root: Path) -> Path:
    return root / "data" / "feedback.json"


def _hidden(root: Path) -> Path:
    return root / "data" / "hidden.json"


@contextmanager
def locked(root: Path, name: str = ".lock", *, readonly=False) -> Iterator[None]:
    """Exclusive lock on data/<name>. Never hold the default one across a network or model call."""
    path = root / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if name == ".lock":
            storage.recover(root)
            if not readonly:
                with storage.transaction(root):
                    yield
                return
        yield
    finally:
        os.close(fd)  # closing releases the lock


def _write(path: Path, text: str) -> None:
    storage.atomic(path, text.encode())


def _set_aside(path: Path, why) -> None:
    """Keep a copy of a file we can't read, so the next write can't lose it."""
    log.warning("ignoring unreadable %s (copy kept as %s.broken): %s", path, path.name, why)
    try:
        shutil.copyfile(path, path.with_name(path.name + ".broken"))
    except OSError:
        pass


def _read_json(path: Path, kind: type):
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return kind()
    except (OSError, ValueError) as e:
        _set_aside(path, e)
        return kind()
    if not isinstance(data, kind):
        _set_aside(path, f"expected a {kind.__name__}")
        return kind()
    return data


def _write_json(path: Path, data) -> None:
    _write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# --- me.yaml --------------------------------------------------------------


def load_me(root: Path) -> dict:
    try:
        raw = yaml.safe_load(_me(root).read_text())
    except FileNotFoundError:
        raw = None
    except (OSError, yaml.YAMLError) as e:
        _set_aside(_me(root), e)
        raw = {}
    if raw is not None and not isinstance(raw, dict):
        _set_aside(_me(root), "expected a mapping")
    raw = raw if isinstance(raw, dict) else {}
    sources = raw.get("sources")
    return {
        "interests": str(raw.get("interests") or ""),
        "sources": {str(k): bool(v) for k, v in sources.items()} if isinstance(sources, dict) else {},
    }


def save_me(root: Path, me: dict) -> None:
    body = yaml.safe_dump(
        {"interests": me.get("interests", ""), "sources": dict(me.get("sources", {}))},
        sort_keys=False,
        allow_unicode=True,
    )
    _write(_me(root), ME_HEADER + body)


def effective_sources(sources: list[dict], me: dict) -> list[dict]:
    """Copies of sources with `enabled` set by me.yaml where it names the source."""
    toggles = me.get("sources", {})
    out = []
    for s in sources:
        s = dict(s)
        name = s.get("name", "")[:40]
        if name in toggles:
            s["enabled"] = toggles[name]
        out.append(s)
    return out


# --- feedback.json --------------------------------------------------------


FIELDS = ("key", "id", "headline", "source_name", "at")


def load_feedback(root: Path) -> list[dict]:
    out = []
    for r in _read_json(_feedback(root), list):
        if isinstance(r, dict) and all(isinstance(r.get(f), str) for f in FIELDS) and r.get("vote") in ("less", "more"):
            out.append(r)
        else:
            log.warning("skipping incomplete feedback record: %r", r)
    return out


def add_vote(root: Path, story: TopLead, vote: str, now: datetime) -> dict:
    rec = {
        "key": secrets.token_hex(6),
        "id": story.id,
        "vote": vote,
        "headline": story.headline,
        "source_name": story.source_name,
        "at": now.isoformat(),
    }
    _write_json(_feedback(root), load_feedback(root) + [rec])
    return rec


def remove_vote(root: Path, key: str) -> dict | None:
    records = load_feedback(root)
    found = next((r for r in records if r["key"] == key), None)
    if found:
        _write_json(_feedback(root), [r for r in records if r is not found])
    return found


def reader_profile(root: Path) -> dict | None:
    """What the model is told about this reader. None when there is nothing to tell."""
    interests = load_me(root)["interests"].strip()
    recent = load_feedback(root)[-PROFILE_VOTES:]
    if not interests and not recent:
        return None

    def examples(vote: str) -> list[dict]:
        return [{"headline": r["headline"], "source": r["source_name"]} for r in recent if r.get("vote") == vote]

    return {"interests": interests, "more_like": examples("more"), "less_like": examples("less")}


# --- hidden.json ----------------------------------------------------------


def load_hidden(root: Path) -> dict[str, dict]:
    raw = _read_json(_hidden(root), dict)
    valid = {}
    for key, entry in raw.items():
        try:
            story = TopLead.model_validate(entry["story"])
            if key == story.id and entry.get("reason") in ("less", "source_off"):
                valid[key] = entry
        except (KeyError, TypeError, ValidationError):
            log.warning("Ignoring invalid hidden record")
    return valid


def stash(root: Path, stories: list[TopLead], reason: str, key: str | None = None) -> None:
    hidden = load_hidden(root)
    for s in stories:
        hidden[s.id] = {"reason": reason, "key": key, "story": s.model_dump(mode="json")}
    _write_json(_hidden(root), hidden)


def unstash(root: Path, ids: set[str]) -> list[TopLead]:
    hidden = load_hidden(root)
    back = []
    for i in ids:
        entry = hidden.pop(i, None)
        if entry is None:
            continue
        try:
            back.append(TopLead.model_validate(entry["story"]))
        except ValidationError as e:
            log.warning("dropping unreadable hidden story %s: %s", i, e)
    _write_json(_hidden(root), hidden)
    return back


def prune_hidden(root: Path, cutoff: datetime) -> None:
    hidden = load_hidden(root)
    keep = {}
    for i, entry in hidden.items():
        try:
            when = datetime.fromisoformat(entry["story"]["published_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if when >= cutoff:
            keep[i] = entry
    if keep != hidden:
        _write_json(_hidden(root), keep)


def hidden_less_ids(root: Path) -> set[str]:
    return {i for i, e in load_hidden(root).items() if e.get("reason") == "less"}
