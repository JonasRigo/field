from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, StringConstraints

Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
]
Alias = Annotated[str, Field(pattern=r"^E[1-3]$")]


class Record(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", frozen=True, str_max_length=65536
    )


class Asset(Record):
    id: Short
    language: Short
    release: Short
    publisher: Short
    url: Short = Field(pattern="^https://")
    path: Short = Field(pattern=r"^(knowledge|models)/[a-zA-Z0-9._-]+$")
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    provenance: Short
    verified: bool

    @model_validator(mode="after")
    def location(self):
        if self.path.split("/")[1] in (".", ".."):
            raise ValueError("invalid filename")
        return self


class Evidence(Record):
    id: Short
    asset: Short
    path: Short
    title: Short
    heading: str = Field(max_length=1024)
    start: int = Field(ge=1)
    end: int = Field(ge=1)
    text: str = Field(min_length=1)
    rank: float = 0


class Turn(Record):
    question: Short
    mode: Literal["ask", "search", "emergency"]
    terms: list[Short] = Field(max_length=512)
    attempted: list[Short] = Field(default_factory=list, max_length=2)
    ordered: list[Short] = Field(default_factory=list, max_length=5)
    selected: list[Short] = Field(default_factory=list, max_length=3)
    phase: Short = "input"
    failure: str = ""
    timings: dict[str, float] = Field(default_factory=dict, max_length=10)


class Claim(Record):
    text: Short
    sources: list[Alias] = Field(min_length=1, max_length=3)


class Answer(Record):
    status: Literal["answered", "insufficient"]
    claims: list[Claim] = Field(max_length=5)
    clarification: Short | None = None

    @model_validator(mode="after")
    def coherent(self):
        if bool(self.claims) != (self.status == "answered"):
            raise ValueError("inconsistent claims")
        return self


class Manual(Record):
    organization: Short
    jurisdiction: Short
    revision: Short
    language: Short
    url: Short = Field(pattern="^https://")
    section: Short
    text: str = Field(min_length=1)
    digest: str = Field(pattern="^[a-f0-9]{64}$")
