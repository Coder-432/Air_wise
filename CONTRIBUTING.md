# Contributing

Airwise has no runtime dependencies, so setup is just Python 3.10 or newer.

```bash
make check        # Python tests, JavaScript tests, strict type check (pip install mypy)
make run          # run locally in demo mode
```

Guidelines:

- Keep the server standard-library only unless a dependency clearly earns its place.
- Keep `mypy --strict` clean and add type hints to new code.
- Anything from the browser or the model is untrusted. Validate it in `airwise/validate.py`, and render text in the front end with `textContent`, never `innerHTML`.
- Changes to the prompt in `airwise/prompt.py` should keep the JSON shape in sync with `normalize_plan` and the cards in `public/js/render.js`.
- Colors come from the tokens at the top of `public/styles.css`. Add a token before adding a literal color.
- Add or update a test for behavior you change. `npm test` runs the JavaScript unit tests, and `npm run e2e` (Playwright, server running) runs the browser and accessibility checks.
