.PHONY: help run test coverage jstest typecheck check e2e docker
help:       ## list the targets
	@grep -E '^[a-z0-9]+:.*##' Makefile | sed 's/:.*##/ -/'
run:        ## start the server (demo mode without ANTHROPIC_API_KEY)
	python3 server.py
test:       ## run the unit and integration tests
	python3 -W error::ResourceWarning -m unittest discover -s . -p "test_*.py" -t . -v
typecheck:  ## strict type check (needs: pip install mypy)
	python3 -m mypy
coverage:   ## line coverage of the Python code (standard library only)
	python3 scripts/coverage.py
jstest:     ## run the JavaScript unit tests (Node 22)
	npm test
e2e:        ## browser checks against a running server (needs Playwright)
	npm run e2e
check: test jstest typecheck  ## everything CI runs without a browser
docker:     ## build the container image
	docker build -t airwise .
