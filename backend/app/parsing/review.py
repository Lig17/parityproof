"""Server-side checks on a parse that has been through the client for human review."""
from __future__ import annotations

from ..schema.models import Dataset, ParseResult, Representation, Span, Unresolved
from .llm import uncovered
from .offline import OfflineParser, finalize, table_rows


class ReviewError(ValueError):
    pass


def review(dataset: Dataset, rep: Representation, parsed: ParseResult) -> ParseResult:
    """Re-validate spans, references, provenance labels and coverage."""
    parsed = parsed.model_copy(deep=True)
    names = set(dataset.names)
    spans = (
        [c.span for c in parsed.constraints] + [u.span for u in parsed.unresolved]
        + parsed.descriptive + parsed.dismissed)
    for s in spans:
        if s.source == "repair" or rep.get(s.source)[s.start:s.end] != s.text:
            raise ReviewError(f"source span {s.text[:60]!r} does not match the accessible text")
    for c in parsed.constraints:
        if unknown := [e for e in c.entities_used() if e not in names]:
            raise ReviewError(f"constraint refers to unknown categories: {unknown}")
        if c.type == "trend" and not dataset.ordered:
            raise ReviewError("a trend constraint needs a line chart with an ordered axis")

    # A label of machine origin is kept only if the machine really produced that constraint.
    machine = OfflineParser(dataset).parse(rep)
    genuine = {(c.origin, c.span.source, c.span.start, c.key()) for c in machine.constraints}
    for c in parsed.constraints:
        claimed = (c.origin, c.span.source, c.span.start, c.key())
        if c.origin in ("offline_parser", "table_reader") and claimed not in genuine:
            c.origin = "user"
    # Everything in the representation must still be accounted for.
    parsed.unresolved += uncovered(dataset, rep, parsed)
    seen = {(s.start, s.end) for s in spans if s.source == "table"}
    parsed.unresolved += [
        Unresolved(span=Span(source="table", start=a, end=b, text=t), reason="not_covered",
                   detail="This table row was not interpreted.")
        for a, b, t in table_rows(rep.table)
        if (a, b) not in seen
    ]
    return finalize(parsed)
