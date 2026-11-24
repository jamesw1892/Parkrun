import datetime
import html
import logging

from parkrun.api.scraper import fetch_events
from parkrun.api.scraper_runner import fetch_runner_results
from parkrun.maps.render import map_events
from parkrun.models.event import Event
from parkrun.models.runner import Runner
from parkrun.tables.achievements import LON_DONE, LON_DONE_PLUS, LON_DONE_PLUS_PLUS

logger = logging.getLogger(__name__)

DONE_COLOUR: str = "green"
# Each list's name, events and colour when not done
LISTS: list[tuple[str, list[str], str]] = [
    ("LonDone", LON_DONE, "red"),
    ("LonDone+", LON_DONE_PLUS, "orange"),
    ("LonDone++", LON_DONE_PLUS_PLUS, "purple"),
]


def londone_map(
    runner_ids: list[int],
    start_date: datetime.date = datetime.date.min,
    end_date: datetime.date = datetime.date.max,
    voronoi: bool = True,
) -> None:
    """
    Display a map in the browser of the events in the LonDone, LonDone+ and
    LonDone++ achievements: green if the given parkrunner did it between
    start_date and end_date, otherwise the colour of the list it's in.
    Clicking one shows its name, list and how many times the parkrunner did
    it. Takes at most one parkrunner; with none, every event is in its list's
    colour.

    If voronoi, also shade the area closest to each event in its colour.
    """

    if len(runner_ids) > 1:
        raise ValueError(f"The LonDone map takes at most one parkrunner, but got {len(runner_ids)}")
    runner: Runner | None = fetch_runner_results(runner_ids[0], start_date, end_date) if runner_ids else None

    events_by_name: dict[str, Event] = {event.name: event for event in fetch_events() if event.is_adult()}
    event_lists: dict[Event, tuple[str, str]] = dict()
    for list_name, names, not_done_colour in LISTS:
        for name in names:
            if name in events_by_name:
                event_lists[events_by_name[name]] = (list_name, not_done_colour)
            else:
                logger.warning(f"{list_name} event '{name}' isn't in the events list, so leaving it off the map")

    def times_done(event: Event) -> int:
        return 0 if runner is None else runner.locations_counter[event]

    def colour(event: Event) -> str:
        return DONE_COLOUR if times_done(event) else event_lists[event][1]

    def popup_html(event: Event) -> str:
        lines: list[str] = [f"<b>{html.escape(event.name)}</b>", event_lists[event][0]]
        if runner is not None:
            count: int = times_done(event)
            lines.append(f"Done {count} time{'' if count == 1 else 's'}" if count else "Not done")
        return "<br>".join(lines)

    legend: dict[str, str] = dict()
    if runner is not None:
        legend[html.escape(runner.format_identity())] = DONE_COLOUR
    for list_name, _, not_done_colour in LISTS:
        legend[list_name] = not_done_colour

    map_events(event_lists, "LonDone Events", colour, popup_html, voronoi, legend)
