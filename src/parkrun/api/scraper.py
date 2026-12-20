import datetime
import json
import logging
import time
from functools import cache
from typing import Any

import requests
from bs4 import BeautifulSoup, Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import parkrun
from parkrun.api.cache import check_cache_str, write_cache_str
from parkrun.api.parkrun_exception import ParkrunException
from parkrun.models.age_category import AgeCategory
from parkrun.models.age_grade import AgeGrade
from parkrun.models.country_collection import CountryCollection
from parkrun.models.event import Event
from parkrun.models.event_collection import EventCollection
from parkrun.models.event_result import EventResult
from parkrun.models.event_runner_result import EventRunnerResult
from parkrun.models.position import Position
from parkrun.models.time import Time

logger = logging.getLogger(__name__)

# Taken from https://github.com/BadgerHobbs/Parkrun-API-Python
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:93.0) Gecko/20100101 Firefox/93.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1"
})

# Retry once (immediately) upon a network error before the response headers
# arrive or a status code that might not happen again, unlike e.g. 405.
# If it still has a bad status, return the last response rather than
# raising RetryError so raise_for_status gives the status code
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=1,
    status_forcelist=[429, 500, 502, 503, 504],
    raise_on_status=False,
    retry_after_max=60,
)))

last_query: datetime.datetime = datetime.datetime.min

@cache
def fetch(url: str, type_name: str, file_name: str, is_cache_valid_forever: bool, err_msg_404: str | None = None) -> str:
    """
    Get the data of given type and file names from the given URL, checking and
    updating the cache and handling errors. If given, raise a ParkrunException
    with the given error message upon 404. If any other 4xx or 5xx status code
    is received or there is a network error (e.g. failing to connect, timing out
    or the connection dropping part way through) then return any old cache, or
    raise ParkrunException if nothing (even old) is in the cache.
    """

    # If it's in the cache, return that
    contents: str | None = check_cache_str(type_name, file_name, is_cache_valid_forever)
    if contents is not None:
        return contents

    # Sleep if hitting the website too frequently
    global last_query  # noqa: PLW0603 - module-level rate limiting state
    wait_secs: float = (
        datetime.timedelta(seconds=parkrun.get_min_secs_between_queries()) - \
        (datetime.datetime.now() - last_query)
    ).total_seconds()

    if wait_secs > 0:
        logger.debug("Rate limiting for %f seconds...", wait_secs)
        time.sleep(wait_secs)

    last_query = datetime.datetime.now()

    # Otherwise, try to fetch from the URL
    try:
        response: requests.Response = session.get(url, timeout=parkrun.get_request_timeout_secs())

        # If provided, handle 404s with a special error message
        if response.status_code == 404 and err_msg_404 is not None:
            raise ParkrunException(err_msg_404)

        # Raise a HTTPError for bad responses (4xx and 5xx)
        response.raise_for_status()

    # If can't connect, the connection drops part way through or the server
    # misbehaves then check the cache again, using any cached results. Errors
    # from our own bad URLs or headers aren't caught so bugs aren't hidden
    except (
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        requests.exceptions.HTTPError,
        requests.exceptions.ChunkedEncodingError,
        requests.exceptions.ContentDecodingError,
        requests.exceptions.TooManyRedirects,
        requests.exceptions.RetryError,
    ) as e:
        original_cache_force_valid: bool = parkrun._CACHE_FORCE_VALID
        parkrun._CACHE_FORCE_VALID = True
        contents = check_cache_str(type_name, file_name, is_cache_valid_forever)
        parkrun._CACHE_FORCE_VALID = original_cache_force_valid

        # If no cache at all then raise exception
        if contents is None:
            raise ParkrunException(f"Can't connect and no cache for {type_name}/{file_name}", e) from e

        # If there is an old cache then log a warning but return it
        logger.warning("Failed to connect so using old cache for %s/%s", type_name, file_name)
        return contents

    # Update the cache
    write_cache_str(type_name, file_name, response.text)

    return response.text

def find_tag(tag: Tag, name: str, class_: str | None = None) -> Tag:
    """
    Return the first tag inside the given one with the given name and, if
    given, class, asserting that there is one.
    """

    found: Tag | None = tag.find(name) if class_ is None else tag.find(name, class_=class_)
    assert found is not None, f"Unexpectedly found no '{name}' tag with class '{class_}'"
    return found

def get_attr(tag: Tag, attr: str) -> str:
    """
    Return the value of the given attribute of the given tag, or empty string if
    it doesn't have it.
    """

    value = tag.get(attr, "")
    assert isinstance(value, str), f"Unexpectedly found multiple values for attribute '{attr}'"
    return value

@cache
def _fetch_events_json() -> dict[str, dict[str, Any]]:
    json_str: str = fetch(
        url="https://images.parkrun.com/events.json",
        type_name="events",
        file_name="events.json",
        is_cache_valid_forever=False,
    )
    return json.loads(json_str)

@cache
def fetch_events() -> EventCollection:
    """
    Return an EventCollection with all events.
    """

    return EventCollection(_fetch_events_json())

@cache
def fetch_countries() -> CountryCollection:
    """
    Return a CountryCollection with all countries.
    """

    return CountryCollection(_fetch_events_json())

@cache
def fetch_event_result(
    location_name: str,
    event_date: datetime.date,
) -> EventResult:
    """
    Return an EventResult object containing all results at the given location
    on the given date.
    """

    event_date_str: str = event_date.strftime("%Y-%m-%d")

    # The URL depends on which country the location is in
    events: EventCollection = fetch_events()
    event: Event = events.get_event_by_name(location_name)
    if event.country.id_ == 0:
        raise ValueError("Event discontinued so can't fetch its results")

    html: str = fetch(
        url=f"https://{event.country.url}/{event.url_name}/results/{event_date_str}/",
        type_name="event_result",
        file_name=f"{event.url_name}-{event_date_str}.html",
        is_cache_valid_forever=True,
        err_msg_404=f"No event result exists at location '{location_name}' on {event_date_str}",
    )

    # Parse the HTML response
    soup = BeautifulSoup(html, "html.parser")

    info_h3: Tag = find_tag(find_tag(soup, "div", "Results-header"), "h3")

    if info_h3.text.strip().upper().endswith("CANCELLED"):
        raise ParkrunException("Cancelled")

    # Extract date
    date_text: str = find_tag(info_h3, "span", "format-date").text.strip()
    try:
        date: datetime.date = datetime.datetime.strptime(date_text, "%Y-%m-%d").date()
    except ValueError: # TODO: What if US format?
        date = datetime.datetime.strptime(date_text, "%d/%m/%Y").date()

    # Extract run number
    event_number: int = int(info_h3.find_all("span")[2].text.strip().removeprefix("#"))

    # Extract the tables with finishers and volunteers in
    tables: list[Tag] = soup.find_all("table")
    assert len(tables) == 2, f"Unexpectedly found {len(tables)} rather than 2 tables in event result page for location '{location_name}' on {event_date_str}"
    finishers_table, _volunteers_table = tables

    # Extract rows from the table
    finisher_rows: list[Tag] = finishers_table.find_all("tr")
    event_runner_results: list[EventRunnerResult] = []
    for row in finisher_rows[1:]: # Skip the header row

        # If this position hasn't been claimed then the position shows up, but
        # nothing else and the ID is 2214 for some reason. In this case, we
        # could add a special EventRunnerResult but instead we just skip it
        if int(get_attr(row, "data-runs")) == 0:
            continue

        cols: list[Tag] = row.find_all("td")
        parkrunner_col: Tag = find_tag(cols[1], "div", "compact")

        # Some parkrunners have no age category
        try:
            age_category = AgeCategory(get_attr(row, "data-agegroup"))
        except Exception:
            age_category = None

        event_runner_results.append(EventRunnerResult(
            position=Position(get_attr(row, "data-position")),
            name=get_attr(row, "data-name"),
            id_=int(get_attr(find_tag(parkrunner_col, "a"), "href").split("/")[-1]),
            gender=get_attr(row, "data-gender"),
            age_category=age_category,
            age_grade=AgeGrade(get_attr(row, "data-agegrade")),
            club=get_attr(row, "data-club"),
            groups=get_attr(row, "data-groups"),
            achievement=get_attr(row, "data-achievement"),
            time=Time.from_string(find_tag(cols[5], "div", "compact").text.strip()),
        ))

    # TODO: Volunteers table

    return EventResult(event, event_number, date, event_runner_results, len(finisher_rows) - 1)
