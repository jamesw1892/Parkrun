"""
Print a table with statistics about each given parkrunner side-by-side.
"""

import datetime
from collections.abc import Callable, Iterable
from typing import Any

from texttable import Texttable

from parkrun import get_table_max_width
from parkrun.api.cache import max_parkruns_in_year
from parkrun.api.parkrun_exception import ParkrunException
from parkrun.api.scraper import fetch_event_result
from parkrun.api.scraper_runner import fetch_runner_results
from parkrun.api.utils import date_description
from parkrun.models.event_result import EventResult
from parkrun.models.runner import Runner
from parkrun.models.runner_result import RunnerResult


def format_events(results: list[RunnerResult], extra: Callable[[RunnerResult], str | None] = lambda result: None) -> str:
    """
    Format each result's event, followed by the given extra info about it (if
    not None), sorted and separated by semicolons.
    """

    def format_event(result: RunnerResult) -> str:
        result_extra: str | None = extra(result)
        return result.format_for_event() if result_extra is None else f"{result.format_for_event()} {result_extra}"

    return "; ".join(sorted(map(format_event, results)))

def fetch_event_result_of(result: RunnerResult) -> EventResult | None:
    """
    Return the full results of the event the given result was at, or None if
    they can't be fetched (e.g. discontinued or offline with no cache).
    """

    try:
        return fetch_event_result(result.location.name, result.date)
    except (ParkrunException, ValueError):
        return None

def age_category_at(runner: Runner, result: RunnerResult) -> str | None:
    """
    Return the age category the runner was in for the given result, or None if
    unknown.
    """

    event_result: EventResult | None = fetch_event_result_of(result)
    if event_result is None:
        return None

    for event_runner_result in event_result.event_runner_results:
        if event_runner_result.id_ == runner.number:
            return None if event_runner_result.age_category is None else f"when {event_runner_result.age_category}"
    return None

def num_finishers_at(result: RunnerResult) -> str | None:
    """
    Return 'of N' where N is the number of finishers at the event of the given
    result, or None if unknown.
    """

    event_result: EventResult | None = fetch_event_result_of(result)
    return None if event_result is None else f"of {event_result.num_finishers}"

def format_iterable(iterable: Iterable[Any]) -> str:
    return ", ".join(sorted(map(str, iterable)))

def format_streak(streak: int, start: datetime.date, end: datetime.date) -> str:
    if streak == 0:
        return "0"

    if streak == 1:
        return f"1 ({end})"

    return f"{streak} ({start} - {end})"

def format_floating_streak(streak: int, stretches: list[tuple[datetime.date, datetime.date]]) -> str:
    if streak == 0:
        return "0"

    ranges: str = ", ".join(f"{start} - {end}" if start != end else f"{end}" for start, end in stretches)
    return f"{streak} ({ranges})"

def get_stats(start_date: datetime.date, end_date: datetime.date) -> tuple[tuple[str, Callable[[Runner], Any]], ...]:
    """
    Return the statistics to display as pairs of the name of the statistic and a
    function to calculate it from a runner, whose results are only those between
    the given start and end dates.
    """

    # The end date defaults to forever so limit it to today since there can't be
    # any results after then anyway
    last_date: datetime.date = min(end_date, datetime.date.today())
    max_parkruns: int = max_parkruns_in_year(last_date.year, start_date, last_date)
    when: str = f"{last_date.year} (/{max_parkruns})"

    return (
        ("Num Runs"                  , lambda runner: len(runner.results)),
        ("Total Run Time"            , lambda runner: runner.total_run_time),
        ("Average Run Time"          , lambda runner: runner.average_run_time),
        ("First Run"                 , lambda runner: runner.first_result),
        ("Latest Run"                , lambda runner: runner.latest_result),
        ("Best Time"                 , lambda runner: f"{runner.best_times[0].time} ({format_events(runner.best_times)})" if len(runner.best_times) > 0 else "None"),
        ("Best Age Grade"            , lambda runner: f"{runner.best_age_grades[0].age_grade} ({format_events(runner.best_age_grades, lambda result: age_category_at(runner, result))})" if len(runner.best_age_grades) > 0 else "None"),
        ("Best Position"             , lambda runner: f"{runner.best_positions[0].position} ({format_events(runner.best_positions, num_finishers_at)})" if len(runner.best_positions) > 0 else "None"),
        ("Most Runs In A Year"       , lambda runner: f"{runner.most_runs_per_year_count} ({format_iterable(runner.most_runs_per_year_years)})"),
        ("Most Runs At A Location"   , lambda runner: f"{runner.most_runs_per_location_count} ({format_iterable(runner.most_runs_per_location_locations)})"),
        ("Most Runs In A Country"    , lambda runner: f"{runner.most_runs_per_country_count} ({format_iterable(runner.most_runs_per_country_countries)})"),
        ("Countries Visited"         , lambda runner: len(runner.countries_visited)),
        ("Number of Unique Locations", lambda runner: runner.num_unique_locations),
        ("Tourism Percentage"        , lambda runner: f"{runner.tourism_percentage * 100:.2f}%"),
        ("Consistency"               , lambda runner: f"{runner.consistency * 100:.2f}%"),
        ("International Percentage"  , lambda runner: f"{runner.international_percentage * 100:.2f}%"),
        (f"Runs so far in {when}"    , lambda runner: sum(result.date.year == last_date.year for result in runner.results)),
        ("Streak"                    , lambda runner: format_streak(*runner.streak)),
        ("Floating Streak"           , lambda runner: format_floating_streak(*runner.floating_streak)),
        ("Tourist Streak"            , lambda runner: format_streak(*runner.tourist_streak)),
        ("Tourist Streak 2"          , lambda runner: format_streak(*runner.tourist_streak2)),
        ("Floating Tourist Streak"   , lambda runner: format_floating_streak(*runner.floating_tourist_streak)),
        ("Floating Tourist Streak 2" , lambda runner: format_floating_streak(*runner.floating_tourist_streak2)),
        ("Re-Index"                  , lambda runner: f"{runner.re_index}"),
        ("P-Index"                   , lambda runner: f"{runner.p_index}"),
        ("C-Index"                   , lambda runner: f"{runner.c_index}"),
        ("PC-Index"                  , lambda runner: f"{runner.pc_index}"),
    )

def runner_stats(runner_ids: Iterable[int], start_date: datetime.date, end_date: datetime.date) -> None:
    """
    Print a table with statistics about each given parkrunner side-by-side.
    """

    runners: list[Runner] = [fetch_runner_results(runner_id, start_date, end_date) for runner_id in runner_ids]

    print(f"Runner stats {date_description(start_date, end_date)}")

    table = Texttable(get_table_max_width())
    table.header(["Parkrunner"] + [runner.format_identity() for runner in runners])
    for stat_name, stat_func in get_stats(start_date, end_date):
        table.add_row([stat_name] + [stat_func(runner) for runner in runners])
    print(table.draw())
