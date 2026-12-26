# AGENTS.md

Scrapes the parkrun website and prints stat tables / shows graphs about parkrunners' results. Read `docs/ARCHITECTURE.md` before making structural changes.

## Rules

- Never make requests to the parkrun website (or `images.parkrun.com`) yourself, e.g. with curl or WebFetch.
- Always ask before running `prcli`, `src/main.py` or any other code that calls the package, including fetching the events list, since it may hit the parkrun website or use real parkrunners' data. Unit tests, ruff and basedpyright are fine to run without asking.
- Never run code on real parkrunners' data, e.g. the runners in `.env` or `__main__` blocks that fetch runner results, and don't save anything derived from it. Test with made-up data instead (fake results / location names) that doesn't touch the network or cache. If a real-data run seems necessary, ask the user to run it themselves.
- Don't read `.env`; it holds personal parkrunner numbers. `.env.example` shows its format.
- Don't read the cache directory (`platformdirs` `user_cache_dir("parkrun")`, see `api/cache.py`); it contains real parkrunners' results.
- Any new scraping must go through `fetch()` in `api/scraper.py` so it is cached and rate-limited.
- Read settings via the getters in `parkrun/__init__.py` at call time, never at import (see `docs/ARCHITECTURE.md`).
- When adding, moving, renaming or deleting a file, update the Files list in `docs/ARCHITECTURE.md` to match.

## Tests and checks

After changing code, run all three and fix any errors before finishing. See "Development" in `docs/ARCHITECTURE.md` for details.

- Tests: `.venv/bin/python src/tests.py` (one class: `.venv/bin/python src/tests.py <class>`)
- Lint: `.venv/bin/ruff check`
- Type check: `.venv/bin/basedpyright`

Run the tools in `.venv` directly like this. Don't run `uv`, and don't activate `.venv`, since activation doesn't carry between shell commands. The user manages the environment with uv. If `.venv` is missing or out of date with `uv.lock`, ask them to run `uv sync`. Don't add, remove or upgrade dependencies without asking.
