import datetime
import math
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from typing import Protocol, Self, TypeVar


class _Comparable(Protocol):
    def __lt__(self, other: Self, /) -> bool: ...

T = TypeVar("T")
K = TypeVar("K", bound=_Comparable)

def maximals(iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    """
    Analagous to the max(iterable, key) function but returns a list of all
    elements of the given iterable that have the maximum value according to key.
    """

    it: Iterator[T] = iter(iterable)
    try:
        first: T = next(it)
    except StopIteration:
        return []

    max_key: K = key(first)
    values: list[T] = [first]
    for value in it:
        this_key: K = key(value)
        if max_key < this_key:
            max_key = this_key
            values = [value]
        elif this_key == max_key:
            values.append(value)

    return values

def minimals(iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    """
    Analagous to the min(iterable, key) function but returns a list of all
    elements of the given iterable that have the minimum value according to key.
    """

    it: Iterator[T] = iter(iterable)
    try:
        first: T = next(it)
    except StopIteration:
        return []

    min_key: K = key(first)
    values: list[T] = [first]
    for value in it:
        this_key: K = key(value)
        if this_key < min_key:
            min_key = this_key
            values = [value]
        elif this_key == min_key:
            values.append(value)

    return values

def most_common(counter: Counter[T]) -> tuple[list[T], int]:
    """
    Given a counter, return the maximum number of any one thing and the list of
    all of those things with the maximum value.
    """

    frequencies: list[tuple[T, int]] = counter.most_common()
    values: list[T] = []
    max_frequency: int = frequencies[0][1] if len(frequencies) > 0 else 0
    for value, frequency in frequencies:
        if frequency != max_frequency:
            break
        values.append(value)

    return (values, max_frequency)

def date_description(start_date: datetime.date, end_date: datetime.date) -> str:
    """
    Return a human-readable message describing the date range.
    """

    if start_date == datetime.date.min:
        if end_date == datetime.date.max:
            return "from all time"
        else:
            return f"up to {end_date}"
    else:
        if end_date == datetime.date.max:
            return f"since {start_date}"
        else:
            return f"between {start_date} and {end_date}"

EARTH_RADIUS_KM: float = 6371.0

def distance_km(lat1: float, long1: float, lat2: float, long2: float) -> float:
    """
    Return the great circle distance in km between two points given in degrees,
    using the haversine formula.
    """

    lat1, long1, lat2, long2 = map(math.radians, (lat1, long1, lat2, long2))
    a: float = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((long2 - long1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
