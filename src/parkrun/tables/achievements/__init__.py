"""
Print a table with a side-by-side comparison of achievement progress by each
parkrunner.
"""

import datetime
import re
import string
from collections.abc import Callable
from functools import cache
from typing import Any

import unidecode
from texttable import Texttable

from parkrun import get_table_max_width
from parkrun.api.scraper import fetch_events
from parkrun.api.scraper_runner import fetch_runner_results
from parkrun.api.utils import date_description
from parkrun.models.event import Event
from parkrun.models.runner import Runner
from parkrun.models.runner_result import RunnerResult
from parkrun.tables.achievements.periodic_table import ELEMENTS, periodic_table_achieved

RESULT_TO_EVENT: Callable[[RunnerResult], str] = lambda result: result.format_for_event()
RESULT_TO_DATE : Callable[[RunnerResult], str] = lambda result: f"{result.date}"

# An achievement ticked off just by doing locations: its name, a function from
# an event to the part of the ticklist it achieves (which needn't be in the
# ticklist), the ticklist and how to format the result that achieved a part
LocationAchievement = tuple[str, Callable[[Event], Any], list[Any], Callable[[RunnerResult], str]]

def each_result(result_func: Callable[[RunnerResult], Any]) -> Callable[[Runner], dict[Any, RunnerResult]]:
    """
    Return a function for an achievement where each result achieves the part
    of the ticklist given by the result function. The returned function takes
    a runner and returns each part achieved mapped to the first result that
    achieved it.
    """

    # Results are most recent first so earlier results overwrite later ones
    return lambda runner: {result_func(result): result for result in runner.results}

def each_location(event_func: Callable[[Event], Any]) -> Callable[[Runner], dict[Any, RunnerResult]]:
    """
    Like each_result but for an achievement where each result's location
    achieves the part of the ticklist given by the event function.
    """

    return each_result(lambda result: event_func(result.location))

def event_first_letter(event: Event) -> str:
    return unidecode.unidecode(event.name)[0].upper()

def event_name(event: Event) -> str:
    return event.name

def location_contains(name: str, ticklist: list[str]) -> LocationAchievement:
    """
    Return the location achievement with the given name for all locations that
    contain one of the given substrings in the ticklist.
    """

    def event_func(event: Event) -> str:
        for substr in ticklist:
            if substr.lower() in event.name.lower():
                return substr
        return ""

    return name, event_func, ticklist, RESULT_TO_EVENT

def location_matches(name: str, pattern: str | re.Pattern[str]) -> LocationAchievement:
    """
    Return the location achievement with the given name for all locations
    matching the given regular expression pattern.
    """

    compiled_pattern: re.Pattern[str] = re.compile(pattern, flags=re.IGNORECASE) if isinstance(pattern, str) else pattern

    ticklist: list[str] = sorted(event.name for event in fetch_events() if event.is_adult() and compiled_pattern.search(event.name))

    return name, event_name, ticklist, RESULT_TO_DATE

ALPHABET: list[str] = list(string.ascii_uppercase.replace("X", ""))

LON_DONE: list[str] = [
    "Oak Hill",
    "Grovelands",
    "Pymmes",
    "Walthamstow",
    "Canons Park",
    "Sunny Hill",
    "Ally Pally",
    "Lordship Recreation Ground",
    "Wanstead Flats",
    "Valentines",
    "Raphael",
    "Barking",
    "Harrow Lodge",
    "Ingrebourne Hill",
    "Hackney Marshes",
    "Highbury Fields",
    "Finsbury Park",
    "Harrow",
    "Gladstone",
    "Hampstead Heath",
    "Mile End",
    "Beckton",
    "Thames Path, Woolwich",
    "Avery Hill",
    "Bexley",
    "Foots Cray Meadows",
    "Hoblingwell",
    "Orpington",
    "Bromley",
    "Bethlem Royal Hospital",
    "Beckenham Place",
    "Catford",
    "Sutcliffe",
    "Charlton",
    "Greenwich Peninsula",
    "Southwark",
    "Hilly Fields",
    "Burgess",
    "Battersea",
    "Brockwell",
    "Peckham Rye",
    "Dulwich",
    "Crystal Palace",
    "South Norwood",
    "Lloyd",
    "Roundshaw Downs",
    "Riddlesdown",
    "Morden",
    "Tooting Common",
    "Clapham Common",
    "Wimbledon Common",
    "Richmond Park",
    "Old Deer Park",
    "Kingston",
    "Bushy Park",
    "Crane Park",
    "Hanworth",
    "Bedfont Lakes",
    "Stockley Country",
    "Osterley",
    "Southall",
    "Northala Fields",
    "Gunnersbury",
    "Fulham Palace",
    "Wormwood Scrubs",
]

LON_DONE_PLUS: list[str] = [
    "Gunpowder",
    "Roding Valley",
    "Dartford",
    "Dartford Heath",
    "Swanley",
    "Banstead Woods",
    "Nonsuch",
    "Brooklands",
    "Hazelwood",
    "Egham Orbit",
    "Rickmansworth",
    "South Oxhey",
    "Aldenham",
    "Holywell King George V Playing Fields",
    "Cassiobury",
    "Leavesden Country",
]

LON_DONE_PLUS_PLUS: list[str] = [
    "St Albans",
    "Oaklands College",
    "Brentwood",
    "Lullingstone",
    "Squerryes Winery",
    "Reigate Priory",
    "Mole Valley",
    "Homewood",
    "Black Park",
]

@cache
def location_achievements() -> tuple[LocationAchievement, ...]:
    """
    Return the achievements ticked off just by doing locations, except the
    Periodic Table since a location's element depends on the others done.
    """

    return (
        ("Alphabet", event_first_letter, ALPHABET, RESULT_TO_EVENT),
        ("LonDone", event_name, LON_DONE, RESULT_TO_DATE),
        ("LonDone+", event_name, LON_DONE_PLUS, RESULT_TO_DATE),
        ("LonDone++", event_name, LON_DONE_PLUS_PLUS, RESULT_TO_DATE),
        location_matches("All Saints", r"\bSt\b"),
        location_matches("Bay Watch", r"\bBay\b"),
        location_contains("Compass Club", ["North", "South", "East", "West"]),
        location_matches("King Of The Castle", r"\bCastle\b"),
        location_matches("Queen of the Palace", r"\bPalace\b|\bPally\b"),
    )

def location_parts_achieved(runner: Runner, event_func: Callable[[Event], Any], ticklist: list[Any]) -> set[Any]:
    """
    Return the parts of the ticklist of a location achievement that the runner
    has achieved.
    """

    return {event_func(event) for event in runner.unique_locations}.intersection(ticklist)

@cache
def _calc_achievements() -> tuple[tuple[str, Callable[[Runner], dict[Any, RunnerResult]], list[Any], Callable[[RunnerResult], str]], ...]:

    # Calculate all strings of the form MM-DD for all days in a (leap) year for use
    # in the Calendar Bingo achievement
    ALL_DAYS_OF_YEAR: list[str] = []
    current = datetime.date(2000, 1, 1)
    while current.year == 2000:
        ALL_DAYS_OF_YEAR.append(current.strftime("%m-%d"))
        current += datetime.timedelta(days=1)

    return (
        *((name, each_location(event_func), ticklist, format_result) for name, event_func, ticklist, format_result in location_achievements()),
        ("Calendar Bingo", each_result(lambda result: result.date.strftime("%m-%d")), ALL_DAYS_OF_YEAR, lambda result: f"{result.date.year} {result.location}"),
        ("Periodic Table", periodic_table_achieved, list(ELEMENTS), RESULT_TO_EVENT),
        ("Stopwatch Bingo", each_result(lambda result: f"{result.time.timedelta.seconds % 60:02}"), [f"{n:02}" for n in range(60)], RESULT_TO_EVENT),
    )

def runner_to_achievement_progress(runner: Runner, runner_func: Callable[[Runner], dict[Any, RunnerResult]], ticklist: list[Any], format_result: Callable[[RunnerResult], str]) -> str:
    """
    Helper function for achievements. Takes a runner and the runner function
    and ticklist of an achievement and returns a string detailing the runner's
    progress towards the achievement.
    """

    achieved_where: dict[Any, RunnerResult] = runner_func(runner)
    achieved: set[Any] = set(achieved_where)

    # Remove any not in the ticklist
    achieved.intersection_update(set(ticklist))

    num_achieved: int = len(achieved)
    total: int = len(ticklist)
    percentage: int = round(num_achieved / total * 100)

    # Give headline progress and then list all parts and the event they were
    # first achieved at or blank if not yet achieved
    return f"{num_achieved}/{total} = {percentage}%\n" + "\n".join(
        f"{part}: {format_result(achieved_where[part]) if part in achieved_where else ''}"
        for part in ticklist
    )

def achievements(runner_ids: list[int], start_date: datetime.date, end_date: datetime.date) -> None:
    """
    Print a table with a side-by-side comparison of achievement progress by each
    parkrunner.
    """

    runners: list[Runner] = [fetch_runner_results(runner_id, start_date, end_date) for runner_id in runner_ids]

    print(f"Achievements {date_description(start_date, end_date)}")

    table = Texttable(get_table_max_width())
    table.header(["Achievement"] + [runner.format_identity() for runner in runners])
    for name, runner_func, ticklist, format_result in _calc_achievements():
        table.add_row([name] + [runner_to_achievement_progress(runner, runner_func, ticklist, format_result) for runner in runners])
    print(table.draw())
