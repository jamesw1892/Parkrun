"""
The Periodic Table achievement: assign each chemical element symbol a different
location that can spell it, getting as many elements as possible.
"""

import logging
from collections import deque
from collections.abc import Callable, Sequence
from functools import cache

import unidecode

from parkrun.api.scraper import fetch_events
from parkrun.models.runner import Runner
from parkrun.models.runner_result import RunnerResult

logger = logging.getLogger(__name__)

ELEMENTS: Sequence[str] = "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og".split()  # noqa: SIM905 - more readable than a list of 118 strings

logger.debug("Loaded %d elements", len(ELEMENTS))


def normalise(name: str) -> str:
    """
    Return the name in the form used for comparisons: accents removed and
    lowercase.
    """

    return unidecode.unidecode(name).strip().lower()


# No parkrun starts with X so these use the relaxed rule in can_spell
ELEMENTS_ANYWHERE: set[str] = set(map(normalise, {"Xe"}))


def can_spell(element: str, location_name: str) -> bool:
    """
    Return whether the location name can be used for the element. It can if it
    starts with the element's first letter and each of the element's remaining
    letters appears somewhere in the rest of the name, in any order. Elements
    in ELEMENTS_ANYWHERE are an exception: all of their letters just need to
    appear somewhere in the name, in any order.
    """

    element = normalise(element)
    location_name = normalise(location_name)

    if element in ELEMENTS_ANYWHERE:
        return all(letter in location_name for letter in element)

    return location_name.startswith(element[0]) and all(letter in location_name[1:] for letter in element[1:])


@cache
def elements_by_rarity() -> list[str]:
    """
    Return ELEMENTS sorted by how many current adult parkrun events
    worldwide can spell them, fewest first. Elements with the same number stay
    in their given order.

    When a location can spell multiple free elements, taking the rarest one
    makes it least likely that a future location will need that element, and
    so least likely that the location will have to be moved later.
    """

    event_names: list[str] = [event.name for event in fetch_events() if event.is_adult()]
    num_events: dict[str, int] = {
        element: sum(1 for event_name in event_names if can_spell(element, event_name))
        for element in ELEMENTS
    }
    logger.debug("Number of events that can spell each element: %s", num_events)

    # Sort is stable so ties keep their given order
    return sorted(ELEMENTS, key=lambda element: num_events[element])


def best_assignment(
    elements: Sequence[str],
    location_names: Sequence[str],
    assignment: dict[str, str] | None = None,
    candidates: dict[str, list[str]] | None = None,
) -> dict[str, str]:
    """
    Return an assignment of elements to locations with as many elements
    assigned as possible, where each location is used at most once and each
    element is only assigned a location it can spell. Where there is a choice
    of which locations to use, locations earlier in location_names are
    preferred, so pass them in order of priority (e.g. first visited first).
    Similarly, where a location has a choice of elements, elements earlier in
    elements are preferred (e.g. rarest first).

    This is maximum bipartite matching: locations on one side, elements on the
    other, and an edge wherever the location can spell the element. It is
    solved with Kuhn's augmenting path algorithm:

    Go through the locations one at a time, trying to find each one an element
    while keeping every location assigned so far assigned (possibly to a
    different element). If one of the elements the current location can spell
    is free, take it. Otherwise, one of the locations holding those elements
    could move to a different element it can spell, freeing its element for the
    current location. If that element isn't free either, its location could
    move too, and so on. A chain of moves ending in a free element is an
    "augmenting path" and applying it increases the number of assigned elements
    by one without unassigning any location.

    The augmenting path is found with a breadth-first search so that it is the
    shortest possible, i.e. it moves the fewest already assigned locations. In
    particular, a free element is always taken if there is one. This keeps
    assignments as stable as possible as locations are added over time.

    If no augmenting path exists for a location then it can't be assigned
    without unassigning another, so it is left unassigned. It can be proven
    that this greedy order never has to be revisited: a location with no
    augmenting path now will never gain one later, so the result is optimal.

    Since a location, once assigned, only ever moves to a different element
    and never becomes unassigned, earlier locations are never given up in
    favour of later ones. So of all the optimal assignments, this uses the
    earliest locations possible. It also means that computing the assignment
    from scratch with a new location added to the end gives the same result as
    adding the new location to the previous assignment.

    So to add locations to a previous result, pass it as assignment (it isn't
    modified) and only the new locations as location_names.

    Each location's search visits each element at most once, so the whole
    thing takes at most locations * edges steps.

    candidates optionally maps location names to the elements they can spell,
    in the order of elements, and is filled in for any missing. Pass the same
    one to repeated calls to save recalculating them.
    """

    # Precompute the edges of the graph: which elements each location could be
    # used for, in the given order of elements for deterministic results.
    if candidates is None:
        candidates = {}
    for location_name in [*location_names, *(assignment or {}).values()]:
        if location_name not in candidates:
            candidates[location_name] = [element for element in elements if can_spell(element, location_name)]
    element_to_location: dict[str, str] = dict(assignment or {})
    location_to_element: dict[str, str] = {location_name: element for element, location_name in element_to_location.items()}

    def try_assign(new_location_name: str) -> bool:
        """
        Try to assign the new location an element using the shortest augmenting
        path. Return whether this succeeded.
        """

        # Breadth-first search over locations that could move. For each element
        # reached, record which location in the search reached it so the path
        # can be followed back. Each element is only reached once, so the first
        # time is by the shortest path, and elements already reached are skipped
        # to avoid going round in circles.
        queue: deque[str] = deque([new_location_name])
        reached_from: dict[str, str] = {}
        while queue:
            location_name = queue.popleft()
            for element in candidates[location_name]:
                if element in reached_from:
                    continue
                reached_from[element] = location_name

                if element in element_to_location:
                    # Taken, so try moving its location in a later step of the search
                    queue.append(element_to_location[element])
                    continue

                # Free, so apply the augmenting path: follow it back to the new
                # location, moving each location on it to the element after it
                path_element: str = element
                while True:
                    location_name = reached_from[path_element]
                    previous_element = location_to_element.get(location_name)
                    if previous_element is not None:
                        logger.debug("Moving %s from %s to %s", location_name, previous_element, path_element)
                    element_to_location[path_element] = location_name
                    location_to_element[location_name] = path_element
                    if location_name == new_location_name:
                        return True
                    assert previous_element is not None
                    path_element = previous_element

        return False

    for location_name in location_names:
        if not try_assign(location_name):
            logger.debug("Could not assign %s from candidates %s", location_name, candidates[location_name])

    return element_to_location


def addition(
    elements: Sequence[str],
    assignment: dict[str, str],
    new_location_name: str,
    candidates: dict[str, list[str]] | None = None,
) -> tuple[str, list[tuple[str, str]]] | None:
    """
    Given the best assignment of elements to locations (from best_assignment),
    return the element that would be newly assigned if the new location were
    added and the moves that would make that happen, or None if it wouldn't
    add one. The moves are the augmenting path (see best_assignment): each
    location on it and the element it would then be assigned. The first move
    is the new location's own and the last is to the newly assigned element,
    so there's just one if the new location can spell a free element itself.
    candidates is as for best_assignment.
    """

    new_assignment: dict[str, str] = best_assignment(elements, [new_location_name], assignment, candidates)
    if len(new_assignment) == len(assignment):
        return None

    # Follow the path from the new location: each takes the element of the
    # next, until one takes the free element
    location_to_element: dict[str, str] = {location_name: element for element, location_name in new_assignment.items()}
    moves: list[tuple[str, str]] = []
    location_name: str = new_location_name
    while True:
        element: str = location_to_element[location_name]
        moves.append((location_name, element))
        if element not in assignment:
            return element, moves
        location_name = assignment[element]


def _first_visit_location_names(runner: Runner) -> dict[str, RunnerResult]:
    """
    Return the name of each location the runner has visited, in order of first
    visit, mapped to their first result there.
    """

    # Results are most recent first so reverse to get the first result at each
    # location, in order of first visit
    first_results: dict[str, RunnerResult] = {}
    for result in reversed(runner.results):
        first_results.setdefault(result.location.name, result)
    return first_results


def periodic_table_achieved(runner: Runner) -> dict[str, RunnerResult]:
    """
    Return the best assignment of elements to the locations the runner has
    visited, with each element mapped to the runner's first result at its
    location. Locations are prioritised in order of first visit so that
    assignments stay as stable as possible as the runner visits new locations.
    """

    first_results: dict[str, RunnerResult] = _first_visit_location_names(runner)
    assignment: dict[str, str] = best_assignment(elements_by_rarity(), list(first_results))
    return {element: first_results[location_name] for element, location_name in assignment.items()}


def periodic_table_addition(runner: Runner) -> Callable[[str], tuple[str, list[tuple[str, str]]] | None]:
    """
    Return a function from the name of a location the runner hasn't done to
    the element it would add to their Periodic Table and the moves needed, as
    in addition.
    """

    elements: list[str] = elements_by_rarity()
    candidates: dict[str, list[str]] = {}
    assignment: dict[str, str] = best_assignment(elements, list(_first_visit_location_names(runner)), candidates=candidates)
    return lambda location_name: addition(elements, assignment, location_name, candidates)
