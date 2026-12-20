import datetime as dt
from typing import override

from parkrun.models.event import Event
from parkrun.models.event_runner_result import EventRunnerResult


class EventResult:
    def __init__(
        self,
        event: Event,
        event_number: int,
        date: dt.date,
        event_runner_results: list[EventRunnerResult],
        num_finishers: int,
        #event_volunteer_results: list[EventVolunteerResult], # TODO
    ) -> None:
        """
        num_finishers includes finishers whose position was never claimed, who
        aren't in event_runner_results.
        """

        self.event: Event = event
        self.event_number: int = event_number
        self.date: dt.date = date
        self.event_runner_results: list[EventRunnerResult] = event_runner_results
        self.num_finishers: int = num_finishers
        #event_volunteer_results: list[EventVolunteerResult] = event_volunteer_results

    @override
    def __str__(self) -> str:
        return f"{len(self.event_runner_results)} runners at event {self.event_number} on {self.date} at {self.event}"
