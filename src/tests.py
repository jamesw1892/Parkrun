# unittest sets up instance variables in setUp rather than __init__
# pyright: reportUninitializedInstanceVariable=false

import datetime
import html
import io
import os
import random
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from typing import Any, ClassVar, cast, override
from unittest.mock import patch

import numpy as np
from matplotlib.path import Path
from parameterized import parameterized
from texttable import Texttable

from parkrun import _env_strtobool, projected_age_range
from parkrun.api.cache import HR_RESULT_END, HR_RESULT_START, max_parkruns_in_year, most_recent_parkrun
from parkrun.api.parkrun_exception import ParkrunException
from parkrun.api.utils import distance_km
from parkrun.graphs.activity import _get_num_months
from parkrun.maps.latest_update_map import latest_update_map
from parkrun.maps.londone_map import londone_map
from parkrun.maps.next_event_map import next_event_map
from parkrun.maps.voronoi import voronoi_cells, voronoi_layer
from parkrun.models.age_category import AgeCategory
from parkrun.models.age_grade import AgeGrade
from parkrun.models.country import Country
from parkrun.models.country_collection import CountryCollection
from parkrun.models.event import Event
from parkrun.models.event_result import EventResult
from parkrun.models.event_runner_result import EventRunnerResult
from parkrun.models.origin import Origin
from parkrun.models.pb import PB
from parkrun.models.position import Position
from parkrun.models.runner import Runner
from parkrun.models.runner_result import RunnerResult
from parkrun.models.time import Time
from parkrun.tables.achievements import location_achievements
from parkrun.tables.achievements.next_event import (
    format_periodic_table_moves,
    new_event_distances,
    next_event,
    parse_origin,
    resolve_origin,
)
from parkrun.tables.achievements.periodic_table import (
    ELEMENTS,
    addition,
    best_assignment,
    can_spell,
    elements_by_rarity,
    normalise,
    periodic_table_achieved,
    periodic_table_addition,
)
from parkrun.tables.runner_stats import age_category_at, format_events, num_finishers_at
from parkrun.tables.table_printer import TablePrinter

DUMMY_COUNTRY: Country = Country(0, "url", [0, 0, 0, 0])
DUMMY_POSITION: Position = Position("1")
DUMMY_TIME: Time = Time("00:00", datetime.timedelta())
DUMMY_AGE_GRADE: AgeGrade = AgeGrade("50.00%")
DUMMY_PB: PB = PB(False)
DUMMY_AGE_CATEGORY: AgeCategory = AgeCategory("SM20-24")

def make_event(id_: int = 0, name: str | None = None, lat: float = 0.0, long: float = 0.0, country: Country = DUMMY_COUNTRY, series: int = 1) -> Event:
    """
    Return an Event, with the name defaulting to "Name<id_>" and the URL name
    being the lowercase name without spaces.
    """
    if name is None:
        name = f"Name{id_}"
    return Event(id_, name, name.lower().replace(" ", "-"), lat, long, country, series)

DUMMY_EVENT: Event = make_event()
DUMMY_DATE: datetime.date = datetime.date(2026, 4, 11)

def make_result(event: Event = DUMMY_EVENT, date: datetime.date = DUMMY_DATE, run_number: int = 0) -> RunnerResult:
    """
    Return a RunnerResult with dummy position, time, age grade and PB.
    """
    return RunnerResult(event, date, run_number, DUMMY_POSITION, DUMMY_TIME, DUMMY_AGE_GRADE, DUMMY_PB)

def make_runner(results: list[RunnerResult] | None = None, name: str = "Name") -> Runner:
    """
    Return a Runner with the given results (most recent first) and no date
    limits.
    """
    return Runner(1, name, DUMMY_AGE_CATEGORY, results or [], datetime.date.min, datetime.date.max)

class TestStreaks(unittest.TestCase):
    @parameterized.expand([
        ([], (0, [])),
        ([datetime.date(2026, 4, 11)], (1, [(datetime.date(2026, 4, 11), datetime.date(2026, 4, 11))])),
        ([datetime.date(2026, 4, 11), datetime.date(2026, 4, 4)], (2, [(datetime.date(2026, 4, 4), datetime.date(2026, 4, 11))])),
        ([datetime.date(2026, 4, 11), datetime.date(2026, 3, 28)], (1, [(datetime.date(2026, 4, 11), datetime.date(2026, 4, 11)), (datetime.date(2026, 3, 28), datetime.date(2026, 3, 28))])),
        ([datetime.date(2026, 4, 11), datetime.date(2026, 3, 28), datetime.date(2026, 3, 21)], (2, [(datetime.date(2026, 3, 21), datetime.date(2026, 3, 28))])),
        ([datetime.date(2026, 4, 11), datetime.date(2026, 3, 28), datetime.date(2026, 3, 21), datetime.date(2026, 3, 7)], (2, [(datetime.date(2026, 3, 21), datetime.date(2026, 3, 28))])),
    ])
    def test_floating_streak(self, dates: list[datetime.date], expected: tuple[int, list[tuple[datetime.date, datetime.date]]]):
        runner = make_runner([make_result(date=date) for date in dates])
        self.assertEqual(runner.floating_streak, expected)

    @parameterized.expand([
        ([], (0, [])),
        ([(1, datetime.date(2026, 4, 11))], (1, [(datetime.date(2026, 4, 11), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 4, 4))], (2, [(datetime.date(2026, 4, 4), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 3, 28))], (2, [(datetime.date(2026, 3, 28), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (1, datetime.date(2026, 3, 28))], (1, [(datetime.date(2026, 4, 11), datetime.date(2026, 4, 11)), (datetime.date(2026, 3, 28), datetime.date(2026, 3, 28))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 4, 4)), (1, datetime.date(2026, 3, 28)), (3, datetime.date(2026, 3, 21))], (3, [(datetime.date(2026, 3, 21), datetime.date(2026, 4, 4))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 4, 4)), (1, datetime.date(2026, 3, 28)), (2, datetime.date(2026, 3, 21))], (2, [(datetime.date(2026, 4, 4), datetime.date(2026, 4, 11)), (datetime.date(2026, 3, 28), datetime.date(2026, 4, 4)), (datetime.date(2026, 3, 21), datetime.date(2026, 3, 28))])),
    ])
    def test_floating_tourist_streak2(self, results: list[tuple[int, datetime.date]], expected: tuple[int, list[tuple[datetime.date, datetime.date]]]):
        runner = make_runner([make_result(make_event(loc_id), date) for loc_id, date in results])
        self.assertEqual(runner.floating_tourist_streak2, expected)

    @parameterized.expand([
        ([], (0, [])),
        ([(1, datetime.date(2026, 4, 11))], (1, [(datetime.date(2026, 4, 11), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 4, 4))], (2, [(datetime.date(2026, 4, 4), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 3, 28))], (2, [(datetime.date(2026, 3, 28), datetime.date(2026, 4, 11))])),
        ([(1, datetime.date(2026, 4, 11)), (1, datetime.date(2026, 3, 28))], (1, [(datetime.date(2026, 3, 28), datetime.date(2026, 3, 28))])),
        ([(1, datetime.date(2026, 4, 11)), (2, datetime.date(2026, 4, 4)), (1, datetime.date(2026, 3, 28))], (2, [(datetime.date(2026, 3, 28), datetime.date(2026, 4, 4))])),
        ([(4, datetime.date(2026, 4, 18)), (3, datetime.date(2026, 4, 4)), (1, datetime.date(2026, 3, 28)), (2, datetime.date(2026, 3, 21)), (1, datetime.date(2026, 3, 14))], (2, [(datetime.date(2026, 3, 14), datetime.date(2026, 3, 21)), (datetime.date(2026, 4, 4), datetime.date(2026, 4, 18))])),
        ([(4, datetime.date(2026, 4, 25)), (3, datetime.date(2026, 4, 18)), (1, datetime.date(2026, 4, 11)), (5, datetime.date(2026, 4, 4)), (1, datetime.date(2026, 3, 28)), (2, datetime.date(2026, 3, 21)), (1, datetime.date(2026, 3, 14))], (2, [(datetime.date(2026, 3, 14), datetime.date(2026, 3, 21)), (datetime.date(2026, 4, 18), datetime.date(2026, 4, 25))])),
    ])
    def test_floating_tourist_streak(self, results: list[tuple[int, datetime.date]], expected: tuple[int, list[tuple[datetime.date, datetime.date]]]):
        runner = make_runner([make_result(make_event(loc_id), date) for loc_id, date in results])
        self.assertEqual(runner.floating_tourist_streak, expected)

class TestPcIndex(unittest.TestCase):
    @parameterized.expand([
        ("no_results", [], 0),
        ("one_run", [(1, 1)], 1),
        ("one_country_only", [(1, 1), (1, 1), (2, 1), (2, 1)], 1),
        ("two_countries_once_each", [(1, 1), (2, 2)], 1),
        ("two_countries_two_events_twice", [(1, 1), (1, 1), (2, 1), (2, 1), (3, 2), (3, 2), (4, 2), (4, 2)], 2),
        ("two_countries_one_short", [(1, 1), (1, 1), (2, 1), (2, 1), (3, 2), (3, 2), (4, 2)], 1),
        ("three_countries_limited_by_count", [(1, 1), (1, 1), (2, 1), (2, 1), (3, 2), (3, 2), (4, 2), (4, 2), (5, 3), (5, 3), (5, 3)], 2),
        ("discontinued_ignored", [(1, 1), (1, 1), (2, 1), (2, 1), (3, 0), (3, 0), (4, 0), (4, 0)], 1),
    ])
    def test_pc_index(self, _name: str, results: list[tuple[int, int]], expected: int):
        countries: dict[int, Country] = {country_id: Country(country_id, "url", [0, 0, 0, 0]) for _, country_id in results}
        runner = make_runner([make_result(make_event(loc_id, country=countries[country_id])) for loc_id, country_id in results])
        self.assertEqual(runner.pc_index, expected)

class TestCIndex(unittest.TestCase):
    @parameterized.expand([
        ("no_results", [], 0),
        ("one_run", [(1, 1)], 1),
        ("one_country_only", [(1, 1), (2, 1), (3, 1)], 1),
        ("two_countries_two_events", [(1, 1), (2, 1), (3, 2), (4, 2)], 2),
        ("repeats_dont_count", [(1, 1), (1, 1), (2, 1), (3, 2), (3, 2)], 1),
        ("three_countries_limited_by_count", [(1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 3), (7, 3)], 2),
        ("three_countries_three_events", [(1, 1), (2, 1), (3, 1), (4, 2), (5, 2), (6, 2), (7, 3), (8, 3), (9, 3)], 3),
        ("discontinued_ignored", [(1, 1), (2, 1), (3, 0), (4, 0)], 1),
    ])
    def test_c_index(self, _name: str, results: list[tuple[int, int]], expected: int):
        countries: dict[int, Country] = {country_id: Country(country_id, "url", [0, 0, 0, 0]) for _, country_id in results}
        runner = make_runner([make_result(make_event(loc_id, country=countries[country_id])) for loc_id, country_id in results])
        self.assertEqual(runner.c_index, expected)

class TestMostRecentParkrun(unittest.TestCase):

    def test_today_is_saturday_before_start(self):
        reference = datetime.datetime(2025, 8, 16, HR_RESULT_START - 1, 59)  # Saturday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 9, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_saturday_after_start(self):
        reference = datetime.datetime(2025, 8, 16, HR_RESULT_START)  # Saturday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 16, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_saturday_before_end(self):
        reference = datetime.datetime(2025, 8, 16, HR_RESULT_END)  # Saturday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 16, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_saturday_after_end(self):
        reference = datetime.datetime(2025, 8, 16, HR_RESULT_END, 1)  # Saturday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 16, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_sunday(self):
        reference = datetime.datetime(2025, 8, 17)  # Sunday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 16, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_monday(self):
        reference = datetime.datetime(2025, 8, 18)  # Monday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 16, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_today_is_friday(self):
        reference = datetime.datetime(2025, 8, 15)  # Friday
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 8, 9, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_christmas_day_before_start(self):
        reference = datetime.datetime(2025, 12, 25, HR_RESULT_START - 1, 59)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 20, HR_RESULT_END) # Saturday before Christmas
        self.assertEqual(result, expected)

    def test_christmas_day_after_start(self):
        reference = datetime.datetime(2025, 12, 25, HR_RESULT_START)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 25, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_christmas_day_before_end(self):
        reference = datetime.datetime(2025, 12, 25, HR_RESULT_END)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 25, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_christmas_day_after_end(self):
        reference = datetime.datetime(2025, 12, 25, HR_RESULT_END, 1)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 25, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_day_after_christmas_day(self):
        reference = datetime.datetime(2025, 12, 26)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 25, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_christmas_day_before_start(self):
        reference = datetime.datetime(2025, 12, 27, HR_RESULT_START - 1, 59)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 25, HR_RESULT_END) # Christmas
        self.assertEqual(result, expected)

    def test_sat_after_christmas_day_after_start(self):
        reference = datetime.datetime(2025, 12, 27, HR_RESULT_START)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 27, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_christmas_day_before_end(self):
        reference = datetime.datetime(2025, 12, 27, HR_RESULT_END)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 27, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_christmas_day_after_end(self):
        reference = datetime.datetime(2025, 12, 27, HR_RESULT_END, 1)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 27, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_new_years_day_before_start(self):
        reference = datetime.datetime(2026, 1, 1, HR_RESULT_START - 1, 59)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2025, 12, 27, HR_RESULT_END) # Saturday before NY
        self.assertEqual(result, expected)

    def test_new_years_day_after_start(self):
        reference = datetime.datetime(2026, 1, 1, HR_RESULT_START)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 1, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_new_years_day_before_end(self):
        reference = datetime.datetime(2026, 1, 1, HR_RESULT_END)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 1, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_new_years_day_after_end(self):
        reference = datetime.datetime(2026, 1, 1, HR_RESULT_END, 1)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 1, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_day_after_new_years_day(self):
        reference = datetime.datetime(2026, 1, 2)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 1, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_new_years_day_before_start(self):
        reference = datetime.datetime(2026, 1, 3, HR_RESULT_START - 1, 59)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 1, HR_RESULT_END) # NY
        self.assertEqual(result, expected)

    def test_sat_after_new_years_day_after_start(self):
        reference = datetime.datetime(2026, 1, 3, HR_RESULT_START)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 3, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_new_years_day_before_end(self):
        reference = datetime.datetime(2026, 1, 3, HR_RESULT_END)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 3, HR_RESULT_END)
        self.assertEqual(result, expected)

    def test_sat_after_new_years_day_after_end(self):
        reference = datetime.datetime(2026, 1, 3, HR_RESULT_END, 1)
        result = most_recent_parkrun(reference)
        expected = datetime.datetime(2026, 1, 3, HR_RESULT_END)
        self.assertEqual(result, expected)

class TestMaxParkrunsInYear(unittest.TestCase):
    @parameterized.expand([
        (2016, 55, "53 Saturdays and both special dates on weekdays"),
        (2021, 53, "52 Saturdays and Christmas Day on Saturday"),
        (2022, 54, "53 Saturdays and New Year's Day on Saturday"),
        (2023, 54, "52 Saturdays and both special dates on weekdays"),
        (2024, 54, "Leap year with 52 Saturdays and both special dates on weekdays"),
    ])
    def test_max_parkruns_in_year(self, year: int, expected: int, description: str):
        got: int = max_parkruns_in_year(year)
        self.assertEqual(got, expected, f"{description}: expected {expected} but got {got}")

    @parameterized.expand([
        (datetime.date(2026, 1, 1), 1, "New Year's Day only"),
        (datetime.date(2026, 9, 20), 39, "Through 20 September"),
        (datetime.date(2026, 12, 24), 52, "Before Christmas Day"),
        (datetime.date(2026, 12, 25), 53, "Including Christmas Day"),
    ])
    def test_max_parkruns_in_year_to_date(self, end_date: datetime.date, expected: int, description: str):
        got: int = max_parkruns_in_year(end_date.year, end_date=end_date)
        self.assertEqual(got, expected, f"{description}: expected {expected} but got {got}")

    @parameterized.expand([
        (datetime.date(2025, 1, 1), 0, "Before the requested year"),
        (datetime.date(2028, 1, 1), 54, "After the requested year"),
    ])
    def test_end_date_outside_requested_year(self, end_date: datetime.date, expected: int, description: str):
        got: int = max_parkruns_in_year(2026, end_date=end_date)
        self.assertEqual(got, expected, f"{description}: expected {expected} but got {got}")

    @parameterized.expand([
        (datetime.date(2026, 1, 1), 54, "From New Year's Day"),
        (datetime.date(2026, 1, 2), 53, "After New Year's Day, from Friday"),
        (datetime.date(2026, 1, 3), 53, "From first Saturday"),
        (datetime.date(2026, 1, 4), 52, "After first Saturday"),
        (datetime.date(2026, 12, 25), 2, "From Christmas Day"),
        (datetime.date(2026, 12, 26), 1, "From last Saturday"),
        (datetime.date(2026, 12, 27), 0, "After last Saturday"),
    ])
    def test_max_parkruns_in_year_from_date(self, start_date: datetime.date, expected: int, description: str):
        got: int = max_parkruns_in_year(start_date.year, start_date=start_date)
        self.assertEqual(got, expected, f"{description}: expected {expected} but got {got}")

    @parameterized.expand([
        (datetime.date(2026, 3, 1), datetime.date(2026, 3, 31), 4, "March"),
        (datetime.date(2026, 3, 7), datetime.date(2026, 3, 7), 1, "Single Saturday"),
        (datetime.date(2026, 3, 8), datetime.date(2026, 3, 13), 0, "Sunday to Friday"),
        (datetime.date(2026, 12, 20), datetime.date(2026, 12, 31), 2, "Christmas Day and the Saturday after"),
        (datetime.date(2025, 6, 1), datetime.date(2027, 6, 1), 54, "Period spanning the whole year"),
        (datetime.date(2026, 6, 1), datetime.date(2026, 5, 1), 0, "Start after end"),
        (datetime.date(2027, 1, 1), None, 0, "Start after the requested year"),
    ])
    def test_max_parkruns_in_year_between_dates(self, start_date: datetime.date, end_date: datetime.date | None, expected: int, description: str):
        got: int = max_parkruns_in_year(2026, start_date, end_date)
        self.assertEqual(got, expected, f"{description}: expected {expected} but got {got}")

class TestActivityGraph(unittest.TestCase):
    @parameterized.expand([
        (2025, 12, 2025, 12, 1),
        (2025, 11, 2025, 12, 2),
        (2025, 1, 2025, 12, 12),
        (2024, 1, 2025, 12, 24),
        (2024, 12, 2025, 12, 13),
        (2024, 12, 2025, 1, 2),
    ])
    def test_num_months(self, start_year: int, start_month: int, end_year: int, end_month: int, expected: int):
        self.assertEqual(_get_num_months(datetime.date(start_year, start_month, 1), datetime.date(end_year, end_month, 1)), expected)

class TestMyStrToBool(unittest.TestCase):
    ENV_VAR_NAME: str = "CACHE_FORCE_VALID"

    @parameterized.expand((
        (None, False, False),
        (None, True, True),
        ("", False, False),
        ("", True, True),
        ("invalid", False, False),
        ("invalid", True, True),
        ("y", False, True),
        ("y", True, True),
        ("yes", False, True),
        ("yes", True, True),
        ("t", False, True),
        ("t", True, True),
        ("true", False, True),
        ("true", True, True),
        ("True", False, True),
        ("True", True, True),
        ("on", False, True),
        ("on", True, True),
        ("1", False, True),
        ("1", True, True),
        ("n", False, False),
        ("n", True, False),
        ("no", False, False),
        ("no", True, False),
        ("f", False, False),
        ("f", True, False),
        ("false", False, False),
        ("false", True, False),
        ("False", False, False),
        ("False", True, False),
        ("off", False, False),
        ("off", True, False),
        ("0", False, False),
        ("0", True, False),
    ))
    def test_absent(self, value: str | None, default: bool, expected: bool):

        # Set the value in the environment
        if value is None:
            if TestMyStrToBool.ENV_VAR_NAME in os.environ:
                del os.environ[TestMyStrToBool.ENV_VAR_NAME]
        else:
            os.environ[TestMyStrToBool.ENV_VAR_NAME] = value

        self.assertEqual(_env_strtobool(TestMyStrToBool.ENV_VAR_NAME, default), expected)


class TestProjectedAgeRange(unittest.TestCase):
    @parameterized.expand([
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2026, 9, 19), 25, 29, "Same day"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2026, 9, 20), 25, 30, "Day after"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2027, 9, 18), 25, 30, "A year minus a day after"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2027, 9, 19), 26, 30, "A year after"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2027, 9, 20), 26, 31, "A year and a day after"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2028, 9, 18), 26, 31, "Two years minus a day after leap year"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2028, 9, 19), 27, 31, "Two years after leap year"),
        (25, 29, datetime.date(2026, 9, 19), datetime.date(2028, 9, 20), 27, 32, "Two years and a day after leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2028, 9, 19), 25, 29, "Same day leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2028, 9, 20), 25, 30, "Day after leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2029, 9, 18), 25, 30, "A year minus a day after leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2029, 9, 19), 26, 30, "A year after leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2029, 9, 20), 26, 31, "A year and a day after leap year"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2030, 9, 18), 26, 31, "Two years minus a day after"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2030, 9, 19), 27, 31, "Two years after"),
        (25, 29, datetime.date(2028, 9, 19), datetime.date(2030, 9, 20), 27, 32, "Two years and a day after"),
    ])
    def test_projected_age_range(
        self,
        start_min_age: int,
        start_max_age: int,
        date_of_age_category: datetime.date,
        today: datetime.date,
        expected_min_age: int,
        expected_max_age: int,
        description: str,
    ):
        got_min_age, got_max_age = projected_age_range(
            start_min_age,
            start_max_age,
            date_of_age_category,
            today,
        )
        self.assertEqual(got_min_age, expected_min_age, f"Min age: {description}: expected {expected_min_age} but got {got_min_age}")
        self.assertEqual(got_max_age, expected_max_age, f"Max age: {description}: expected {expected_max_age} but got {got_max_age}")

class TestPeriodicTable(unittest.TestCase):
    @parameterized.expand([
        ("Name", "name"),
        ("  Spaced Name ", "spaced name"),
        ("Émile Ölström", "emile olstrom"),
    ])
    def test_normalise(self, name: str, expected: str):
        self.assertEqual(normalise(name), expected)

    @parameterized.expand([
        ("H", "Hilltop", True),
        ("H", "Oakhill", False),
        ("He", "Hollowe", True),
        ("He", "Eastholm", False),
        ("He", "H", False),
        ("Cl", "Clay Fields", True),
        ("Cl", "Coldwater", True),
        ("Cl", "Crossways", False),
        ("Er", "Érmitage", True),
        ("Ni", "  nIGHTFIELD", True),
        ("Er", "Emmet", False),
        ("Xe", "Oxenmoor", True),
        ("Xe", "Exmoor", True),
        ("Xe", "Oxmoor", False),
    ])
    def test_can_spell(self, element: str, location_name: str, expected: bool):
        self.assertEqual(can_spell(element, location_name), expected)

    @parameterized.expand([
        ("empty", [], [], {}),
        ("no elements", [], ["Hill"], {}),
        ("no locations", ["H"], [], {}),
        ("cannot spell", ["O"], ["Park"], {}),
        ("earlier element preferred", ["He", "H"], ["Heath"], {"He": "Heath"}),
        ("earlier location preferred", ["H"], ["Hill", "Hall"], {"H": "Hill"}),
        ("free element taken", ["H", "He"], ["Hill", "Heath"], {"H": "Hill", "He": "Heath"}),
        ("location moved", ["H", "He"], ["Heath", "Hill"], {"He": "Heath", "H": "Hill"}),
        ("chain of moves", ["B", "Be", "Br"], ["Bere", "Bee", "Bay"], {"Br": "Bere", "Be": "Bee", "B": "Bay"}),
        ("unassignable left out", ["H", "He"], ["Heath", "Hill", "Hall"], {"He": "Heath", "H": "Hill"}),
    ])
    def test_best_assignment(self, _description: str, elements: list[str], location_names: list[str], expected: dict[str, str]):
        self.assertEqual(best_assignment(elements, location_names), expected)

    @staticmethod
    def _max_assignment_size(elements: list[str], location_names: list[str]) -> int:
        """
        Brute force the size of the largest possible assignment.
        """

        def search(index: int, used: frozenset[str]) -> int:
            if index == len(location_names):
                return 0
            best = search(index + 1, used)
            for element in elements:
                if element not in used and can_spell(element, location_names[index]):
                    best = max(best, 1 + search(index + 1, used | {element}))
            return best

        return search(0, frozenset())

    def test_best_assignment_random(self):
        rng = random.Random(0)
        elements = ["A", "Ab", "Ac", "B", "Ba", "Bc", "C", "Ca", "Cb"]
        for _ in range(200):
            location_names = list(dict.fromkeys("".join(rng.choice("abc") for _ in range(rng.randint(1, 4))).capitalize() for _ in range(rng.randint(0, 7))))
            assignment = best_assignment(elements, location_names)

            # Valid: each location used at most once and can spell its element
            self.assertEqual(len(set(assignment.values())), len(assignment))
            for element, location_name in assignment.items():
                self.assertTrue(can_spell(element, location_name))

            # Optimal
            self.assertEqual(len(assignment), self._max_assignment_size(elements, location_names), f"{location_names}: {assignment}")

            # Stable: adding a location never unassigns an existing one
            for i in range(len(location_names)):
                before = set(best_assignment(elements, location_names[:i]).values())
                after = set(best_assignment(elements, location_names[:i + 1]).values())
                self.assertLessEqual(before, after, f"{location_names[:i + 1]}")

    def test_elements_by_rarity(self):
        events = [
            make_event(1, "Hope"),
            make_event(2, "Hill"),
            make_event(3, "Hexley Juniors", series=2),
        ]
        elements_by_rarity.cache_clear()
        try:
            with patch("parkrun.tables.achievements.periodic_table.fetch_events", return_value=events):
                result = elements_by_rarity()
        finally:
            elements_by_rarity.cache_clear()

        # Junior events are ignored and ties keep the order of ELEMENTS
        self.assertEqual(result, [element for element in ELEMENTS if element not in {"H", "He", "Ho"}] + ["He", "Ho", "H"])

    def test_periodic_table_achieved(self):
        heath = make_event(1, "Heath")
        hill = make_event(2, "Hill")
        park = make_event(3, "Park")
        # Most recent first
        results = [
            make_result(park, datetime.date(2026, 4, 25), 4),
            make_result(hill, datetime.date(2026, 4, 18), 3),
            make_result(heath, datetime.date(2026, 4, 11), 2),
            make_result(heath, datetime.date(2026, 4, 4), 1),
        ]
        runner = make_runner(results)

        # Heath is visited first so takes H, then moves to He so Hill can have
        # H. Each element maps to the first result at its location.
        with patch("parkrun.tables.achievements.periodic_table.elements_by_rarity", return_value=["H", "He"]):
            self.assertEqual(periodic_table_achieved(runner), {"He": results[3], "H": results[1]})

    def test_periodic_table_achieved_no_results(self):
        runner = make_runner()
        with patch("parkrun.tables.achievements.periodic_table.elements_by_rarity", return_value=["H", "He"]):
            self.assertEqual(periodic_table_achieved(runner), {})

class TestEvent(unittest.TestCase):
    COUNTRIES: CountryCollection = CountryCollection({"countries": {
        "0": {"url": None, "bounds": [0, 0, 0, 0]},
        "97": {"url": "www.example.com", "bounds": [0, 0, 0, 0]},
    }})

    @staticmethod
    def make_event_dict(countrycode: int) -> dict[str, Any]:
        # GeoJSON feature in the format of events.json
        return {
            "id": 7,
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-1.25, 52.5]},
            "properties": {
                "eventname": "fakepark",
                "EventShortName": "Fake Park",
                "countrycode": countrycode,
                "seriesid": 1,
            },
        }

    def test_from_dict(self):
        event = Event.from_dict(self.make_event_dict(97), self.COUNTRIES)
        self.assertEqual(event.id_, 7)
        self.assertEqual(event.name, "Fake Park")
        self.assertEqual(event.url_name, "fakepark")
        self.assertEqual(event.country.id_, 97)
        self.assertTrue(event.is_adult())

    def test_from_dict_coordinates_are_long_lat(self):
        # GeoJSON coordinates are [longitude, latitude]
        event = Event.from_dict(self.make_event_dict(97), self.COUNTRIES)
        self.assertEqual(event.lat, 52.5)
        self.assertEqual(event.long, -1.25)

    def test_from_dict_unknown_country(self):
        event = Event.from_dict(self.make_event_dict(12345), self.COUNTRIES)
        self.assertEqual(event.country.id_, 0)

class TestVoronoi(unittest.TestCase):
    @staticmethod
    def unit_vectors(lat_long: np.ndarray) -> np.ndarray:
        lat_long = np.radians(lat_long)
        return np.column_stack([
            np.cos(lat_long[:, 0]) * np.cos(lat_long[:, 1]),
            np.cos(lat_long[:, 0]) * np.sin(lat_long[:, 1]),
            np.sin(lat_long[:, 0]),
        ])

    @parameterized.expand([
        ("few_southern", 5, -45, -10),
        ("few_anywhere", 6, -80, 80),
        ("near_poles", 5, -89, 89),
        ("near_equator", 10, -10, 10),
        ("northern", 40, 20, 60),
        ("many", 100, -60, 70),
    ])
    def test_each_point_in_nearest_locations_cell(self, _, num_locations: int, min_lat: float, max_lat: float):
        rng = np.random.default_rng(0)
        locations = np.column_stack([
            rng.uniform(min_lat, max_lat, num_locations),
            rng.uniform(-180, 180, num_locations),
        ])
        cells = voronoi_cells([(lat, long) for lat, long in locations])
        paths = [[Path(np.array(ring)) for ring in rings] for rings in cells]

        # Random points spread evenly over the sphere, avoiding the very edges
        # of the map
        num_points = 500
        points = np.column_stack([
            np.degrees(np.arcsin(rng.uniform(-0.995, 0.995, num_points))),
            rng.uniform(-179.99, 179.99, num_points),
        ])
        similarities = self.unit_vectors(points) @ self.unit_vectors(locations).T
        for (lat, long), similarity in zip(points, similarities, strict=True):
            nearest, second_nearest = np.argsort(similarity)[::-1][:2]
            # Cell edges are approximated by short straight lines, so skip
            # points almost equally close to two locations
            if similarity[nearest] - similarity[second_nearest] < 1e-5:
                continue
            containing = [i for i, cell in enumerate(paths) if any(path.contains_point((long, lat)) for path in cell)]
            self.assertEqual(containing, [nearest], f"({lat}, {long})")

    @parameterized.expand([
        ("north", 90),
        ("south", -90),
    ])
    def test_pole_cell_one_ring_across_map(self, _, pole: float):
        rng = np.random.default_rng(0)
        locations = np.column_stack([rng.uniform(-60, 60, 20), rng.uniform(-180, 180, 20)])
        cells = voronoi_cells([(lat, long) for lat, long in locations])
        pole_index = int(np.argmax(np.sign(pole) * locations[:, 0]))
        rings = cells[pole_index]
        # Otherwise the outlines where copies meet would be drawn down from
        # the pole, splitting the cell in two
        self.assertEqual(len(rings), 1)
        # Its sides going down from the pole are at the edges of the map or
        # beyond
        longs_at_pole = [long for long, lat in rings[0] if lat == pole]
        self.assertLessEqual(min(longs_at_pole), -180)
        self.assertGreaterEqual(max(longs_at_pole), 180)

    def test_layer_shares_cell_between_events_at_same_location(self):
        events = [
            make_event(i, lat=lat, long=long)
            for i, (lat, long) in enumerate([(0, 0), (0, 0), (50, 10), (-30, 100), (10, -120)])
        ]
        layer = voronoi_layer(events, lambda event: str(event.id_))
        # folium's inferred type for data is too loose
        features = cast(list[dict[str, dict[str, str]]], layer.data["features"])
        self.assertEqual([feature["properties"]["colour"] for feature in features], ["0", "2", "3", "4"])

    def test_layer_empty_with_too_few_locations(self):
        events = [make_event(i, lat=i, long=i) for i in range(3)]
        with self.assertLogs("parkrun.maps.voronoi", "WARNING"):
            layer = voronoi_layer(events, lambda event: "red")
        self.assertEqual(layer.data["features"], [])

class TestLatestUpdateMap(unittest.TestCase):
    def test_colours_legend_and_popups(self):
        event1 = make_event(1, "Park <1>", 51.0, 0.0)
        event2 = make_event(2, "Park 2", 52.0, 1.0)
        event_runners = {event1: [make_runner(name="Alice"), make_runner(name="Bob & co")], event2: [make_runner(name="Carol")]}
        with patch("parkrun.maps.latest_update_map.map_events") as map_events:
            latest_update_map(event_runners, datetime.date(2026, 10, 17))
        map_events.assert_called_once()
        events, _, colour, popup_html = map_events.call_args.args
        self.assertEqual(list(events), [event1, event2])
        self.assertFalse(map_events.call_args.kwargs["voronoi"])
        self.assertNotEqual(colour(event1), colour(event2))
        self.assertEqual(map_events.call_args.kwargs["legend"], {"<b>Park &lt;1&gt;</b>: Alice, Bob &amp; co": colour(event1), "<b>Park 2</b>: Carol": colour(event2)})
        self.assertEqual(popup_html(event1), "<b>Park &lt;1&gt;</b><br>Alice<br>Bob &amp; co")

    def test_no_events_no_map(self):
        with patch("parkrun.maps.latest_update_map.map_events") as map_events:
            latest_update_map({}, datetime.date(2026, 10, 17))
        map_events.assert_not_called()

class TestLonDoneMap(unittest.TestCase):
    @override
    def setUp(self):
        # One from each list, plus a junior and an unrelated event that should be left off
        self.lon_done: Event = make_event(1, "Bushy Park")
        self.lon_done_plus: Event = make_event(2, "Gunpowder")
        self.lon_done_plus_plus: Event = make_event(3, "Black Park")
        self.junior: Event = make_event(4, "Grovelands", series=2)
        self.other: Event = make_event(5, "Not In London")
        self.events: list[Event] = [self.lon_done, self.lon_done_plus, self.lon_done_plus_plus, self.junior, self.other]

    def run_map(self, runner_ids: list[int], runner: Runner | None = None) -> Any:
        with (
            patch("parkrun.maps.londone_map.fetch_events", return_value=self.events),
            patch("parkrun.maps.londone_map.fetch_runner_results", return_value=runner),
            patch("parkrun.maps.londone_map.map_events") as map_events,
            self.assertLogs("parkrun.maps.londone_map", "WARNING"),
        ):
            londone_map(runner_ids)
        map_events.assert_called_once()
        return map_events.call_args

    def test_one_runner(self):
        runner = make_runner([make_result(self.lon_done_plus), make_result(self.lon_done_plus), make_result(self.other)], name="Alice & co")
        events, _, colour, popup_html, voronoi, legend = self.run_map([1], runner).args
        self.assertEqual(list(events), [self.lon_done, self.lon_done_plus, self.lon_done_plus_plus])
        self.assertTrue(voronoi)
        self.assertEqual([colour(event) for event in events], ["red", "green", "purple"])
        self.assertEqual(popup_html(self.lon_done), "<b>Bushy Park</b><br>LonDone<br>Not done")
        self.assertEqual(popup_html(self.lon_done_plus), "<b>Gunpowder</b><br>LonDone+<br>Done 2 times")
        self.assertEqual(legend, {html.escape(runner.format_identity()): "green", "LonDone": "red", "LonDone+": "orange", "LonDone++": "purple"})

    def test_done_once(self):
        runner = make_runner([make_result(self.lon_done)])
        _, _, colour, popup_html, _, _ = self.run_map([1], runner).args
        self.assertEqual(colour(self.lon_done), "green")
        self.assertEqual(popup_html(self.lon_done), "<b>Bushy Park</b><br>LonDone<br>Done 1 time")

    def test_no_runners(self):
        events, _, colour, popup_html, _, legend = self.run_map([]).args
        self.assertEqual([colour(event) for event in events], ["red", "orange", "purple"])
        self.assertEqual(popup_html(self.lon_done_plus_plus), "<b>Black Park</b><br>LonDone++")
        self.assertEqual(legend, {"LonDone": "red", "LonDone+": "orange", "LonDone++": "purple"})

    def test_multiple_runners_error(self):
        with patch("parkrun.maps.londone_map.fetch_runner_results") as fetch_runner_results, self.assertRaises(ValueError):
            londone_map([1, 2])
        fetch_runner_results.assert_not_called()

class TestRunnerStatsEventInfo(unittest.TestCase):
    @override
    def setUp(self):
        self.event_a: Event = make_event(1, "Alpha")
        self.event_b: Event = make_event(2, "Beta")
        self.event_results: dict[tuple[str, datetime.date], EventResult] = {
            ("Alpha", datetime.date(2026, 4, 11)): self.make_event_result(self.event_a, [(2, "SM30-34"), (1, "VM35-39"), (4, None)], 3),
            ("Beta", datetime.date(2026, 4, 4)): self.make_event_result(self.event_b, [(1, "SM30-34")], 10),
        }

    @staticmethod
    def make_event_result(event: Event, runners: list[tuple[int, str | None]], num_finishers: int) -> EventResult:
        event_runner_results: list[EventRunnerResult] = [
            EventRunnerResult(DUMMY_POSITION, "Name", id_, "Male", AgeCategory(age_category) if age_category is not None else None, DUMMY_AGE_GRADE, "", "", "", DUMMY_TIME)
            for id_, age_category in runners
        ]
        return EventResult(event, 1, datetime.date(2026, 4, 11), event_runner_results, num_finishers)

    def fake_fetch_event_result(self, location_name: str, event_date: datetime.date) -> EventResult:
        if (location_name, event_date) not in self.event_results:
            raise ParkrunException("No cache")
        return self.event_results[(location_name, event_date)]

    def format(self, results: list[RunnerResult], extra: Callable[[RunnerResult], str | None]) -> str:
        with patch("parkrun.tables.runner_stats.fetch_event_result", side_effect=self.fake_fetch_event_result):
            return format_events(results, extra)

    def test_no_extra(self):
        self.assertEqual(format_events([make_result(self.event_a), make_result(self.event_b, datetime.date(2026, 4, 4))]), "2026-04-04 Beta; 2026-04-11 Alpha")

    def test_age_category_per_result(self):
        runner = make_runner()
        results = [make_result(self.event_a), make_result(self.event_b, datetime.date(2026, 4, 4))]
        self.assertEqual(self.format(results, lambda result: age_category_at(runner, result)), "2026-04-04 Beta when SM30-34; 2026-04-11 Alpha when VM35-39")

    def test_age_category_unknown(self):
        runner = make_runner()
        # Not in the event results, and an event result that can't be fetched
        not_there = make_result(self.event_a)
        runner.number = 3
        unfetchable = make_result(make_event(3, "Gamma"))
        self.assertEqual(self.format([not_there, unfetchable], lambda result: age_category_at(runner, result)), "2026-04-11 Alpha; 2026-04-11 Gamma")

    def test_no_age_category(self):
        runner = make_runner()
        runner.number = 4
        self.assertEqual(self.format([make_result(self.event_a)], lambda result: age_category_at(runner, result)), "2026-04-11 Alpha")

    def test_num_finishers(self):
        results = [make_result(self.event_a), make_result(self.event_b, datetime.date(2026, 4, 4)), make_result(make_event(3, "Gamma"))]
        self.assertEqual(self.format(results, num_finishers_at), "2026-04-04 Beta of 10; 2026-04-11 Alpha of 3; 2026-04-11 Gamma")

    def test_discontinued(self):
        with patch("parkrun.tables.runner_stats.fetch_event_result", side_effect=ValueError("Event discontinued")):
            self.assertIsNone(num_finishers_at(make_result()))

class TestTablePrinter(unittest.TestCase):
    COLUMNS: ClassVar[list[tuple[str, Any]]] = [("Name", "60%"), ("Count", 6), ("Place", "40%")]
    ROWS: ClassVar[list[list[Any]]] =[["A long made up name", 3, "Fakeville"], ["B", 12, "Nowhere"]]

    def draw(self, rows: list[list[Any]], incremental: bool) -> str:
        out = io.StringIO()
        with TablePrinter(self.COLUMNS, 40, incremental, file=out) as table:
            for row in rows:
                table.add_row(row)
        return out.getvalue()

    @parameterized.expand([
        (60, ["50%", 7, "50%", 7], [17, 7, 16, 7]),
        (61, ["50%", 7, "50%", 7], [17, 7, 17, 7]),
        (50, ["33.3%", "33.3%", "33.4%"], [13, 13, 14]),
        (20, [5, 6], [5, 6]),
        (None, [5, 6], [5, 6]),
    ])
    def test_calc_col_widths(self, max_width: int | None, widths: list[Any], expected: list[int]):
        self.assertEqual(TablePrinter.calc_col_widths(widths, max_width), expected)
        if any(isinstance(w, str) for w in widths):
            self.assertEqual(sum(expected) + 3 * len(expected) + 1, max_width)

    @parameterized.expand([
        (25, ["50%", "40%"]),
        (25, ["50", "50%"]),
        (25, ["abc%", "100%"]),
        (25, ["50%", 15, "50%"]),
        (12, ["99%", "1%"]),
        (40, ["-50%", "150%"]),
        (40, ["0%", "100%"]),
        (40, [-5, "100%"]),
        (40, [0, "100%"]),
        (10, [5, 6]),
        (None, [0, 5]),
        (None, [5, "100%"]),
    ])
    def test_calc_col_widths_invalid(self, max_width: int | None, widths: list[Any]):
        with self.assertRaises(ValueError):
            TablePrinter.calc_col_widths(widths, max_width)

    @parameterized.expand([([],), (ROWS,)])
    def test_incremental_matches_whole_table(self, rows: list[list[Any]]):
        widths = TablePrinter.calc_col_widths([w for _, w in self.COLUMNS], 40)
        expected = Texttable().set_cols_width(widths).header([h for h, _ in self.COLUMNS]).add_rows(rows, header=False).draw()
        self.assertEqual(self.draw(rows, True), expected + "\n")

    @parameterized.expand([([],), (ROWS,)])
    def test_all_at_once_fits_contents(self, rows: list[list[Any]]):
        expected = Texttable(40).header([h for h, _ in self.COLUMNS]).add_rows(rows, header=False).draw()
        self.assertEqual(self.draw(rows, False), expected + "\n")

    def test_incremental_prints_as_it_goes(self):
        out = io.StringIO()
        table = TablePrinter(self.COLUMNS, 40, file=out)
        self.assertIn("Name", out.getvalue())
        table.add_row(self.ROWS[0])
        self.assertIn("Fakeville", out.getvalue())

    def test_all_at_once_prints_at_finish(self):
        out = io.StringIO()
        table = TablePrinter([("Name", 5), ("Count", "100%")], 40, False, file=out)
        table.add_row(["A", 1])
        self.assertEqual(out.getvalue(), "")
        table.finish()
        self.assertIn("A", out.getvalue())

    def test_incremental_percentage_without_max_width(self):
        with self.assertRaises(ValueError):
            TablePrinter([("Name", "100%"), ("Count", 5)], None, file=io.StringIO())

    def test_incremental_fixed_widths_without_max_width(self):
        out = io.StringIO()
        with TablePrinter([("Name", 50), ("Count", 50)], None, file=out) as table:
            table.add_row(["A", 1])
        expected = Texttable().set_cols_width([50, 50]).header(["Name", "Count"]).add_rows([["A", 1]], header=False).draw()
        self.assertEqual(out.getvalue(), expected + "\n")

    def test_all_at_once_without_max_width(self):
        out = io.StringIO()
        with TablePrinter([("Name", 5), ("Count", "100%")], None, False, file=out) as table:
            table.add_row(["A " * 50, 1])
        expected = Texttable().header(["Name", "Count"]).add_rows([["A " * 50, 1]], header=False).draw()
        self.assertEqual(out.getvalue(), expected + "\n")

    def test_wrong_row_length(self):
        table = TablePrinter(self.COLUMNS, 40, file=io.StringIO())
        with self.assertRaises(ValueError):
            table.add_row(["A", 1])

    def test_finished(self):
        table = TablePrinter(self.COLUMNS, 40, file=io.StringIO())
        table.finish()
        with self.assertRaises(RuntimeError):
            table.add_row(self.ROWS[0])
        with self.assertRaises(RuntimeError):
            table.finish()

    def test_exception_does_not_finish(self):
        out = io.StringIO()
        with self.assertRaises(KeyError), TablePrinter(self.COLUMNS, 40, False, file=out) as table:
            table.add_row(self.ROWS[0])
            raise KeyError
        self.assertEqual(out.getvalue(), "")

class TestDistanceKm(unittest.TestCase):
    @parameterized.expand([
        ("same point", (51.5, -0.1, 51.5, -0.1), 0.0),
        ("one degree along equator", (0, 0, 0, 1), 111.19),
        ("across antimeridian", (0, 179.5, 0, -179.5), 111.19),
        ("pole to pole", (90, 0, -90, 0), 20015.09),
        ("antipodes", (10, 20, -10, -160), 20015.09),
    ])
    def test_distance_km(self, _description: str, points: tuple[float, float, float, float], expected: float):
        self.assertAlmostEqual(distance_km(*points), expected, places=1)

class TestPeriodicTableAddition(unittest.TestCase):
    ELEMENTS: ClassVar[list[str]] =["A", "Ab", "Ac", "B", "Ba", "Bc", "C", "Ca", "Cb"]

    @staticmethod
    def random_location_names(rng: random.Random) -> list[str]:
        return list(dict.fromkeys("".join(rng.choice("abc") for _ in range(rng.randint(1, 4))).capitalize() for _ in range(rng.randint(1, 7))))

    def test_best_assignment_extend(self):
        rng = random.Random(0)
        for _ in range(200):
            location_names = self.random_location_names(rng)
            for i in range(len(location_names) + 1):
                before = best_assignment(self.ELEMENTS, location_names[:i])
                before_copy = dict(before)
                extended = best_assignment(self.ELEMENTS, location_names[i:], before, {})
                self.assertEqual(extended, best_assignment(self.ELEMENTS, location_names), location_names)
                self.assertEqual(before, before_copy, "Previous assignment modified")

    @parameterized.expand([
        ("nothing assigned", ["H", "He"], {}, "Hill", ("H", [("Hill", "H")])),
        ("free element", ["H", "He"], {"H": "Heath"}, "Hope", ("He", [("Hope", "He")])),
        ("move to make room", ["H", "He"], {"H": "Heath"}, "Hill", ("He", [("Hill", "H"), ("Heath", "He")])),
        ("free element with others taken", ["B", "Be", "Br"], {"Br": "Bere", "Be": "Bee"}, "Bay", ("B", [("Bay", "B")])),
        ("long chain", ["B", "Be", "Br"], {"B": "Bee", "Be": "Bere"}, "Bay", ("Br", [("Bay", "B"), ("Bee", "Be"), ("Bere", "Br")])),
        ("no room", ["H", "He"], {"H": "Hill"}, "Hall", None),
        ("cannot spell", ["H"], {}, "Park", None),
        ("free element preferred to moving", ["H", "He", "Ho"], {"H": "Hill"}, "Hoe", ("He", [("Hoe", "He")])),
    ])
    def test_addition(self, _description: str, elements: list[str], assignment: dict[str, str], new_location_name: str, expected: tuple[str, list[tuple[str, str]]] | None):
        self.assertEqual(addition(elements, assignment, new_location_name), expected)

    def test_addition_matches_best_assignment(self):
        rng = random.Random(0)
        for _ in range(200):
            location_names = self.random_location_names(rng)
            for i in range(len(location_names)):
                before = best_assignment(self.ELEMENTS, location_names[:i])
                after = best_assignment(self.ELEMENTS, location_names[:i + 1])
                result = addition(self.ELEMENTS, before, location_names[i])
                description = f"{location_names[:i + 1]}: {result}"

                self.assertEqual(result is not None, len(after) == len(before) + 1, description)
                if result is None:
                    continue

                # The moves applied to the previous assignment give the new one
                element, moves = result
                location_to_element = {location_name: e for e, location_name in before.items()}
                location_to_element.update(moves)
                self.assertEqual(moves[0][0], location_names[i], description)
                self.assertEqual(moves[-1][1], element, description)
                self.assertEqual(set(after) - set(before), {element}, description)
                self.assertEqual({e: location_name for location_name, e in location_to_element.items()}, after, description)

    def test_periodic_table_addition(self):
        runner = make_runner([make_result(make_event(1, "Heath"))])
        with patch("parkrun.tables.achievements.periodic_table.elements_by_rarity", return_value=["H", "He"]):
            addition_func = periodic_table_addition(runner)
        self.assertEqual(addition_func("Hill"), ("He", [("Hill", "H"), ("Heath", "He")]))
        self.assertEqual(addition_func("Hall"), ("He", [("Hall", "H"), ("Heath", "He")]))
        self.assertIsNone(addition_func("Park"))

    @parameterized.expand([
        ("direct", [("Frome", "Fr")], ""),
        ("one move", [("Teddington", "Te"), ("Tring", "Tb")], "takes Te, Tring moves to Tb"),
        ("two moves", [("Bay", "B"), ("Bee", "Be"), ("Bere", "Br")], "takes B, Bee moves to Be, Bere moves to Br"),
    ])
    def test_format_periodic_table_moves(self, _description: str, moves: list[tuple[str, str]], expected: str):
        self.assertEqual(format_periodic_table_moves(moves), expected)

class TestNextEvent(unittest.TestCase):
    @override
    def setUp(self):
        self.home: Event = make_event(1, "Apple", 0, 0)
        self.away: Event = make_event(2, "Orchard", 0, 1)
        self.events: list[Event] = [self.home, self.away, make_event(3, "Orchard juniors", 0, 0.5, series=2)]

    @parameterized.expand([
        ("lat long", "51.5,-0.25", Origin("51.5, -0.25", 51.5, -0.25)),
        ("lat long with spaces", " -12 , 34.5 ", Origin("-12.0, 34.5", -12.0, 34.5)),
        ("event name", "orchard", Origin("Orchard", 0, 1, make_event(2, "Orchard", 0, 1))),
    ])
    def test_parse_origin(self, _description: str, origin: str, expected: Origin):
        self.assertEqual(parse_origin(origin, self.events), expected)

    def test_parse_origin_suggests_close_matches(self):
        with self.assertRaisesRegex(ValueError, "did you mean 'Orchard'"):
            parse_origin("Orchrd", self.events)

    def test_parse_origin_out_of_range(self):
        with self.assertRaises(ValueError):
            parse_origin("91,0", self.events)

    def resolve(self, runner: Runner, origin_setting: str | None = None) -> Origin:
        with (
            patch("parkrun.tables.achievements.next_event.fetch_events", return_value=self.events),
            patch("parkrun.tables.achievements.next_event.get_origin", return_value=origin_setting),
        ):
            return resolve_origin(runner)

    def test_resolve_origin_most_common(self):
        gone = make_event(0, "Gone (discontinued)")
        runner = make_runner([make_result(self.away), make_result(gone), make_result(gone), make_result(self.home), make_result(self.home)])
        self.assertEqual(self.resolve(runner).event, self.home)

    def test_resolve_origin_tie_most_recent(self):
        runner = make_runner([make_result(self.away), make_result(self.home), make_result(self.home), make_result(self.away)])
        self.assertEqual(self.resolve(runner).event, self.away)

    def test_resolve_origin_setting(self):
        runner = make_runner([make_result(self.home)])
        self.assertEqual(self.resolve(runner, "Orchard").event, self.away)

    def test_resolve_origin_no_results(self):
        with self.assertRaises(ValueError):
            self.resolve(make_runner())

    def test_new_event_distances(self):
        far = make_event(4, "Far", 0, 3)
        self.events.insert(0, far)
        runner = make_runner([make_result(self.home)])
        with patch("parkrun.tables.achievements.next_event.fetch_events", return_value=self.events):
            distances = new_event_distances(runner, Origin.from_event(self.home))
        # Done and junior events are left out, and nearest come first
        self.assertEqual(list(distances), [self.away, far])
        self.assertAlmostEqual(distances[self.away], 111.19, places=1)

    def test_next_event_needs_one_runner(self):
        with patch("parkrun.tables.achievements.next_event.fetch_runner_results") as fetch_runner_results:
            for runner_ids in ([], [1, 2]):
                with self.assertRaisesRegex(ValueError, "exactly one parkrunner"):
                    next_event(runner_ids, datetime.date.min, datetime.date.max)
            fetch_runner_results.assert_not_called()

    def run_command(
        self,
        command: Any,
        events: list[Event],
        runner: Runner,
        map_target: str,
        elements: list[str] | None = None,
        limit: int | None = None,
        achievements: list[str] | None = None,
        parts: list[str] | None = None,
    ) -> tuple[str, Any]:
        """
        Run the command on the runner with the given events and settings,
        returning what it printed and the call to its map function.
        """

        location_achievements.cache_clear()
        out = io.StringIO()
        try:
            with (
                patch("parkrun.tables.achievements.fetch_events", return_value=events),
                patch("parkrun.tables.achievements.next_event.fetch_events", return_value=events),
                patch("parkrun.tables.achievements.next_event.fetch_runner_results", return_value=runner),
                patch("parkrun.tables.achievements.next_event.get_origin", return_value=None),
                patch("parkrun.tables.achievements.next_event.get_next_event_limit", return_value=limit),
                patch("parkrun.tables.achievements.next_event.get_achievements", return_value=achievements),
                patch("parkrun.tables.achievements.next_event.get_parts", return_value=parts),
                patch("parkrun.tables.achievements.periodic_table.elements_by_rarity", return_value=elements or []),
                patch(map_target) as map_func,
                redirect_stdout(out),
            ):
                command([1], datetime.date.min, datetime.date.max)
        finally:
            location_achievements.cache_clear()
        map_func.assert_called_once()
        return out.getvalue(), map_func.call_args

    def next_event_setup(self) -> tuple[list[Event], Runner, Event, Event, Event]:
        gone = make_event(0, "Gone (discontinued)")
        brean_bay = make_event(5, "Brean Bay", 0, 1)
        bushy_park = make_event(6, "Bushy Park", 0, 2)
        ash = make_event(7, "Ash", 0, 3)
        events = [ash, bushy_park, self.home, brean_bay]
        runner = make_runner([make_result(gone), make_result(self.home), make_result(self.home)])
        return events, runner, brean_bay, bushy_park, ash

    def test_next_event(self):
        events, runner, brean_bay, bushy_park, ash = self.next_event_setup()

        out, call = self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", ["B"], limit=2)
        origin, progress = call.args

        self.assertEqual(origin.event, self.home)
        self.assertEqual(progress, {
            brean_bay: ["Alphabet (B)", "Bay Watch", "Periodic Table (B)"],
            bushy_park: ["Alphabet (B)", "LonDone", "Periodic Table (B)"],
            ash: [],
        })
        self.assertIn("from Apple", out)
        # Only up to the limit in the table
        self.assertIn("Brean Bay", out)
        self.assertIn("Bushy Park", out)
        self.assertNotIn("Ash", out)

    def test_next_event_filtered(self):
        events, runner, brean_bay, bushy_park, _ = self.next_event_setup()

        out, call = self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", ["B"], achievements=["periodic TABLE", "bay watch"])
        _, progress = call.args

        # Only the given achievements, in the order given, and only events
        # making progress towards them
        self.assertEqual(progress, {
            brean_bay: ["Periodic Table (B)", "Bay Watch"],
            bushy_park: ["Periodic Table (B)"],
        })
        self.assertIn("towards Periodic Table, Bay Watch", out)
        self.assertNotIn("Alphabet", out)

    def test_next_event_periodic_table_moves(self):
        heath = make_event(1, "Heath", 0, 0)
        hill = make_event(2, "Hill", 0, 1)
        runner = make_runner([make_result(heath)])
        _, call = self.run_command(next_event, [heath, hill], runner, "parkrun.tables.achievements.next_event.next_event_map", ["H", "He"], achievements=["Periodic Table"])
        self.assertEqual(call.args[1], {hill: ["Periodic Table (He: takes H, Heath moves to He)"]})

    def test_next_event_unknown_achievement(self):
        events, runner, _, _, _ = self.next_event_setup()
        with self.assertRaisesRegex(ValueError, "did you mean 'Alphabet'"):
            self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", achievements=["Alphabett"])

    def alphabet_setup(self) -> tuple[list[Event], Runner, Event, Event, Event]:
        brook = make_event(5, "Brook", 0, 2)
        bridge = make_event(6, "Bridge", 0, 1)
        cedar = make_event(7, "Cedar", 0, 0.5)
        events = [self.home, brook, bridge, cedar, make_event(8, "Ash", 0, 0.1)]
        runner = make_runner([make_result(self.home)])
        return events, runner, brook, bridge, cedar

    def test_next_event_parts(self):
        events, runner, brook, bridge, _ = self.alphabet_setup()

        out, call = self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", achievements=["alphabet"], parts=["b", "A"], limit=1)
        _, progress = call.args

        # Only events ticking the given parts, all on the map but only up to
        # the limit in the table
        self.assertEqual(progress, {bridge: ["Alphabet (B)"], brook: ["Alphabet (B)"]})
        self.assertIn("towards Alphabet (B, A)", out)
        self.assertIn("Already done: A", out)
        self.assertIn("Bridge", out)
        self.assertNotIn("Brook", out)
        self.assertNotIn("Cedar", out)

    def test_next_event_parts_periodic_table(self):
        heath = make_event(1, "Heath", 0, 0)
        hill = make_event(2, "Hill", 0, 1)
        hoe = make_event(3, "Hoe", 0, 2)
        park = make_event(4, "Park", 0, 3)
        runner = make_runner([make_result(heath)])

        _, call = self.run_command(next_event, [heath, hill, hoe, park], runner, "parkrun.tables.achievements.next_event.next_event_map", ["H", "He", "Ho"], achievements=["Periodic Table"], parts=["he"])

        # Each event is shown under the element it would add next
        self.assertEqual(call.args[1], {hill: ["Periodic Table (He: takes H, Heath moves to He)"], hoe: ["Periodic Table (He)"]})

    @parameterized.expand([
        ("none", None),
        ("two", ["Alphabet", "Bay Watch"]),
    ])
    def test_next_event_parts_need_one_achievement(self, _description: str, achievements: list[str] | None):
        events, runner, _, _, _ = self.alphabet_setup()
        with self.assertRaisesRegex(ValueError, "--part needs exactly one --achievement"):
            self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", achievements=achievements, parts=["B"])

    def test_next_event_unknown_part(self):
        events, runner, _, _, _ = self.alphabet_setup()
        with self.assertRaisesRegex(ValueError, "Unknown Compass Club part 'Norht', did you mean 'North'"):
            self.run_command(next_event, events, runner, "parkrun.tables.achievements.next_event.next_event_map", achievements=["Compass Club"], parts=["Norht"])

class TestNextEventMap(unittest.TestCase):
    @override
    def setUp(self):
        self.home: Event = make_event(1, "Home <1>", 0, 0)
        self.new: Event = make_event(2, "New & Co", 0, 1)
        self.other: Event = make_event(4, "Other", 0, 3)
        self.origin: Origin = Origin.from_event(self.home)

    def test_next_event_map(self):
        with patch("parkrun.maps.next_event_map.map_events") as map_events:
            next_event_map(self.origin, {self.new: ["Alphabet (N)"], self.other: []})
        events, _ = map_events.call_args.args
        kwargs = map_events.call_args.kwargs
        popup_html = kwargs["popup_html"]
        # Only the new events, not the origin, in the default colour
        self.assertEqual(list(events), [self.new, self.other])
        self.assertNotIn("colour", kwargs)
        self.assertNotIn("legend", kwargs)
        self.assertTrue(kwargs["voronoi"])
        self.assertEqual(popup_html(self.new), "<b>New &amp; Co</b><br>111 km from Home &lt;1&gt;<br>Alphabet (N)")
        self.assertEqual(popup_html(self.other), "<b>Other</b><br>334 km from Home &lt;1&gt;<br>New location only")

    def test_next_event_map_origin_coordinates(self):
        origin = Origin("1.0, 2.0", 1.0, 2.0)
        with patch("parkrun.maps.next_event_map.map_events") as map_events:
            next_event_map(origin, {self.new: ["Alphabet (N)"]})
        self.assertIn("km from 1.0, 2.0", map_events.call_args.kwargs["popup_html"](self.new))

if __name__ == "__main__":
    unittest.main()
