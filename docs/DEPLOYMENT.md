# Public deployment

**Nothing has been deployed.** These steps are for the owner to run. Hosting facts were read from the providers' own pages on 23 December 2026.

## Decide first

- **Keep the language model off** (`PARITYPROOF_LLM_PROVIDER=none`). There are no accounts or per-visitor limits, so any visitor could use up your quota or money. Show live AI in the video, or put the site behind a password.
- A local Ollama model does not come along to a hosted server.
- Everything else works without a key: examples, checking, interpretations, repairs, proof records and the benchmark page.

## Option A: a small server you control

Suited to a 2 GB, 2-CPU Linux server with Docker and a domain name pointing to it. Compose allows the app 2 GB, so leave some spare.

```bash
docker compose up --build -d          # listens on 127.0.0.1:8000 only
curl -f http://127.0.0.1:8000/api/health
```

Put [Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy) in front. It obtains the TLS certificate itself. `/etc/caddy/Caddyfile`:

```
parityproof.example.org {
    reverse_proxy 127.0.0.1:8000
}
```

Open only ports 80, 443 and SSH in the firewall. To add a password, use Caddy's `basic_auth`. Stock Caddy has no rate limiting. `PARITYPROOF_MAX_CONCURRENT_SOLVES` caps parallel solver work for everyone together, so one heavy visitor can still make others wait.

## Option B: Render

The included [`render.yaml`](../render.yaml) holds these settings. It has not been run on Render. By hand:

1. Create a web service from the repository's Dockerfile, or from an image you have pushed.
2. Set `PORT=8000`, because the container always listens on 8000.
3. Set the health check path to `/api/health`.
4. Leave the model settings empty.

TLS is included. The [free instance](https://render.com/docs/free) has 0.1 CPU and 512 MB, sleeps after 15 idle minutes and takes about a minute to wake. Solving will be slow there and may end as Unverified. Use a paid instance while judges are looking, or open the page a few minutes before.

## Option C: Hugging Face Spaces

Docker Spaces now [need a paid plan](https://huggingface.co/docs/hub/spaces-overview). Set `sdk: docker` and `app_port: 8000` in the Space's README. Share the direct `hf.space` address: the page on huggingface.co shows apps in a frame, and ParityProof refuses to be framed.

## After deploying

```bash
curl -f https://YOUR-ADDRESS/api/health       # language_model should be off
cd frontend && BASE_URL=https://YOUR-ADDRESS node demo/walkthrough.mjs --fast
```

The walkthrough stops at the first step that fails. Then check the site on a phone, and read [SECURITY.md](SECURITY.md) for what is not included.

## Before making the repository public

- Nothing has been committed yet. Look through `git status` before the first commit.
- `.env` and the downloaded VisText data are ignored by Git and must stay that way.
- The GitHub Actions workflow has never run on GitHub.
