"""Deterministic restricted-language parser. This is pattern matching, NOT a language model.

Design rule: a sentence is either matched in full or left unresolved. Partial matches are never
used, so qualifiers the grammar does not understand ("in 2020", "about", "the second most")
cause abstention instead of a silently wrong constraint.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from fractions import Fraction as F

from pydantic import ValidationError

from ..schema.models import (
    AllBound, Bound, Compare, CountThreshold, Dataset, Difference, Equal, Exact, ExtremeValue,
    ParseResult, Representation, Rounded, Span, TiedExtreme, Total, Trend, UniqueExtreme,
    Unresolved,
)
from ..schema.numbers import parse_number

WORDS = {
    w: str(i)
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
}
NUM = r"[-\u2212]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
HEDGES = re.compile(
    r"\b(about|approximately|approx|around|roughly|nearly|almost|some|several|circa|"
    r"close to|just (?:over|under)|or so)\b|~", re.I)
SCALE = re.compile(r"<n\d+> ?(thousand|million|billion|k|m|bn|dozen|percent|percentage|<u>\w)", re.I)
FRAMING = re.compile(
    r"(?:(?:a|an|the|this) )?(?:(?:simple|vertical|horizontal) )?(?:bar |line |column )?"
    r"(?:chart|graph|plot|figure)(?: (?:shows|showing|of|titled|depicts|depicting|displays|"
    r"displaying|comparing|compares|illustrating|illustrates)\b.*)?", re.I)
CLAIM = re.compile(
    r"<n\d+>|\b(more|most|less|least|fewer|fewest|highest|lowest|greater|greatest|larger|largest|"
    r"smaller|smallest|higher|lower|equal|equals|same|tie|tied|total|increas\w*|decreas\w*|ris\w+|"
    r"rose|fall\w*|fell|grow\w*|grew|declin\w*|drop\w*|constant|steady|steadily|exceed\w*|above|"
    r"below|over|under|between|half|double|twice|majority|average|mean|median|leads?|leading|top|"
    r"bottom|best|worst|peak\w*|ranges?|than|only|no|not|never|maximum|minimum|trend\w*|first|"
    r"last|second|third|outperform\w*|ahead|behind)\b", re.I)


@dataclass
class Sentence:
    start: int
    end: int
    text: str
    tokens: str = ""
    numbers: list[str] = field(default_factory=list)


def unit_forms(unit: str) -> list[str]:
    u = unit.strip().casefold()
    if not u:
        return []
    if u in {"%", "percent", "per cent"}:
        return ["%", "percent", "per cent"]
    if u in {"$", "usd", "dollar", "dollars"}:
        return ["$", "usd", "dollars", "dollar"]
    forms = {u, u + "s"}
    if u.endswith("s") and len(u) > 2:
        forms.add(u[:-1])
    return sorted(forms, key=len, reverse=True)


class Tokenizer:
    def __init__(self, dataset: Dataset):
        self.names = dataset.names
        order = sorted(range(len(self.names)), key=lambda i: -len(self.names[i]))
        self.index = {self.names[i].casefold(): i for i in order}
        # One- and two-letter names are matched case-sensitively so "A" is not the article "a".
        alts = [
            re.escape(self.names[i])
            if len(self.names[i]) <= 2
            else f"(?i:{re.escape(self.names[i])})"
            for i in order
        ]
        self.entity = re.compile(r"(?<![\w-])(?:" + "|".join(alts) + r")(?!\w|-\w|\.\d)")
        forms = [re.escape(f) for f in unit_forms(dataset.unit)]
        body = "|".join(f if not f[-1].isalnum() else rf"(?<![A-Za-z]){f}(?!\w)" for f in forms)
        self.unit = re.compile(f"(?i:{body})") if body else None
        self.currency = "$" in unit_forms(dataset.unit)
        self.number = re.compile(
            rf"(?P<cur>\$)?(?<![\w.])(?P<num>{NUM})(?![\d]|\.\d)|"
            rf"\b(?P<word>{'|'.join(WORDS)})\b", re.I)

    def sentences(self, text: str) -> list[Sentence]:
        inside = {i for m in self.entity.finditer(text) for i in range(m.start(), m.end())}
        out, start = [], 0
        for m in re.finditer(r"[.!?;]+(?=\s|$)|\n+", text):
            if m.start() in inside and m.end() < len(text) and not text[m.start()] == "\n":
                continue
            tail = re.search(r"(?:^|\s)([A-Z]\.)$", text[: m.end()])
            following = re.match(r"\s+[\w'-]+", text[m.end():])
            if tail and following and any(tail[1] + following.group() in n for n in self.names):
                continue  # an initial inside a category name, as in "Lyndon B. Johnson"
            out.append((start, m.end()))
            start = m.end()
        out.append((start, len(text)))
        result = []
        for a, b in out:
            raw = text[a:b]
            lead = len(raw) - len(raw.lstrip())
            body = raw.strip()
            if re.search(r"\w", body):
                result.append(self._tokenize(Sentence(a + lead, a + lead + len(body), body)))
        return result

    def _tokenize(self, s: Sentence) -> Sentence:
        out, pos = [], 0
        text = s.text
        while pos < len(text):
            if m := self.entity.match(text, pos):
                out.append(f"<e{self.index[m.group().casefold()]}>")
            elif m := self.number.match(text, pos):
                if m["cur"] and not self.currency:
                    out.append("<foreign-unit> ")
                raw = WORDS[m["word"].lower()] if m["word"] else m["num"]
                s.numbers.append(parse_number(raw))
                out.append(f"<n{len(s.numbers) - 1}>")
            elif self.unit and (m := self.unit.match(text, pos)):
                out.append(" <u>")
            else:
                word = re.compile(r"[A-Za-z]+|.", re.S).match(text, pos)
                m = word
                out.append(m.group().lower())
            pos = m.end()
        joined = " ".join("".join(out).replace("\u2019", "'").split())
        s.tokens = re.sub(r"\s*[.!?;]+$", "", joined).strip()
        return s


# ----------------------------------------------------------------------- grammar

V = (r"(?:received|had|has|recorded|reported|reached|got|is|was|measured|scored|sold|served|shows|"
     r"showed|stood at|distributed|collected|is at|was at|registered|achieved|totaled|totalled)")
VP = (r"(?:received|had|have|recorded|reported|reached|got|are|were|measured|scored|sold|served|"
      r"show|showed|distributed|collected|are at|were at|registered|achieved|distribute|receive)")
U = r"(?: (?:of )?<u>)?"
QTY = r"(?: (?:number|amount|value|count|quantity|figure|total))?" + U
NOUNS = r"(?: (?!and\b|or\b|of\b|with\b|than\b|that\b|which\b|except\b|not\b)[a-z]+){1,3}"
MAXW = r"(?:most|highest|largest|greatest|maximum|biggest)"
MINW = r"(?:fewest|least|lowest|smallest|minimum)"
GT = r"(?:more|greater|higher|larger|bigger)"
LT = r"(?:fewer|less|lower|smaller)"
BY = r"(?: across| in| over| for| among| between)"
SCOPE = rf"(?:{BY} (?:all|the)(?: <n(?P<cnt>\d+)>)?{NOUNS})"
UP = r"(?:increase|increased|rise|rose|grow|grew|climb|climbed)"
DOWN = r"(?:decrease|decreased|fall|fell|decline|declined|drop|dropped)"
EVERY = rf"(?:(?: (?:across|over|in|through|at|with))? (?:all|every|each)(?: <n(?P<cnt>\d+)>)?{NOUNS})"
SERIES = r"(?:(?:the )?values|(?:the )?<u>)"
BOUNDS = {
    r"(?:at least|no less than|no fewer than|a minimum of)": ">=",
    r"(?:at most|no more than|a maximum of)": "<=",
    r"(?:more than|over|above|greater than|higher than)": ">",
    r"(?:less than|fewer than|under|below|lower than)": "<",
}


def E(name: str) -> str:
    return rf"(?:the )?<e(?P<{name}>\d+)>"


def N(name: str) -> str:
    return rf"(?:<u> ?)?<n(?P<{name}>\d+)>{U}"


class Clause:
    """Resolves captured token indexes to entity names and numbers."""

    def __init__(self, m: re.Match, names: list[str], numbers: list[str], ordered: bool):
        self.m, self.names, self.numbers, self.ordered = m, names, numbers, ordered

    def e(self, g: str) -> str:
        return self.names[int(self.m[g])]

    def n(self, g: str) -> str:
        return self.numbers[int(self.m[g])]

    def scope_ok(self) -> bool:
        g = self.m.groupdict().get("cnt")
        return g is None or F(self.numbers[int(g)]) == len(self.names)


class Abstain(Exception):
    def __init__(self, reason: str, detail: str):
        self.reason, self.detail = reason, detail


def _neg(v: str) -> str:
    return v[1:] if v.startswith("-") else f"-{v}"


def _rules():
    r: list[tuple[re.Pattern, object]] = []

    def rule(pattern: str, build):
        r.append((re.compile(pattern), build))

    # exact values
    rule(rf"{E('a')} {V}(?: (?:exactly|a total of|a value of))? {N('n')}",
         lambda c: [(Exact, dict(entity=c.e("a"), value=c.n("n")))])
    rule(rf"{E('a')}(?: ?[:=] ?| ?\(){N('n')}\)?",
         lambda c: [(Exact, dict(entity=c.e("a"), value=c.n("n")))])
    rule(rf"the (?:value|figure|total|number|amount|count)(?: of <u>)? (?:for|of|at|in) {E('a')} "
         rf"(?:is|was) (?:exactly )?{N('n')}",
         lambda c: [(Exact, dict(entity=c.e("a"), value=c.n("n")))])

    # explicit rounding
    rounded = lambda c: [  # noqa: E731
        (Rounded, dict(entity=c.e("a"), value=c.n("n"), increment=c.n("i")))]
    rule(rf"{E('a')} {V} {N('n')},? (?:when )?rounded to the nearest {N('i')}", rounded)
    rule(rf"rounded to the nearest {N('i')}, {E('a')} {V} {N('n')}", rounded)

    # per-category and whole-chart bounds
    for phrase, op in BOUNDS.items():
        rule(rf"{E('a')} {V} {phrase} {N('n')}",
             lambda c, op=op: [(Bound, dict(entity=c.e("a"), op=op, value=c.n("n")))])
        rule(rf"(?:all|every|each)(?: <n(?P<cnt>\d+)>)?{NOUNS} (?:{VP}|{V}) {phrase} {N('n')}",
             lambda c, op=op: [(AllBound, dict(op=op, value=c.n("n")))])
        rule(rf"exactly <n(?P<k>\d+)>{NOUNS} (?:{VP}|{V}) {phrase} {N('n')}",
             lambda c, op=op: [(CountThreshold, dict(count=_int(c.n("k")), op=op, value=c.n("n")))])
    rule(rf"{E('a')} (?:exceeds|exceeded) {N('n')}",
         lambda c: [(Bound, dict(entity=c.e("a"), op=">", value=c.n("n")))])
    rule(rf"all(?: <n(?P<cnt>\d+)>)?{NOUNS} (?:exceed|exceeded) {N('n')}",
         lambda c: [(AllBound, dict(op=">", value=c.n("n")))])
    rule(rf"{E('a')} {V} between {N('n')} and {N('o')}",
         lambda c: [(Bound, dict(entity=c.e("a"), op=">=", value=c.n("n"))),
                    (Bound, dict(entity=c.e("a"), op="<=", value=c.n("o")))])
    rule(rf"(?:the )?values range(?:d)? from {N('n')} to {N('o')}",
         lambda c: [(ExtremeValue, dict(kind="min", value=c.n("n"))),
                    (ExtremeValue, dict(kind="max", value=c.n("o")))])

    # totals; a head count must equal the number of categories in the chart
    total = lambda c: [(Total, dict(value=c.n("n")))]  # noqa: E731
    rule(rf"(?:all |the |all the )?<n(?P<cnt>\d+)>{NOUNS} {VP} a (?:combined )?total of {N('n')}", total)
    rule(rf"all{NOUNS} {VP} a (?:combined )?total of {N('n')}", total)
    rule(rf"the (?:overall |combined |grand )?total(?: number of <u>)?{SCOPE}? "
         rf"(?:is|was) {N('n')}", total)
    rule(rf"in total, {N('n')} were (?:received|distributed|recorded|sold|served|collected|reported)"
         rf"{SCOPE}?", total)

    # extremes
    for words, kind in ((MAXW, "max"), (MINW, "min")):
        rule(rf"{E('a')} {V} the {words}{QTY}",
             lambda c, kind=kind: [(UniqueExtreme, dict(kind=kind, entity=c.e("a")))])
        rule(rf"the {words}(?: (?:number|amount|value|count|total|figure))(?: of <u>)? "
             rf"(?:is|was|belongs to|belonged to)(?: (?:at|for|in|from))? {E('a')}",
             lambda c, kind=kind: [(UniqueExtreme, dict(kind=kind, entity=c.e("a")))])
        rule(rf"the {words} (?:value|amount|number|count|figure) (?:is|was) {N('n')}",
             lambda c, kind=kind: [(ExtremeValue, dict(kind=kind, value=c.n("n")))])
        rule(rf"(?P<list>(?:the )?<e\d+>(?:, (?:the )?<e\d+>)*,? and (?:the )?<e\d+>) "
             rf"(?:tied|tie|are tied|were tied) for the {words}{QTY}",
             lambda c, kind=kind: [(TiedExtreme, dict(kind=kind, entities=[
                 c.names[int(i)] for i in re.findall(r"<e(\d+)>", c.m["list"])]))])

    # pairwise order, equality and difference
    for words, op, sign in ((GT, ">", 1), (LT, "<", -1)):
        rule(rf"{E('a')} {V} (?:a )?{words}{QTY} than {E('b')}",
             lambda c, op=op: [(Compare, dict(left=c.e("a"), op=op, right=c.e("b")))])
        rule(rf"{E('a')} {V} {N('n')} {words}{U} than {E('b')}",
             lambda c, sign=sign: [(Difference, dict(left=c.e("a"), right=c.e("b"),
                                   value=c.n("n") if sign > 0 else _neg(c.n("n"))))])
    rule(rf"{E('a')} (?:exceeds|exceeded) {E('b')}",
         lambda c: [(Compare, dict(left=c.e("a"), op=">", right=c.e("b")))])
    rule(rf"{E('a')} (?:exceeds|exceeded) {E('b')} by {N('n')}",
         lambda c: [(Difference, dict(left=c.e("a"), right=c.e("b"), value=c.n("n")))])
    rule(rf"the difference between {E('a')} and {E('b')} (?:is|was) {N('n')}",
         lambda c: [(Difference, dict(left=c.e("a"), right=c.e("b"), value=c.n("n"), absolute=True))])
    rule(rf"{E('a')} and {E('b')} {VP} (?:the same|equal|an equal){QTY}",
         lambda c: [(Equal, dict(left=c.e("a"), right=c.e("b")))])
    rule(rf"{E('a')} (?:equals|equaled|equalled|matches|matched|is equal to|was equal to) {E('b')}",
         lambda c: [(Equal, dict(left=c.e("a"), right=c.e("b")))])

    # monotonic trends: "increase from Jan to Mar" is deliberately absent (net or monotonic?)
    def trend(direction):
        def build(c):
            if not c.ordered:
                raise Abstain("unsupported_semantics",
                              "A trend needs an ordered category axis; this is not a line chart.")
            return [(Trend, dict(direction=direction))]
        return build

    rule(rf"{SERIES} {UP}(?: strictly| steadily| consistently)?{EVERY}", trend("increasing"))
    rule(rf"{SERIES} {DOWN}(?: strictly| steadily| consistently)?{EVERY}", trend("decreasing"))
    rule(rf"{SERIES} never {DOWN}", trend("nondecreasing"))
    rule(rf"{SERIES} never {UP}", trend("nonincreasing"))
    rule(rf"{SERIES} (?:remain|remained|stay|stayed|are|were) (?:constant|unchanged|the same){EVERY}",
         trend("constant"))
    return r


def _int(v: str) -> int:
    f = F(v)
    if f.denominator != 1 or f < 0:
        raise Abstain("unsupported_semantics", "A count must be a whole number.")
    return int(f)


RULES = _rules()
SPLIT = re.compile(r", and |, but |, while |, whereas |, | and | but | while | whereas ")


class OfflineParser:
    method = "offline"

    def __init__(self, dataset: Dataset):
        self.dataset = dataset
        self.tok = Tokenizer(dataset)

    def sentences(self, text: str) -> list[Sentence]:
        return self.tok.sentences(text)

    def _match(self, tokens: str, numbers: list[str]) -> list[tuple] | None:
        found: dict[str, list[tuple]] = {}
        for pattern, build in RULES:
            if m := pattern.fullmatch(tokens):
                clause = Clause(m, self.dataset.names, numbers, self.dataset.ordered)
                if not clause.scope_ok():
                    raise Abstain("unresolved_reference",
                                  "The stated number of categories does not match the chart, so "
                                  "it is unclear which categories are meant.")
                built = build(clause)
                found[repr([(k.__name__, sorted(a.items(), key=str)) for k, a in built])] = built
        if len(found) > 1:
            raise Abstain("conflicting_interpretations", "More than one reading is possible.")
        return next(iter(found.values())) if found else None

    def _clauses(self, tokens: str, numbers: list[str], depth: int = 0) -> list[tuple] | None:
        if (hit := self._match(tokens, numbers)) is not None:
            return hit
        if depth > MAX_CLAUSES:
            return None
        for m in SPLIT.finditer(tokens):
            head = self._match(tokens[: m.start()], numbers)
            if head is not None:
                rest = self._clauses(tokens[m.end():], numbers, depth + 1)
                if rest is not None:
                    return head + rest
        return None

    def parse_sentence(self, s: Sentence, span: Span) -> tuple[list, Unresolved | None, bool]:
        """Returns (constraints, unresolved, is_descriptive)."""
        try:
            if "<foreign-unit>" in s.tokens:
                raise Abstain("ambiguous_unit", "The currency symbol does not match the chart unit.")
            built = self._clauses(s.tokens, s.numbers)
            if built is not None:
                return [k(span=span, origin="offline_parser", **a) for k, a in built], None, False
            if FRAMING.fullmatch(s.tokens) and not CLAIM.search(s.tokens):
                return [], None, True
            raise self._diagnose(s)
        except Abstain as a:
            return [], Unresolved(span=span, reason=a.reason, detail=a.detail), False
        except ValidationError as exc:
            msg = "; ".join(e["msg"] for e in exc.errors())[:400]
            return [], Unresolved(span=span, reason="invalid_output", detail=msg), False

    def _diagnose(self, s: Sentence) -> Abstain:
        if HEDGES.search(s.tokens):
            return Abstain("ambiguous_quantity",
                           "Hedged quantities have no definite bounds. State a range or rounding.")
        if SCALE.search(s.tokens):
            return Abstain("ambiguous_unit",
                           f"The unit or scale does not match the chart unit "
                           f"({self.dataset.unit or 'none'}).")
        if not re.search(r"<e\d+>", s.tokens) and re.search(
            r"\b(it|its|they|their|this|that|these|those|former|latter)\b", s.tokens
        ):
            return Abstain("unresolved_reference", "A pronoun could not be tied to a category.")
        return Abstain("unsupported_semantics",
                       "The offline restricted-language parser does not recognise this sentence.")

    def parse(self, rep: Representation) -> ParseResult:
        out = ParseResult(method="offline")
        for source in ("alt_text", "long_description"):
            for s in self.sentences(rep.get(source)):
                span = Span(source=source, start=s.start, end=s.end, text=s.text)
                constraints, unresolved, descriptive = self.parse_sentence(s, span)
                out.constraints += constraints
                if unresolved:
                    out.unresolved.append(unresolved)
                if descriptive:
                    out.descriptive.append(span)
        parse_table(self.dataset, rep.table, out)
        return finalize(out)


MAX_CLAUSES = 40


def finalize(out: ParseResult) -> ParseResult:
    out.constraints = [
        c.model_copy(update={"id": f"c{i}"}) for i, c in enumerate(out.constraints, 1)
    ]
    return out


def table_rows(text: str) -> list[tuple[int, int, str]]:
    rows, pos = [], 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if body.strip():
            rows.append((pos, pos + len(body), body))
        pos += len(line)
    return rows


def parse_table(dataset: Dataset, text: str, out: ParseResult) -> None:
    """Read a two-column accessible table with a header row. Every data row is one exact value."""
    rows = table_rows(text)
    if not rows:
        return
    lookup = {n.casefold(): n for n in dataset.names}
    forms = unit_forms(dataset.unit)

    def bad(row, reason, detail):
        out.unresolved.append(Unresolved(
            span=Span(source="table", start=row[0], end=row[1], text=row[2]),
            reason=reason, detail=detail))

    def cells(line: str) -> list[str]:
        try:
            return [c.strip() for c in next(csv.reader([line], skipinitialspace=True, strict=True))]
        except (csv.Error, StopIteration):
            return []

    header = cells(rows[0][2])
    if len(header) != 2 or header[0].casefold() in lookup:
        for row in rows:
            bad(row, "unsupported_semantics",
                "The table needs a header row and exactly two columns: category and value.")
        return
    noted = re.search(r"\(([^)]*)\)\s*$", header[1])
    if (noted and noted[1].strip().casefold() not in forms) or SCALE.search(f"<n0> {header[1]}"):
        for row in rows:
            bad(row, "ambiguous_unit",
                f"Header {header[1]!r} does not match the chart unit ({dataset.unit or 'none'}).")
        return
    out.descriptive.append(Span(source="table", start=rows[0][0], end=rows[0][1], text=rows[0][2]))
    for row in rows[1:]:
        c = cells(row[2])
        if len(c) != 2:
            bad(row, "unsupported_semantics", "Expected exactly two cells.")
            continue
        name = lookup.get(" ".join(c[0].split()).casefold())
        if name is None:
            bad(row, "unresolved_reference", f"{c[0][:80]!r} is not a category in the chart.")
            continue
        cell = c[1]
        for f in forms:
            if cell.casefold().endswith(f) and cell.casefold() != f:
                cell = cell[: -len(f)].strip()
                break
            if f == "$" and cell.startswith("$"):
                cell = cell[1:]
                break
        try:
            value = parse_number(cell)
        except ValueError as exc:
            bad(row, "ambiguous_quantity", str(exc))
            continue
        out.constraints.append(Exact(
            span=Span(source="table", start=row[0], end=row[1], text=row[2]),
            origin="table_reader", entity=name, value=value))
