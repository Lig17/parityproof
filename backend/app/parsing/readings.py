"""Multi-interpretation offline reader for looser prose. Pattern matching, NOT a language model.

It first tries the strict grammar. Failing that, it uses broader sentence shapes in which every
content word must be accounted for: a category, a number, a listed function word, or a word from
the chart's own title and unit ("grounding"). A leftover word such as "growth" or "population"
that the chart does not mention means the sentence may be about another measure, so it abstains.
"""
from __future__ import annotations

import re
from fractions import Fraction as F

from pydantic import TypeAdapter, ValidationError

from ..schema.models import (
    MAX_READINGS, Constraint, Dataset, Reading, ReadingSet, Representation, SentenceReadings, Span,
)
from ..schema.numbers import fmt
from .offline import WORDS, OfflineParser, parse_table
from .quantities import ABOVE, APPROX, BELOW, QUANTITY, convert, number_readings, stated_step, unit_scale

ADAPTER = TypeAdapter(Constraint)
MAX_LIST = 8
FUNCTION = set("""a an the of in on at for by to from with and or per as is are was were be been being has have
had it its their this that these those there which who whose out all total overall each other any
number numbers amount amounts value values figure figures level levels quantity count rate rates
percentage percentages percent proportion share shares score scores result results year years month
months period quarter category categories country countries city cities region regions state states
company companies group groups time place shown listed chart graph data bar bars recorded reported
seen according during over between across among respondents people users overall
reaching reported about respectively approximately time period one ones""".split())
# Words that change the measure being ranked. They ground only if the title itself uses them.
DERIVED = re.compile(r"\b(increas\w*|decreas\w*|growth|grow\w*|chang\w*|declin\w*|drop\w*|rise|rises|fall|"
                     r"falls|difference|gap|average|mean|median|jump\w*|improv\w*|variation)\b")
MAXW = r"(?:most|highest|largest|greatest|biggest|maximum|top|longest|peak|leading)"
MINW = r"(?:least|lowest|smallest|fewest|minimum|shortest)"
VERB = (r"(?:is|was|are|were|has|have|had|shows?|showed|recorded|received|reached|holds?|held|got|achieved|"
        r"saw|sees|ranks?|ranked|scored|produced|comes?|came|made|spent|sold|seems to have|appears to have|"
        r"appears to be|seems to be|having|being|with|had by far|account(?:s|ed) for|stands at|stood at|at)")
SOFT = r"(?: (?:by far|clearly|easily|considered|overall|also|then|still|significantly|definitely))?"
G = r"(?P<g{0}>[a-z' ./()-]*?)"
E = r"(?:the )?(?:year |country |city |region )?<e(?P<{0}>\d+)>"
LIST = r"(?P<{0}>(?:the )?<e\d+>(?:,? (?:and |& )?(?:the )?<e\d+>)*)"
ORD = {"second": 2, "third": 3, "fourth": 4, "fifth": 5, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5}
ORDW = "(?P<ord>" + "|".join(ORD) + ")"
UP = r"(?:increas(?:ed|es|ing)|ris(?:en|es|ing)|rose|gr(?:ew|own|ows|owing)|climbed|gone up|went up)"
DOWN = r"(?:decreas(?:ed|es|ing)|fall(?:en|s|ing)|fell|declin(?:ed|es|ing)|dropped|reduced|gone down|went down)"
AUX = r"(?:has |have |had |is |was |were |are )?(?:been )?"
STEADY = r"(?: (?:steadily|consistently|gradually|continuously|every year|each year|year on year|year over year))"
LEAD = re.compile(
    r"^(?:overall|however|and|also|in addition|finally|additionally|furthermore|clearly|"
    r"(?:the|this) (?:bar )?(?:chart|graph) shows(?: that)?|it is clear(?: to see)? that|"
    r"it can be seen that|we can see(?: that)?|according to (?:the|this) (?:bar )?(?:chart|graph)|"
    r"(?:based on|looking at|from) (?:the|this) (?:bar )?(?:chart|graph)(?:,? (?:we|you|it) can (?:see|be seen)(?: that)?)?|"
    r"(?:we|you|one) can (?:clearly |also )?see(?: from (?:the|this) (?:bar )?(?:chart|graph))?(?: that)?|"
    r"(?:the|this) (?:bar )?(?:chart|graph) (?:also )?(?:indicates|reveals|tells us|suggests|says)(?: that)?|"
    r"it (?:appears|seems|shows|is (?:apparent|evident|obvious)) that|"
    r"in (?:the|this) (?:bar )?(?:chart|graph)|as (?:of|at) (?:[a-z]+ )?<q\d+>|in <q\d+>|in <e\d+>(?=,)),? ")
QTAIL = (r"(?:,? (?:with|at|of|having|being|reaching|scoring|recording|totall?ing|with a (?:value|total|share|score)"
         r"(?: value)? of|at a (?:value|total) of|with a total value of)(?: (?:a|an|the) (?:value|total) of)?"
         r"(?: (?P<h>H|over|more than|above|under|less than|below))? <q(?P<q>\d+)>(?P<g9>[a-z' .-]*))?").replace("(?P<h>H|", r"(?P<h><h\d>|")
BOUND = {r"(?:more than|over|above|greater than|higher than|exceeding|at over|well above|well over)": ">",
         r"(?:less than|under|below|fewer than|lower than|at under|well under|well below)": "<",
         r"(?:at least|no less than|a minimum of)": ">=", r"(?:at most|no more than|up to)": "<="}


COUNTRIES = [{"united states", "usa", "us", "u.s.", "united states of america"},
             {"united kingdom", "uk", "u.k.", "great britain"}, {"south korea", "republic of korea"},
             {"russia", "russian federation"}, {"czechia", "czech republic"}]


def stem(w: str) -> str:
    return re.sub(r"(?:ies|es|s|ing|ed)$", "", w) if len(w) > 4 else w


def aliases(ds: Dataset) -> dict[str, tuple[int, str]]:
    """Alternative surface forms, kept only when they identify exactly one category."""
    found: dict[str, set[int]] = {}
    taken = {n.casefold() for n in ds.names}
    for i, n in enumerate(ds.names):
        forms = {n.rstrip("*").strip(), n.replace(" ,", ","), re.sub(r"\s*[(\[].*?[)\]]", "", n).rstrip("* ").strip(),
                 n.split(",")[0].rstrip("*").strip()}
        if m := re.fullmatch(r"((?:19|20)?)(\d\d)/(?:(?:19|20)?)(\d\d)(\*?)", n):  # 05/06, 2005/06, 2005/2006
            for a in ([m[1]] if m[1] else ["19", "20"] if int(m[2]) > 40 else ["20"]):
                b = a if m[2] != "99" else str(int(a) + 1)
                forms |= {f"{a}{m[2]}/{b}{m[3]}", f"{a}{m[2]}/{m[3]}"}
        for group in COUNTRIES:
            if n.rstrip("*").strip().casefold() in group:
                forms |= group
        if m := re.fullmatch(r"(?:FY |'|\D{3} \d\d?, )?((?:19|20)\d\d)\*?", n):
            forms.add(m[1])
        if m := re.fullmatch(r"([A-Za-z'.-]+) ?, ([A-Za-z'. -]+)", n):
            forms.add(f"{m[2]} {m[1]}")
        for f in forms:
            if (len(f) > 2 or f in ("us", "uk")) and f.casefold() not in taken:
                found.setdefault(f.casefold(), set()).add(i)
    return {f: (next(iter(ix)), f) for f, ix in found.items() if len(ix) == 1}


def year_of(name: str) -> int | None:
    years = re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", name)
    return int(years[0]) if years else None


class Abstain(Exception):
    def __init__(self, reason: str, detail: str):
        self.reason, self.detail = reason, detail


class Reader:
    def __init__(self, ds: Dataset):
        self.ds, self.strict = ds, OfflineParser(ds)
        self.alias = aliases(ds)
        surface = {n.casefold(): i for i, n in enumerate(ds.names)} | {
            f: i for f, (i, _) in self.alias.items()}
        self.surface = surface
        alts = sorted(surface, key=len, reverse=True)
        self.entity = re.compile(
            r"(?<![\w-])(?:" + "|".join(re.escape(a) for a in alts) + r")(?!\w|-\w|\.\d)", re.I)
        words = re.findall(r"[a-z]+", f"{ds.title} {ds.unit} {ds.category_label}".casefold())
        self.title_words = {stem(w) for w in words}
        self.title_numbers = {F(x) for x in re.findall(r"\d+", ds.title)}
        years = [(year_of(n), i) for i, n in enumerate(ds.names)]
        self.timeline: list[str] | None = None
        if all(y is not None for y, _ in years) and len({y for y, _ in years}) == len(years):
            self.timeline = [ds.names[i] for _, i in sorted(years)]
        elif ds.ordered:
            self.timeline = list(ds.names)

    # -------------------------------------------------------------- tokens
    def tokens(self, text: str) -> str:
        self.q: list[re.Match] = []
        self.used_alias: list[str] = []
        out, pos = [], 0
        hedge = re.compile(rf"\b(?:(?P<a>{APPROX})|(?P<b>{BELOW})|(?P<c>{ABOVE}))(?= ?[$£€]?\d| (?:a |an )?(?:{'|'.join(WORDS)})\b)", re.I)
        while pos < len(text):
            boundary = pos == 0 or not text[pos - 1].isalnum()
            if boundary and (m := self.entity.match(text, pos)):
                key = m.group().casefold()
                i = self.surface[key]
                if key in self.alias:
                    self.used_alias.append(f"\u201c{m.group()}\u201d means {self.ds.names[i]}")
                out.append(f"<e{i}>")
            elif boundary and (m := hedge.match(text, pos)):
                out.append("<h1>" if m["a"] else "<h2>" if m["b"] else "<h3>")
            elif boundary and (m := QUANTITY.match(text, pos)):
                self.q.append(m)
                out.append(f"<q{len(self.q) - 1}>")
                if m.group().endswith(" "):
                    out.append(" ")
            else:
                m = re.compile(r"[A-Za-z]+|.", re.S).match(text, pos)
                out.append(m.group().lower())
            pos = m.end()
        t = " ".join("".join(out).replace("\u2019", "'").split())
        return re.sub(r"\s*[.!?;,]+$", "", t).strip()

    def _is_title_number(self, m: re.Match) -> bool:
        return (not (m["scale"] or m["pct"] or m["cur"]) and m["num"].isdigit()
                and F(m["num"]) in self.title_numbers and 1900 <= int(m["num"]) <= 2100)

    def drop_title_dates(self, t: str) -> str:
        """Remove a date that only repeats the chart title, such as "in 2016"."""
        def cut(m: re.Match) -> str:
            month = (m["mon"] or "").strip()
            ok = self._is_title_number(self.q[int(m["q"])]) and (not month or stem(month) in self.title_words)
            return "" if ok else m.group()
        return " ".join(re.sub(
            r",? ?\b(?:as of|as at|in|of|for|during|by|on)(?: the year)?(?P<mon> [a-z]+)? <q(?P<q>\d+)>(?! [a-z]+ (?:million|people))",
            cut, t).split())

    def _titled(self, w: str) -> bool:
        """In the title or unit, allowing for endings: "registrations" matches "registered"."""
        return stem(w) in self.title_words or (len(w) > 6 and any(
            len(t) > 5 and t[:6] == w[:6] for t in self.title_words))

    def grounded(self, phrase: str | None) -> bool:
        """Every content word belongs to the chart's own vocabulary."""
        phrase = phrase or ""
        if "<" in phrase:
            return False
        words = re.findall(r"[a-z]+", phrase)
        return all(w in FUNCTION or self._titled(w) for w in words) and not any(
            not self._titled(w) for w in DERIVED.findall(phrase))

    def _popular(self, m: re.Match) -> str:
        self.used_alias.append(f"\u201c{m.group()}\u201d means the {'highest' if m[1] == 'most' else 'lowest'} value")
        return "highest" if m[1] == "most" else "lowest"

    def _check(self, m: re.Match) -> None:
        for k, v in m.groupdict().items():
            if re.fullmatch(r"g\d", k) and not self.grounded(v):
                raise Abstain("unsupported_semantics",
                              f"\u201c{(v or '').strip()}\u201d may refer to something the chart does not show.")

    def value(self, i: str) -> tuple[F, F]:
        m = self.q[int(i)]
        try:
            v, step = convert(m, self.ds.unit), stated_step(m, self.ds.unit)
            if self._is_title_number(m):
                raise Abstain("ambiguous_quantity", "This number also appears in the title, so it may be a date.")
            if self.ds.unit == "%" and not m["pct"] and "." in m["num"] and abs(v) <= 1:
                self.used_alias.append(f"\u201c{m['num']}\u201d is a fraction, meaning {fmt(v * 100)}%")
                return v * 100, step * 100
            if unit_scale(self.ds.unit) > 1 and not m["scale"]:
                if abs(v) >= unit_scale(self.ds.unit):
                    raise Abstain("ambiguous_unit", f"\u201c{m['num']}\u201d could be written in full or in chart "
                                                    f"units ({self.ds.unit}).")
                self.used_alias.append(f"\u201c{m['num']}\u201d is in chart units ({self.ds.unit})")
            return v, step
        except ValueError as exc:
            raise Abstain("ambiguous_unit", str(exc)) from exc

    def count(self, i: str) -> int:
        m = self.q[int(i)]
        if m["scale"] or m["pct"] or m["cur"]:
            raise Abstain("unsupported_semantics", "A count was expected.")
        v = convert(m, self.ds.unit)
        if v.denominator != 1 or not 0 < v <= len(self.ds.names):
            raise Abstain("unsupported_semantics", "The count does not fit this chart.")
        return int(v)

    def amount(self, entity: str, m: re.Match) -> list[tuple[str, list[dict]]]:
        v, step = self.value(m["q"])
        if m["h"] and not m["h"].startswith("<"):
            op = ">" if m["h"] in ("over", "more than", "above") else "<"
            return [(f"{op} {fmt(v)}", [{"type": "bound", "entity": entity, "op": op, "value": fmt(v)}])]
        hedge = {"<h1>": "approx", "<h2>": "below", "<h3>": "above"}.get(m["h"] or "", "")
        return number_readings(entity, v, step, hedge)

    def names(self, s: str) -> list[str]:
        out = [self.ds.names[int(i)] for i in re.findall(r"<e(\d+)>", s)]
        if len(set(out)) != len(out) or len(out) > MAX_LIST:
            raise Abstain("unsupported_semantics", "The list of categories could not be used.")
        return out

    # ------------------------------------------------------------- sentence shapes
    def shapes(self, t: str) -> list[tuple[str, list[dict]]] | None:
        names = self.ds.names
        for words, kind in ((MAXW, "max"), (MINW, "min")):
            forms = [
                rf"{LIST.format('l')}(?: {VERB})?{SOFT} (?:the )?{words}{G.format(1)}{QTAIL}",
                rf"{G.format(0)} {VERB}{SOFT} (?:the )?{words}{G.format(1)} (?:in|at|by|for|from) {LIST.format('l')}{QTAIL}",
                rf"(?:the )?{words}{G.format(1)} (?:is|was|are|were|occurr?e?d?s?|happened|came from|belongs? to|came|comes|goes|went to|being)"
                rf"(?: (?:in|at|for|from|by|to|seen in|recorded in))? {LIST.format('l')}{QTAIL}",
                rf"(?:the )?{G.format(0)} with the {words}{G.format(1)} (?:is|was|are|were) {LIST.format('l')}{QTAIL}",
            ]
            for f in forms:
                if m := re.fullmatch(f, t):
                    self._check(m)
                    who = self.names(m["l"])
                    if t.startswith("most "):
                        raise Abstain("conflicting_interpretations",
                                      "\u201cMost\u201d could mean the largest category or more than half of the total.")
                    if len(who) == 1:
                        base = {"type": "unique_extreme", "kind": kind, "entity": who[0]}
                        if m["q"]:
                            return [(f"{a}, and the {'highest' if kind == 'max' else 'lowest'}", [base, *c])
                                    for a, c in self.amount(who[0], m)]
                        return [(f"{who[0]} alone is {'highest' if kind == 'max' else 'lowest'}", [base])]
                    if m["q"]:
                        raise Abstain("conflicting_interpretations", "One number is given for several categories.")
                    end = "top" if kind == "max" else "bottom"
                    return [
                        (f"these are the {end} {len(who)}, in any order",
                         [{"type": "leading_set", "kind": kind, "entities": who}]),
                        ("these tie exactly", [{"type": "tied_extreme", "kind": kind, "entities": who}])]
            end = "(?:top|leading|highest|largest|biggest)" if kind == "max" else "(?:bottom|lowest|smallest)"
            for f in (rf"(?:the )?{end} <q(?P<n>\d+)>{G.format(1)} (?:is|are|were|being) {LIST.format('l')}",
                      rf"{LIST.format('l')} (?:is|are|were|make up) (?:the |in the )?{end} <q(?P<n>\d+)>{G.format(1)}"):
                if m := re.fullmatch(f, t):
                    self._check(m)
                    who = self.names(m["l"])
                    if len(who) != self.count(m["n"]):
                        raise Abstain("conflicting_interpretations", "The number of categories listed differs from the count.")
                    group = {"type": "leading_set", "kind": kind, "entities": who}
                    order = [{"type": "rank", "kind": kind, "rank": i, "entity": e} for i, e in enumerate(who[1:], 2)]
                    return [("these categories, in any order", [group]),
                            ("these categories, in the order given",
                             [{"type": "unique_extreme", "kind": kind, "entity": who[0]}, *order])]
            follow = (rf"{E.format('a')} {VERB}{SOFT} (?:the )?{words}{G.format(1)},? (?:closely )?followed (?:closely )?by "
                      rf"{E.format('b')}(?:(?:,| and)? then {E.format('c')})?")
            if m := re.fullmatch(follow, t):
                self._check(m)
                out = [{"type": "unique_extreme", "kind": kind, "entity": names[int(m["a"])]},
                       {"type": "rank", "kind": kind, "rank": 2, "entity": names[int(m["b"])]}]
                if m["c"]:
                    out.append({"type": "rank", "kind": kind, "rank": 3, "entity": names[int(m["c"])]})
                return [("ranked in the order given", out)]
            for f in (rf"{E.format('a')} {VERB}{SOFT} (?:the )?{ORDW} {words}{G.format(1)}{QTAIL}",
                      rf"(?:the )?{ORDW} {words}{G.format(1)} (?:is|was|came from|comes from|belongs to) {E.format('a')}{QTAIL}"):
                if m := re.fullmatch(f, t):
                    self._check(m)
                    who, end = names[int(m["a"])], "highest" if kind == "max" else "lowest"
                    base = {"type": "rank", "kind": kind, "rank": ORD[m["ord"]], "entity": who}
                    if m["q"]:
                        return [(f"{a}, ranked {m['ord']} {end}", [base, *c]) for a, c in self.amount(who, m)]
                    return [(f"{who} is ranked {m['ord']} {end}, with no tie", [base])]

        if m := re.fullmatch(rf"{E.format('a')} {VERB}(?: (?:a|an))?{G.format(1)}(?: (?P<h><h\d>))? <q(?P<q>\d+)>{G.format(2)}", t):
            self._check(m)
            return self.amount(names[int(m["a"])], m)

        for phrase, op in BOUND.items():
            if m := re.fullmatch(rf"{E.format('a')} {VERB}{G.format(1)} {phrase} <q(?P<q>\d+)>{G.format(2)}", t):
                self._check(m)
                v = fmt(self.value(m["q"])[0])
                return [(f"{names[int(m['a'])]} {op} {v}",
                         [{"type": "bound", "entity": names[int(m["a"])], "op": op, "value": v}])]
            m = re.fullmatch(rf"(?P<who>all|every|each|none|no|most|the majority|a majority|only <q(?P<k>\d+)>|<q(?P<k2>\d+)>)"
                             rf"(?: of)?{G.format(0)} {VERB}{G.format(1)} {phrase} <q(?P<q>\d+)>{G.format(2)}", t)
            if m:
                self._check(m)
                v, who, n = fmt(self.value(m["q"])[0]), m["who"], len(names)
                if who in ("all", "every", "each"):
                    return [(f"every category {op} {v}", [{"type": "all_bound", "op": op, "value": v}])]
                if who in ("none", "no"):
                    neg = {">": "<=", ">=": "<", "<": ">=", "<=": ">"}[op]
                    return [(f"every category {neg} {v}", [{"type": "all_bound", "op": neg, "value": v}])]
                if "major" in who or who == "most":
                    return [(f"more than half are {op} {v}",
                             [{"type": "min_count", "count": n // 2 + 1, "op": op, "value": v}])]
                k = self.count(m["k"] or m["k2"])
                exact = (f"exactly {k} are {op} {v}", [{"type": "count_threshold", "count": k, "op": op, "value": v}])
                least = (f"at least {k} are {op} {v}", [{"type": "min_count", "count": k, "op": op, "value": v}])
                return [exact] if who.startswith("only") else [exact, least]

        if m := re.fullmatch(rf"{E.format('a')} {VERB}{SOFT}(?: (?:a|much|significantly|considerably))? "
                             rf"(?P<w>more|higher|larger|greater|bigger|less|lower|smaller|fewer){G.format(1)} than "
                             rf"(?:any other|all other|all the other|every other|the other|any of the other|the rest)(?: of the)?{G.format(2)}", t):
            self._check(m)
            kind = "min" if m["w"] in ("less", "lower", "smaller", "fewer") else "max"
            who = names[int(m["a"])]
            return [(f"{who} alone is {'highest' if kind == 'max' else 'lowest'}",
                     [{"type": "unique_extreme", "kind": kind, "entity": who}])]

        for phrase, op in ((r"(?:more|higher|larger|greater|bigger)", ">"), (r"(?:less|lower|smaller|fewer)", "<")):
            if m := re.fullmatch(rf"{E.format('a')} {VERB}{SOFT}(?: (?:a|much))? {phrase}{G.format(1)} than {E.format('b')}{G.format(2)}", t):
                self._check(m)
                return [(f"{names[int(m['a'])]} {op} {names[int(m['b'])]}",
                         [{"type": "compare", "left": names[int(m["a"])], "op": op, "right": names[int(m["b"])]}])]

        rng = r"(?:between|from|ranging from|ranges? from|ranged from|within) <q(?P<q1>\d+)> ?[a-z%]* ?(?:and|to|-) <q(?P<q2>\d+)>"
        if m := re.fullmatch(rf"(?:(?P<all>all|every|each)(?: of)?{G.format(0)}|{E.format('a')})(?: {VERB})?{G.format(1)} {rng}{G.format(2)}", t):
            self._check(m)
            lo, hi = (fmt(self.value(m[k])[0]) for k in ("q1", "q2"))
            if m["all"]:
                return [(f"every category is from {lo} to {hi}", [
                    {"type": "all_bound", "op": ">=", "value": lo}, {"type": "all_bound", "op": "<=", "value": hi}])]
            who = names[int(m["a"])]
            return [(f"{who} is from {lo} to {hi}", [
                {"type": "bound", "entity": who, "op": ">=", "value": lo},
                {"type": "bound", "entity": who, "op": "<=", "value": hi}])]

        if m := re.fullmatch(rf"{G.format(0)} (?:peaked|(?:was|is) at its (?:peak|(?P<w>highest|lowest))|reached (?:a|its) peak) in {E.format('a')}{QTAIL}", t):
            self._check(m)
            who = names[int(m["a"])]
            low = m["w"] == "lowest"
            base, word = {"type": "unique_extreme", "kind": "min" if low else "max", "entity": who}, "lowest" if low else "highest"
            return [(f"{who} is {word}; {a}", [base, *c]) for a, c in self.amount(who, m)] if m["q"] else [
                (f"{who} alone is {word}", [base])]

        if m := re.fullmatch(rf"{G.format(0)} (?:was|is|were) {MAXW} in {E.format('a')},? (?:and )?(?:was )?{MINW} in {E.format('b')}", t):
            self._check(m)
            a, b = names[int(m["a"])], names[int(m["b"])]
            return [(f"{a} alone is highest; {b} alone is lowest", [
                {"type": "unique_extreme", "kind": "max", "entity": a}, {"type": "unique_extreme", "kind": "min", "entity": b}])]

        if m := re.fullmatch(rf"(?P<span>(?:from|between) {E.format('a')} (?:to|and|until) {E.format('b')}|since {E.format('s')}),? (?P<rest>.+)", t):
            if not re.search(r"<e\d+>", m["rest"]):
                t = f"{m['rest']} {m['span']}"

        for words, up in ((UP, True), (DOWN, False)):
            fromto = (rf"{G.format(0)} {AUX}{words} from(?: (?P<h><h\d>|over|more than|under|less than))? <q(?P<q>\d+)>{G.format(1)} in {E.format('a')},? "
                      rf"to(?: (?P<k><h\d>|over|more than|under|less than))? <q(?P<r>\d+)>{G.format(2)} (?:in|by) {E.format('b')}")
            if m := re.fullmatch(fromto, t):
                self._check(m)
                a, b = names[int(m["a"])], names[int(m["b"])]
                first = self.amount(a, m)
                second = self.amount(b, {"q": m["r"], "h": m["k"]})
                order = {"type": "compare", "left": b, "op": ">" if up else "<", "right": a}
                if len(first) == len(second):  # one precision convention for the whole sentence
                    return [(f"{a}: {x}; {b}: {y}", [order, *c, *d]) for (x, c), (y, d) in zip(first, second)]
                return [(f"{a}: {x}; {b}: {y}", [order, *c, *d]) for x, c in first for y, d in second]
            whole = (rf"{G.format(0)} {AUX}(?:steadily |consistently |gradually |generally |slowly )?{words}(?P<adv>{STEADY})?"
                     rf"(?: over (?:the years|time|the period|the course of the (?:chart|graph)))?")
            noun = "(?:upward|increasing|rising|positive)" if up else "(?:downward|decreasing|declining|falling|negative)"
            whole2 = rf"(?:there is|there has been|the (?:chart|graph) shows) (?:a|an)(?: (?:general|overall|clear|steady|gradual|consistent))? {noun} trend{G.format(0)}"
            if self.timeline and ((m := re.fullmatch(whole, t)) or (m := re.fullmatch(whole2, t))):
                self._check(m)
                run, word = self.timeline, "increasing" if up else "decreasing"
                net = (f"the last value is {'above' if up else 'below'} the first",
                       [{"type": "compare", "left": run[-1], "op": ">" if up else "<", "right": run[0]}])
                strict = (f"{word} at every step", [{"type": "sequence_trend", "direction": word, "entities": run}])
                if re.search(r"general|overall", t):
                    return [net]
                return [net, strict]

            span = rf"(?: (?:from|between) {E.format('a')} (?:to|and|until|through to) {E.format('b')}| since {E.format('s')})"
            m = re.fullmatch(rf"{G.format(0)} {AUX}(?P<pre>steadily |consistently |gradually |generally )?{words}(?P<adv>{STEADY})?{span}", t)
            if m:
                self._check(m)
                line = self.timeline
                if not line:
                    raise Abstain("unsupported_semantics", "The categories have no known order.")
                a = line.index(names[int(m["a"] or m["s"])])
                b = line.index(names[int(m["b"])]) if m["b"] else len(line) - 1
                if a >= b:
                    raise Abstain("conflicting_interpretations", "The stated period runs backwards.")
                run = line[a: b + 1]
                word, weak = ("increasing", "nondecreasing") if up else ("decreasing", "nonincreasing")
                net = (f"the last value is {'above' if up else 'below'} the first",
                       [{"type": "compare", "left": run[-1], "op": ">" if up else "<", "right": run[0]}])
                strict = (f"{word} at every step", [{"type": "sequence_trend", "direction": word, "entities": run}])
                loose = (f"{weak} at every step", [{"type": "sequence_trend", "direction": weak, "entities": run}])
                if (m["pre"] or "").strip() == "generally":
                    return [net]
                return [strict, loose] if m["adv"] or m["pre"] else [net, strict]
        return None

    def clauses(self, t: str, depth: int = 0) -> list[tuple[str, list[dict]]] | None:
        hit = self.shapes(t)
        if hit is not None or depth > 4:
            return hit
        for m in re.finditer(r", and |, but |, while |, whereas |, with | and | but | while | whereas |, ", t):
            try:
                left = self.shapes(LEAD.sub("", t[: m.start()]))
                right = left and self.clauses(LEAD.sub("", t[m.end():]), depth + 1)
            except Abstain:
                continue
            if left and right:
                joined = [(f"{a}; {b}", [*x, *y]) for a, x in left for b, y in right]
                if len(joined) > MAX_READINGS:
                    raise Abstain("conflicting_interpretations", "Too many possible readings.")
                return joined
        return None

    def sentence(self, span: Span, strict_sentence) -> SentenceReadings:
        found, _, descriptive = self.strict.parse_sentence(strict_sentence, span)
        if descriptive:
            return SentenceReadings(span=span, descriptive=True)
        if found:
            return SentenceReadings(span=span, readings=[Reading(label="as written", constraints=found)])
        try:
            t = self.tokens(span.text)
            t = re.sub(r"(?<= )(most|least) (popular|common|used)\b", self._popular, " " + t).strip()
            t = self.drop_title_dates(t).strip(" ,")
            for _ in range(3):
                t = LEAD.sub("", t)
            built = self.clauses(t)
            if built is None:
                raise Abstain("unsupported_semantics", "No offline sentence pattern covers this wording.")
            readings, seen = [], set()
            for label, items in built:
                cons = [ADAPTER.validate_python({**x, "span": span, "origin": "offline_parser"}) for x in items]
                key = tuple(sorted(c.key() for c in cons))
                if key not in seen:
                    seen.add(key)
                    readings.append(Reading(label=label[:300], constraints=cons,
                                            assumptions=list(dict.fromkeys(self.used_alias))[:20]))
            return SentenceReadings(span=span, readings=readings)
        except Abstain as a:
            return SentenceReadings(span=span, reason=a.reason, detail=a.detail[:500])
        except ValidationError as exc:
            return SentenceReadings(span=span, reason="invalid_output", detail=exc.errors()[0]["msg"][:500])


def read_offline(ds: Dataset, rep: Representation) -> ReadingSet:
    reader, out = Reader(ds), ReadingSet(method="offline")
    for source in ("alt_text", "long_description"):
        for s in reader.strict.sentences(rep.get(source)):
            out.sentences.append(reader.sentence(
                Span(source=source, start=s.start, end=s.end, text=s.text), s))
    out.sentences += table_sentences(ds, rep)
    return out


def table_sentences(ds: Dataset, rep: Representation) -> list[SentenceReadings]:
    from ..schema.models import ParseResult

    p = ParseResult()
    parse_table(ds, rep.table, p)
    rows = [SentenceReadings(span=s, descriptive=True) for s in p.descriptive]
    rows += [SentenceReadings(span=c.span, readings=[Reading(label="as written", constraints=[c])])
             for c in p.constraints]
    rows += [SentenceReadings(span=u.span, reason=u.reason, detail=u.detail) for u in p.unresolved]
    return sorted(rows, key=lambda r: r.span.start)
