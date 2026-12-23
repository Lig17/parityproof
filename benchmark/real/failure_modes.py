"""Rough failure categories for unread sentences in the DEVELOPMENT split (regular expressions, first match wins)."""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parents[2] / "backend")]
from app.parsing.offline import OfflineParser  # noqa: E402
from app.parsing.readings import read_offline  # noqa: E402
from app.schema.models import Representation  # noqa: E402
from benchmark.vistext_data import load  # noqa: E402

RULES = [
    ("Pronoun or back-reference", r"^(it|this|that|they|these|those|which|here|then|after)\b|\b(respectively|its|their|the same)\b"),
    ("Derived measure (ratio, average, change, gap)", r"\b(times|half|halved|doubl\w+|tripl\w+|average|mean|median|gap|difference|combined|ratio|quarter of|percent (?:more|less|higher|lower)|increase of|by (?:around|about|over)? ?[\d$£€])"),
    ("Trend over a loosely described period", r"\b(increas\w*|decreas\w*|rose|rise\w*|rising|fall\w*|fell|declin\w*|grow\w*|grew|drop\w*|trend\w*|steady|steadily|stable|constant|fluctuat\w*|peak\w*|dip\w*)\b"),
    ("Superlative or rank in unsupported wording", r"\b(most|least|highest|lowest|largest|smallest|biggest|fewest|top|bottom|leading|second|third|followed|ahead|best|worst|popular)\b"),
    ("Comparison", r"\b(more|less|fewer|higher|lower|than|compared|similar|equal)\b"),
    ("Other sentence with a number", r"\d"),
]
FEATURES = {  # a sentence can have several
    "Written numbers": r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half|quarter|third of|dozen|hundred|thousand)\b",
    "Approximate quantities": r"\b(about|around|approximately|roughly|nearly|almost|just (?:over|under|above|below)|close to|slightly|circa)\b",
    "Implicit comparisons": r"\b(other|others|rest|remaining|next|followed|than average|by far|both|the former|the latter)\b",
    "Percentages": r"%|\bper ?cent\w*|\bpercentage|\b0\.\d+\b",
    "Ties": r"\b(same|equal\w*|tie[ds]?|joint\w*|identical|similar)\b",
    "Units or scale": r"\b(thousand|million|billion|trillion)s?\b|[$£€]|\d,000\b",
    "Multi-series wording": r"\b(male|female|men|women|respectively|each (?:group|series)|both (?:groups|genders|sexes)|gender)\b",
}
total, read, count, whole, features = 0, 0, Counter(), 0, Counter()
rows = load("validation")
for r in rows:
    rep, ds = Representation(alt_text=r["caption"][:9000]), r["dataset"]
    got = read_offline(ds, rep).sentences
    whole += all(s.readings or s.descriptive for s in got)
    for s in got:
        total += 1
        if s.readings or s.descriptive:
            read += 1
            continue
        t = s.span.text.lower()
        found = [n for n, p in FEATURES.items() if re.search(p, t)]
        features.update(found or ["None of these"])
        count[next((n for n, p in RULES if re.search(p, t)), "No recognisable claim, opinion or fragment")] += 1
out = {"split": "VisText validation (development)", "captions": len(rows), "sentences": total, "read": read,
       "captions_fully_read": whole, "unread_by_category": dict(count.most_common()),
       "unread_by_feature": dict(features.most_common()),
       "method": "regular expressions, first match wins; approximate, not hand-labelled"}
Path(__file__).with_name("failure_modes.json").write_text(json.dumps(out, indent=1) + "\n", "utf-8")
print(json.dumps(out, indent=1))
