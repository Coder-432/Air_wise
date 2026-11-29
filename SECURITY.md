# Security policy

## Reporting a vulnerability

Please report security issues privately through GitHub's "Report a vulnerability" button on the Security tab, not in a public issue. Include steps to reproduce and the version (`airwise/__init__.py`). You can expect an acknowledgement within a few days.

## Supported versions

Only the latest release on `main` receives fixes.

## What the project defends against

| Threat | Defence |
|---|---|
| Stolen API key | The key lives only in the server environment. It is never sent to the browser, logged, or included in error messages. |
| Cross-site abuse of your key (CSRF) | `POST /api/plan` requires `Content-Type: application/json`, rejects cross-site `Sec-Fetch-Site` values and any `Origin` that does not match `Host` or `AIRWISE_ALLOWED_ORIGINS`. No CORS headers are sent. |
| Cost abuse | Per-address rate limit, a cap on concurrent model calls, a 16 KB body limit, a 15 s socket timeout, and a TTL cache so identical requests are not paid for twice. |
| Prompt injection | User text is length-limited, stripped of control and bidi characters and angle brackets, and placed in a fenced data block that the prompt says to treat as data. The reply is validated and coerced, so an injected reply can change wording but not the shape of the page. |
| Cross-site scripting | Strict Content-Security-Policy (`default-src 'none'`, scripts from self only, no inline code). The front end renders all server text with `textContent`. A test fails if `innerHTML`, `eval` or inline handlers appear. |
| Path traversal and file disclosure | Static files are served from an allow-list of extensions below `public/`, dotfiles and symlinks that leave the folder are refused. |
| Slow-client resource exhaustion | Socket timeout, cap on concurrent model calls, 408 for stalled uploads, bounded memory for the rate limiter and cache. |
| Clickjacking, MIME sniffing, leakage | `X-Frame-Options`, `frame-ancestors 'none'`, `nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP and CORP. HSTS is sent when the server runs behind a trusted HTTPS proxy. |

## Deployment notes

- Serve over HTTPS (a reverse proxy such as Caddy or nginx) when exposing the app publicly.
- Behind a proxy, set `AIRWISE_TRUST_PROXY=true` only if the proxy appends `X-Forwarded-For`, and add `AIRWISE_ALLOWED_ORIGINS` if the proxy changes the `Host` header.
- The rate limiter and cache are in memory and per process. For several replicas, also limit at the proxy.
- Plans are generated from what people type. Do not log request bodies, and tell users that their inputs are sent to the model provider.
- There are no runtime dependencies, so there is no third-party package supply chain to audit. CI runs CodeQL and Dependabot covers GitHub Actions and the base image.
