"""Google Gemini, Groq and local Ollama behind the same interface as the Anthropic provider.

Each class only translates one request and one reply. Resending, output checks, the cache and the
spending record are shared (SchemaProvider in llm.py). Only documented endpoints and API keys are used.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx2

from .llm_support import ProviderError, ProviderUnavailable, Rejected, SchemaProvider


@dataclass(frozen=True)
class Service:
    label: str
    url: str
    keys: tuple[str, ...]
    max_tokens: int
    privacy: str
    timeout: float = 180.0


SERVICES = {
    "anthropic": Service("Anthropic", "", ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"), 16000, ""),
    "gemini": Service(
        "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        ("GEMINI_API_KEY",), 8000,
        "On the free tier Google may use what you send to improve its products, and people may read it."),
    # Groq's free plan allows 8,000 tokens a minute, counting the requested output.
    "groq": Service("Groq", "https://api.groq.com/openai/v1/chat/completions", ("GROQ_API_KEY",), 4000, ""),
    "ollama": Service("Ollama", "", (), 3000, "", 900.0),  # a laptop processor is slow
}


def key_for(provider: str) -> str:
    return next((os.environ[k] for k in SERVICES[provider].keys if os.environ.get(k)), "")


def _usage(tokens_in, tokens_out):
    if not isinstance(tokens_in, int) or not isinstance(tokens_out, int):
        return None  # unreported usage stays charged at the worst case
    return SimpleNamespace(input_tokens=tokens_in, output_tokens=tokens_out)


def _reply(text, stop, model, usage):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text or "")], stop_reason=stop, model=model, usage=usage)


class HttpProvider(SchemaProvider):
    shapes_by_type = True  # one exact shape per constraint type

    def __init__(self, service: str, model: str, *, client=None, wait_seconds: float = 0, **kw):
        info = SERVICES[service]
        super().__init__(model, max_tokens=kw.pop("max_tokens", None) or info.max_tokens, **kw)
        self.info, self.wait_seconds = info, wait_seconds
        self._client = client or httpx2.Client(timeout=info.timeout, follow_redirects=False)

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        """One request. A rate limit may be waited out once, for as long as the server asks."""
        waited = False
        while True:
            try:
                r = self._client.post(url, json=body, headers=headers)
            except httpx2.ConnectError as exc:
                problem = ProviderUnavailable(f"{self.info.label} could not be reached.")
                problem.__cause__ = exc
                raise Rejected from problem  # never sent
            except httpx2.HTTPError as exc:
                raise ProviderError(f"{self.info.label} did not answer.") from exc
            if r.status_code == 429 and not waited:
                try:
                    pause = float(r.headers.get("retry-after", ""))
                except ValueError:
                    pause = 60.0
                if 0 <= pause <= self.wait_seconds:
                    waited = True
                    time.sleep(pause)
                    continue
            break
        if r.status_code == 200:
            try:
                out = r.json()
            except ValueError as exc:
                raise ProviderError(f"{self.info.label} returned an unreadable reply.") from exc
            if not isinstance(out, dict):
                raise ProviderError(f"{self.info.label} returned an unreadable reply.")
            return out
        problem: Exception
        if r.status_code in (401, 403):
            problem = ProviderUnavailable("The configured API credentials were rejected.")
        elif r.status_code == 429:
            problem = ProviderError(f"The {self.info.label} usage limit was reached. Try again later.")
        else:
            problem = ProviderError(f"{self.info.label} returned HTTP {r.status_code}.")
        if 400 <= r.status_code < 500 and r.status_code != 408:
            raise Rejected from problem  # refused before a model ran
        raise problem


class ChatCompletionsProvider(HttpProvider):
    """Gemini and Groq, through the chat-completions interface that both document."""

    def __init__(self, service: str, model: str, api_key: str, **kw):
        super().__init__(service, model, **kw)
        self._key = api_key

    def _send(self, system, content, schema):
        parts = [{"type": "text", "text": b["text"]} if b["type"] == "text" else {
            "type": "image_url", "image_url": {"url": f"data:{b['source']['media_type']};base64,{b['source']['data']}"}}
            for b in content]
        effort = "high" if self.effort in ("xhigh", "max") else self.effort
        out = self._post(self.info.url, {
            "model": self.model, "max_completion_tokens": self.max_tokens, "reasoning_effort": effort,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": parts}],
            "response_format": {
                "type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": schema}},
        }, {"Authorization": f"Bearer {self._key}"})
        used = out.get("usage") or {}
        usage = _usage(used.get("prompt_tokens"), used.get("completion_tokens"))
        if usage and isinstance(used.get("total_tokens"), int):  # count hidden reasoning if it is reported apart
            usage.output_tokens = max(usage.output_tokens, used["total_tokens"] - usage.input_tokens)
        try:
            choice = out["choices"][0]
            text, why = choice["message"].get("content"), choice.get("finish_reason")
        except (KeyError, IndexError, TypeError, AttributeError):
            text, why = "", "empty reply"
        if text is not None and not isinstance(text, str):
            text = ""
        return _reply(text, "end_turn" if why == "stop" else str(why), str(out.get("model") or self.model), usage)


def is_local(url: str) -> bool:
    return (urlsplit(url).hostname or "") in ("localhost", "127.0.0.1", "::1", "host.docker.internal")


_MOST = {"readings": 3, "assumptions": 2, "constraints": 6, "sentences": 20}

_HOW_MANY = {"compare": (2, 2), "equal": (2, 2), "difference": (2, 2), "tied_extreme": (2, 12),
             "leading_set": (2, 12), "sequence_trend": (2, 24)}


def bounded(schema: dict, name: str = "") -> dict:
    """The same schema with limits on length, because small models can otherwise repeat themselves without end."""
    if "anyOf" in schema:
        return {"anyOf": [bounded(s) for s in schema["anyOf"]]}
    if schema["type"] == "object":
        props = {k: bounded(v, k) for k, v in schema["properties"].items()}
        if "entities" in props and "type" in props:  # the flat reader: one constraint, a fixed number of categories
            low, high = _HOW_MANY.get(props["type"]["enum"][0], (1, 1))
            props["entities"] |= {"minItems": low, "maxItems": high}
        return {**schema, "properties": props}
    if schema["type"] == "array":
        return {**schema, "items": bounded(schema["items"]), "maxItems": schema.get("maxItems", _MOST.get(name, 24)),
                **({"minItems": 1} if name == "constraints" else {})}  # an empty reading is never valid
    if schema["type"] == "string" and "enum" not in schema:
        return {**schema, "maxLength": 300 if name == "evidence" else 120}
    return schema


def _without_names(schema: dict, name: str = "") -> dict:
    """The schema as shown to the model: the chart's names are left out (the request itself lists them), so
    this text is the same for every chart and the server can reuse its work. The names are still enforced."""
    if "anyOf" in schema:
        return {"anyOf": [_without_names(s) for s in schema["anyOf"]]}
    if schema["type"] == "object":
        return {**schema, "properties": {k: _without_names(v, k) for k, v in schema["properties"].items()}}
    if schema["type"] == "array":
        shown = {k: v for k, v in schema.items() if name != "sentences" or k not in ("minItems", "maxItems")}
        return {**shown, "items": _without_names(schema["items"], name)}
    if name in ("category", "entities"):
        return {"type": "string"}
    return schema


class OllamaProvider(HttpProvider):
    """A model on this computer. Free, so it is recorded with a price of zero."""

    CONTEXT = 8192
    limits_lists = True  # Ollama enforces the length of a list while generating

    def __init__(self, model: str, url: str, **kw):
        if model.endswith("cloud"):
            raise ProviderUnavailable(
                "Ollama cloud models run elsewhere and do not support fixed output formats. Use a local model.")
        super().__init__("ollama", f"ollama/{model}", **kw)
        self._tag, self._url = model, url.rstrip("/")

    def complete(self, system, content, schema):
        return super().complete(system, content, bounded(schema))  # here, so the cache sees the limits too

    def _send(self, system, content, schema):
        # Ollama enforces the schema while generating but does not show it to the model, so include it.
        system = f"{system}\n\nReply with compact JSON on one line, without spaces or line breaks between \
fields, that follows this schema:\n{json.dumps(_without_names(schema), separators=(',', ':'))}"
        text = "\n".join(b["text"] for b in content if b["type"] == "text")
        images = [b["source"]["data"] for b in content if b["type"] == "image"]
        if (len(system.encode()) + len(text.encode())) / 3 + 1500 * len(images) > self.CONTEXT - self.max_tokens:
            raise Rejected from ProviderError("The text is too long for the local model.")  # it would be cut silently
        out = self._post(f"{self._url}/api/chat", {
            "model": self._tag, "stream": False, "think": False, "format": schema, "keep_alive": "10m",
            # Some models ship with a penalty on repeated words, which would discourage repeating names and quotes.
            "options": {"temperature": 0, "seed": 1, "presence_penalty": 0, "frequency_penalty": 0, "repeat_penalty": 1,
                        "num_ctx": self.CONTEXT, "num_predict": self.max_tokens},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": text, **({"images": images} if images else {})}]}, {})
        message = out.get("message") if isinstance(out.get("message"), dict) else {}
        why = out.get("done_reason")
        return _reply(message.get("content"), "end_turn" if why == "stop" else str(why), self.model,
                      _usage(out.get("prompt_eval_count"), out.get("eval_count")))


def describe(settings) -> dict:
    """Where the text goes, in words the consent box can use."""
    info = SERVICES.get(settings.llm_provider)
    if info is None:
        return {"external": True, "destination": "", "privacy": ""}
    if settings.llm_provider == "ollama" and is_local(settings.ollama_url):
        return {"external": False, "destination": "a model on the server running ParityProof", "privacy": ""}
    return {"external": True, "destination": info.label, "privacy": info.privacy}
