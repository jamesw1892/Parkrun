from typing import NamedTuple, override

from parkrun.api.utils import distance_km
from parkrun.models.event import Event


class Origin(NamedTuple):
    """
    A place to measure distances to events from: either an event or just
    coordinates, in which case event is None.
    """

    name: str
    lat: float
    long: float
    event: Event | None = None

    @staticmethod
    def from_event(event: Event) -> "Origin":
        return Origin(event.name, event.lat, event.long, event)

    def distance_km(self, event: Event) -> float:
        return distance_km(self.lat, self.long, event.lat, event.long)

    @override
    def __str__(self) -> str:
        return self.name
