# Changelog

## 1.2.0
### Quality
- Server rebuilt around injected dependencies (`Settings`, `PlanModel` protocol, `App`) so every part can be tested alone
- Security helpers moved to `airwise/security.py`
- Front end split into native ES modules (`public/js/`): `dom`, `plan`, `storage`, `api`, `form`, `render`, `main`
- Hygiene tests: unused imports, line length, docstrings, function size, no debug leftovers, no unsafe DOM sinks
- HTML form options and flags are tested against the server's `CHOICES` and `FLAGS`

### Fixes after an independent review
- Numbers such as `1e999` or `Infinity` in a request or model reply no longer cause a 500
- A client that stalls while sending its body now gets 408 instead of a logged traceback
- `AIRWISE_API_URL` must be https (http only for localhost), and redirects are refused so the key cannot be sent elsewhere
- A failed build after a failed example load no longer throws in the page
- The Docker health check follows `PORT`; the CI browser job waits for the server instead of sleeping
- "Worth knowing" is a real `<legend>`; the rent/own dropdown is labelled "Rent or own"

### Fixes after a second review
- A 4,300-digit integer in a request, or an absurdly nested or huge-number model reply, no longer causes a 500
- `HEAD` error responses carry no body, and protocol errors (such as an unknown method) carry the security headers
- `Content-Length` must be plain digits; a saved profile of the wrong shape no longer blanks the page
- Long place names wrap instead of scrolling sideways; focus returns to a sensible place after Stop, an error or Clear
- The demo notice stays after each pick; picks and filters are announced by name and count
- Example plan numbers corrected (heating, beef swap, bus/bike wording) and every item now shows its assumption
- The prompt no longer demands filler: fewer items are allowed, estimates are for the whole household, units and currency are local

### Fixes after a third review
- `/api/health` reports the version; a test keeps `__init__.py`, `pyproject.toml`, `package.json` and the changelog in step
- Shared facts (categories, form fields, location message, field lengths, the 20,000 kg ceiling) are named once in Python and checked against the JavaScript and HTML by tests
- Front end rejects saved items with a non-integer effort or an out-of-range saving, like the server does
- Both dark-mode blocks are contrast-tested; the example plan no longer contains text the server would rewrite
- Tests: honest rate-limit test on its own server, resettable fake model, one raw-socket helper, exact assertions, log-forging test
- Dependabot also watches npm; `make help` lists the targets; dead `head` plumbing removed

### Accessibility
- Inline field error with `aria-describedby`, `role="alert"` and focus on the field
- Chart is a real list with text equivalents; selected state shown with a checkmark, not colour alone
- 44px touch targets, `prefers-contrast` and `forced-colors` support, focus kept after re-render

### Efficiency
- Module preload hints so the split front end loads in parallel, not one file after another

### Security
- Removed an inline `style` attribute the CSP would have blocked; a test now forbids them

### Testing
- 145 Python tests, about 99% line coverage (`make coverage`)
- 40 JavaScript tests (fake DOM) and 20 browser checks: layout at 7 widths, keyboard, axe-style audit, live CSP-violation check
- CI runs Python 3.10 to 3.13, mypy, JavaScript tests and the browser checks

## 1.1.0
### Security
- Cross-site request checks, JSON-only content type, per-address rate limit that ignores spoofed headers by default
- Strict CSP (`default-src 'none'`), COOP, CORP, Permissions-Policy, X-Frame-Options, HSTS behind a trusted HTTPS proxy
- Prompt hardening: sanitized input, fenced data block, bounded model reply
- Socket timeouts, concurrency cap, bounded rate-limiter and cache memory, generic 500 responses
- Static file allow-list, dotfile and symlink escape protection, log-injection-safe logging

### Efficiency
- In-memory static file cache with gzip and ETag/304
- TTL cache for identical profiles, one retry on transient upstream failures
- Response size cap on upstream replies

### Quality
- Server split into modules, strict type checking with mypy
- 70 tests covering validation, prompt, model client, rate limit, cache, static files, security and the front end
- Accessibility: landmarks, skip link, live region, focus preserved across updates, validated saved state
- Docker image runs as a non-root user with a health check; CI, CodeQL, Dependabot, SECURITY.md, templates

## 1.0.0
- First release: profile form, Claude-generated plan, impact explanations, savings chart
