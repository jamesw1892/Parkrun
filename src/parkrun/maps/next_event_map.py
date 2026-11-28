import html

from parkrun.maps.render import map_events
from parkrun.models.event import Event
from parkrun.models.origin import Origin


def next_event_map(origin: Origin, progress: dict[Event, list[str]]) -> None:
    """
    Display a map in the browser of the events a parkrunner hasn't done in
    progress, which maps each to the achievement progress it would make.
    Clicking an event shows its name, distance from the origin and progress.
    """

    def popup_html(event: Event) -> str:
        return "<br>".join([
            f"<b>{html.escape(event.name)}</b>",
            f"{origin.distance_km(event):,.0f} km from {html.escape(origin.name)}",
            *(html.escape(line) for line in progress[event] or ["New location only"]),
        ])

    map_events(progress, "Next Event Options", popup_html=popup_html, voronoi=True)
