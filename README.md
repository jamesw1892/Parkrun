# Parkrun

Objective: to scrape the Parkrun API (or website since the API has been deprecated for years) to get info and use to show stats and graphs.

## Demo

This mainly uses Darren WOOD (parkrunner number 490) because he was the first parkrunner to run 1000 parkruns. These outputs were created 2026-12-01.

### Runner Stats

```text
$ prcli stats darren_wood
Runner stats from all time
+----------------------------+--------------------------------------------------------------------------------------------------------+
|         Parkrunner         |                                       Darren WOOD (490) VM40-45                                        |
+============================+========================================================================================================+
| Num Runs                   | 1026                                                                                                   |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Total Run Time             | 16 days, 12:30:19                                                                                      |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Average Run Time           | 23:11                                                                                                  |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| First Run                  | 2004-10-09 Bushy Park: 10th, 24:15, 53.20%                                                             |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Latest Run                 | 2026-11-28 Nonsuch: 440th, 29:27, 47.76%                                                               |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Best Time                  | 17:58 (2007-11-03 Bushy Park)                                                                          |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Best Age Grade             | 72.39% (2025-03-01 Bromley when VM40-44)                                                               |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Best Position              | 1st (2012-01-14 Hanley of 45; 2016-02-06 Durham NC of 32; 2025-02-15 Delaware and Raritan Canal of 49) |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Most Runs In A Year        | 55 (2016)                                                                                              |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Most Runs At A Location    | 401 (Frimley Lodge)                                                                                    |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Most Runs In A Country     | 1008 (UK)                                                                                              |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Countries Visited          | 11                                                                                                     |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Number of Unique Locations | 124                                                                                                    |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Tourism Percentage         | 12.09%                                                                                                 |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Consistency                | 88.75%                                                                                                 |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| International Percentage   | 1.75%                                                                                                  |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Runs so far in 2026 (/49)  | 47                                                                                                     |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Streak                     | 27 (2026-05-30 - 2026-11-28)                                                                           |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Floating Streak            | 63 (2007-02-10 - 2008-04-05)                                                                           |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Tourist Streak             | 0                                                                                                      |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Tourist Streak 2           | 1 (2026-11-28)                                                                                         |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Floating Tourist Streak    | 6 (2021-07-24 - 2021-08-28)                                                                            |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Floating Tourist Streak 2  | 17 (2020-02-22 - 2021-10-16)                                                                           |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| Re-Index                   | 33                                                                                                     |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| P-Index                    | 10                                                                                                     |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| C-Index                    | 2                                                                                                      |
+----------------------------+--------------------------------------------------------------------------------------------------------+
| PC-Index                   | 1                                                                                                      |
+----------------------------+--------------------------------------------------------------------------------------------------------+
```

### World map of parkruns with Voronoi

```text
$ prcli map
```

![](img/World%20Map%20Parkruns%20Voronoi.png)

### World map of parkruns done by Darren WOOD

```text
$ prcli map darren_wood
```

![](img/World%20Map%20Parkruns%20Voronoi%20Darren%20WOOD.png)

![](img/Local%20Map%20Parkruns%20Voronoi%20Darren%20WOOD.png)

### Map of LonDone, LonDone+ and LonDone++ parkruns

```text
$ prcli londone_map
```

![](img/LonDone%20Map.png)

### Map of LonDone, LonDone+ and LonDone++ parkruns done by Darren WOOD

```text
$ prcli londone_map darren_wood
```

![](img/LonDone%20Map%20Darren%20WOOD.png)

## Installation

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). Then from the root directory of the repo run `uv sync` to create a virtual environment in `.venv/` and install the package and the locked dependencies into it.

Then either:

- activate the environment with `source .venv/bin/activate`, after which `prcli` and `python` use it directly, or
- prefix commands with `uv run`, e.g. `uv run prcli`, which uses the environment without activating it.

The commands below assume the environment is activated.

Without uv, `pip install .` into a virtual environment also works, but doesn't use the locked dependency versions.

For development (tests, lint, type check, adding dependencies), see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#development).

## Usage

### Command-Line Interface

Run `prcli` (same as running `python src/parkrun/cli.py`). It takes command-line arguments and has help text.

You can use the names (case in-sensitive) in the `.env` file that you may have created as below to use their numbers, e.g.:

```bash
prcli stats me
```

### Editing Main.py to call library

1. Copy the file `.env.example` and name the copy `.env`.
2. Edit it to include the parkrun numbers you're interested in (numbers can be found on barcodes, results emails and online at https://www.parkrun.org.uk/). It is often displayed following an 'A' but don't include the 'A' in the `.env` file. Also adjust other settings stored in `.env` as desired.
3. Edit `src/main.py` to change which parkrunner(s) to act on and the start and end dates for graphs.
4. Uncomment the graph or stat function you want to run and comment the rest out.
5. Run `python src/main.py`.

## Configuration

Settings are read from `.env` (copy `.env.example`) and most can be overridden with `prcli` flags:

| Setting | Default | Meaning |
|---|---|---|
| `PARKRUNNER_<NAME>` | | Parkrun number of a parkrunner of interest, usable as `<name>` on the command line |
| `TABLE_MAX_WIDTH` | 180 | Maximum width of printed tables in characters |
| `CACHE_FORCE_VALID` | false | Use cached pages even if they may be out of date |
| `CACHE_FORCE_INVALID` | false | Re-fetch pages even if the cache is up to date |
| `MIN_SECS_BETWEEN_QUERIES` | 5 | Minimum seconds between requests to the parkrun website |
| `REQUEST_TIMEOUT_SECS` | 5 | Seconds to wait for the parkrun website to connect or send data before falling back to the cache |
| `MIN_LOG_LEVEL` | WARNING | Minimum level of log messages to show |
| `ORIGIN` | | Where `next_event` measures distances from: an event name or `lat,long`. Defaults to the parkrunner's most common location |

## How it works

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the code is structured, how caching works and how to run the tests.
