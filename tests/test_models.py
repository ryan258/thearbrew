"""Schema and headline gate (spec.md section 9, items 1 and 2)."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from models import Columns, RelatedLink, StoryItem, TopLead, froth_problems

NOW = datetime(2026, 12, 12, 18, tzinfo=UTC)


def story(**kw):
    base = dict(
        id="0123456789abcdef",
        headline="Rogers council approves budget for trail work",
        url="https://example.com/a",
        source_name="Talk Business",
        published_at=NOW,
        column="rules",
        impact=3,
    )
    return StoryItem(**base | kw)


@pytest.mark.parametrize(
    "text",
    [
        "Walmart expands drone delivery to Rogers...",
        "Walmart expands drone delivery to Rogers…",
        "Will Walmart expand drone delivery to Rogers?",
        "Walmart expands drone delivery to Rogers!",
        "Walmart SLAMS supplier over late deliveries",
        "Walmart slams supplier over late deliveries",
        "Tyson stock Plunging after earnings report",
        "BREAKING Walmart expands drone delivery",
    ],
)
def test_gate_rejects(text):
    assert froth_problems(text)


@pytest.mark.parametrize(
    "text",
    [
        "NWA hiring climbs as XNA adds routes",
        "SEC filing shows Walmart CEO pay rose",
        "Tyson moves listing to NASDAQ from NYSE",  # NYSE is 4 letters
        "SQZBX opens a second taproom in Hot Springs",
        "Ozark Beer releases a winter NEIPA",
    ],
)
def test_gate_accepts(text):
    assert froth_problems(text) == []


def test_status_defaults_to_reported():
    assert story().status == "reported"


@pytest.mark.parametrize(
    "kw",
    [
        {"status": "rumor"},
        {"column": "sports"},
        {"published_at": datetime(2026, 12, 12, 18)},  # naive
        {"headline": "   "},
        {"headline": "x" * 301},
        {"headline": "Walmart expands drone delivery to Rogers!"},
        {"url": "javascript:alert(1)"},
        {"impact": 6},
    ],
)
def test_story_rejects(kw):
    with pytest.raises(ValidationError):
        story(**kw)


def test_fourth_related_link_rejected():
    link = RelatedLink(label="City of Rogers", url="https://example.com/b")
    story(related_links=[link] * 3)
    with pytest.raises(ValidationError):
        story(related_links=[link] * 4)


def test_eleventh_story_in_column_rejected():
    Columns(rules=[story()] * 10)
    with pytest.raises(ValidationError):
        Columns(rules=[story()] * 11)


def test_why_it_matters_gate():
    base = story().model_dump(exclude={"why_it_matters"})  # every story has the field now
    assert TopLead(**base, why_it_matters="Sets the pace for regional trail funding").why_it_matters
    with pytest.raises(ValidationError):
        TopLead(**base, why_it_matters="This changes EVERYTHING for the region")
