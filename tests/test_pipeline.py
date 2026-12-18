"""Fixture-based ingest, clustering, lead, carry-over and render (spec.md section 9)."""

import json
import re
import threading
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from xml.sax.saxutils import escape

import httpx
import pytest
import yaml

import health
import ingest
import reader
from models import Columns, FrontpagePayload, RelatedLink, StoryItem, TopLead

NOW = datetime(2026, 12, 12, 18, tzinfo=UTC)
OUTLET, CITY = "https://outlet.test/feed", "https://city.test/feed"


def rss(*entries) -> bytes:
    """entries: (title, link, hours_ago[, summary])"""
    items = "".join(
        f"<item><title>{escape(e[0])}</title><link>{e[1]}</link>"
        f"<pubDate>{format_datetime(NOW - timedelta(hours=e[2]))}</pubDate>"
        f"<description>{escape(e[3] if len(e) > 3 else '')}</description></item>"
        for e in entries
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>{items}</channel></rss>'.encode()


class FakeModel:
    """Classifies everything as relevant, reported, impact 3, unless a rule says otherwise."""

    def __init__(self):
        self.rules, self.calls, self.readers = {}, [], []

    def __call__(self, items, existing, reader=None):
        self.calls.append((items, existing))
        self.readers.append(reader)
        out = []
        for it in items:
            c = dict(id=it["id"], relevant=True, column="board", status="reported",
                     impact=3, cluster_with=None, headline=None, why_it_matters=None)
            rule = self.rules.get(it["title"], {})
            c.update(rule(it) if callable(rule) else rule)
            out.append(c)
        return out

    def sent_titles(self):
        return [it["title"] for items, _ in self.calls for it in items]


@pytest.fixture
def site(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "sources.yaml").write_text(yaml.safe_dump([
        {"name": "Outlet", "url": OUTLET, "tier": 1, "enabled": True},
        {"name": "City Hall", "url": CITY, "tier": 2, "enabled": True},
    ]))
    feeds, model = {}, FakeModel()

    def fetch(url):
        if url not in feeds:
            raise OSError("feed down")
        return feeds[url]

    monkeypatch.setattr(ingest, "fetch_feed", fetch)
    monkeypatch.setattr(ingest, "ask_model", model)
    site = type("Site", (type(tmp_path),), {})(tmp_path)  # a path that can carry attributes
    site.feeds, site.model = feeds, model
    return site


def overrides(site, **kw):
    (site / "config" / "overrides.yaml").write_text(yaml.safe_dump(kw))


def all_stories(p: FrontpagePayload):
    return [p.top_lead] + [s for _, col in p.columns for s in col]


# --- No new facts and canonical ids ---------------------------------------


def test_new_facts_flags_added_name_and_number():
    src = "Rogers planning commission considers rezoning on Pleasant Grove Rd"
    assert ingest.new_facts("Rogers commission considers 80-acre rezoning", src) == ["80"]
    assert ingest.new_facts("Rogers commission considers Walmart rezoning", src) == ["Walmart"]
    assert ingest.new_facts("Rogers commission considers rezoning on Pleasant Grove Rd", src) == []


def test_canonical_id_ignores_tracking_case_and_slash():
    a = ingest.url_id("HTTPS://Example.com/story/?utm_source=x&fbclid=1&id=4#top")
    assert a == ingest.url_id("https://example.com/story?id=4")


def test_shouting_title_rewritten_within_the_facts(site):
    site.feeds[OUTLET] = rss(("CITY OF ROGERS ANNOUNCES NEW TRAIL GRANT", "https://o.test/1", 1))
    site.model.rules["CITY OF ROGERS ANNOUNCES NEW TRAIL GRANT"] = {"headline": "City of Rogers announces new trail grant"}
    assert ingest.build(site, NOW).top_lead.headline == "City of Rogers announces new trail grant"


def test_rewrite_with_new_fact_is_retried_then_dropped(site):
    bad = "WALMART ANNOUNCES EXPANSION"
    site.feeds[OUTLET] = rss((bad, "https://o.test/1", 1), ("Tyson opens new office in Springdale", "https://o.test/2", 1))
    site.model.rules[bad] = {"headline": "Walmart announces $500 million expansion in Bentonville"}
    p = ingest.build(site, NOW)
    assert [s.headline for s in all_stories(p)] == ["Tyson opens new office in Springdale"]
    assert site.model.sent_titles().count(bad) == 2  # one retry
    assert "previous_problem" in site.model.calls[1][0][0]


def test_region_words_are_not_new_facts():
    src = "Kingswood Capital acquires Twin Rivers Foods in Fayetteville"
    assert ingest.new_facts("Kingswood keeps a food maker in Arkansas hands", src) == []
    assert ingest.new_facts("Kingswood moves jobs to Rogers", src) == ["Rogers"]  # city names stay facts


def test_emoji_stripped_from_titles():
    assert ingest.clean_text("Guide to New Year's Eve events 🎉") == "Guide to New Year's Eve events"
    assert ingest.clean_text("I Would Walk 16 Miles 🍕 ☕️ today") == "I Would Walk 16 Miles today"
    assert ingest.clean_text("Walmart® posts 72° day") == "Walmart® posts 72° day"


def test_retry_pass_sees_first_pass_stories(site):
    bad = "WALMART ANNOUNCES EXPANSION"
    site.feeds[OUTLET] = rss((bad, "https://o.test/1", 1), ("Tyson opens new office in Springdale", "https://o.test/2", 1))
    site.model.rules[bad] = {"headline": "Walmart announces $500 million expansion in Bentonville"}
    ingest.build(site, NOW)
    assert {"id": ingest.url_id("https://o.test/2"), "headline": "Tyson opens new office in Springdale"} in site.model.calls[1][1]


def test_model_comes_from_env_with_default(monkeypatch):
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    assert ingest.model() == ingest.DEFAULT_MODEL
    monkeypatch.setenv("OPENROUTER_MODEL", " openai/gpt-x ")
    assert ingest.model() == "openai/gpt-x"
    monkeypatch.setenv("OPENROUTER_MODEL", "")
    assert ingest.model() == ingest.DEFAULT_MODEL


# --- Reader training ------------------------------------------------------

LEAD = ("Tyson closes Springdale plant expansion deal", "https://o.test/lead", 1)


def test_reader_profile_sent_to_model(site):
    reader.save_me(site, {"interests": "Commercial real estate", "sources": {}})
    liked = TopLead(id="0" * 16, headline="Kingswood Capital acquires Twin Rivers Foods", url="https://x.test/k",
                    source_name="Outlet", published_at=NOW, column="board", impact=4)
    reader.add_vote(site, liked, "more", NOW)
    site.feeds[OUTLET] = rss(LEAD)
    ingest.build(site, NOW)
    [profile] = site.model.readers
    assert profile["interests"] == "Commercial real estate"
    assert profile["more_like"] == [{"headline": "Kingswood Capital acquires Twin Rivers Foods", "source": "Outlet"}]


def test_no_profile_sends_no_reader(site):
    site.feeds[OUTLET] = rss(LEAD)
    ingest.build(site, NOW)
    assert site.model.readers == [None]


def test_me_yaml_turns_source_off_and_on(site):
    site.feeds[OUTLET] = rss(LEAD)
    site.feeds[CITY] = rss(("Rogers names new parks director for city", "https://c.test/1", 1))
    reader.save_me(site, {"interests": "", "sources": {"City Hall": False}})
    ingest.build(site, NOW)
    assert "Rogers names new parks director for city" not in site.model.sent_titles()

    sources = yaml.safe_load((site / "config" / "sources.yaml").read_text())
    sources[1]["enabled"] = False  # shipped off in sources.yaml...
    (site / "config" / "sources.yaml").write_text(yaml.safe_dump(sources))
    reader.save_me(site, {"interests": "", "sources": {"City Hall": True}})  # ...but switched on by the reader
    ingest.build(site, NOW + timedelta(hours=1))
    assert "Rogers names new parks director for city" in site.model.sent_titles()


def test_less_hides_the_whole_event(site):
    hidden = TopLead(id=ingest.url_id("https://o.test/old"), headline="Walmart opens new Bentonville campus",
                     url="https://o.test/old", source_name="Outlet", published_at=NOW - timedelta(hours=5),
                     column="board", impact=4)
    reader.stash(site, [hidden], "less", key="aaaaaaaaaaaa")
    other = ("City welcomes Walmart Bentonville campus", "https://c.test/1", 1)
    site.feeds[OUTLET] = rss(LEAD)
    site.feeds[CITY] = rss(other)
    site.model.rules[other[0]] = {"cluster_with": hidden.id}
    p = ingest.build(site, NOW)
    assert other[0] not in [s.headline for s in all_stories(p)]
    assert ingest.url_id(other[1]) in json.loads((site / "data" / "seen.json").read_text())
    assert {"id": hidden.id, "headline": hidden.headline} in site.model.calls[0][1]


# --- Reassemble and re-rate ------------------------------------------------

A = ("Walmart moves headquarters staff to Bentonville campus", "https://o.test/a", 1)
B = ("Tyson buys Springdale poultry plant", "https://o.test/b", 1)
C = ("Rogers council approves Pinnacle Hills rezoning", "https://o.test/c", 1)


def three(site):
    site.feeds[OUTLET] = rss(A, B, C)
    site.model.rules.update({A[0]: {"impact": 5}, B[0]: {"impact": 4, "column": "rules"}})
    return ingest.build(site, NOW)


def headlines(p):
    return [s.headline for s in all_stories(p)]


def outputs_bytes(site):
    return [(site / f).read_bytes() for f in ("data/frontpage.json", "public/index.html", "public/feed.xml")]


def test_reassemble_removes_and_restores(site):
    p = three(site)
    b = next(s for s in all_stories(p) if s.headline == B[0])
    with reader.locked(site):
        assert B[0] not in headlines(ingest.reassemble(site, NOW, remove={b.id}))
        back = ingest.reassemble(site, NOW, restore=[b])
    assert dict(back.columns)["rules"][0].headline == B[0]
    assert headlines(FrontpagePayload.model_validate_json((site / "data/frontpage.json").read_text())) == headlines(back)


def test_reassemble_repicks_lead(site):
    p = three(site)
    assert p.top_lead.headline == A[0]
    with reader.locked(site):
        assert ingest.reassemble(site, NOW, remove={p.top_lead.id}).top_lead.headline == B[0]


def test_reassemble_refuses_last_reported(site):
    site.feeds[OUTLET] = rss(A, B)
    site.model.rules.update({A[0]: {"impact": 5}, B[0]: {"status": "proposed"}})
    p = ingest.build(site, NOW)
    before = outputs_bytes(site)
    with reader.locked(site), pytest.raises(ingest.BuildError):
        ingest.reassemble(site, NOW, remove={p.top_lead.id})
    assert outputs_bytes(site) == before


def test_build_respects_hide_made_during_build(site):
    p = three(site)
    s = next(x for x in all_stories(p) if x.headline == C[0])
    late = ("Bentonville startup raises seed round", "https://o.test/d", 0)
    site.feeds[OUTLET] = rss(A, B, C, late)

    def tap_during_build(item):
        reader.stash(site, [s], "less")  # Ryan taps Less while the model is thinking
        return {}

    site.model.rules[late[0]] = tap_during_build
    p2 = ingest.build(site, NOW + timedelta(hours=1))
    assert C[0] not in headlines(p2)
    assert late[0] in headlines(p2)


def test_rerate_reclassifies_everything(site):
    p = three(site)
    hidden = next(x for x in all_stories(p) if x.headline == C[0])
    reader.stash(site, [hidden], "less")
    site.model.calls.clear()
    p2 = ingest.build(site, NOW + timedelta(hours=1), rerate=True)
    assert sorted(site.model.sent_titles()) == sorted([A[0], B[0]])  # carried stories re-sent; hidden one not
    assert C[0] not in headlines(p2)


def test_rerate_flag_on_the_command_line(monkeypatch):
    called = {}
    monkeypatch.setattr(ingest, "build", lambda **kw: called.update(kw))
    assert ingest.main(["--rerate"]) == 0
    assert called == {"rerate": True}


def test_undo_during_build_is_kept(site):
    p = three(site)
    s = next(x for x in all_stories(p) if x.headline == C[0])
    reader.stash(site, [s], "less")
    late = ("Bentonville startup raises seed round", "https://o.test/d", 0)
    site.feeds[OUTLET] = rss(A, B, C, late)

    def undo_during_build(item):
        reader.unstash(site, {s.id})  # Ryan taps Undo while the model is thinking
        return {}

    site.model.rules[late[0]] = undo_during_build
    assert C[0] in headlines(ingest.build(site, NOW + timedelta(hours=1)))


def test_source_off_during_build_is_honored(site):
    p = three(site)
    late = ("Bentonville startup raises seed round", "https://o.test/d", 0)
    site.feeds[OUTLET] = rss(A, B, C, late)
    other = ("Rogers names new parks director for city", "https://c.test/1", 0)
    site.feeds[CITY] = rss(other)
    site.model.rules[late[0]] = lambda item: reader.save_me(site, {"interests": "", "sources": {"City Hall": False}}) or {}
    p2 = ingest.build(site, NOW + timedelta(hours=1))
    assert other[0] not in headlines(p2)


def test_rerate_keeps_hidden_event_hidden(site):
    lead = ("Tyson buys Springdale poultry plant", "https://o.test/b", 1)
    echo = ("City confirms Tyson plant purchase", "https://c.test/e", 1)
    site.feeds[OUTLET] = rss(lead, A)
    site.feeds[CITY] = rss(echo)
    site.model.rules.update({A[0]: {"impact": 5}, echo[0]: {"cluster_with": ingest.url_id(lead[1])}})
    p = ingest.build(site, NOW)
    parent = next(x for x in all_stories(p) if x.headline == lead[0])
    assert parent.related_links  # the echo joined it
    reader.stash(site, [parent], "less")
    site.model.rules[echo[0]] = {}  # on re-rate the model does not re-cluster it
    assert echo[0] not in headlines(ingest.build(site, NOW + timedelta(hours=1), rerate=True))


# --- Seen cache -----------------------------------------------------------


def test_rejected_item_not_resent_next_run(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Little Rock hosts state fair parade", "https://o.test/2", 1))
    site.model.rules["Little Rock hosts state fair parade"] = {"relevant": False}
    ingest.build(site, NOW)
    ingest.build(site, NOW + timedelta(hours=6))
    assert site.model.sent_titles().count("Little Rock hosts state fair parade") == 1


def test_model_outage_item_is_retried_next_run(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1))
    ingest.build(site, NOW)
    title = "Walmart opens new Bentonville campus"
    site.feeds[CITY] = rss((title, "https://c.test/1", 1))
    site.model.rules[title] = lambda it: (_ for _ in ()).throw(RuntimeError("api down"))
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW + timedelta(hours=1))
    del site.model.rules[title]
    p = ingest.build(site, NOW + timedelta(hours=2))
    assert title in [s.headline for s in all_stories(p)]


def test_capped_story_stays_out(site):
    entries = [(f"Springdale shop number {i} opens downtown", f"https://o.test/{i}", 1 + i) for i in range(11)]
    entries.append(("Tyson closes Springdale plant expansion deal", "https://o.test/lead", 1))
    site.feeds[OUTLET] = rss(*entries)
    site.model.rules = {e[0]: {"column": "on_tap", "impact": 2} for e in entries[:11]}
    site.model.rules["Tyson closes Springdale plant expansion deal"] = {"impact": 5}
    ingest.build(site, NOW)
    p = ingest.build(site, NOW + timedelta(hours=6))
    assert len(site.model.calls) == 1 and len(p.columns.on_tap) == 10


# --- Clustering -----------------------------------------------------------


def test_same_event_becomes_one_story_with_related_link(site):
    site.feeds[OUTLET] = rss(("Walmart opens new Bentonville campus", "https://o.test/1", 2))
    site.feeds[CITY] = rss(("City welcomes Walmart Bentonville campus", "https://c.test/1", 1))
    site.model.rules["City welcomes Walmart Bentonville campus"] = {"cluster_with": ingest.url_id("https://o.test/1")}
    p = ingest.build(site, NOW)
    assert len(all_stories(p)) == 1
    lead = p.top_lead
    assert lead.source_name == "Outlet"  # ranked higher in sources.yaml
    assert lead.related_links == [RelatedLink(label="City Hall", url="https://c.test/1", is_primary_source=True)]


def test_reported_item_replaces_proposed_parent(site):
    site.feeds[OUTLET] = rss(
        ("Rogers weighs rezoning on Pleasant Grove Rd", "https://o.test/1", 10),
        ("Tyson names new chief financial officer", "https://o.test/2", 10),
    )
    site.model.rules["Rogers weighs rezoning on Pleasant Grove Rd"] = {"status": "proposed", "column": "rules"}
    ingest.build(site, NOW)
    site.feeds[CITY] = rss(("Rogers approves rezoning on Pleasant Grove Rd", "https://c.test/1", 1))
    site.model.rules["Rogers approves rezoning on Pleasant Grove Rd"] = {
        "cluster_with": ingest.url_id("https://o.test/1"), "column": "rules"}
    p = ingest.build(site, NOW)
    [story] = [s for s in all_stories(p) if s.column == "rules"]
    assert story.headline == "Rogers approves rezoning on Pleasant Grove Rd"
    assert [l.label for l in story.related_links] == ["Outlet"]


# --- Top Lead -------------------------------------------------------------


def test_pin_beats_automatic_selection(site):
    site.feeds[OUTLET] = rss(("Walmart moves headquarters staff to Bentonville", "https://o.test/1", 1),
                             ("Springdale bakery opens second location", "https://o.test/2", 30))
    site.model.rules["Walmart moves headquarters staff to Bentonville"] = {"impact": 5}
    overrides(site, pin_top_lead="https://o.test/2")
    assert ingest.build(site, NOW).top_lead.headline == "Springdale bakery opens second location"


def test_lead_falls_back_to_the_full_window(site):
    site.feeds[OUTLET] = rss(("Rogers drafts plan for new downtown garage", "https://o.test/1", 1),
                             ("Tyson closes Springdale plant expansion deal", "https://o.test/2", 100))
    site.model.rules["Rogers drafts plan for new downtown garage"] = {"status": "proposed", "impact": 5}
    assert ingest.build(site, NOW).top_lead.headline == "Tyson closes Springdale plant expansion deal"


def test_72_hour_window_beats_higher_impact_older_story(site):
    site.feeds[OUTLET] = rss(("Walmart names new chief executive officer", "https://o.test/1", 96),
                             ("Springdale bakery opens second location", "https://o.test/2", 2))
    site.model.rules["Walmart names new chief executive officer"] = {"impact": 5}
    assert ingest.build(site, NOW).top_lead.headline == "Springdale bakery opens second location"


def test_no_reported_story_fails_build(site):
    site.feeds[OUTLET] = rss(("Rogers drafts plan for new downtown garage", "https://o.test/1", 1))
    site.model.rules["Rogers drafts plan for new downtown garage"] = {"status": "proposed"}
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW)


# --- Carry-over -----------------------------------------------------------


def test_carried_story_is_not_resent_and_keeps_headline(site):
    title = "BENTONVILLE OPENS NEW SQUARE PARKING DECK"
    site.feeds[OUTLET] = rss((title, "https://o.test/1", 2))
    site.model.rules[title] = {"headline": "Bentonville opens new square parking deck"}
    ingest.build(site, NOW)
    site.model.rules[title] = {"headline": "Bentonville opens a different parking deck"}
    site.feeds[CITY] = rss(("Rogers names new parks director for city", "https://c.test/1", 1))
    p = ingest.build(site, NOW + timedelta(hours=3))
    assert site.model.sent_titles().count(title) == 1
    assert "Bentonville opens new square parking deck" in [s.headline for s in all_stories(p)]
    assert {"id": ingest.url_id("https://o.test/1"), "headline": "Bentonville opens new square parking deck"} in site.model.calls[-1][1]


def test_sub_line_stays_with_a_column_story(site):
    big = "Tyson closes Springdale plant expansion deal"
    site.feeds[OUTLET] = rss(("Walmart opens new Bentonville campus", "https://o.test/1", 1), (big, "https://o.test/2", 90, "Tyson is a large Springdale employer"))
    site.model.rules[big] = {"impact": 4, "why_it_matters": "Tyson is a large Springdale employer"}
    ingest.build(site, NOW)  # the 90-hour-old story is outside the lead window, so it sits in a column
    p = ingest.build(site, NOW + timedelta(hours=1))  # and is carried over
    [s] = p.columns.board
    assert s.why_it_matters == "Tyson is a large Springdale employer"
    assert '<p class="why">Tyson is a large Springdale employer</p>' in (site / "public" / "index.html").read_text()


def test_story_ages_out_after_45_days(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Walmart opens new Bentonville campus", "https://o.test/2", 45 * 24 - 2))
    ingest.build(site, NOW)
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1))
    p = ingest.build(site, NOW + timedelta(hours=5))
    assert [s.headline for s in all_stories(p)] == ["Tyson closes Springdale plant expansion deal"]


# --- Failure isolation ----------------------------------------------------


def test_irrelevant_item_not_published(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Little Rock hosts state fair parade", "https://o.test/2", 1))
    site.model.rules["Little Rock hosts state fair parade"] = {"relevant": False}
    assert len(all_stories(ingest.build(site, NOW))) == 1


def test_one_invalid_item_dropped_page_still_builds(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Walmart opens new Bentonville campus", "https://o.test/2", 1))
    site.model.rules["Walmart opens new Bentonville campus"] = {"impact": 9}
    assert len(all_stories(ingest.build(site, NOW))) == 1


def test_suppressed_url_dropped(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Walmart opens new Bentonville campus", "https://o.test/2", 1))
    overrides(site, suppress=["https://o.test/2/?utm_source=rss"])
    assert len(all_stories(ingest.build(site, NOW))) == 1


def test_failed_build_leaves_outputs_untouched(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1))
    ingest.build(site, NOW)
    files = [site / "data/frontpage.json", site / "public/index.html", site / "public/feed.xml"]
    before = [f.read_bytes() for f in files]
    site.feeds.clear()  # every source fails
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW + timedelta(hours=1))
    assert [f.read_bytes() for f in files] == before
    site.feeds[OUTLET] = rss(("Walmart opens new Bentonville campus", "https://o.test/2", 1))
    site.model.rules["Walmart opens new Bentonville campus"] = lambda it: (_ for _ in ()).throw(RuntimeError("api down"))
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW + timedelta(hours=1))
    assert [f.read_bytes() for f in files] == before


def test_column_cap_drops_lowest_impact(site):
    entries = [(f"Springdale shop number {i} opens downtown", f"https://o.test/{i}", 1 + i) for i in range(12)]
    entries.append(("Tyson closes Springdale plant expansion deal", "https://o.test/lead", 1))
    site.feeds[OUTLET] = rss(*entries)
    site.model.rules = {e[0]: {"column": "on_tap", "impact": 2} for e in entries[:12]}
    site.model.rules["Springdale shop number 11 opens downtown"] = {"column": "on_tap", "impact": 4}
    site.model.rules["Tyson closes Springdale plant expansion deal"] = {"impact": 5}
    col = ingest.build(site, NOW).columns.on_tap
    assert len(col) == 10
    assert "Springdale shop number 11 opens downtown" in [s.headline for s in col]
    assert col == sorted(col, key=lambda s: s.published_at, reverse=True)


def test_impact_one_only_fills_short_columns(site):
    lead = ("Tyson closes Springdale plant expansion deal", "https://o.test/lead", 1)
    shops = [(f"Springdale shop number {i} opens downtown", f"https://o.test/{i}", 2 + i) for i in range(5)]
    meeting = ("Rogers parks board meets on trail signage", "https://o.test/m", 3)
    site.feeds[OUTLET] = rss(lead, *shops, meeting)
    site.model.rules = {lead[0]: {"impact": 5}, meeting[0]: {"column": "rules", "impact": 1}}
    site.model.rules |= {s[0]: {"column": "on_tap", "impact": 2 if i < 2 else 1} for i, s in enumerate(shops)}
    p = ingest.build(site, NOW)
    assert sorted(s.impact for s in p.columns.on_tap) == [1, 2, 2]  # two real stories, one filler
    assert [s.headline for s in p.columns.rules] == [meeting[0]]  # a quiet column keeps its one item


def test_skip_titles_never_published(site):
    sources = yaml.safe_load((site / "config" / "sources.yaml").read_text())
    sources[0]["skip_titles"] = ["^Business People\\b"]
    (site / "config" / "sources.yaml").write_text(yaml.safe_dump(sources))
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1),
                             ("Business People Northwest Arkansas", "https://o.test/2", 1))
    p = ingest.build(site, NOW)
    assert "Business People Northwest Arkansas" not in site.model.sent_titles()
    assert len(all_stories(p)) == 1


def test_disabling_a_source_removes_its_stories(site):
    site.feeds[OUTLET] = rss(("Tyson closes Springdale plant expansion deal", "https://o.test/1", 1))
    site.feeds[CITY] = rss(("Rogers names new parks director for city", "https://c.test/1", 1))
    assert len(all_stories(ingest.build(site, NOW))) == 2
    sources = yaml.safe_load((site / "config" / "sources.yaml").read_text())
    sources[1]["enabled"] = False
    (site / "config" / "sources.yaml").write_text(yaml.safe_dump(sources))
    p = ingest.build(site, NOW + timedelta(hours=1))
    assert [s.source_name for s in all_stories(p)] == ["Outlet"]


# --- Render ---------------------------------------------------------------


def max_payload() -> FrontpagePayload:
    def item(i, status, col):
        return dict(
            id=f"{i:016x}",
            headline=("Bentonville Planning Commission approves mixed-use project with <ground floor> retail" + "x" * 95)[:95],
            url=f"https://www.example-regional-news-outlet.com/news/2026/12/12/a-very-long-story-slug-number-{i}-for-testing",
            source_name="Arkansas Democrat-Gazette Business Desk",
            published_at=NOW,
            column=col,
            status=status,
            impact=3,
            related_links=[RelatedLink(label="City of Bentonville News Flash Feed", is_primary_source=True,
                                       url=f"https://www.bentonvillear.example.gov/CivicAlerts.aspx?AID={i}{j}&ARC=12345")
                           for j in range(3)],
        )
    statuses = ["reported", "proposed", "analysis"]
    cols = {c: [StoryItem(**item(n * 10 + i, statuses[i % 3], c)) for i in range(10)]
            for n, c in enumerate(ingest.COLUMN_TITLES)}
    lead = TopLead(**item(999, "reported", "board"), why_it_matters="w" * 140)
    return FrontpagePayload(generated_at=NOW, top_lead=lead, columns=Columns(**cols))


def test_max_size_page_fits_and_is_safe():
    page = ingest.render_page(max_payload(), ["Talk Business & Politics", "City of Rogers"])
    assert len(page.encode()) <= ingest.MAX_PAGE_BYTES, len(page.encode())
    assert "<script" not in page.lower()
    assert "&lt;ground floor&gt;" in page and "<ground floor>" not in page
    for link in re.findall(r'<a class="feed-link"[^>]*>.*?</a>', page):
        status = re.search(r'data-status="(\w+)"', link)
        suffix = re.search(r'<span class="sr-only"> \((\w+)\)</span>', link)
        if status or suffix:
            assert status and suffix and status[1] == suffix[1] in ("proposed", "analysis")
    assert page.count('data-status="proposed"') == 10 and page.count('data-status="analysis"') == 10
    # Less / More on every story, each tied to its headline for screen readers
    assert page.count('name="v" value="less"') == page.count('name="v" value="more"') == 31
    described = re.findall(r'aria-describedby="(s[0-9a-f]+)"', page)
    assert len(described) == 62 and all(f'id="{d}"' in page for d in described)
    assert 'href="/settings"' in page


def test_feed_is_valid_rss():
    from xml.etree import ElementTree as ET

    root = ET.fromstring(ingest.render_feed(max_payload()))
    assert len(root.findall("channel/item")) == 31


def _luminance(hex_):
    rgb = [int(hex_[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_contrast_meets_wcag_aa():
    css = (ingest.TEMPLATES / "index.html.j2").read_text()
    var = dict(re.findall(r"--([\w-]+):\s*(#[0-9A-Fa-f]{6})", css))
    bg = _luminance(var["bg-page"])
    for name in ("link-reported", "link-proposed", "link-analysis", "text-muted"):
        ratio = (bg + 0.05) / (_luminance(var[name]) + 0.05)
        assert ratio >= 4.5, (name, ratio)




def test_google_news_item_shows_its_publisher(site):
    feed = rss(("Point Remove expands to Pinnacle Mountain - Arkansas Times", "https://o.test/g", 1))
    feed = feed.replace(b"</item>", b'<source url="https://arktimes.com">Arkansas Times</source></item>')
    site.feeds[OUTLET] = feed
    lead = ingest.build(site, NOW).top_lead
    assert lead.headline == "Point Remove expands to Pinnacle Mountain"
    assert lead.outlet == "Arkansas Times"
    assert '<span class="source">Arkansas Times</span>' in (site / "public" / "index.html").read_text()


# --- Regressions ----------------------------------------------------------


def test_rerate_keeps_stories_that_left_their_feed(site):
    three(site)
    site.feeds[OUTLET] = rss(A)  # B and C have scrolled out of the feed
    site.model.rules[B[0]] = {"impact": 2, "column": "on_tap"}
    p = ingest.build(site, NOW + timedelta(hours=1), rerate=True)
    assert sorted(headlines(p)) == sorted([A[0], B[0], C[0]])
    b = next(s for s in all_stories(p) if s.headline == B[0])
    assert (b.impact, b.column) == (2, "on_tap")  # re-rated, not merely kept


def test_rerate_drops_a_saved_story_now_rated_irrelevant(site):
    three(site)
    site.feeds[OUTLET] = rss(A)
    site.model.rules[C[0]] = {"relevant": False}
    assert C[0] not in headlines(ingest.build(site, NOW + timedelta(hours=1), rerate=True))


def test_rerate_keeps_a_saved_story_the_model_did_not_answer_for(site):
    three(site)
    site.feeds[OUTLET] = rss(A)
    site.model.rules[C[0]] = {"impact": 9}  # invalid answer, both attempts
    assert C[0] in headlines(ingest.build(site, NOW + timedelta(hours=1), rerate=True))


def test_rerate_keeps_headline_and_related_links_of_a_saved_story(site):
    raw = "BENTONVILLE OPENS NEW SQUARE PARKING DECK"
    echo = ("City confirms new Bentonville parking deck", "https://c.test/1", 1)
    site.feeds[OUTLET] = rss((raw, "https://o.test/1", 2))
    site.feeds[CITY] = rss(echo)
    site.model.rules[raw] = {"headline": "Bentonville opens new square parking deck"}
    site.model.rules[echo[0]] = {"cluster_with": ingest.url_id("https://o.test/1")}
    ingest.build(site, NOW)
    site.feeds[CITY] = rss()  # the echo has scrolled out
    lead = ingest.build(site, NOW + timedelta(hours=1), rerate=True).top_lead
    assert lead.headline == "Bentonville opens new square parking deck"
    assert [str(l.url) for l in lead.related_links] == [echo[1]]


def test_two_letter_publisher_can_be_a_related_link(site):
    first = ("Walmart opens new Bentonville campus", "https://o.test/1", 2)
    feed = rss(("City welcomes Walmart Bentonville campus", "https://c.test/1", 1))
    site.feeds[OUTLET] = rss(first)
    site.feeds[CITY] = feed.replace(b"</item>", b'<source url="https://apnews.com">AP</source></item>')
    site.model.rules["City welcomes Walmart Bentonville campus"] = {"cluster_with": ingest.url_id(first[1])}
    assert [l.label for l in ingest.build(site, NOW).top_lead.related_links] == ["AP"]


def spoil(site, headline):
    path = site / "data" / "frontpage.json"
    path.write_text(path.read_text().replace(headline, "Tyson slams shut its Springdale poultry plant"))


def test_one_invalid_saved_headline_does_not_drop_the_others(site):
    three(site)
    spoil(site, B[0])
    p = ingest.build(site, NOW + timedelta(hours=1))
    assert sorted(headlines(p)) == sorted([A[0], C[0]])


def test_invalid_saved_lead_does_not_break_a_tap(site):
    p = three(site)
    c = next(s for s in all_stories(p) if s.headline == C[0])
    spoil(site, A[0])  # A is the lead
    with reader.locked(site):
        assert headlines(ingest.reassemble(site, NOW, remove={c.id})) == [B[0]]


def test_overlapping_builds_run_one_after_the_other(site, monkeypatch):
    site.feeds[OUTLET] = rss(A)
    ingest.build(site, NOW)
    entered, release = threading.Event(), threading.Event()

    def slow(items, existing, reader=None):
        if not entered.is_set():
            entered.set()
            assert release.wait(5)
        return site.model(items, existing, reader)

    monkeypatch.setattr(ingest, "ask_model", slow)
    site.feeds[OUTLET] = rss(A, B)
    first = threading.Thread(target=ingest.build, args=(site, NOW))
    first.start()
    assert entered.wait(5)
    site.feeds[OUTLET] = rss(A, B, C)
    second = threading.Thread(target=ingest.build, args=(site, NOW))
    second.start()
    second.join(0.5)
    waited = second.is_alive()
    release.set()
    first.join(5)
    second.join(5)
    assert waited
    saved = [s.headline for s in ingest.load_state(site / "data" / "frontpage.json")]
    assert sorted(saved) == sorted([A[0], B[0], C[0]])


# --- Source headline length (spec.md section 4.2) --------------------------


@pytest.mark.parametrize("title", [
    "Lost Forty Brewing will close its Little Rock production facility and taproom after twelve years in business",
    "Flyway closes",
])
def test_headline_length_never_drops_a_story(site, title):
    site.feeds[OUTLET] = rss((title, "https://o.test/1", 1))
    assert ingest.build(site, NOW).top_lead.headline == title
    assert len(site.model.calls) == 1


def test_very_long_headline_is_cut_at_a_word_boundary(site):
    site.feeds[OUTLET] = rss((" ".join(["brewery"] * 60), "https://o.test/1", 1))
    assert ingest.build(site, NOW).top_lead.headline == " ".join(["brewery"] * 37)


# --- No reported lead (spec.md section 2.1) --------------------------------


GARAGE = "Rogers drafts plan for new downtown garage"


def test_no_lead_does_not_resend_classified_or_rejected_items(site):
    off = "Weather turns colder across the state"
    site.feeds[OUTLET] = rss((GARAGE, "https://o.test/1", 1), (off, "https://o.test/2", 1))
    site.model.rules.update({GARAGE: {"status": "proposed"}, off: {"relevant": False}})
    for hour in range(3):
        with pytest.raises(ingest.BuildError, match="no reported story"):
            ingest.build(site, NOW + timedelta(hours=hour))
    assert len(site.model.calls) == 1
    assert not (site / "data/frontpage.json").exists()


def test_held_story_is_published_once_a_reported_story_arrives(site):
    site.feeds[OUTLET] = rss((GARAGE, "https://o.test/1", 1))
    site.model.rules[GARAGE] = {"status": "proposed"}
    with pytest.raises(ingest.BuildError):
        ingest.build(site, NOW)
    site.feeds[OUTLET] = rss(LEAD)  # the held item has left its feed by now
    p = ingest.build(site, NOW + timedelta(hours=1))
    assert {s.headline for s in all_stories(p)} == {GARAGE, LEAD[0]}
    assert site.model.sent_titles() == [GARAGE, LEAD[0]]
    assert not (site / "data/held.json").exists()


# --- Rate limits and failing sources (spec.md section 7.2) -----------------


def too_many(url):
    request = httpx.Request("GET", url)
    return httpx.HTTPStatusError("429", request=request, response=httpx.Response(429, request=request))


@pytest.mark.parametrize("failures,recovers", [(1, True), (2, False)])
def test_rate_limited_feed_is_retried_once(site, monkeypatch, failures, recovers):
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) <= failures:
            raise too_many(url)
        return rss(LEAD)

    monkeypatch.setattr(ingest, "fetch_feed", fetch)
    monkeypatch.setattr(ingest.time, "sleep", lambda s: None)
    sources = [{"name": "Outlet", "url": OUTLET}]
    if recovers:
        assert len(ingest.fetch_all(sources, NOW)) == 1
    else:
        with pytest.raises(ingest.BuildError):
            ingest.fetch_all(sources, NOW)
    assert len(calls) == 2


def test_only_same_host_feeds_are_spaced(monkeypatch):
    events = []
    monkeypatch.setattr(ingest, "fetch_feed", lambda url: events.append(url) or rss(LEAD))
    monkeypatch.setattr(ingest.time, "sleep", lambda s: events.append("pause"))
    urls = ["https://news.test/a", "https://news.test/b", "https://other.test/c"]
    ingest.fetch_all([{"name": f"Feed {i}", "url": u} for i, u in enumerate(urls)], NOW)
    assert events == [urls[0], "pause", urls[1], urls[2]]


def test_source_failing_three_runs_is_named_until_it_recovers(site):
    site.feeds[OUTLET] = rss(LEAD)  # City Hall is down
    def summary(hour):
        ingest.build(site, NOW + timedelta(hours=hour))
        return health.summary(health.read(site), NOW, NOW)
    assert "Failing" not in summary(0)
    assert "Failing" not in summary(1)
    assert "Failing 3+ runs: City Hall" in summary(2)
    site.feeds[CITY] = rss(LEAD)
    assert "Failing" not in summary(3)


def test_quiet_news_day_is_partial_and_exits_3(site, monkeypatch):
    site.feeds[OUTLET] = rss((GARAGE, "https://o.test/1", 1))
    site.model.rules[GARAGE] = {"status": "proposed"}
    with pytest.raises(ingest.NoLead):
        ingest.build(site, NOW)
    report = json.loads((site / "data/health.json").read_text())
    assert report["state"] == "partial" and "no reported lead" in report["error"]
    monkeypatch.setattr(ingest, "build", lambda **kw: (_ for _ in ()).throw(ingest.NoLead("no reported story")))
    assert ingest.main([]) == 3
