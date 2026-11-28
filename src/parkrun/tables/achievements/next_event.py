"""
Print a table of the nearest events a parkrunner hasn't done and the
achievement progress each would make, then show them on a map.
"""

from collections import Counter
from collections.abc import Callable
import datetime
import difflib
import re
from typing import Any, NamedTuple

from parkrun import get_achievements, get_next_event_limit, get_origin, get_parts, get_table_max_width
from parkrun.api.scraper import fetch_events
from parkrun.api.scraper_runner import fetch_runner_results
from parkrun.api.utils import date_description
from parkrun.maps.next_event_map import next_event_map
from parkrun.models.event import Event
from parkrun.models.origin import Origin
from parkrun.models.runner import Runner
from parkrun.tables.achievements import location_achievements, location_parts_achieved
from parkrun.tables.achievements.periodic_table import ELEMENTS, periodic_table_achieved, periodic_table_addition
from parkrun.tables.table_printer import TablePrinter

DEFAULT_LIMIT: int = 10

LAT_LONG_PATTERN: re.Pattern[str] = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")

def parse_origin(origin: str, events: list[Event]) -> Origin:
    """
    Return the origin given as "lat,long" in degrees or the name of an event
    (case insensitive). Raise ValueError if it's neither, suggesting similar
    event names.
    """

    match: re.Match[str] | None = LAT_LONG_PATTERN.match(origin)
    if match is not None:
        lat, long = float(match[1]), float(match[2])
        if not (-90 <= lat <= 90 and -180 <= long <= 180):
            raise ValueError(f"Origin coordinates '{origin}' are out of range")
        return Origin(f"{lat}, {long}", lat, long)

    for event in events:
        if event.name.lower() == origin.strip().lower():
            return Origin.from_event(event)

    close_matches: list[str] = difflib.get_close_matches(origin, [event.name for event in events], n=3)
    suggestion: str = f", did you mean {' or '.join(repr(name) for name in close_matches)}?" if close_matches else ""
    raise ValueError(f"Origin '{origin}' is not an event name or 'lat,long'{suggestion}")

def resolve_origin(runner: Runner) -> Origin:
    """
    Return the origin setting if given, otherwise the runner's most common
    location that's still an event, preferring the most recently visited if
    tied.
    """

    events: list[Event] = list(fetch_events())
    origin_setting: str | None = get_origin()
    if origin_setting is not None:
        return parse_origin(origin_setting, events)

    # Discontinued events have no location so leave them out
    current_events: set[Event] = set(events)
    counter: Counter[Event] = Counter(result.location for result in runner.results if result.location in current_events)
    if not counter:
        raise ValueError(f"{runner.format_identity()} has no results at current events {date_description(runner.start_date, runner.end_date)}, so give somewhere to measure distances from with --origin")

    # Results are most recent first
    most_runs: int = max(counter.values())
    return Origin.from_event(next(result.location for result in runner.results if counter[result.location] == most_runs))

def new_event_distances(runner: Runner, origin: Origin) -> dict[Event, float]:
    """
    Return each current adult event the runner hasn't done mapped to its
    distance from the origin in km, nearest first.
    """

    distances: dict[Event, float] = {
        event: origin.distance_km(event)
        for event in fetch_events()
        if event.is_adult() and event not in runner.unique_locations
    }
    return dict(sorted(distances.items(), key=lambda item: item[1]))

def format_distance(km: float) -> str:
    return f"{km:,.0f} km"

def format_periodic_table_moves(moves: list[tuple[str, str]]) -> str:
    """
    Format the moves needed for a new location to add an element to the
    Periodic Table (see periodic_table.addition), e.g. "takes Te, Tring moves
    to Tb", or "" if it takes a free element.
    """

    if len(moves) == 1:
        return ""
    return f"takes {moves[0][1]}, " + ", ".join(f"{location_name} moves to {moved_to}" for location_name, moved_to in moves[1:])

class RunnerAchievement(NamedTuple):
    """
    An achievement ticked off by doing locations, from a runner's point of
    view. part maps an event they haven't done to the part of the ticklist it
    would tick and any detail of how, or None if it wouldn't tick one.
    """

    name: str
    ticklist: list[Any]
    achieved: set[Any]
    part: Callable[[Event], tuple[Any, str] | None]

    def describe(self, event: Event, part: Any, detail: str) -> str:
        """
        Describe the progress an event makes, e.g. "Alphabet (B)" or
        "Periodic Table (Tb: takes Te, Tring moves to Tb)".
        """

        # Parts that are just the event's name don't need repeating
        if part == event.name:
            return self.name
        return f"{self.name} ({part}{': ' + detail if detail else ''})"

def runner_achievements(runner: Runner) -> list[RunnerAchievement]:
    """
    Return the location achievements, including the Periodic Table, from the
    runner's point of view.
    """

    def ticklist_part(event_func: Callable[[Event], Any], ticklist: set[Any], achieved: set[Any]) -> Callable[[Event], tuple[Any, str] | None]:
        def part(event: Event) -> tuple[Any, str] | None:
            event_part: Any = event_func(event)
            return (event_part, "") if event_part in ticklist and event_part not in achieved else None
        return part

    achievements: list[RunnerAchievement] = []
    for name, event_func, ticklist, _ in location_achievements():
        achieved: set[Any] = location_parts_achieved(runner, event_func, ticklist)
        achievements.append(RunnerAchievement(name, list(ticklist), achieved, ticklist_part(event_func, set(ticklist), achieved)))

    addition_func: Callable[[str], tuple[str, list[tuple[str, str]]] | None] = periodic_table_addition(runner)

    def periodic_table_part(event: Event) -> tuple[Any, str] | None:
        addition: tuple[str, list[tuple[str, str]]] | None = addition_func(event.name)
        return None if addition is None else (addition[0], format_periodic_table_moves(addition[1]))

    achievements.append(RunnerAchievement("Periodic Table", list(ELEMENTS), set(periodic_table_achieved(runner)), periodic_table_part))
    return achievements

def _match_names(given: list[str], available: list[str], what: str) -> list[str]:
    """
    Return the available names matching each given name case insensitively,
    raising ValueError suggesting similar names if any don't match.
    """

    by_lower: dict[str, str] = {name.lower(): name for name in available}
    matched: list[str] = []
    for name in given:
        if name.strip().lower() not in by_lower:
            close_matches: list[str] = difflib.get_close_matches(name, available, n=3, cutoff=0.4)
            suggestion: str = f", did you mean {' or '.join(repr(match) for match in close_matches)}?" if close_matches else ""
            raise ValueError(f"Unknown {what} '{name}'{suggestion}")
        matched.append(by_lower[name.strip().lower()])
    return matched

def select_achievements(achievements: list[RunnerAchievement]) -> list[RunnerAchievement]:
    """
    Return the achievements chosen by the achievements setting, in the order
    given, or all of them if not set.
    """

    names: list[str] | None = get_achievements()
    if names is None:
        return achievements
    by_name: dict[str, RunnerAchievement] = {achievement.name: achievement for achievement in achievements}
    return [by_name[name] for name in dict.fromkeys(_match_names(names, list(by_name), "achievement"))]

def select_parts(achievement: RunnerAchievement) -> list[Any] | None:
    """
    Return the parts of the achievement's ticklist chosen by the parts setting,
    in the order given, or None if not set.
    """

    names: list[str] | None = get_parts()
    if names is None:
        return None
    by_name: dict[str, Any] = {str(part): part for part in achievement.ticklist}
    return [by_name[name] for name in dict.fromkeys(_match_names(names, list(by_name), f"{achievement.name} part"))]

def location_progress(achievements: list[RunnerAchievement]) -> Callable[[Event], list[str]]:
    """
    Return a function from an event the runner hasn't done to a description of
    the progress it would make towards each of the given achievements.
    """

    def progress(event: Event) -> list[str]:
        descriptions: list[str] = []
        for achievement in achievements:
            part: tuple[Any, str] | None = achievement.part(event)
            if part is not None:
                descriptions.append(achievement.describe(event, *part))
        return descriptions

    return progress

def next_event(runner_ids: list[int], start_date: datetime.date, end_date: datetime.date) -> None:
    """
    Print a table of the nearest events the one given parkrunner hasn't done
    between the given dates, with the progress each would make towards
    achievements that depend on location. Then show a map of all the new
    events, with or without progress.

    If the achievements setting is given, only show progress towards those
    achievements and only the new events that make some. If the parts setting
    is also given, there must be one achievement and only the new events that
    would tick one of those parts of it are shown.
    """

    if len(runner_ids) != 1:
        raise ValueError(f"next_event takes exactly one parkrunner, but got {len(runner_ids)}")
    runner: Runner = fetch_runner_results(runner_ids[0], start_date, end_date)

    achievements: list[RunnerAchievement] = runner_achievements(runner)
    selected: list[RunnerAchievement] = select_achievements(achievements)
    is_filtered: bool = get_achievements() is not None

    parts: list[Any] | None = None
    if get_parts() is not None:
        if not is_filtered or len(selected) != 1:
            raise ValueError(f"--part needs exactly one --achievement, one of: {', '.join(achievement.name for achievement in achievements)}")
        parts = select_parts(selected[0])

    origin: Origin = resolve_origin(runner)
    distances: dict[Event, float] = new_event_distances(runner, origin)
    if parts is not None:
        distances = {event: distance for event, distance in distances.items() if (part := selected[0].part(event)) is not None and part[0] in parts}

    progress_func = location_progress(selected)
    progress: dict[Event, list[str]] = {event: progress_func(event) for event in distances}
    if is_filtered:
        progress = {event: event_progress for event, event_progress in progress.items() if event_progress}
    limit: int | None = get_next_event_limit()
    listed: list[Event] = list(progress)[:DEFAULT_LIMIT if limit is None else limit]

    towards: str = f" towards {', '.join(achievement.name for achievement in selected)}" if is_filtered else ""
    if parts is not None:
        towards += f" ({', '.join(map(str, parts))})"
    print(f"Nearest new events{towards} for {runner.format_identity()} {date_description(start_date, end_date)}, from {origin}")
    if parts is not None:
        done: list[Any] = [part for part in parts if part in selected[0].achieved]
        if done:
            print(f"Already done: {', '.join(map(str, done))}")

    with TablePrinter([
        ("Event", "40%"),
        ("Distance", 9),
        ("Achievement Progress", "60%"),
    ], get_table_max_width(), incremental=False) as table:
        for event in listed:
            table.add_row([event.name, format_distance(distances[event]), "\n".join(progress[event])])

    next_event_map(origin, progress)
