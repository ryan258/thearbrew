"""Reader preference files and the data lock (spec.md section 6.2)."""

import json
import re
from datetime import UTC, datetime, timedelta

import reader
from models import TopLead

NOW = datetime(2026, 12, 12, 18, tzinfo=UTC)


def story(i: int, hours_ago: int = 1) -> TopLead:
    return TopLead(
        id=f"{i:016x}",
        headline=f"Springdale shop number {i} opens downtown",
        url=f"https://o.test/{i}",
        source_name="Outlet",
        published_at=NOW - timedelta(hours=hours_ago),
        column="on_tap",
        impact=2,
    )


def test_me_roundtrip_and_defaults(tmp_path):
    assert reader.load_me(tmp_path) == {"interests": "", "sources": {}}
    me = {"interests": "Commercial real estate", "sources": {"Outlet": False}}
    reader.save_me(tmp_path, me)
    assert reader.load_me(tmp_path) == me
    first = (tmp_path / "config" / "me.yaml").read_text().splitlines()[0]
    assert first == "# Written by the Settings page. Safe to edit by hand."


def test_effective_sources_override_both_ways():
    sources = [{"name": "A", "enabled": True}, {"name": "B", "enabled": False}, {"name": "C"}]
    out = reader.effective_sources(sources, {"interests": "", "sources": {"A": False, "B": True}})
    assert [s["enabled"] if "enabled" in s else None for s in out] == [False, True, None]
    assert sources[0]["enabled"] is True and sources[1]["enabled"] is False  # input untouched


def test_vote_add_remove(tmp_path):
    rec = reader.add_vote(tmp_path, story(1), "less", NOW)
    assert re.fullmatch(r"[0-9a-f]{12}", rec["key"])
    assert rec["id"] == story(1).id and rec["vote"] == "less" and rec["source_name"] == "Outlet"
    assert reader.load_feedback(tmp_path) == [rec]
    assert reader.remove_vote(tmp_path, rec["key"]) == rec
    assert reader.remove_vote(tmp_path, rec["key"]) is None
    assert reader.load_feedback(tmp_path) == []


def test_stash_unstash_prune(tmp_path):
    a, b = story(1, hours_ago=1), story(2, hours_ago=60)
    reader.stash(tmp_path, [a, b], "less", key="abc123abc123")
    assert reader.load_hidden(tmp_path)[a.id]["key"] == "abc123abc123"
    assert reader.hidden_less_ids(tmp_path) == {a.id, b.id}
    [back] = reader.unstash(tmp_path, {a.id})
    assert back.model_dump() == a.model_dump()
    assert set(reader.load_hidden(tmp_path)) == {b.id}
    reader.prune_hidden(tmp_path, NOW - timedelta(hours=10))
    assert reader.load_hidden(tmp_path) == {}


def test_source_off_is_not_a_less(tmp_path):
    reader.stash(tmp_path, [story(1)], "source_off")
    assert reader.hidden_less_ids(tmp_path) == set()


def test_profile_keeps_newest_40_split_by_vote(tmp_path):
    assert reader.reader_profile(tmp_path) is None
    for i in range(45):
        reader.add_vote(tmp_path, story(i), "less" if i % 2 else "more", NOW + timedelta(minutes=i))
    p = reader.reader_profile(tmp_path)
    headlines = [x["headline"] for x in p["more_like"] + p["less_like"]]
    assert len(headlines) == 40
    assert all(story(i).headline not in headlines for i in range(5))
    assert p["more_like"][0] == {"headline": story(6).headline, "source": "Outlet"}
    assert p["interests"] == ""


def test_profile_with_only_interests(tmp_path):
    reader.save_me(tmp_path, {"interests": "Bentonville real estate", "sources": {}})
    assert reader.reader_profile(tmp_path) == {"interests": "Bentonville real estate", "more_like": [], "less_like": []}


def test_broken_files_read_as_empty(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "feedback.json").write_text("{not json")
    (tmp_path / "data" / "hidden.json").write_text("{not json")
    (tmp_path / "config" / "me.yaml").write_text(":\n- [")
    assert reader.load_feedback(tmp_path) == []
    assert reader.load_hidden(tmp_path) == {}
    assert reader.load_me(tmp_path) == {"interests": "", "sources": {}}


def test_wrong_shapes_read_as_empty(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "feedback.json").write_text('{"a": 1}')
    (tmp_path / "data" / "hidden.json").write_text("[1, 2]")
    (tmp_path / "config" / "me.yaml").write_text("- just\n- a list\n")
    assert reader.load_feedback(tmp_path) == []
    assert reader.load_hidden(tmp_path) == {}
    assert reader.load_me(tmp_path) == {"interests": "", "sources": {}}


def test_lock_creates_data_dir(tmp_path):
    with reader.locked(tmp_path):
        assert (tmp_path / "data" / ".lock").exists()


def test_incomplete_feedback_records_skipped(tmp_path):
    (tmp_path / "data").mkdir()
    good = {"key": "a" * 12, "id": "0" * 16, "vote": "more", "headline": "H", "source_name": "S", "at": "x"}
    bad = {"key": "b" * 12, "id": "1" * 16, "vote": "less"}  # hand-added, no headline
    (tmp_path / "data" / "feedback.json").write_text(json.dumps([good, bad, good | {"vote": "meh"}]))
    assert reader.load_feedback(tmp_path) == [good]
    assert reader.reader_profile(tmp_path)["more_like"] == [{"headline": "H", "source": "S"}]


def test_broken_file_kept_before_next_write(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "feedback.json").write_text('[{"key": 1},]')
    (tmp_path / "config" / "me.yaml").write_text("interests: Not: school events\n")
    reader.add_vote(tmp_path, story(1), "less", NOW)
    me = reader.load_me(tmp_path)  # the server always loads before it saves
    reader.save_me(tmp_path, me | {"interests": "Bentonville"})
    assert (tmp_path / "data" / "feedback.json.broken").read_text() == '[{"key": 1},]'
    assert (tmp_path / "config" / "me.yaml.broken").read_text() == "interests: Not: school events\n"
