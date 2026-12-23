from app.schema.models import AuditRequest, Dataset, Domain, Span

SPAN = Span(source="alt_text", start=0, end=1, text="x")


def ds(values=(45, 35, 20), names=None, **kw):
    names = names or [f"Center {chr(65 + i)}" for i in range(len(values))]
    kw = {"unit": "kits", "category_label": "Center", **kw}
    return Dataset(points=[{"name": n, "value": v} for n, v in zip(names, values)], **kw)


def dom(lo=0, hi=100, step="1", unit="kits"):
    return Domain(minimum=lo, maximum=hi, step=step, unit=unit)


def req(text="", tasks=({"type": "maximum"},), values=(45, 35, 20), domain=None, table="",
        options=None, parse=None, **kw):
    return AuditRequest(
        dataset=ds(values, **kw), domain=domain or dom(), tasks=list(tasks),
        representation={"alt_text": text, "table": table}, options=options or {}, parse=parse)
