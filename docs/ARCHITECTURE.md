# Architecture

## Layers

Everything lives under `src/parkrun/`:

1. **Scraping (`api/scraper.py`, `api/scraper_runner.py`).** `fetch()` in `scraper.py` is the only place that makes HTTP requests. It checks the disk cache first, then rate-limits (`MIN_SECS_BETWEEN_QUERIES`, default 5 seconds, to be polite to parkrun), times out requests after `REQUEST_TIMEOUT_SECS` (default 5 seconds), and on connection/timeout/HTTP errors falls back to any stale cached copy. It is also memoised in-process with `@cache`. `scraper.py` fetches the events list (`images.parkrun.com/events.json`) and event results; `scraper_runner.py` fetches a runner's `/parkrunner/<n>/all/` page and parses it with BeautifulSoup into a `Runner`. Any new scraping must go through `fetch()`.
2. **Caching (`api/cache.py`).** Raw responses are stored under the platformdirs user cache dir (`~/.cache/parkrun/<type_name>/<file_name>` on Linux). An entry is stale if it was written before `most_recent_parkrun()`, which models when results are usually published (Saturdays, plus Christmas Day and New Year's Day). Entries fetched with `is_cache_valid_forever=True` (past event results) never expire. `CACHE_FORCE_VALID` / `CACHE_FORCE_INVALID` override this.
3. **Models (`models/`).** Value objects such as `Time`, `Position`, `AgeGrade`, `AgeCategory`, `PB`, `Event` and `Country`. `Runner` holds all of a runner's `RunnerResult`s and computes derived stats (streaks, tourism, consistency, re-index, p-index, ...) as `@cached_property`s.
4. **Outputs (`tables/`, `graphs/`, `maps/`).** Tables are printed with `texttable`, capped at `get_table_max_width()` characters wide; graphs use matplotlib. Each public entry point in these two has the signature `(runner_ids: list[int], start_date: date, end_date: date) -> None` and shows several runners side by side. Maps are drawn with folium on OpenStreetMap tiles and opened in the browser: `maps/render.py` has `map_events()`, which draws any events with a given colour and popup for each, optionally with a Voronoi diagram shading the area closest to each; entry points such as `maps/event_map.py` choose the events, colours, popups and an optional legend. With no parkrunner IDs, `prcli map` and `prcli londone_map` show no parkrunners rather than falling back to `.env`.

`cli.py` maps command names to those entry points in `command_funcs`; add a new table or graph there to expose it on `prcli`. `src/main.py` is an example script that calls the library directly and isn't part of the package.

## Settings

`src/parkrun/__init__.py` loads `.env` with `dotenv` on import and stores settings as module globals (`_TABLE_MAX_WIDTH`, `_CACHE_FORCE_VALID`, ...). `cli.py` overwrites these from command-line flags after import, so code must read them through the getters (`get_table_max_width()` etc.) at call time. Copying a value at import time silently ignores CLI overrides.

Logging goes to stderr and is filtered to the `parkrun` package and `__main__` loggers, so use `logging.getLogger(__name__)`.

## Development

### Environment and dependencies

Dependencies are managed with uv (see `README.md` for installing it). `uv sync` creates `.venv` and installs the package (editable), its dependencies and the `dev` dependency group (ruff, basedpyright, parameterized) at the versions in `uv.lock`.

- Add or remove dependencies with `uv add` / `uv remove` (`--dev` for the dev group). They update `pyproject.toml` and `uv.lock` together, so commit both.
- Upgrade the locked versions with `uv lock --upgrade`, then `uv sync`.

Run commands in the environment in any of these ways:

- Activate it with `source .venv/bin/activate` and run commands as shown below. This is handy for running `prcli` repeatedly.
- Prefix each command with `uv run`, e.g. `uv run ruff check`. Nothing needs activating, so this suits scripts and CI.
- Run the tools in `.venv/bin` directly, e.g. `.venv/bin/ruff check`. This needs neither activation nor uv, so agents use it (see `AGENTS.md`).

basedpyright finds `.venv` in the project root by itself and resolves imports from it, so `.venv/bin/basedpyright` works without activating the environment.

### Tests and checks

Run all three after every change and before committing. They should all pass with no errors.

```bash
python src/tests.py              # tests: all of them
python src/tests.py TestStreaks  # tests: one class (or TestStreaks.<method>)
ruff check                       # lint (add --fix to apply safe automatic fixes)
basedpyright                     # type check
```

`src/tests.py` uses `unittest` with `parameterized`. Tests build model objects directly and never hit the network. ruff and basedpyright are configured in `pyproject.toml`. Neither runs any code, so they are safe to run at any time.

## Files

- `src/main.py`: Example program using the `parkrun` package and the parkrunners in `.env`; edit as desired.
- `src/tests.py`: Unit tests for tricky functions.
- `src/parkrun/`: The package
    - `cli.py`: Command-line interface (`prcli`).
    - `api/`:
        - `cache.py`: `check_cache` / `write_cache` and the cache-expiry logic described above.
        - `parkrun_exception.py`: Custom exception.
        - `scraper.py`: Fetches and parses pages on the parkrun website, caching results.
        - `scraper_runner.py`: Fetches and parses runner pages.
        - `utils.py`: Utility functions used by the rest of the package.
    - `graphs/`:
        - `activity.py`: Number of parkruns each parkrunner did each month.
        - `age_grades.py`: Age grades of parkrunners.
        - `times.py`: Finish times of parkrunners.
        - `utils.py`: Shared graph helpers, including a line graph of any value from each parkrunner's results over time.
    - `maps/`:
        - `browser.py`: Serves a map page once from localhost, since OpenStreetMap tiles don't load from `file://`.
        - `event_map.py`: Map of all parkrun events in the world, coloured by which of several parkrunners have done them, with who did each and how many times.
        - `londone_map.py`: Map of the LonDone, LonDone+ and LonDone++ achievement events, green if a parkrunner has done them and otherwise coloured by list.
        - `latest_update_map.py`: Map of the events the parkrunners in the latest update table did, coloured by who did each.
        - `next_event_map.py`: Map of the events in `tables/achievements/next_event.py`: the new events, with their distance and what they'd achieve.
        - `render.py`: Draws events on a folium map and shows it in the browser.
        - `voronoi.py`: Spherical Voronoi diagram of events, as a map layer.
    - `models/`:
        - `age_category.py`: Age category of a parkrunner at a fixed time.
        - `age_grade.py`: Age grade of a run.
        - `country.py` / `country_collection.py`: A country with parkruns / many of them.
        - `event.py` / `event_collection.py`: A parkrun event / many of them.
        - `origin.py`: A place to measure distances to events from: an event or coordinates.
        - `event_result.py`: Finishers and volunteers of a single event on a single date.
        - `event_runner_result.py`: A single finisher's result at a single event on a single date.
        - `pb.py`: Whether a run is a personal best.
        - `position.py`: Finish position of a run.
        - `runner_result.py`: A run.
        - `runner.py`: A runner with their number, name and all their runs.
        - `time.py`: A finish time or any other parkrun-related time, e.g. total/average.
    - `tables/`:
        - `achievements/`:
            - `__init__.py`: Side-by-side achievement progress. Achievements ticked off just by doing locations are defined by a function from an event to the part it achieves, so `next_event` can also ask what a new event would achieve.
            - `next_event.py`: The nearest events a parkrunner hasn't done and the location achievement progress each would make, optionally only towards some achievements (`--achievement`) or some parts of one (`--part`), then a map. Distances are from `--origin`/`ORIGIN`, defaulting to their most common location. Each achievement from the parkrunner's point of view is a `RunnerAchievement`, which says which part each new event would tick next, including the Periodic Table element and the moves it causes.
            - `periodic_table.py`: The Periodic Table achievement: matching chemical element symbols to locations that can spell them, and which new locations would add an element.
        - `common_run_comparison.py`: Side-by-side comparison of runs parkrunners did together.
        - `latest_update.py`: Summary of each parkrunner's result at the most recent parkrun between the given dates, then a map of where they went (`maps/latest_update_map.py`).
        - `most_common.py`: A property of each parkrunner's runs, sorted by how often it occurred.
        - `pb_progress.py`: Each time each parkrunner improved their PB.
        - `runner_stats.py`: Statistics about parkrunners side by side.
        - `table_printer.py`: Wrapper around `texttable` to print a table either a row at a time as rows are added or all at once at the end, with column widths given as fixed widths or percentages of the remaining width.
