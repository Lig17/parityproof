"""Strict, allowlisted schema shared by every ParityProof component."""
from __future__ import annotations

from fractions import Fraction
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .numbers import Number

MAX_ENTITIES = 30
MAX_TEXT = 10_000
MAX_TASKS = 12


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _clean(text: str) -> str:
    text = " ".join(text.split())
    if any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError("control characters are not allowed")
    return text


# ---------------------------------------------------------------- data and domain


class Point(Strict):
    name: str = Field(min_length=1, max_length=80)
    value: Number

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            raise ValueError("name must not be blank")
        if "<" in v or ">" in v:
            raise ValueError("names must not contain angle brackets")
        return v


class Dataset(Strict):
    title: str = Field(default="Untitled chart", max_length=200)
    chart_type: Literal["bar", "line"] = "bar"
    unit: str = Field(default="", max_length=40)
    category_label: str = Field(default="Category", min_length=1, max_length=60)
    points: list[Point] = Field(min_length=2, max_length=MAX_ENTITIES)
    provenance: Literal["csv", "json", "manual", "image", "example"] = "manual"
    confirmed: bool = True

    @field_validator("title", "unit", "category_label")
    @classmethod
    def clean(cls, v: str) -> str:
        return _clean(v)

    @model_validator(mode="before")
    @classmethod
    def images_need_confirmation(cls, data):
        """Values read from an image count as unconfirmed unless the request says a person checked them."""
        if isinstance(data, dict) and data.get("provenance") == "image" and "confirmed" not in data:
            return {**data, "confirmed": False}
        return data

    @model_validator(mode="after")
    def unique_names(self) -> Dataset:
        seen: set[str] = set()
        for p in self.points:
            key = p.name.casefold()
            if key in seen:
                raise ValueError(f"duplicate category name: {p.name!r}")
            seen.add(key)
        return self

    @property
    def ordered(self) -> bool:
        """A line chart's category axis is treated as ordered (e.g. time)."""
        return self.chart_type == "line"

    @property
    def names(self) -> list[str]:
        return [p.name for p in self.points]

    def values(self) -> dict[str, Fraction]:
        return {p.name: Fraction(p.value) for p in self.points}


class Domain(Strict):
    """V: every value lies in [minimum, maximum] on a grid of the given step."""

    minimum: Number
    maximum: Number
    step: Number = "1"
    unit: str = Field(default="", max_length=40)

    @model_validator(mode="after")
    def coherent(self) -> Domain:
        lo, hi, step = Fraction(self.minimum), Fraction(self.maximum), Fraction(self.step)
        if step <= 0:
            raise ValueError("step must be positive")
        if lo >= hi:
            raise ValueError("minimum must be below maximum")
        if (lo / step).denominator != 1 or (hi / step).denominator != 1:
            raise ValueError("minimum and maximum must be multiples of step")
        return self


def domain_errors(dataset: Dataset, domain: Domain) -> list[str]:
    """Reasons why the source data do not themselves lie in V."""
    lo, hi, step = Fraction(domain.minimum), Fraction(domain.maximum), Fraction(domain.step)
    errors = []
    if domain.unit.casefold() != dataset.unit.casefold():
        errors.append(f"domain unit {domain.unit!r} does not match dataset unit {dataset.unit!r}")
    for p in dataset.points:
        v = Fraction(p.value)
        if not lo <= v <= hi:
            errors.append(f"{p.name} = {p.value} is outside [{domain.minimum}, {domain.maximum}]")
        elif (v / step).denominator != 1:
            errors.append(f"{p.name} = {p.value} is not a multiple of step {domain.step}")
    return errors


# ------------------------------------------------------- accessible representation

SourceName = Literal["alt_text", "long_description", "table"]


class Representation(Strict):
    """All accessible content is considered collectively."""

    alt_text: str = Field(default="", max_length=MAX_TEXT)
    long_description: str = Field(default="", max_length=MAX_TEXT)
    table: str = Field(default="", max_length=MAX_TEXT, description="Accessible table as CSV text")

    def get(self, source: str) -> str:
        return {
            "alt_text": self.alt_text,
            "long_description": self.long_description,
            "table": self.table,
        }.get(source, "")


class Span(Strict):
    source: SourceName | Literal["repair"]
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=MAX_TEXT)


# ------------------------------------------------------------------- constraints

Op = Literal[">", ">=", "<", "<="]
Extreme = Literal["max", "min"]
Direction = Literal["increasing", "decreasing", "constant", "nondecreasing", "nonincreasing"]
Origin = Literal["offline_parser", "llm_parser", "table_reader", "user", "repair"]


class _Constraint(Strict):
    id: str = Field(default="", max_length=20)
    span: Span
    origin: Origin

    def entities_used(self) -> list[str]:
        out: list[str] = []
        for key in ("entity", "left", "right"):
            if (v := getattr(self, key, None)) is not None:
                out.append(v)
        return out + list(getattr(self, "entities", []))

    def key(self) -> str:
        """Semantic identity, ignoring provenance."""
        data = self.model_dump(exclude={"id", "span", "origin"})
        for k in ("value", "increment"):
            if k in data:
                data[k] = str(Fraction(data[k]))
        if "entities" in data and data["type"] != "sequence_trend":
            data["entities"] = sorted(data["entities"])
        symmetric = data["type"] == "equal" or data.get("absolute")
        if symmetric:
            data["left"], data["right"] = sorted([data["left"], data["right"]])
        elif data["type"] == "compare" and data["op"].startswith("<"):
            data.update(left=data["right"], right=data["left"], op=data["op"].replace("<", ">"))
        elif data["type"] == "difference" and Fraction(data["value"]) < 0:
            data.update(
                left=data["right"], right=data["left"], value=str(-Fraction(data["value"]))
            )
        return repr(sorted(data.items()))


class Exact(_Constraint):
    type: Literal["exact"] = "exact"
    entity: str
    value: Number


class Rounded(_Constraint):
    """Value was rounded to a multiple of `increment`; modelled as a closed interval."""

    type: Literal["rounded"] = "rounded"
    entity: str
    value: Number
    increment: Number

    @field_validator("increment")
    @classmethod
    def positive(cls, v: str) -> str:
        if Fraction(v) <= 0:
            raise ValueError("increment must be positive")
        return v


class Bound(_Constraint):
    type: Literal["bound"] = "bound"
    entity: str
    op: Op
    value: Number


class AllBound(_Constraint):
    type: Literal["all_bound"] = "all_bound"
    op: Op
    value: Number


class CountThreshold(_Constraint):
    type: Literal["count_threshold"] = "count_threshold"
    count: int = Field(ge=0, le=MAX_ENTITIES)
    op: Op
    value: Number


class Total(_Constraint):
    type: Literal["total"] = "total"
    value: Number


class _Pair(_Constraint):
    left: str
    right: str

    @model_validator(mode="after")
    def distinct(self):
        if self.left == self.right:
            raise ValueError("left and right must be different entities")
        return self


class Compare(_Pair):
    type: Literal["compare"] = "compare"
    op: Op


class Equal(_Pair):
    type: Literal["equal"] = "equal"


class Difference(_Pair):
    """left - right = value, or |left - right| = value when direction was not stated."""

    type: Literal["difference"] = "difference"
    value: Number
    absolute: bool = False

    @model_validator(mode="after")
    def sign(self):
        if self.absolute and Fraction(self.value) < 0:
            raise ValueError("an absolute difference cannot be negative")
        return self


class UniqueExtreme(_Constraint):
    type: Literal["unique_extreme"] = "unique_extreme"
    kind: Extreme
    entity: str


class TiedExtreme(_Constraint):
    """Exactly these entities share the extreme value."""

    type: Literal["tied_extreme"] = "tied_extreme"
    kind: Extreme
    entities: list[str] = Field(min_length=2, max_length=MAX_ENTITIES)

    @field_validator("entities")
    @classmethod
    def distinct(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("tied entities must be distinct")
        return v


class ExtremeValue(_Constraint):
    type: Literal["extreme_value"] = "extreme_value"
    kind: Extreme
    value: Number


class Trend(_Constraint):
    type: Literal["trend"] = "trend"
    direction: Direction


class Rank(_Constraint):
    """Exactly rank-1 categories lie strictly beyond this one, and none ties with it."""

    type: Literal["rank"] = "rank"
    kind: Extreme
    rank: int = Field(ge=2, le=MAX_ENTITIES)
    entity: str


class LeadingSet(_Constraint):
    """Every named category lies strictly beyond every unnamed one (order inside is open)."""

    type: Literal["leading_set"] = "leading_set"
    kind: Extreme
    entities: list[str] = Field(min_length=2, max_length=MAX_ENTITIES)

    @field_validator("entities")
    @classmethod
    def distinct(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("entities must be distinct")
        return v


class SequenceTrend(_Constraint):
    """Monotonic change along an explicitly ordered run of categories, on any chart type."""

    type: Literal["sequence_trend"] = "sequence_trend"
    direction: Direction
    entities: list[str] = Field(min_length=2, max_length=MAX_ENTITIES)

    @field_validator("entities")
    @classmethod
    def distinct(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("entities must be distinct")
        return v


class MinCount(_Constraint):
    """At least `count` categories satisfy the comparison (for example, a majority)."""

    type: Literal["min_count"] = "min_count"
    count: int = Field(ge=1, le=MAX_ENTITIES)
    op: Op
    value: Number


Constraint = Annotated[
    Union[
        Exact, Rounded, Bound, AllBound, CountThreshold, Total, Compare, Equal,
        Difference, UniqueExtreme, TiedExtreme, ExtremeValue, Trend,
        Rank, LeadingSet, SequenceTrend, MinCount,
    ],
    Field(discriminator="type"),
]

UnresolvedReason = Literal[
    "unsupported_semantics", "unresolved_reference", "ambiguous_unit", "ambiguous_quantity",
    "conflicting_interpretations", "invalid_output", "not_covered",
]


class Unresolved(Strict):
    span: Span
    reason: UnresolvedReason
    detail: str = Field(default="", max_length=500)


class ParseResult(Strict):
    method: Literal["offline", "llm", "gold"] = "offline"
    model: str | None = Field(default=None, max_length=100)
    constraints: list[Constraint] = Field(default_factory=list, max_length=200)
    unresolved: list[Unresolved] = Field(default_factory=list, max_length=200)
    descriptive: list[Span] = Field(
        default_factory=list, max_length=200, description="Framing text with no checkable claim"
    )
    dismissed: list[Span] = Field(
        default_factory=list, max_length=200, description="Segments a person marked as irrelevant"
    )
    warnings: list[str] = Field(default_factory=list, max_length=200)
    confirmed: bool = False


# ------------------------------------------------------------------------- tasks


class _Task(Strict):
    id: str = Field(default="", max_length=20)


class Lookup(_Task):
    type: Literal["lookup"] = "lookup"
    entity: str


class Maximum(_Task):
    type: Literal["maximum"] = "maximum"


class Minimum(_Task):
    type: Literal["minimum"] = "minimum"


class _PairTask(_Task):
    left: str
    right: str

    @model_validator(mode="after")
    def distinct(self):
        if self.left == self.right:
            raise ValueError("choose two different entities")
        return self


class Ordering(_PairTask):
    type: Literal["ordering"] = "ordering"


class DifferenceTask(_PairTask):
    type: Literal["difference"] = "difference"


class Threshold(_Task):
    type: Literal["threshold"] = "threshold"
    entity: str
    op: Op
    value: Number


class TrendTask(_Task):
    type: Literal["trend"] = "trend"


Task = Annotated[
    Union[Lookup, Maximum, Minimum, Ordering, DifferenceTask, Threshold, TrendTask],
    Field(discriminator="type"),
]


class Answer(Strict):
    kind: Literal["entities", "number", "label"]
    entities: list[str] = Field(default_factory=list)
    value: str = ""
    text: str


# ----------------------------------------------------------------------- results

Status = Literal["DETERMINED", "AMBIGUOUS", "CONTRADICTED", "UNVERIFIED"]


class Options(Strict):
    tolerance: Number = "0"
    timeout_ms: int | None = Field(default=None, ge=1)
    prefer_unique_alternative: bool = Field(
        default=False,
        description="For maximum/minimum, prefer a witness whose alternative answer is not a tie",
    )

    @field_validator("tolerance")
    @classmethod
    def nonneg(cls, v: str) -> str:
        if Fraction(v) < 0:
            raise ValueError("tolerance must not be negative")
        return v


class Check(Strict):
    name: str
    passed: bool
    detail: str = ""


class Verification(Strict):
    valid: bool
    checks: list[Check]
    verifier: str = "pure-python exact-rational evaluator (does not import Z3)"


class Witness(Strict):
    values: list[Point]
    changed: list[str]
    l1_distance: str
    minimality: Literal["proven", "not_established"]
    minimality_scope: str
    l1_lower_bound: str
    tie_break: Literal["complete", "incomplete"]
    answer: Answer
    verification: Verification


class TaskResult(Strict):
    task: Task
    question: str
    status: Status
    solver_status: Literal["sat", "unsat", "unknown", "not_run"]
    original_answer: Answer
    explanation: str
    reasons: list[str] = Field(default_factory=list)
    violated: list[Constraint] = Field(default_factory=list)
    witness: Witness | None = None
    solver_checks: int = 0
    elapsed_ms: float = 0


class AuditRequest(Strict):
    dataset: Dataset
    domain: Domain
    representation: Representation
    tasks: list[Task] = Field(min_length=1, max_length=MAX_TASKS)
    options: Options = Field(default_factory=Options)
    parse: ParseResult | None = Field(
        default=None, description="Reviewed constraints. Omit to use the offline parser."
    )


class AuditResponse(Strict):
    audit_version: str
    solver: str
    parse: ParseResult
    dataset: Dataset
    domain: Domain
    representation: Representation
    options: Options
    results: list[TaskResult]
    limitations: list[str]


class Addition(Strict):
    text: str
    constraint: Constraint
    supporting_data: list[Point]
    resolves: list[str] = Field(description="Task ids this statement resolves on its own")
    jointly_resolves: list[str] = Field(
        default_factory=list, description="Task ids resolved only by the additions taken together")
    words: int


class Correction(Strict):
    source: SourceName
    original: str
    action: Literal["remove", "replace_row"]
    replacement: str = ""
    reason: str


class RepairResponse(Strict):
    status: Literal["not_needed", "repaired", "partial", "blocked"]
    message: str
    additions: list[Addition]
    corrections: list[Correction]
    proposed: Representation
    before: list[TaskResult]
    after: list[TaskResult]
    selection_method: str
    added_words: int
    table_recommended: bool
    table_reason: str = ""
    candidates_considered: int
    scope_note: str


# --------------------------------------------------------------- interpretations

MAX_READINGS = 4
MAX_COMBINATIONS = 64


class Reading(Strict):
    """One admissible meaning of a sentence. All of its constraints hold together."""

    label: str = Field(min_length=1, max_length=300)
    constraints: list[Constraint] = Field(min_length=1, max_length=40)
    assumptions: list[str] = Field(default_factory=list, max_length=20)


class SentenceReadings(Strict):
    span: Span
    readings: list[Reading] = Field(default_factory=list, max_length=MAX_READINGS)
    descriptive: bool = False
    dismissed: bool = False
    reason: UnresolvedReason | None = None
    detail: str = Field(default="", max_length=500)


class ReadingSet(Strict):
    method: Literal["offline", "llm"] = "offline"
    model: str | None = Field(default=None, max_length=100)
    sentences: list[SentenceReadings] = Field(default_factory=list, max_length=200)
    warnings: list[str] = Field(default_factory=list, max_length=200)
    confirmed: bool = False


Finding = Literal[
    "ROBUSTLY_DETERMINED", "ROBUSTLY_AMBIGUOUS", "ROBUSTLY_CONTRADICTED",
    "INTERPRETATION_DEPENDENT", "CONDITIONALLY_DETERMINED", "UNVERIFIED",
]


class InterpretationResult(Strict):
    id: str
    choices: list[int] = Field(description="Reading chosen for each multi-reading sentence")
    labels: list[str]
    constraints: list[Constraint]
    result: TaskResult


class RobustTaskResult(Strict):
    task: Task
    question: str
    finding: Finding
    explanation: str
    original_answer: Answer
    reasons: list[str] = Field(default_factory=list)
    interpretations: list[InterpretationResult] = Field(default_factory=list)
    agreement: dict[str, int] = Field(default_factory=dict)


class RobustRequest(Strict):
    dataset: Dataset
    domain: Domain
    representation: Representation
    tasks: list[Task] = Field(min_length=1, max_length=MAX_TASKS)
    options: Options = Field(default_factory=Options)
    readings: ReadingSet | None = None


class RobustResponse(Strict):
    audit_version: str
    solver: str
    readings: ReadingSet
    results: list[RobustTaskResult]
    combinations: int
    limitations: list[str]
