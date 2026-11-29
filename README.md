# Airwise

![Tests: Python, JavaScript, browser](https://img.shields.io/badge/tests-Python%20%C2%B7%20JS%20%C2%B7%20browser-brightgreen)
![Types: mypy strict](https://img.shields.io/badge/types-mypy%20strict-blue)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: none](https://img.shields.io/badge/runtime%20dependencies-none-brightgreen)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

A GenAI assistant that turns where and how you live into a personal plan: **low-emission daily routines**, **indoor air quality fixes** and **greener swaps**. Every suggestion explains its direct impact: what changes, what that does, how big it is, and what the estimate assumes.

![Airwise screenshot](docs/screenshot.png)

## Contents

[What it does](#what-it-does) · [Quick start](#quick-start) · [Configuration](#configuration) · [How it works](#how-it-works) · [API](#api) · [Security](#security) · [Efficiency](#efficiency) · [Testing](#testing) · [Deploying](#deploying) · [Limits](#limits-to-know-about) · [FAQ](#faq) · [Review guide](#review-guide)

## What it does

You describe your setup: city, home type, heating and cooking, how you get around, food, health and home factors (asthma, pets, damp, a busy road) and budget. A Claude model returns a plan of up to 11 actions:

- **4 daily routines**, such as shifting commute days or turning the thermostat down.
- **4 indoor air actions**, such as using the extractor with a gas hob, ventilation timing and humidity control.
- **3 swaps**, such as laundry and household product changes.

(The offline demo plan is a shorter example with 8 actions.)

Each action card shows the steps, effort and cost, then a **Direct impact** box:

- **What changes**: the physical change in plain words.
- **What it does**: the effect on emissions or on the air you breathe, with a number.
- An estimated kg CO₂e saved per year and the assumption behind it.

Add actions to your plan and the page totals your yearly savings (also shown as km of petrol driving avoided) and charts where they come from. Your last plan is saved in your browser only, and one button clears it.

## Quick start

Requirements: Python 3.10 or newer. There is nothing to install.

```bash
git clone <your-repository-url> airwise
cd airwise
python3 server.py
```

Open http://127.0.0.1:8000. Without an API key the app runs in **demo mode** and returns a built-in example plan, so you can explore the interface right away.

To generate real plans, set an Anthropic API key before starting:

```bash
export ANTHROPIC_API_KEY=your-key
python server.py
```

With Docker:

```bash
docker build -t airwise .
docker run --rm -p 8000:8000 -e ANTHROPIC_API_KEY=your-key airwise
```

Or use the Makefile: `make run`, `make test`, `make check`.

## Configuration

All settings are environment variables (see [`.env.example`](.env.example)). Invalid values stop the server at startup with a clear message.

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | empty | Enables live generation. Empty means demo mode. |
| `AIRWISE_MODEL` | `claude-sonnet-5-5` | Model used for plans. |
| `AIRWISE_API_URL` | Anthropic Messages API | Override the endpoint, for a proxy or a local test stub. Must be `https://` (`http://` only for localhost); redirects are refused. |
| `HOST` | `127.0.0.1` | Bind address. Use `0.0.0.0` in a container. |
| `PORT` | `8000` | Port. |
| `AIRWISE_RATE_PER_MIN` | `10` | Plan requests allowed per client address per minute. |
| `AIRWISE_MAX_CONCURRENT` | `4` | Model calls allowed at once. Extra requests get `503`. |
| `AIRWISE_CACHE_TTL` | `600` | Seconds an identical profile reuses its plan. `0` turns the cache off. |
| `AIRWISE_TRUST_PROXY` | `false` | Take the client address from the last `X-Forwarded-For` entry. Only behind a proxy you control. |
| `AIRWISE_ALLOWED_ORIGINS` | empty | Extra allowed browser origins, comma separated. Needed if a proxy changes the `Host` header. |

## How it works

```
browser (public/)  ->  POST /api/plan  ->  airwise/app.py  ->  Anthropic Messages API
 form + cards           profile JSON        checks, cache,       one prompt, JSON reply
                                            prompt, normalize
```

| File | Role |
|---|---|
| `server.py` | Entry point: reads settings, starts the server. |
| `airwise/app.py` | `App` (shared state) and `Handler` (routing, request checks, the plan endpoint). |
| `airwise/security.py` | Security headers, same-origin check, client key, gzip negotiation. |
| `airwise/validate.py` | Validates the profile in and coerces the model reply out. |
| `airwise/prompt.py` | Builds the instruction sent to the model. |
| `airwise/llm.py` | Anthropic Messages API client (standard library, one retry on transient errors). |
| `airwise/static.py` | Allow-listed static files with in-memory cache, gzip and ETag. |
| `airwise/ratelimit.py` | Sliding-window rate limiter and TTL cache. |
| `airwise/config.py` | Environment settings with validation. |
| `public/index.html`, `styles.css` | Page and styles (palette tokens, light and dark). |
| `public/js/` | Native ES modules: `plan` (pure logic), `render` (DOM views), `form`, `api`, `storage`, `dom`, `main` (controller). |
| `public/example.json` | The demo plan served when no API key is set. |

The prompt tells the model to tailor advice to the place and season, give conservative numbers with their assumptions, never invent live readings, and avoid medical advice. The person's details sit in a fenced data block that the prompt says to treat as data.

## API

`POST /api/plan` with `Content-Type: application/json`:

```json
{"loc": "Leeds, UK", "home": "Flat / apartment", "tenure": "Rent", "heat": "Gas boiler",
 "cook": "Gas hob", "commute": "Petrol or diesel car", "dist": 12, "days": 5,
 "diet": "Some meat", "people": 2, "flags": ["asthma or allergies"],
 "budget": "Low (under about 50)", "extra": ""}
```

Returns `{"plan": {"headline", "context", "items": [...]}, "demo": false, "cached": false}`.

| Status | Meaning |
|---|---|
| 200 | Plan returned. `demo` is true when no API key is set. |
| 400 | Invalid JSON or profile. |
| 403 | Cross-site request refused. |
| 404 | Unknown path. |
| 405 | Wrong method (`GET /api/plan`, `PUT`, `DELETE`). `Allow` lists the right ones. |
| 408 | The request body stalled for more than 15 seconds. |
| 411 | `Content-Length` missing or not a plain number. |
| 413 | Body empty or larger than 16 KB. |
| 415 | Content type is not JSON. |
| 429 | Rate limit hit. `Retry-After: 60`. |
| 502 | The model call failed or replied in an unusable shape. |
| 500 | Unexpected server error. The message is generic and nothing internal is shown. |
| 503 | Too many model calls in flight. `Retry-After: 5`. |

`GET /api/health` returns `{"ok": true, "version": "...", "demo": bool, "model": "..."}`.

## Security

The full threat table is in [SECURITY.md](SECURITY.md). In short:

- **The API key never leaves the server.** It is not logged, not in errors and not in the page.
- **Cross-site abuse is blocked.** JSON content type is required, cross-site `Sec-Fetch-Site` and mismatched `Origin` are refused, and no CORS headers are sent.
- **Cost is bounded.** Rate limit per address, a cap on concurrent model calls, a 16 KB body limit, a 15 s socket timeout and a plan cache.
- **Untrusted input everywhere.** The profile is allow-listed, clamped and stripped of control characters and angle brackets. The model reply is coerced into a fixed shape with capped lengths and counts.
- **Strict CSP** with `default-src 'none'`, scripts from self only and no inline code, plus `nosniff`, frame denial, `no-referrer`, a restrictive `Permissions-Policy`, COOP and CORP.
- **Safe rendering.** All server text is written with `textContent`. A test fails if `innerHTML`, `eval` or inline handlers appear.
- **Safe files.** Static serving is limited to an extension allow-list below `public/`, with dotfile and symlink-escape protection.
- **Generic errors.** Unexpected failures return a plain message and log details server-side only.
- **No dependencies**, so no third-party supply chain. CodeQL runs in CI and Dependabot watches the Actions, Docker and npm dependencies.

## Efficiency

- Static files are read once, kept in memory, gzipped (CSS shrinks about 70%) and revalidated with ETag and `304`.
- Identical profiles reuse the last plan for `AIRWISE_CACHE_TTL` seconds, so repeat clicks do not call the model again.
- Transient upstream failures get one retry with jitter. Upstream replies are size-capped.
- Model calls are capped by a concurrency limit, idle connections time out, and rate-limiter and cache memory are bounded.
- The page is one HTML file, one stylesheet and a few small native modules (preloaded), with no framework or build step.

## Testing

```bash
make coverage       # line coverage of the Python code (about 99%; every line except one fallback and the `__main__` guard)
make check          # Python tests, JavaScript tests, strict type check
npm test           # JavaScript unit tests (Node 22)
npm run e2e        # browser checks (needs Playwright and a running server)
python -m unittest discover -s . -p "test_*.py" -t . -v
```

145 Python tests, 40 JavaScript tests and 20 browser checks cover validation and sanitizing, the prompt contract, the model client (retries, errors, size limits), the rate limiter and cache, static file safety (traversal, dotfiles, symlinks, gzip, ETag), every API status code, cross-site refusal, concurrency, caching, header checks, and the front end's CSP compatibility, accessibility basics and WCAG AA colour contrast in both themes. The model is replaced by test doubles, so no network or API key is needed. The code passes `mypy --strict`, and hygiene tests fail the build on unused imports, long lines, missing docstrings and unsafe DOM sinks.

## Deploying

- Put it behind HTTPS (Caddy, nginx or a platform router). Set `AIRWISE_TRUST_PROXY=true` only if the proxy appends `X-Forwarded-For`, and set `AIRWISE_ALLOWED_ORIGINS=https://your.domain` if the proxy rewrites `Host`.
- The container runs as a non-root user and has a health check on `/api/health`.
- The rate limiter and cache are per process. With several replicas, also rate limit at the proxy.
- Treat people's inputs as personal data: they are sent to the model provider. Do not log request bodies.

## Limits to know about

- The model cannot look anything up. Local advice reflects what is typical for the place and season, not live air quality, weather or tariffs. Check a live air-quality source before relying on window timing.
- CO₂e figures are estimates from typical emission factors, shown with their assumptions. They are not measurements of your home.
- Airwise gives general good practice, not medical advice. For symptoms, talk to a clinician.

## FAQ

**Can I use a different model?** Set `AIRWISE_MODEL`. The prompt asks for strict JSON and the server validates it, so a model that follows the format will work.

**Why no framework or packages?** The app is small, and standard-library code keeps it easy to audit, run and deploy.

**Why does demo mode show the same plan?** Demo mode returns the bundled example so the interface works without a key. Set `ANTHROPIC_API_KEY` for personal plans.

**Where is my data stored?** The last plan and your picks are in your browser's local storage. The server keeps plans in memory for `AIRWISE_CACHE_TTL` seconds and nothing on disk.

## Review guide

Where to look, and how to check each claim yourself.

| Area | Evidence | Check it |
|---|---|---|
| Problem fit | `airwise/prompt.py`, `public/example.json` | `python3 server.py`, open the page, press Build |
| Code quality | `airwise/` (one job per module), `public/js/` (pure logic apart from DOM code), `tests/test_hygiene.py` | `make check` |
| Efficiency | gzip, ETag/304, plan cache, preloaded modules (`airwise/static.py`, `airwise/ratelimit.py`) | `curl -sI -H 'Accept-Encoding: gzip' localhost:8000/styles.css` |
| Tests | 145 Python, 40 JavaScript, 20 browser checks, about 99% line coverage | `make check`, `make coverage`, `make e2e` |
| Security | `airwise/security.py`, `airwise/validate.py`, `SECURITY.md` threat table | `tests/test_security.py`, `tests/test_server.py` |
| Accessibility | `public/index.html`, `public/styles.css`, `tests/test_contrast.py`, `scripts/e2e.cjs` | `make e2e` (keyboard, focus, layout at 7 widths, contrast) |

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md). Changes: [CHANGELOG.md](CHANGELOG.md).

## License

MIT, see [LICENSE](LICENSE).
