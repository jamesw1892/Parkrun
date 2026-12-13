"""
Parse command-line arguments to display the table or graph of choice with the
parkrunners of choice.
"""

import argparse
import datetime
import logging
from collections.abc import Callable

import parkrun
from parkrun.graphs.activity import activity_graph
from parkrun.graphs.age_grades import age_grade_graph
from parkrun.graphs.times import time_graph
from parkrun.maps.event_map import event_map
from parkrun.maps.londone_map import londone_map
from parkrun.tables.achievements import achievements
from parkrun.tables.achievements.next_event import next_event
from parkrun.tables.common_run_comparison import common_run_comparison
from parkrun.tables.latest_update import latest_update
from parkrun.tables.most_common import (
    most_common_country,
    most_common_location,
    most_common_location_initial,
    most_common_month,
    most_common_time_seconds,
    most_common_year,
)
from parkrun.tables.pb_progress import pb_progress
from parkrun.tables.runner_stats import runner_stats

command_funcs: dict[str, Callable[[list[int], datetime.date, datetime.date], None]] = {
    "activity": activity_graph,
    "age_grades": age_grade_graph,
    "times": time_graph,
    "map": event_map,
    "londone_map": londone_map,
    "achievements": achievements,
    "next_event": next_event,
    "compare": common_run_comparison,
    "latest": latest_update,
    "most_common_location": most_common_location,
    "most_common_location_initial": most_common_location_initial,
    "most_common_month": most_common_month,
    "most_common_time_seconds": most_common_time_seconds,
    "most_common_year": most_common_year,
    "most_common_country": most_common_country,
    "pb_progress": pb_progress,
    "stats": runner_stats,
}

# Commands that show no parkrunners when none are given, rather than those in env
MAPS_WITHOUT_ENV_DEFAULT: set[str] = {"map", "londone_map"}

def cli():

    parser = argparse.ArgumentParser(
        description="Print statistic tables or show graphs or maps about parkrun results. The first positional argument must be the table, graph or map to show and all subsequent positional arguments must be the parkrunners to show, as integer parkrunner IDs or names from the environment variables. If no parkrunner IDs are given, use all environment variables starting with PARKRUNNER_ (e.g. those in the .env file), except for map and londone_map which then show no parkrunners (londone_map takes at most one)."
    )

    parser.add_argument("command", choices=command_funcs.keys(), help="The table, graph or map to show")
    parser.add_argument("runner", type=lambda arg: int(arg) if arg.isnumeric() else arg, nargs="*", help="Parkrunners to analyse. If none are given, use all environment variables starting with PARKRUNNER_ (e.g. those in the .env file), except for map and londone_map which then show no parkrunners (londone_map takes at most one). For each integer, use that as the parkrunner's ID. For each string, use the environment variable PARKRUNNER_<argument>.")
    parser.add_argument("-s", "--start", type=datetime.date.fromisoformat, nargs="?", default=datetime.date.min, help="Date to start from, in any format accepted by datetime.date.fromisoformat, defaulting to forever")
    parser.add_argument("-e", "--end", type=datetime.date.fromisoformat, nargs="?", default=datetime.date.max, help="Date to end at, in any format accepted by datetime.date.fromisoformat, defaulting to forever")
    parser.add_argument("--cache-force-valid", action=argparse.BooleanOptionalAction, help="Force existing cache to be used even if out of date. This overrides the CACHE_FORCE_VALID environment variable, if it was set. This can be useful if you know it's up to date, but the current time is in the window where it's not certain results have come out yet so keeps refreshing.")
    parser.add_argument("--cache-force-invalid", action=argparse.BooleanOptionalAction, help="Force cache to be updated even if existing up to date cache exists. This overrides the CACHE_FORCE_INVALID environment variable, if it was set. This can be useful if results came out outside the window where it thinks they should have.")
    parser.add_argument("--table-max-width", type=int, help="The maximum number of characters wide that tables to be printed should be so they fit in your terminal. This overrides the TABLE_MAX_WIDTH environment variable, if it was set.")
    parser.add_argument("--min-secs-between-queries", type=int, help="The minimum number of seconds between queries to the parkrun website to not overwhelm the website. This overrides the MIN_SECS_BETWEEN_QUERIES environment variable, if it was set. Defaults to 5.")
    parser.add_argument("--request-timeout-secs", type=float, help="The number of seconds to wait for the parkrun website to connect or send data before giving up and falling back to any old cache. This overrides the REQUEST_TIMEOUT_SECS environment variable, if it was set. Defaults to 5.")
    parser.add_argument("--origin", help="For next_event, where to measure distances from: an event name (case insensitive) or 'lat,long' in degrees. This overrides the ORIGIN environment variable, if it was set. Defaults to the parkrunner's most common location.")
    parser.add_argument("--limit", type=int, help="For next_event, how many events to list in the table. Defaults to 10.")
    parser.add_argument("--achievement", action="append", help="For next_event, only show progress towards this achievement (case insensitive) and only the events that make some. Can be given more than once to show several, except with --part.")
    parser.add_argument("--part", action="append", help="For next_event with exactly one --achievement, only show events that would tick this part of its ticklist (case insensitive), e.g. a letter or element. Can be given more than once.")
    parser.add_argument("--min-log-level", choices=logging.getLevelNamesMapping().keys(), help="Override the logger and set the minimum level to log to this. Defaults to WARNING.")

    args = parser.parse_args()

    # Default to all in environment variables, except the maps can show none
    if len(args.runner) == 0 and args.command not in MAPS_WITHOUT_ENV_DEFAULT:
        runner_ids: list[int] = parkrun.ALL_PARKRUNNER_IDS
    else:
        runner_ids: list[int] = []
        for arg in args.runner:
            if isinstance(arg, int):
                runner_ids.append(arg)
            else:
                number: int | None = parkrun.PARKRUNNERS_ENV_NAME_TO_ID.get(arg.upper())
                if number is None:
                    raise ValueError(f"Unknown runner '{arg}': 'PARKRUNNER_{arg.upper()}' not in env")
                runner_ids.append(number)

    # Override environment variable if set
    if args.cache_force_valid:
        parkrun._CACHE_FORCE_VALID = True
    elif args.cache_force_valid is not None:
        parkrun._CACHE_FORCE_VALID = False
    if args.cache_force_invalid:
        parkrun._CACHE_FORCE_INVALID = True
    elif args.cache_force_invalid is not None:
        parkrun._CACHE_FORCE_INVALID = False
    if args.table_max_width is not None:
        parkrun._TABLE_MAX_WIDTH = args.table_max_width
    if args.min_secs_between_queries is not None:
        parkrun._MIN_SECS_BETWEEN_QUERIES = args.min_secs_between_queries
    if args.request_timeout_secs is not None:
        parkrun._REQUEST_TIMEOUT_SECS = args.request_timeout_secs
    if args.origin is not None:
        parkrun._ORIGIN = args.origin
    if args.limit is not None:
        if args.limit < 1:
            parser.error("--limit must be at least 1")
        parkrun._NEXT_EVENT_LIMIT = args.limit
    if args.achievement is not None:
        parkrun._ACHIEVEMENTS = args.achievement
    if args.part is not None:
        parkrun._PARTS = args.part
    if args.min_log_level is not None:
        logging.getLogger().setLevel(args.min_log_level)

    # Call the function with the runner ids
    command_funcs[args.command](runner_ids, args.start, args.end)

if __name__ == "__main__":
    cli()
