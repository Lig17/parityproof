"""Gemini, Groq and Ollama adapters against fake servers. No network, no real keys."""
import json

import httpx2
import pytest

from app.config import get_settings
from app.parsing import llm
from app.parsing.llm_support import BudgetExceeded, Ledger, ProviderError, ProviderUnavailable, price_of
from app.parsing.providers import SERVICES, ChatCompletionsProvider, OllamaProvider, describe

SHAPE = llm._obj({"n": {"type": "integer"}})
MSG = [{"type": "text", "text": "hello"}]
PICTURE = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}, *MSG]


def server(*replies):
    seen, queue = [], list(replies)

    def handle(request):
        seen.append(request)
        got = queue.pop(0)
        if isinstance(got, Exception):
            raise got
        return got
    return httpx2.Client(transport=httpx2.MockTransport(handle)), seen


def chat(text='{"n": 1}', why="stop", **usage):
    return httpx2.Response(200, json={"model": "m-1", "choices": [{"message": {"content": text}, "finish_reason": why}],
                                      "usage": usage or {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 150}})


def local(text='{"n": 1}', why="stop"):
    return httpx2.Response(200, json={"message": {"content": text}, "done_reason": why, "prompt_eval_count": 9, "eval_count": 4})


@pytest.mark.parametrize("name,model,host", [
    ("gemini", "gemini-helium", "generativelanguage.googleapis.com"), ("groq", "openai/gpt-oss-120b", "api.groq.com")])
def test_hosted_request_shape_and_cost(name, model, host):
    client, seen = server(chat())
    p = ChatCompletionsProvider(name, model, "secret", client=client, budget_usd=1)
    assert p.complete("sys", PICTURE, SHAPE) == ({"n": 1}, "m-1")
    body = json.loads(seen[0].content)
    assert seen[0].url.host == host and seen[0].headers["authorization"] == "Bearer secret" and "secret" not in str(body)
    assert body["response_format"]["json_schema"]["strict"] is True and body["response_format"]["json_schema"]["schema"] == SHAPE
    assert body["messages"][1]["content"][0]["image_url"]["url"] == "data:image/png;base64,QUJD"
    assert p.ledger.output_tokens == 50  # hidden reasoning tokens are counted
    assert p.ledger.spent > 0


def test_ollama_request_is_local_free_and_constrained():
    client, seen = server(local())
    p = OllamaProvider("qwen3.5:4b", "http://127.0.0.1:11434/", client=client, budget_usd=0)
    assert p.complete("sys", PICTURE, SHAPE) == ({"n": 1}, "ollama/qwen3.5:4b")
    body = json.loads(seen[0].content)
    assert str(seen[0].url) == "http://127.0.0.1:11434/api/chat" and body["format"] == SHAPE and body["stream"] is False
    assert body["messages"][1]["images"] == ["QUJD"] and '"n"' in body["messages"][0]["content"]
    assert p.ledger.spent == 0 and p.ledger.output_tokens == 4


def test_ollama_refuses_text_it_would_cut_and_cloud_models():
    client, seen = server()
    p = OllamaProvider("qwen3.5:4b", "http://localhost:11434", client=client)
    with pytest.raises(ProviderError, match="too long"):
        p.complete("s", [{"type": "text", "text": "x" * 40000}], SHAPE)
    assert not seen
    with pytest.raises(ProviderUnavailable, match="cloud"):
        OllamaProvider("gpt-oss:120b-cloud", "http://localhost:11434")


@pytest.mark.parametrize("reply,error,charged", [
    (httpx2.Response(401), ProviderUnavailable, False), (httpx2.Response(429), ProviderError, False),
    (httpx2.Response(400), ProviderError, False), (httpx2.Response(500), ProviderError, True),
    (httpx2.Response(200, text="<html>"), ProviderError, True), (httpx2.Response(200, json=[1]), ProviderError, True),
    (httpx2.Response(302, headers={"location": "https://example.invalid"}), ProviderError, True),
    (httpx2.ReadTimeout("slow"), ProviderError, True), (httpx2.ConnectError("off"), ProviderUnavailable, False),
    (httpx2.Response(200, json={}), ProviderError, True), (chat(why="length"), ProviderError, True)])
def test_failures_are_reported_and_charged_correctly(reply, error, charged):
    client, seen = server(reply)
    p = ChatCompletionsProvider("gemini", "gemini-helium", "k", client=client, budget_usd=1)
    with pytest.raises(error):
        p.complete("s", MSG, SHAPE)
    assert len(seen) == 1 and (p.ledger.spent > 0) is charged


def test_bad_output_is_resent_once():
    client, seen = server(chat('{"n": "x"}'), chat())
    assert ChatCompletionsProvider("groq", "openai/gpt-oss-120b", "k", client=client).complete("s", MSG, SHAPE)[0] == {"n": 1}
    client, seen = server(local("{"), local("[]"))
    with pytest.raises(ProviderError, match="twice"):
        OllamaProvider("a", "http://localhost", client=client).complete("s", MSG, SHAPE)
    assert len(seen) == 2


def test_rate_limit_is_waited_out_once_and_only_as_asked(monkeypatch):
    naps = []
    monkeypatch.setattr("app.parsing.providers.time.sleep", naps.append)
    slow = httpx2.Response(429, headers={"retry-after": "7"})
    client, _ = server(slow, chat())
    ChatCompletionsProvider("groq", "openai/gpt-oss-120b", "k", client=client, wait_seconds=30).complete("s", MSG, SHAPE)
    assert naps == [7]
    for replies in ((slow, slow), (httpx2.Response(429, headers={"retry-after": "900"}),)):
        client, seen = server(*replies)
        with pytest.raises(ProviderError, match="limit"):
            ChatCompletionsProvider("groq", "openai/gpt-oss-120b", "k", client=client, wait_seconds=30).complete("s", MSG, SHAPE)
        assert len(seen) == len(replies)


def test_a_zero_budget_blocks_priced_models_unless_the_key_is_declared_free():
    client, seen = server(chat())
    with pytest.raises(BudgetExceeded):
        ChatCompletionsProvider("gemini", "gemini-helium", "k", client=client, budget_usd=0).complete("s", MSG, SHAPE)
    assert not seen
    free = Ledger(0, free=True)
    ChatCompletionsProvider("gemini", "gemini-helium", "k", client=client, ledger=free).complete("s", MSG, SHAPE)
    assert free.spent == 0 and free.output_tokens == 50


def test_selection_and_consent_wording(monkeypatch):
    for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "PARITYPROOF_LLM_MODEL",
              "PARITYPROOF_OLLAMA_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PARITYPROOF_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "other")  # another provider's key is never used
    with pytest.raises(ProviderUnavailable, match="GEMINI_API_KEY"):
        llm.get_provider(get_settings())
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert llm.get_provider(get_settings()).model == "gemini-helium"
    assert describe(get_settings())["external"] and "people may read it" in describe(get_settings())["privacy"]
    monkeypatch.setenv("PARITYPROOF_LLM_PROVIDER", "ollama")
    assert llm.get_provider(get_settings()).model == "ollama/qwen3.5:4b"
    assert describe(get_settings())["external"] is False
    monkeypatch.setenv("PARITYPROOF_OLLAMA_URL", "http://ollama.example.com")
    assert describe(get_settings())["external"] is True
    monkeypatch.setenv("PARITYPROOF_LLM_PROVIDER", "anthropic")
    assert llm.get_provider(get_settings()).model == "claude-opus-5-6"
    assert all(price_of(m) for m in ("gemini-helium", "openai/gpt-oss-120b", "claude-opus-5-6")) and set(SERVICES) == {
        "anthropic", "gemini", "groq", "ollama"}


def test_shapes_allow_only_chart_names_and_the_fields_each_type_needs():
    from app.parsing.llm_readings import readings_schema
    from app.parsing.llm_support import shape_error

    def problem(split=True, **c):
        c = {"evidence": "A is highest", **c}
        return shape_error({"sentences": [{"index": 0, "status": "claims", "reason": "", "detail": "", "readings": [
            {"label": "x", "assumptions": [], "constraints": [c]}]}]}, readings_schema(["A", "B"], split))
    who = [{"category": "A", "surface": "A"}]
    assert not problem(type="unique_extreme", mentions=who, kind="max")
    assert not problem(type="rank", mentions=who, kind="max", count=2)
    assert problem(type="unique_extreme", mentions=[{"category": "Z", "surface": "A"}], kind="max")
    assert problem(type="unique_extreme", mentions=who, kind="")
    assert problem(type="exact", mentions=who, kind="max", value="3")
    blanks = dict(op="", direction="", value="", increment="", count=0, absolute=False)
    assert not problem(False, type="unique_extreme", mentions=who, kind="max", **blanks)  # flat form, used by Anthropic
    assert problem(False, type="unique_extreme", mentions=[{"category": "Z", "surface": "A"}], kind="max", **blanks)


def test_the_worked_example_is_itself_an_acceptable_answer():
    from app.parsing.llm_readings import READINGS_EXAMPLE, read_with_llm
    from app.parsing.llm_support import shape_error
    from app.schema.models import Dataset, Representation
    chart = Dataset(title="Trees", unit="trees", category_label="Species", points=[
        {"name": n, "value": v} for n, v in (("Oak", 41), ("Pine", 33), ("Fir", 20), ("Elm", 10))])
    answer = json.loads(READINGS_EXAMPLE.splitlines()[-1])

    class Echo:
        model, shapes_by_type = "echo", True

        def complete(self, system, content, schema):
            assert shape_error(answer, schema) == "" and READINGS_EXAMPLE in system
            return answer, "echo"
    text = "Oak leads with 41 trees, ahead of Scots pine. The others have under 30 each."
    got = read_with_llm(chart, Representation(alt_text=text), Echo())
    assert [len(s.readings[0].constraints) for s in got.sentences] == [3, 2]


def test_a_change_to_the_local_limits_is_not_answered_from_the_cache(tmp_path, monkeypatch):
    from app.parsing import providers
    calls = []

    class Fake(providers.OllamaProvider):
        def _send(self, *_):
            calls.append(1)
            return providers._reply('{"names":["a"]}', "end_turn", self.model, providers._usage(1, 1))
    schema = {"type": "object", "properties": {"names": {"type": "array", "items": {"type": "string"}}},
              "required": ["names"], "additionalProperties": False}
    p = Fake("m", "http://127.0.0.1:1", cache_dir=str(tmp_path))
    p.complete("s", [{"type": "text", "text": "t"}], schema)
    p.complete("s", [{"type": "text", "text": "t"}], schema)
    assert len(calls) == 1
    monkeypatch.setitem(providers._MOST, "names", 2)
    p.complete("s", [{"type": "text", "text": "t"}], schema)
    assert len(calls) == 2
