"""Pydantic contracts and the headline gate (spec.md sections 4 and 5)."""

import re
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
)

ColumnId = Literal["board", "rules", "on_tap"]
LinkStatus = Literal["reported", "proposed", "analysis", "filing"]  # filing: ABC records only (spec 2.3)

BANNED_WORDS = frozenset(
    {"horrified", "plunging", "shocking", "slams", "blasts", "chaos", "skyrockets"}
)
# All-caps words of 5+ letters that are real names, not shouting.
ALLOWED_CAPS = frozenset({"NASDAQ", "NEIPA", "SQZBX"})
_WORD = re.compile(r"[A-Za-z]+")

Headline = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
SubLine = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=20, max_length=140)
]


def froth_problems(text: str) -> list[str]:
    """Reasons a headline or sub-line fails the gate. Empty means clean."""
    problems = []
    if text.endswith(("...", "…", "?", "!")):
        problems.append("ends with an ellipsis, ? or !")
    words = _WORD.findall(text)
    if any(w.lower() in BANNED_WORDS for w in words):
        problems.append("contains a banned word")
    if any(len(w) >= 5 and w.isupper() and w not in ALLOWED_CAPS for w in words):
        problems.append("contains an all-caps word")
    return problems


class RelatedLink(BaseModel):
    label: str = Field(min_length=1, max_length=60)  # a publisher can be "AP"
    url: HttpUrl
    is_primary_source: bool = False
    source_name: str | None = None


class StoryItem(BaseModel):
    id: str = Field(pattern=r"^[0-9a-f]{16}$")
    headline: Headline
    url: HttpUrl
    source_name: str = Field(min_length=2, max_length=40)
    published_at: AwareDatetime
    column: ColumnId
    status: LinkStatus = "reported"
    impact: int = Field(ge=1, le=5)
    outlet: str | None = Field(default=None, max_length=60)  # publisher, for aggregator feeds
    original_title: str | None = None
    excerpt: str = Field(default="", max_length=600)
    personal: bool = False
    related_links: list[RelatedLink] = Field(default_factory=list, max_length=3)
    why_it_matters: SubLine | None = None  # kept with the story, so it survives a change of lead

    @field_validator("headline")
    @classmethod
    def headline_is_clean(cls, v: str) -> str:
        if problems := froth_problems(v):
            raise ValueError("; ".join(problems))
        return v

    @field_validator("why_it_matters")
    @classmethod
    def sub_line_is_clean(cls, v: str | None) -> str | None:
        if v and (problems := froth_problems(v)):
            raise ValueError("; ".join(problems))
        return v


class TopLead(StoryItem):
    """The lead story. Same fields as any story; the name marks its place in the payload."""


class Columns(BaseModel):
    board: list[StoryItem] = Field(default_factory=list, max_length=10)
    rules: list[StoryItem] = Field(default_factory=list, max_length=10)
    on_tap: list[StoryItem] = Field(default_factory=list, max_length=10)


class FrontpagePayload(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    generated_at: AwareDatetime
    top_lead: TopLead
    columns: Columns


class Classification(BaseModel):
    """What the model returns for one new item. Never published directly."""

    id: str
    relevant: bool  # False = outside the Arkansas beer market
    column: ColumnId
    status: LinkStatus
    impact: int = Field(ge=1, le=5)
    personal: bool = False
    cluster_with: str | None = None  # id of the story this item duplicates
    headline: str | None = None  # only when a rewrite was requested
    why_it_matters: str | None = None  # only when impact >= 4
