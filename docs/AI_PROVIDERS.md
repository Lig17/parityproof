# Choosing a language model

Checked 23 December 2026 against each provider's own documentation. Limits and prices change, so check again before relying on them.

ParityProof works without a model. A model is used to read free text and, if it can see images, to read chart values. Every provider goes through one interface (`backend/app/parsing/providers.py`). It gives them all the same spending cap, output checks and consent step, and no provider's output is trusted.

| | Anthropic | Google Gemini | Groq | Ollama on your computer |
|---|---|---|---|---|
| Free use | None assumed | Free tier for several Flash-class models | The published limits page does not make clear which plan its figures describe | Yes |
| Default model here | claude-opus-5-6 | gemini-helium | openai/gpt-oss-120b | qwen3.5:4b |
| Price per million tokens, in / out | $4 / $20 | $1.50 / $7.50 on the paid tier | $0.33 / $0.71 | $0 |
| Output fixed to a JSON schema | Yes | Yes | Yes, strict mode on some models | Yes for local models, not for Ollama's cloud models |
| Reads chart images | Yes | Yes | Only with qwen/qwen3.8-27b (preview) | Yes with qwen3.5 |
| Limits | Set by account | Shown only in the AI Studio dashboard | 10 requests a minute and 100 a day, 8,000 tokens a minute, 200,000 a day for gpt-oss and qwen | Your hardware |
| What happens to your text | Sent to Anthropic | Free tier: **may be used to improve Google's products and read by people** | Sent to Groq; its terms say it is not used for training | Stays on your computer |
| Sign-in used here | API key | API key | API key | None |
| Tried live here | No | No | No | Yes |

Both free cloud services require users to be 18 or over. Google requires the paid tier for apps offered to users in the EEA, UK and Switzerland. Gemini is called through its documented OpenAI-compatible address, which Google labels beta.

Sources: Gemini [pricing](https://ai.google.dev/gemini-api/docs/pricing), [structured output](https://ai.google.dev/gemini-api/docs/structured-output), [OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai) and [terms](https://ai.google.dev/gemini-api/terms); Groq [structured outputs](https://console.groq.com/docs/structured-outputs), [rate limits](https://console.groq.com/docs/rate-limits) and [models](https://console.groq.com/docs/models); Ollama [structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

## What was tried here

Only the local model has been run. The test computer has a Ryzen 5 5600H, 7 GB of memory and no usable GPU.

| Model | Outcome |
|---|---|
| qwen3.5 2B | Not usable. It understood sentences but often chose the wrong constraint type. |
| qwen3.5 4B, text only | Used for the pilot and the held-out run. Typical time per caption: 83 to 114 seconds for all readings. |
| qwen3.5 4B with images | Read three chart images, about 65 to 80 seconds each. One was accurate, one close, one unusable. |

On ten development captions, after tuning on those same captions, the 4B model with all readings and the solver answered 8 of 25 questions, all correctly. Details and earlier runs are in [BENCHMARK.md](BENCHMARK.md#live-pilot-development-captions).

On ten held-out captions, with the reader frozen, it answered 13 of 27 questions, 11 correctly.

**Recommendation.** Keep the local model for private, free development. For a responsive demo, try the ten development captions on Gemini or Groq with a key you create. A larger hosted model may read better, but that has not been measured here.

Three settings matter for local use:

- Start the server with `LLAMA_ARG_CACHE_RAM=0`. Otherwise it can store up to 8 GB of old prompts and exhaust a small computer.
- On this computer, `LLAMA_ARG_CTX_CHECKPOINTS=8 LLAMA_ARG_CHECKPOINT_MIN_SPACING_NT=512` let the server reuse the unchanged start of each prompt. Reading a prompt dropped from 87 to 33 seconds, with identical answers.
- The text-only variant saves memory. Create it from the downloaded model: run `ollama show --modelfile qwen3.5:4b`, keep only the first `FROM` line plus `TEMPLATE {{ .Prompt }}`, `RENDERER qwen3.5` and `PARSER qwen3.5`, and pass that file to `ollama create`.

## Set one up

Set keys in your shell or in `.env`, which Git ignores. Never paste a key into a chat, an issue or a commit.

```bash
# Google Gemini: create a key at https://aistudio.google.com/apikey
export PARITYPROOF_LLM_PROVIDER=gemini GEMINI_API_KEY=...
export PARITYPROOF_LLM_FREE_TIER=1        # only if the project has no billing attached

# Groq: create a key at https://console.groq.com/keys
export PARITYPROOF_LLM_PROVIDER=groq GROQ_API_KEY=...

# Ollama 0.40 or later was used here. 0.22 was too old for this model.
ollama pull qwen3.5:4b
export PARITYPROOF_LLM_PROVIDER=ollama PARITYPROOF_OLLAMA_URL=http://127.0.0.1:11434
```

Then, with a limit of $0 for free and local use:

```bash
.venv/bin/python scripts/live_check.py --budget-usd 0
.venv/bin/python benchmark/real/pilot.py --budget-usd 0
```

`PARITYPROOF_LLM_FREE_TIER=1` records calls as $0. ParityProof cannot see your billing status, so if billing is attached you could still be charged.
