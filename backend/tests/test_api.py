import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.parsing import llm
from app.parsing.llm import ProviderError

client = TestClient(main.app, raise_server_exceptions=False)
EXAMPLES = {e["id"]: e["request"] for e in client.get("/api/examples").json()}
BASE = EXAMPLES["missing-maximum"]


def post(path, body):
    return client.post(path, json=body)


def png(size=(20, 20)):
    b = io.BytesIO()
    Image.new("RGB", size, "white").save(b, "PNG")
    return b.getvalue()


class Fake:
    model = "fake-model"

    def __init__(self, out):
        self.out, self.sent = out, []

    def complete(self, system, content, schema):
        self.sent.append(json.dumps(content))
        if isinstance(self.out, Exception):
            raise self.out
        return self.out, self.model


@pytest.fixture
def fake(monkeypatch):
    def use(out):
        f = Fake(out)
        monkeypatch.setattr(main, "get_provider", lambda s: f)
        return f
    return use


@pytest.mark.parametrize("name,statuses", [
    ("missing-maximum", {"AMBIGUOUS"}), ("table-resolves", {"DETERMINED"}), ("false-statement", {"CONTRADICTED"}),
    ("safe-abstention", {"UNVERIFIED"}), ("incomplete-trend", {"AMBIGUOUS"})])
def test_scenarios(name, statuses):
    r = post("/api/audit", EXAMPLES[name])
    assert r.status_code == 200 and {x["status"] for x in r.json()["results"]} == statuses


def test_witness_then_independent_verify():
    body = {k: BASE[k] for k in ("dataset", "domain", "representation")} | {"task": {"type": "maximum"}}
    w = post("/api/witness", body).json()
    cons = post("/api/constraints/parse", {k: BASE[k] for k in ("dataset", "representation")}).json()["constraints"]
    v = {"dataset": BASE["dataset"], "domain": BASE["domain"], "constraints": cons, "task": {"type": "maximum"},
         "witness": w["witness"]["values"], "claimed_l1": w["witness"]["l1_distance"]}
    assert post("/api/verify", v).json()["valid"]
    v["witness"][0]["value"] = "99"
    assert not post("/api/verify", v).json()["valid"]


def test_repair_and_export():
    assert post("/api/repair", BASE).json()["status"] == "repaired"
    e = post("/api/export", BASE).json()
    assert '<th scope="row">Center A</th>' in e["html_table"]
    rec = e["record"]
    assert rec["audit"]["results"][0]["witness"]["verification"]["valid"] and rec["limitations"]
    assert rec["parser"] == {"method": "offline", "language_model": None}
    assert "Center A,45" in e["source_csv"] and "alternative" in e["counterexamples_csv"]


def test_exports_escape_hostile_text():
    body = json.loads(json.dumps(BASE))
    body["dataset"]["title"] = '<script>alert("x")</script>'
    body["dataset"]["points"][0]["name"] = "=HYPERLINK(1)"
    body["representation"]["alt_text"] = ""
    e = post("/api/export", body).json()
    assert "<script>" not in e["html_table"] and "'=HYPERLINK(1)" in e["source_csv"]


def test_dataset_uploads():
    r = post("/api/datasets/validate", {"format": "csv", "content": "Month,Value (USD)\nJan,1.50\nFeb,2"}).json()
    assert r["dataset"]["unit"] == "USD" and r["dataset"]["points"][0]["value"] == "1.50"
    assert r["suggested_domain"]["step"] == "0.01"
    r = post("/api/datasets/validate", {"format": "json", "content": '[{"name":"a","value":0.1},{"name":"b","value":-3}]'}).json()
    assert r["dataset"]["points"][0]["value"] == "0.1" and r["suggested_domain"]["minimum"].startswith("-")


@pytest.mark.parametrize("fmt,content", [
    ("csv", "a,b,c\n1,2,3"), ("csv", "x,1\ny,2"), ("csv", "n,v\nx,abc\ny,2"), ("csv", "n,v\nx,1"), ("csv", 'n,v\n"x,1'),
    ("csv", "n,v\nx,1\nx,2"), ("csv", "n,v\n" + "\n".join(f"r{i},1" for i in range(40))), ("json", "{"), ("json", "3"),
    ("json", '{"points": 5}'), ("json", "[" * 100000)])
def test_bad_datasets(fmt, content):
    r = post("/api/datasets/validate", {"format": fmt, "content": content})
    assert r.status_code == 422 and r.json()["error"]["message"]


def test_errors_are_structured():
    r = post("/api/audit", {})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"
    bad = json.loads(json.dumps(BASE))
    bad["domain"]["maximum"] = "10"
    assert post("/api/audit", bad).json()["error"]["code"] == "invalid_input"
    assert client.get("/api/nope").status_code == 404
    big = client.post("/api/audit", content=b"x" * 1_100_000, headers={"content-type": "application/json"})
    assert big.status_code == 413 and big.json()["error"]["code"] == "payload_too_large"


def test_security_headers():
    h = client.get("/api/health").headers
    assert "default-src 'self'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


def test_missing_credentials_are_explicit(monkeypatch):
    for k in ("PARITYPROOF_LLM_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    body = {k: BASE[k] for k in ("dataset", "representation")} | {"method": "llm", "consent_external": True}
    r = post("/api/constraints/parse", body)
    assert r.status_code == 503 and r.json()["error"]["code"] == "provider_unavailable"
    monkeypatch.setenv("PARITYPROOF_LLM_PROVIDER", "anthropic")
    assert "no API key" in post("/api/constraints/parse", body).json()["error"]["message"]
    r = client.post("/api/chart/extract", files={"image": ("c.png", png())}, data={"consent_external": "true"})
    assert r.status_code == 503


def test_image_validation():
    for blob in (b"", b"GIF89a....", b"<svg onload=alert(1)>", png()[:40]):
        r = client.post("/api/chart/extract", files={"image": ("c.png", blob)})
        assert r.status_code == 422, r.text


def c(**kw):
    return {"type": "exact", "source": "alt_text", "quote": "", "entities": [], "op": "", "kind": "", "direction": "",
            "value": "", "increment": "", "count": 0, "absolute": False, **kw}


S1, S2 = "Three community centers received a total of 100 kits.", "Center C received the fewest."


def llm_parse(**kw):
    return post("/api/constraints/parse", {k: BASE[k] for k in ("dataset", "representation")} | {
        "method": "llm", "consent_external": True, **kw})


def test_llm_needs_consent_and_confirmation(fake):
    f = fake({"constraints": [c(type="total", quote=S1, value="100"),
                              c(type="unique_extreme", kind="min", quote=S2, entities=["Center C"])],
              "unresolved": [], "descriptive": []})
    assert llm_parse(consent_external=False).status_code == 422 and not f.sent
    p = llm_parse().json()
    assert p["method"] == "llm" and p["model"] == "fake-model" and not p["unresolved"]
    assert '"45"' not in f.sent[0] and "45" not in f.sent[0]  # source values are withheld
    assert post("/api/audit", BASE | {"parse": p}).json()["results"][0]["status"] == "UNVERIFIED"
    p["confirmed"] = True
    assert post("/api/audit", BASE | {"parse": p}).json()["results"][0]["status"] == "AMBIGUOUS"


def test_llm_output_is_untrusted(fake):
    fake({"constraints": [
        c(quote="not in the text", entities=["Center A"], value="45"),
        c(quote=S2, entities=["Center A"], value="45"),
        c(type="total", quote=S1, value="999"),
        c(type="unique_extreme", kind="", quote=S2, entities=["Center C"]),
        c(type="trend", direction="increasing", quote=S2)], "unresolved": [], "descriptive": []})
    p = llm_parse().json()
    assert p["constraints"] == [] and len(p["unresolved"]) >= 4
    fake({"constraints": [], "unresolved": [], "descriptive": []})
    assert {u["reason"] for u in llm_parse().json()["unresolved"]} == {"not_covered"}
    fake(ProviderError("down"))
    assert llm_parse().status_code == 502


def test_reviewed_parse_is_revalidated():
    p = post("/api/constraints/parse", {k: BASE[k] for k in ("dataset", "representation")}).json()
    full = p["constraints"]
    p["constraints"] = full[:1]
    r = post("/api/audit", BASE | {"parse": p}).json()
    assert r["results"][0]["status"] == "UNVERIFIED"  # silently dropping text is caught
    p["dismissed"] = [full[1]["span"]]
    r = post("/api/audit", BASE | {"parse": p}).json()
    assert r["results"][0]["status"] == "AMBIGUOUS" and r["parse"]["dismissed"]
    p["constraints"][0]["value"] = "101"  # edited but still labelled as machine output
    r = post("/api/audit", BASE | {"parse": p}).json()
    assert r["parse"]["constraints"][0]["origin"] == "user" and r["results"][0]["status"] == "CONTRADICTED"
    p["constraints"][0]["span"]["text"] = "forged"
    assert post("/api/audit", BASE | {"parse": p}).json()["error"]["code"] == "invalid_review"


def test_image_extraction_is_unconfirmed(fake):
    fake({"readable": True, "title": "T", "unit": "kits", "category_label": "Center", "chart_type": "bar",
          "points": [{"name": "A", "value": "1"}, {"name": "B", "value": "2"}], "notes": "estimated"})
    up = lambda: client.post("/api/chart/extract", files={"image": ("c.png", png())}, data={"consent_external": "true"})  # noqa: E731
    d = up().json()["dataset"]
    assert d["confirmed"] is False and d["provenance"] == "image"
    body = {"dataset": d, "domain": {"minimum": 0, "maximum": 5, "unit": "kits"}, "representation": {}, "tasks": [{"type": "maximum"}]}
    assert post("/api/audit", body).json()["error"]["code"] == "invalid_input"
    fake({"readable": False})
    assert up().status_code == 502


def test_anthropic_adapter_handles_refusal_and_errors(monkeypatch):
    import httpx2
    import anthropic
    replies = []
    shape = llm._obj({"ok": {"type": "integer"}})
    p = llm.AnthropicProvider("claude-opus-5-6", client=anthropic.Anthropic(
        api_key="test", max_retries=0, http_client=httpx2.Client(
            transport=httpx2.MockTransport(lambda r: replies.append(json.loads(r.content)) or answer()))))
    msg = {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_sequence": None,
           "usage": {"input_tokens": 1, "output_tokens": 1}}
    answer = lambda: httpx2.Response(200, json=msg | {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"ok": 1}'}]})  # noqa: E731
    assert p.complete("s", [{"type": "text", "text": "t"}], shape) == ({"ok": 1}, "claude-opus-5-6")
    assert replies[0]["output_config"]["format"]["type"] == "json_schema"
    answer = lambda: httpx2.Response(200, json=msg | {"stop_reason": "refusal", "content": []})  # noqa: E731
    with pytest.raises(ProviderError):
        p.complete("s", [], shape)
    answer = lambda: httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "x"}})  # noqa: E731
    with pytest.raises(llm.ProviderUnavailable):
        p.complete("s", [], shape)


def _bomb(w, h):
    """A PNG header that declares huge dimensions with almost no data."""
    import struct
    import zlib
    def chunk(k, d): return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(
        b"IDAT", zlib.compress(b"\0")) + chunk(b"IEND", b"")


def _as(kind):
    b = io.BytesIO()
    Image.new("RGB", (8, 8)).save(b, kind)
    return b.getvalue()


@pytest.mark.parametrize("blob", [
    _bomb(60000, 60000), _bomb(0, 5), _as("TIFF"), _as("BMP"), _as("GIF"), b"%PDF-1.7", b"PK\x03\x04" + b"\0" * 50,
    b"<?xml version='1.0'?><!DOCTYPE x [<!ENTITY a SYSTEM 'file:///etc/passwd'>]><svg>&a;</svg>",
    b"\x89PNG\r\n\x1a\n<script>"])
def test_hostile_images_never_reach_the_model(fake, blob):
    f = fake({"readable": True})
    r = client.post("/api/chart/extract", files={"image": ("../../etc/x.png", blob)}, data={"consent_external": "true"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_image" and not f.sent


def test_trailing_bytes_and_metadata_are_stripped(fake):
    import base64
    f = fake({"readable": False})
    client.post("/api/chart/extract", files={"image": ("c.png", png() + b"SECRET-TRAILER")}, data={"consent_external": "true"})
    data = json.loads(f.sent[0])[0]["source"]["data"]
    assert b"SECRET-TRAILER" not in base64.b64decode(data)


@pytest.mark.parametrize("name", ["\u202eevil", "a\x00b", "__proto__", "'; DROP TABLE x;--", "{{7*7}}", "x" * 500])
def test_hostile_names_are_data_only(name):
    body = {k: json.loads(json.dumps(BASE[k])) for k in ("dataset", "domain", "representation", "tasks")}
    body["dataset"]["points"][0]["name"] = name
    r = post("/api/robust", body)
    assert r.status_code in (200, 422)
    if r.status_code == 200:
        assert r.json()["results"][0]["finding"]


def test_hostile_readings_are_rejected():
    body = {k: json.loads(json.dumps(BASE[k])) for k in ("dataset", "domain", "representation", "tasks")}
    rs = post("/api/robust", body).json()["readings"]
    for change in ({"type": "eval", "code": "1"}, {"type": "exact", "entity": "Center A", "value": "1e999999"},
                   {"type": "exact", "entity": "Nobody", "value": "1"}):
        bad = json.loads(json.dumps(rs))
        s = next(s for s in bad["sentences"] if s["readings"])
        s["readings"][0]["constraints"] = [{"span": s["span"], "origin": "user", **change}]
        assert post("/api/robust", {**body, "readings": bad}).status_code == 422


@pytest.mark.parametrize("path", ["audit", "robust", "repair", "export", "robust/record"])
@pytest.mark.parametrize("flag", [{}, {"confirmed": False}])
def test_chart_values_from_an_image_need_confirmation_everywhere(path, flag):
    dataset = {**BASE["dataset"], "provenance": "image"}
    dataset.pop("confirmed", None)
    r = post(f"/api/{path}", {**BASE, "dataset": {**dataset, **flag}})
    assert r.status_code == 422 and "confirmed by a person" in r.text
    assert post(f"/api/{path}", {**BASE, "dataset": {**dataset, "confirmed": True}}).status_code == 200
