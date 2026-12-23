# Security and responsible AI

| Risk | Handling |
|---|---|
| Code execution from text or model output | No `eval`, `exec` or generated code. Only 17 allowlisted constraint classes reach the solver. |
| Prompt injection | Text is sent as data, output must fit a fixed schema, and quotes, names and numbers are checked against the source text. Uncovered text blocks a verdict, and a person must confirm. |
| Model bias toward the chart | Source values are withheld when parsing text. |
| Edited readings | The server re-checks every span and category, restores dropped sentences, and relabels changed constraints as user-made. |
| Malicious images | Type is detected from content, SVG is refused, size and pixel counts are capped, and the image is re-encoded in memory. |
| Oversized or slow input | Limits on body size, text length, categories, tasks and solver time, plus a cap on concurrent solves. |
| Script or formula injection in exports | HTML is escaped. CSV cells starting with `=`, `+`, `-` or `@` are prefixed. |
| Unexpected model cost | Optional spending cap. The worst-case cost of each call is held before sending, across parallel requests. Calls that may have been billed without a usage report stay charged. Set `PARITYPROOF_LLM_LEDGER` to a file to keep the total across restarts; Docker does this by default. The cap uses prices recorded in the code, so also set a limit with the provider. Malformed output is requested again once, and refusals never are. |
| Records of model use | Logs hold model name, token counts and cost, never prompts, output or keys. The output cache is off by default because it holds text derived from user input. |
| Data leaving the server | Nothing is sent externally unless a provider is configured and the user consents to that request. The consent text names the provider. For Gemini it adds that free-tier text may be used by Google and read by people. |
| Provider access | Documented endpoints with the owner's API key only. Redirects are not followed. Keys are read from the environment and never logged. |
| Browser attacks | Content Security Policy, no framing, `nosniff`, no cookies or accounts. |
| Container | Non-root, read-only filesystem, no capabilities, bound to localhost by default. |

## Known advisory

`pip-audit` reports one advisory: [CVE-2026-137940](https://openadvisories.org/vuln/CVE-2026-137940) in Pillow 13.0.0 (moderate). `ImageMath` can crash on a crafted TIFF. The advisory names 13.1.0 as the fix, but on 23 December 2026 neither [PyPI](https://pypi.org/project/pillow/) nor the project's release page offered it, so there was nothing to upgrade to. ParityProof never uses `ImageMath` and refuses TIFF before decoding. When 13.1.0 appears, change the pin in `backend/requirements.txt` and rerun the tests.

## Not included

Authentication, TLS and per-client rate limiting. Add them at a reverse proxy before any public deployment, and keep the language model off on an open site. See [DEPLOYMENT.md](DEPLOYMENT.md).

ParityProof never reports a confidence score or a compliance badge. Automated checks do not replace testing with disabled people.
