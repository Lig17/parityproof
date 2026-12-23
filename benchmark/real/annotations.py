"""Claim annotations for the 110 held-out captions, written before any reader was run on them.

STATUS: drafted by an AI assistant from the captions and chart data. NOT independently audited by a
person. See worksheet.csv (generated) for a human review form.

Captions are not redistributed. Each entry lists claims per sentence number, with categories given by
position in the chart's data. Rules:
  * One natural reading per sentence. Hedged numbers mean within 10%.
  * An unhedged number must agree with the data to the last digit written.
  * A single named "highest/lowest" is unique; several named together are the top or bottom group.
  * X = a checkable claim outside the constraint language, judged compatible with the data or unclear.
  * XF = such a claim, judged false for the data. A sentence with no entry makes no checkable claim.
"""
import json
from pathlib import Path

X, XF = ("X",), ("XF",)


def mx(i): return ("top", "max", i)
def mn(i): return ("top", "min", i)
def top(*i): return ("top", "max", *i)
def bot(*i): return ("top", "min", *i)
def tie(kind, *i): return ("tie", kind, *i)
def rk(kind, n, i): return ("rank", kind, n, i)
def b(i, op, v): return ("b", i, op, v)
def ex(i, v): return ("b", i, "=", v)
def ap(i, v): return ("ap", i, v)
def pr(i, v, step): return ("pr", i, v, step)
def every(op, v): return ("all", op, v)
def cnt(n, op, v): return ("cnt", n, op, v)
def cge(n, op, v): return ("cge", n, op, v)
def lt(i, *js): return [("cmp", i, "<", j) for j in js]
def gt(i, *js): return [("cmp", i, ">", j) for j in js]
def up(a, z): return ("seq", "<", *range(a, z - 1, -1))      # oldest index a to newest index z
def down(a, z): return ("seq", ">", *range(a, z - 1, -1))


A = {  # sample position: {sentence: claims}
 0: {0: [*gt(1, 9), *lt(0, 1), X]}, 1: {0: [mx(0)]}, 2: {0: [mx(0)], 1: [X], 2: [rk("max", 2, 1), X]},
 3: {0: [X], 1: [top(8, 2, 1)], 2: [bot(9, 5, 4)]}, 4: {0: [("seq", ">", *range(10, 19))], 1: [bot(0, 1)]},
 5: {0: [mx(0)], 1: [rk("max", 2, 1), X], 2: [cnt(9, ">", 10)], 3: [cnt(11, "<", 10)]}, 6: {0: gt(9, 10)},
 7: {0: [mn(10)], 1: [mx(0)], 2: [X]}, 8: {0: [mx(13)]}, 9: {0: [mx(15), b(15, ">", 30)], 1: [mn(13), X]},
 10: {0: [every(">=", 40)]}, 11: {0: [b(0, ">", 10000), b(1, ">", 10000)], 1: [XF]},
 12: {0: [mx(0), b(0, ">", 20)]}, 13: {0: [mx(0), X], 1: [mn(9), X]},
 14: {0: [b(0, ">", 20), b(2, ">", 20), b(1, ">", 20)], 1: [cge(8, "<", 10)]},
 15: {0: [mx(0)], 1: lt(9, *range(9)), 2: [mx(0), rk("max", 2, 4), rk("max", 3, 2), rk("max", 4, 1)]},
 16: {0: [X], 1: [mn(16)]}, 17: {1: [mx(4), *lt(0, 4), *gt(4, 11)]}, 18: {0: [X], 1: [mx(16)], 2: [X]},
 19: {1: [ap(10, 48)], 2: [*gt(0, *range(1, 10)), ap(0, 24)],
      3: [*gt(3, 1, 2, 4, 5, 6, 7, 8, 9), *lt(3, 0), ap(3, 9)],
      4: [*gt(1, 2, 4, 5, 6, 7, 8, 9), *lt(1, 0, 3), ap(1, 6)]},
 20: {0: [up(10, 0)]}, 21: {0: [mx(1)], 1: [mn(17)]}, 22: {0: [mx(0), bot(10, 11, 12)]},
 23: {0: [cge(11, "<", 4000), X, b(0, ">", 11000), b(1, ">", 11000), cnt(2, ">", 11000)]},
 24: {0: [mx(1), *gt(1, 10)], 1: [b(1, ">", 200000), b(0, ">", 200000)]},
 25: {0: [mn(13), X], 1: [mx(2), rk("max", 2, 6)]}, 26: {0: [top(0, 1, 2, 4)]}, 27: {0: [mx(0)]},
 28: {0: [top(0, 1), ap(0, 33), ap(1, 33)], 1: [X]},
 29: {0: [tie("max", 0, 1, 2), ex(0, 5), ex(1, 5), ex(2, 5)], 1: [every(">=", 2), cnt(5, "<=", 2)]},
 30: {0: [mx(2), rk("max", 2, 7), b(2, ">", "0.4"), b(7, ">", "0.4")], 1: [mn(11), b(11, "<", "0.1")]},
 31: {0: [XF]}, 33: {0: [mx(0), ap(0, 80)], 1: [rk("max", 2, 1)], 2: [mn(8)]}, 34: {0: [top(6, 8), X]},
 35: {0: [top(0, 1)]}, 36: {0: [mx(0), b(0, ">", 200000)]},
 37: {0: [up(10, 0), ap(10, 9), b(0, ">", 10), b(0, "<=", 11)]},
 38: {0: [mn(19)], 1: [mx(0)], 2: [every(">=", 30), every("<=", 40)]},
 39: {0: [*gt(0, 10), ap(10, "0.35"), ex(0, "0.41"), X]},
 40: {0: [mx(0), rk("max", 2, 1), rk("max", 3, 2)], 1: [mn(19), rk("min", 2, 18), rk("min", 3, 17)]},
 41: {0: [mx(19), ex(19, 8)], 1: [ex(14, 7), ex(13, 7), ex(16, 7), ex(15, 7)],
      2: [tie("min", 0, 1), ex(0, 1), ex(1, 1)]},
 42: {0: [mx(0), b(0, ">", 8000000)], 1: [rk("max", 2, 1), pr(1, 3000000, 1000000)],
      2: [cnt(4, ">", 2000000)], 3: [cnt(16, "<", 2000000)]},
 43: {0: [top(0, 1), mn(16), X]},
 44: {0: [mx(0), b(0, ">", 6000)], 1: [mn(9), ap(9, 3500)], 2: [top(0, 1)], 3: [every(">", 3000)]},
 45: {0: [mx(0), ex(0, 65), rk("max", 2, 1), ex(1, 62)], 1: [mn(9), ex(9, 39)], 2: [X]},
 46: {0: [every(">=", "3.375"), every("<=", "4.125"), X], 1: lt(4, 5)}, 47: {0: [mx(0)], 1: [mn(9), bot(9, 7, 8)]},
 48: {0: [mx(0)], 1: [rk("max", 2, 1), rk("max", 3, 2)], 2: [cnt(6, ">", 500)]}, 49: {0: [mx(0)], 1: [mn(9)]},
 50: {0: [mx(2), b(2, ">", 120)], 1: [X]}, 51: {0: [mx(0)], 1: [mn(9)]}, 52: {0: [mx(0), mn(18)]},
 54: {0: [mx(0), rk("max", 2, 1)], 1: [mn(9)], 2: [X]},
 55: {0: [mx(0), b(0, ">=", 40), b(0, "<=", 50)], 1: [rk("max", 2, 1), pr(1, 40, 10)], 2: [mn(12), b(12, "<", 10)]},
 56: {1: [mx(0)], 2: [rk("max", 2, 1)], 3: [rk("max", 3, 2), rk("max", 4, 3), rk("max", 5, 4)], 4: [X]},
 57: {0: [X], 1: [cnt(3, ">", 100)]}, 58: {1: [*gt(0, 7), X]}, 59: {0: [X]}, 60: {0: [mx(0)]},
 61: {0: lt(0, 10), 1: [mx(10), ap(4, 6000), ap(3, 6000), ap(2, 6000)], 2: [*lt(1, 2), *lt(0, 1)]},
 62: {0: [ap(6, "0.01"), ap(0, "0.14"), *gt(0, 6)], 3: gt(1, 2), 4: gt(0, 6)},
 63: {0: [mx(0), ap(0, 800000)], 1: [bot(10, 9, 8), ap(10, 30000), ap(9, 30000), ap(8, 30000)]},
 64: {0: [X], 1: [X], 2: [every("<=", 30), every(">=", 5)]},
 65: {0: [pr(10, "4.5", "0.1"), pr(3, 5, 1), b(0, "<", 6), b(0, ">=", "5.4"), *gt(3, 10), *gt(0, 3)]},
 66: {0: [mx(0), rk("max", 2, 1)]}, 67: {0: [mx(0), ex(0, 425)], 1: [mn(11), pr(11, 100, 1)], 2: [X]},
 68: {0: [mn(17)]}, 69: {0: [*gt(0, 10), X]},
 70: {0: [mx(0)], 1: [bot(11, 10)], 2: [rk("max", 2, 1)], 3: [("cmp", 9, "=", 8)]},
 71: {0: [mx(0)], 1: lt(10, *range(10))}, 72: {0: [up(11, 5), down(5, 0)]},
 73: {0: [top(8, 7, 18, 4)], 1: [bot(16, 0, 2, 12, 19)]}, 74: {0: [top(0, 1, 2), XF]},
 75: {0: [b(13, ">", 1500), down(13, 0), ap(0, 750)]}, 76: {0: [top(0, 1, 2, 3)]}, 77: {0: [mn(3), mx(0)]},
 78: {0: [mx(0)], 1: [mn(10)], 2: gt(3, 7), 3: lt(8, 0)}, 79: {0: [every(">", 20)], 1: [cnt(4, ">", 60)], 2: [X], 3: [X]},
 81: {0: [X]}, 82: {0: [b(0, ">", 5), b(1, ">", 3), X]}, 83: {0: [mx(0), rk("max", 2, 1)], 1: [mn(14)]}, 84: {0: [mx(0)]},
 85: {0: [top(1, 2, 3)], 1: [X], 2: [X]}, 86: {0: [mn(9), mx(0)]}, 87: {0: [mx(0)], 1: [mn(9)]},
 88: {0: [pr(0, "0.6", "0.1"), pr(11, 0, "0.1")]},
 89: {0: [top(0, 1), b(0, ">", 40), b(1, ">", 40)], 1: [mn(9), ap(9, 10)], 2: [pr(2, 40, 10)], 3: [X]},
 90: {0: [mx(5), ex(5, 14)], 1: [mn(9), ex(9, 3)]}, 91: {0: [mx(0), pr(0, 21, 1), ex(12, 0)], 1: [X]},
 92: {0: [top(1, 0)], 1: [b(i, "<=", 2500000) for i in range(2, 10)]}, 93: {0: [mx(0)], 1: [bot(10, 9)]},
 94: {0: gt(0, 6)}, 95: {0: [mx(2)], 1: [rk("max", 2, 3)], 2: [rk("max", 3, 1)], 3: [bot(0, 7)]},
 96: {0: [mx(1), *[c for i in range(5, 11) for c in gt(i, 2, 3, 4)]], 1: [tie("min", 2, 3, 4)]},
 97: {0: gt(0, 12)}, 98: {0: [mn(4), mx(9)]}, 99: {1: [b(0, ">", 20), *gt(0, 10), X]}, 101: {0: [XF]}, 102: {1: [X]},
 103: {0: [X]}, 104: {0: [top(0, 1)], 1: [X]}, 105: {0: [up(10, 0)]}, 106: {0: [mx(0)], 1: [X]},
 107: {0: [up(14, 0)], 1: [mx(2)]},
 108: {1: [mx(0), pr(0, 90, 10), bot(8, 7, 9)], 2: [X], 3: [rk("max", 2, 1)]},
 109: {0: gt(1, 0), 1: [*gt(1, 0), *gt(2, 1)], 2: [*lt(5, 3), X]},
}
SAMPLE = json.loads(Path(__file__).with_name("sample.json").read_text("utf-8"))["ids"]
CLAIMS = {SAMPLE[k]: {s: list(v) for s, v in A.get(k, {}).items()} for k in range(len(SAMPLE))}
