import datetime
from collections import Counter, defaultdict
from functools import cached_property

from parkrun import projected_age_range
from parkrun.api.cache import most_recent_parkrun, parkrun_before
from parkrun.api.utils import date_description, maximals, minimals, most_common
from parkrun.models.age_category import AgeCategory
from parkrun.models.country import Country
from parkrun.models.event import Event
from parkrun.models.runner_result import RunnerResult
from parkrun.models.time import Time


class Runner:
    def __init__(
        self,
        number: int,
        name: str,
        most_recent_age_category: AgeCategory | None,
        results: list[RunnerResult],
        start_date: datetime.date,
        end_date: datetime.date
    ):
        """
        Assume results in descending order of date. Only stores results
        between start_date and end_date, but most_recent_age_category could be
        since then.
        """

        self.number: int = number
        self.name: str = name
        self.most_recent_age_category: AgeCategory | None = most_recent_age_category
        self.results: list[RunnerResult] = results
        self.start_date: datetime.date = start_date
        self.end_date: datetime.date = end_date

        # Calculated stats
        # TODO: Move these to different function?
        self.best_times: list[RunnerResult] = minimals(results, key=lambda result: result.time.timedelta)
        self.best_positions: list[RunnerResult] = minimals(results, key=lambda result: result.position.value)
        self.best_age_grades: list[RunnerResult] = maximals(results, key=lambda result: result.age_grade.value)
        self.first_result: RunnerResult | None = results[-1] if len(results) > 0 else None
        self.latest_result: RunnerResult | None = results[0] if len(results) > 0 else None

        self.total_run_time: Time = Time.from_timedelta(sum(map(lambda result: result.time.timedelta, results), start=datetime.timedelta()))
        self.average_run_time: Time = Time.from_timedelta(self.total_run_time.timedelta / max(len(results), 1))
        # total_seconds: int = round(ans.total_seconds())
        # mins, secs = divmod(total_seconds, 60)
        # return f"{mins:02d}:{secs:02d}"

        self.unique_locations: set[Event] = set(map(lambda result: result.location, results))
        self.num_unique_locations: int = len(self.unique_locations)

        self.tourism_percentage: float = self.num_unique_locations / max(len(results), 1)

        self.year_counter: Counter[int] = Counter(result.date.year for result in results)
        most_common_year: tuple[list[int], int] = most_common(self.year_counter)
        self.most_runs_per_year_years: list[int] = most_common_year[0]
        self.most_runs_per_year_count: int = most_common_year[1]

        self.locations_counter: Counter[Event] = Counter(result.location for result in results)
        most_common_location: tuple[list[Event], int] = most_common(self.locations_counter)
        self.most_runs_per_location_locations: list[Event] = most_common_location[0]
        self.most_runs_per_location_count: int = most_common_location[1]

        self.countries_counter: Counter[Country] = Counter(result.location.country for result in results)
        most_common_country: tuple[list[Country], int] = most_common(self.countries_counter)
        self.most_runs_per_country_countries: list[Country] = most_common_country[0]
        self.most_runs_per_country_count: int = most_common_country[1]

    @cached_property
    def countries_visited(self) -> set[Country]:
        """
        A set of Country objects visited
        """
        return {result.location.country for result in self.results if result.location.country.id_ != 0}

    @cached_property
    def consistency(self) -> float:
        """
        A float between 0 and 1 representing the percentage of weeks between the
        first and last parkruns that the parkrunner has run between start_date
        and end_date.
        NOTE: This does not consider the Christmas and New Years Day parkruns.
        """

        if len(self.results) == 0:
            return 0.0

        start_date: datetime.date = self.results[-1].date
        end_date  : datetime.date = self.results[ 0].date
        weeks: int = (end_date - start_date).days // 7 + 1

        return len(self.results) / weeks

    @cached_property
    def international_percentage(self) -> float:
        """
        A float between 0 and 1 representing the proportion of the parkrunner's
        runs that are in a country other than their home (judged as the country
        they have done the most runs in).
        """

        if len(self.results) == 0:
            return 0.0

        return (len(self.results) - self.most_runs_per_country_count) / len(self.results)

    @cached_property
    def streak(self) -> tuple[int, datetime.date, datetime.date]:
        """
        The number of consecutive parkruns that the runner has done, where the
        most recent parkrun to date must be the last in this streak. Therefore,
        if they did not do the most recent parkrun, this is 0. The Christmas day
        and New Years Day parkruns must also be run for the streak to continue.
        The first return is the number of parkruns in the streak, the second is
        the date of the first parkrun in the streak and the third is the date of
        the last parkrun in the streak (always the most recent parkrun). If the
        streak is 0 then the start and end date will be the most recent parkrun
        but these do not make sense when the streak is 0.
        """

        target_parkrun_date: datetime.date = most_recent_parkrun().date()
        end: datetime.date = target_parkrun_date
        _streak: int = 0
        index: int = 0

        while len(self.results) > index and self.results[index].date == target_parkrun_date:
            target_parkrun_date = parkrun_before(target_parkrun_date)
            _streak += 1
            index += 1

        start: datetime.date = self.results[index - 1].date if 0 <= index - 1 < len(self.results) else end

        return _streak, start, end

    @cached_property
    def floating_streak(self) -> tuple[int, list[tuple[datetime.date, datetime.date]]]:
        """
        The number of consecutive parkruns that the runner has done, not
        necessarily ending with the most recent parkrun to date. The first
        return is the number, the second is a list of time periods in which the
        runner has done this many consecutive parkruns.
        """

        longest_streak: int = 0
        stretches: list[tuple[datetime.date, datetime.date]] = []

        if len(self.results) == 0:
            return longest_streak, stretches

        # Go through parkruns from most recent to oldest and initialise the
        # first streak as the most recent parkrun they did
        current_streak: int = 1
        target_parkrun_date: datetime.date = parkrun_before(self.results[0].date)
        current_end: datetime.date = self.results[0].date

        for index, result in enumerate(self.results[1:], 1):

            if result.date == target_parkrun_date:
                current_streak += 1
                target_parkrun_date = parkrun_before(target_parkrun_date)
            else:

                # Save the streak starting at the previous parkrun that the
                # runner ran
                start: datetime.date = self.results[index - 1].date
                if current_streak > longest_streak:
                    longest_streak = current_streak
                    stretches = [(start, current_end)]
                elif current_streak == longest_streak:
                    stretches.append((start, current_end))

                current_streak = 1
                target_parkrun_date = parkrun_before(result.date)
                current_end = result.date

        # Save the streak starting at the last parkrun that the runner ran
        start: datetime.date = self.results[-1].date
        if current_streak > longest_streak:
            longest_streak = current_streak
            stretches = [(start, current_end)]
        elif current_streak == longest_streak:
            stretches.append((start, current_end))

        return longest_streak, stretches

    @cached_property
    def tourist_streak(self) -> tuple[int, datetime.date, datetime.date]:
        """
        The number of consecutive parkruns that the runner has done (can miss
        weeks) at locations not ran before. The most recent parkrun that
        the runner has done is always the end of the streak, but if they
        repeated it then their streak will be 0.
        The first return is the number of parkruns in the streak, the
        second is the date of the first parkrun in the streak and the third is
        the date of the last parkrun in the streak (always the date of the most
        recent parkrun the runner did).
        """

        if len(self.results) == 0:
            today: datetime.date = datetime.date.today()
            return 0, today, today

        _streak: int = 0
        end: datetime.date = self.results[0].date
        for index in range(len(self.results)):
            if self.locations_counter[self.results[index].location] != 1:
                start: datetime.date = self.results[index - 1].date if index > 0 else end
                break
            _streak += 1
        else:
            start: datetime.date = self.results[-1].date
        return _streak, start, end

    @cached_property
    def tourist_streak2(self) -> tuple[int, datetime.date, datetime.date]:
        """
        The number of consecutive parkruns that the runner has done (can miss
        weeks) in unique locations to each other (but could have been ran before
        outside of the streak). The most recent parkrun that
        the runner has done is always the end of the streak so the minimum value
        is 1 if they have done any parkruns at all.

        The first return is the number of parkruns in the streak, the
        second is the date of the first parkrun in the streak and the third is
        the date of the last parkrun in the streak (always the date of the most
        recent parkrun the runner did).
        """

        if len(self.results) == 0:
            today: datetime.date = datetime.date.today()
            return 0, today, today

        locations: set[str] = set()
        end: datetime.date = self.results[0].date

        for index, result in enumerate(self.results):
            if result.location.name in locations:

                # This is never out of range because the first element is never
                # already in the set
                start: datetime.date = self.results[index - 1].date
                break
            else:
                locations.add(result.location.name)
        else:
            start: datetime.date = self.results[-1].date

        return len(locations), start, end

    @cached_property
    def floating_tourist_streak(self) -> tuple[int, list[tuple[datetime.date, datetime.date]]]:
        """
        The number of consecutive parkruns that the runner has done (can miss
        weeks) at locations not ran before. The streak can have occurred at any
        time and doesn't have to end with the most recent parkrun that the
        runner has done. The minimum value is 1 if they have done any parkruns
        at all and 0 if they haven't done any. The first return is the number of
        parkruns in the streak, the second is a list of time periods in which
        the runner has achieved a streak of this length.
        """

        longest_streak: int = 0
        stretches: list[tuple[datetime.date, datetime.date]] = []

        locations_done_so_far: set[int] = set()
        start: datetime.date | None = None
        current_streak: int = 0

        # Go through in reverse order (chronological order)
        for index in range(len(self.results) - 1, -1, -1):
            result = self.results[index]

            if result.location.id_ in locations_done_so_far:
                if start is not None:
                    end: datetime.date = self.results[index + 1].date
                    if current_streak > longest_streak:
                        longest_streak = current_streak
                        stretches = [(start, end)]
                    elif current_streak == longest_streak:
                        stretches.append((start, end))
                    start = None

            elif start is None:
                start = result.date
                current_streak = 1
            else:
                current_streak += 1

            locations_done_so_far.add(result.location.id_)

        if start is not None:
            end: datetime.date = self.results[0].date
            if current_streak > longest_streak:
                longest_streak = current_streak
                stretches = [(start, end)]
            elif current_streak == longest_streak:
                stretches.append((start, end))

        return longest_streak, stretches

    @cached_property
    def floating_tourist_streak2(self) -> tuple[int, list[tuple[datetime.date, datetime.date]]]:
        """
        The number of consecutive parkruns that the runner has done (can miss
        weeks) in unique locations to each other (but could have been ran before
        outside of the streak). The streak can have occurred at any time and
        doesn't have to end with the most recent parkrun that the runner has
        done. The minimum value is 1 if they have done any parkruns at all and 0
        if they haven't done any. The first return is the number of parkruns in
        the streak, the second is a list of time periods in which the runner has
        achieved a streak of this length.
        """

        longest_streak: int = 0
        stretches: list[tuple[datetime.date, datetime.date]] = []

        if len(self.results) == 0:
            return longest_streak, stretches

        current_locations: set[int] = set()
        streak_end_index: int = 0

        for index, result in enumerate(self.results):

            if result.location.id_ in current_locations:

                # Save the streak starting at the previous parkrun that the
                # runner ran
                start: datetime.date = self.results[index - 1].date
                end: datetime.date = self.results[streak_end_index].date
                if len(current_locations) > longest_streak:
                    longest_streak = len(current_locations)
                    stretches = [(start, end)]
                elif len(current_locations) == longest_streak:
                    stretches.append((start, end))

                # Move the end of the streak backwards in time until it doesn't
                # contain the current location
                while result.location.id_ in current_locations:
                    current_locations.remove(self.results[streak_end_index].location.id_)
                    streak_end_index += 1

            current_locations.add(result.location.id_)

        # Save the streak starting at the last parkrun that the runner ran
        start: datetime.date = self.results[-1].date
        end: datetime.date = self.results[streak_end_index].date
        if len(current_locations) > longest_streak:
            longest_streak = len(current_locations)
            stretches = [(start, end)]
        elif len(current_locations) == longest_streak:
            stretches.append((start, end))

        return longest_streak, stretches

    @cached_property
    def re_index(self) -> int:
        """
        The number of events that the runner has done more than once.
        """

        return sum(1 for _, count in self.locations_counter.most_common() if count >= 2)

    @cached_property
    def p_index(self) -> int:
        """
        The highest integer p such that the runner has done at least p events,
        at least p times each.
        """

        p_index: int = 0
        for _, location_count in self.locations_counter.most_common():
            if location_count > p_index:
                p_index += 1

        return p_index

    @cached_property
    def pc_index(self) -> int:
        """
        The highest integer p such that the runner has done at least p events in
        each of at least p countries, at least p times each. Discontinued events
        are ignored since their country is unknown.
        """

        # Group the number of times each event was done by country, skipping
        # discontinued events
        location_counts_by_country: defaultdict[Country, list[int]] = defaultdict(list)
        for location, location_count in self.locations_counter.items():
            if location.country.id_ != 0:
                location_counts_by_country[location.country].append(location_count)

        # Calculate each country's own p-index (the highest p such that at
        # least p events in that country were done at least p times each), in
        # the same way as p_index
        country_p_indices: list[int] = []
        for location_counts in location_counts_by_country.values():
            country_p_index: int = 0
            for location_count in sorted(location_counts, reverse=True):
                if location_count > country_p_index:
                    country_p_index += 1
            country_p_indices.append(country_p_index)

        # Merge them: a country has at least p events done at least p times
        # each exactly when its p-index is at least p, so pc-index is the
        # highest p such that at least p countries have a p-index of at least p
        pc_index: int = 0
        for country_p_index in sorted(country_p_indices, reverse=True):
            if country_p_index > pc_index:
                pc_index += 1

        return pc_index

    @cached_property
    def c_index(self) -> int:
        """
        The highest integer c such that the runner has done at least c events in
        each of at least c countries. Discontinued events are ignored since
        their country is unknown.
        """

        locations_per_country: Counter[Country] = Counter(location.country for location in self.unique_locations if location.country.id_ != 0)

        c_index: int = 0
        for _, location_count in locations_per_country.most_common():
            if location_count > c_index:
                c_index += 1

        return c_index

    @cached_property
    def projected_age_category(self) -> AgeCategory | None:
        """
        Return a (non-standard) age category of the same format as normal but
        numbers adjusted to the current time
        """

        if self.latest_result is None or self.most_recent_age_category is None:
            return None

        min_age, max_age = projected_age_range(
            self.most_recent_age_category.min_age,
            self.most_recent_age_category.max_age,
            self.latest_result.date,
            datetime.date.today()
        )

        return AgeCategory(f"{self.most_recent_age_category.age_group}{self.most_recent_age_category.gender}{min_age}-{max_age}")

    def format_identity(self) -> str:
        estimated_age_cat: str = "" if self.projected_age_category is None else f" {self.projected_age_category}"
        return f"{self.name} ({self.number}){estimated_age_cat}"

    def __repr__(self) -> str:
        return f"Runner({self.format_identity()}, {len(self.results)} results {date_description(self.start_date, self.end_date)})"
