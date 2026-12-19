"""Rules that keep AI fighters out of enemy SAM coverage ("SAM leash").

Shared by the mission-generation export (the samleash plugin's Lua script turns
fighters away at these rings) and by flight planning (fighters near the rings get
a shorter commit range so fewer chases start towards SAMs).

A "leash ring" is drawn around every live enemy air-defence site whose threat
range is over MIN_LEASH_SITE_RANGE. Its radius is the site's threat range (or a
none at all for very long-range SAMs such as the SA-5, which only count when
they fire) plus LEASH_MARGIN.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional, Sequence, TYPE_CHECKING

from dcs import Point
from shapely.geometry import LineString, Point as ShapelyPoint

from game.utils import Distance, meters, nautical_miles

if TYPE_CHECKING:
    from game.ato import Flight
    from game.coalition import Coalition
    from game.settings import Settings
    from game.theater import TheaterGroundObject
    from game.theater.theatergroup import TheaterGroup

#: Identifier of the plugin that turns the whole feature on and off.
SAM_LEASH_PLUGIN = "samleash"

#: Sites with a threat range at or below this are ignored (short-range guns such
#: as the ZU-23 and Vulcan, whose ceiling DCS cannot report). SA-9/SA-13-type
#: SHORADs (about 2.3-2.7 NM) are leashed; the altitude rule lets fighters above
#: their ceiling pass over them.
MIN_LEASH_SITE_RANGE = nautical_miles(2)

#: Sites with a threat range over this are "shot only": no ring (fighters may
#: fly inside their range), but a launch at a flight still sends it cold. Set so
#: that only the SA-5 (138 NM) qualifies; the next longest is the Kirov-class
#: cruiser at 103 NM, and the SA-10 is 65 NM.
LONG_RANGE_SAM_THRESHOLD = nautical_miles(110)

#: Auto-planner: a long-range SAM (over LONG_RANGE_SAM_THRESHOLD, i.e. the
#: SA-5) only blocks targets inside this fraction of its threat range, otherwise
#: it would put nearly every target on the map out of bounds. The site itself is
#: still a normal DEAD target.
LONG_RANGE_BLOCKING_FRACTION = 0.4

#: Added to every ring, so fighters turn before they reach the real envelope.
LEASH_MARGIN = nautical_miles(5)

#: Planning: a fighter's commit range stops this far short of the nearest ring.
ENGAGE_RANGE_BUFFER = nautical_miles(5)

#: Planning: commit ranges are never shortened below this.
MIN_ENGAGE_RANGE = nautical_miles(10)

#: Planning: only SAMs with a threat range over this stop a fighter sweep's leg
#: (SA-2, SA-3, SA-6, SA-11, Hawk, SA-10...). Shorter-range sites (SA-8, SA-15,
#: SA-9/13, Roland, guns, MANPADS) are flown over at sweep height.
SWEEP_STOP_MIN_SITE_RANGE = nautical_miles(8)

#: Planning: a sweep leg ends this far outside such a SAM's WEZ, just clear of
#: the script's keep-out line (WEZ + 3 NM) and its 25 s look-ahead.
SWEEP_STOP_MARGIN = nautical_miles(7)

#: Planning: step used to walk a sweep leg looking for the first stop ring.
SWEEP_STOP_STEP = nautical_miles(0.25)


#: Planning: a TARCAP racetrack is pulled back towards its own side by at most
#: this much to get out of SAM cover.
TARCAP_MAX_PULL_BACK = nautical_miles(50)

#: Planning: step used to pull a TARCAP racetrack back.
TARCAP_PULL_BACK_STEP = nautical_miles(0.5)


@dataclass(frozen=True)
class LeashRing:
    """A circle fighters should not enter. radius includes LEASH_MARGIN."""

    position: Point
    radius: Distance


def sam_leash_enabled(settings: Settings) -> bool:
    """True when the samleash plugin is ticked (it is on by default)."""
    value = settings.plugins.get(SAM_LEASH_PLUGIN, True)
    return value is True


def is_leash_site(threat_range: Distance) -> bool:
    return threat_range > MIN_LEASH_SITE_RANGE


def is_shot_only_site(threat_range: Distance) -> bool:
    """True for very long-range SAMs (the SA-5): no ring, only launches count."""
    return threat_range > LONG_RANGE_SAM_THRESHOLD


def blocking_threat_range(threat_range: Distance) -> Distance:
    """Threat range the auto-planner treats as blocking targets.

    The full threat range, except for long-range SAMs (the SA-5), which only
    count within LONG_RANGE_BLOCKING_FRACTION of it.
    """
    if is_shot_only_site(threat_range):
        return threat_range * LONG_RANGE_BLOCKING_FRACTION
    return threat_range


def leash_range(threat_range: Distance) -> Distance:
    """The site's WEZ, before margin: its full threat range."""
    return threat_range


def ring_for(position: Point, threat_range: Distance) -> Optional[LeashRing]:
    if not is_leash_site(threat_range) or is_shot_only_site(threat_range):
        return None
    return LeashRing(position, leash_range(threat_range) + LEASH_MARGIN)


def rings_for_groups(
    groups: Iterable[tuple[TheaterGroundObject, TheaterGroup]],
) -> list[LeashRing]:
    rings = []
    for ground_object, group in groups:
        ring = ring_for(ground_object.position, group.max_threat_range())
        if ring is not None:
            rings.append(ring)
    return rings


def enemy_leash_rings(coalition: Coalition) -> list[LeashRing]:
    """Rings around the live air defences of the coalition's opponent."""
    enemy = coalition.opponent.player
    theater = coalition.game.theater
    return rings_for_groups(
        (ground_object, group)
        for cp in theater.control_points_for(enemy)
        for ground_object in cp.ground_objects
        for group in ground_object.groups
    )


def distance_outside_rings(
    route: Sequence[Point], rings: Iterable[LeashRing]
) -> Optional[Distance]:
    """Closest gap between the route and the edge of any ring.

    Negative when the route enters a ring. None when there are no rings.
    """
    if not route:
        return None
    if len(route) == 1:
        geometry: ShapelyPoint | LineString = ShapelyPoint(route[0].x, route[0].y)
    else:
        geometry = LineString([(p.x, p.y) for p in route])
    closest: Optional[float] = None
    for ring in rings:
        gap = (
            geometry.distance(ShapelyPoint(ring.position.x, ring.position.y))
            - ring.radius.meters
        )
        if closest is None or gap < closest:
            closest = gap
    return None if closest is None else meters(closest)


def threat_aware_engage_range(
    default: Distance, route: Sequence[Point], rings: Iterable[LeashRing]
) -> Distance:
    """min(default, gap to the nearest ring - buffer), never below the minimum.

    A default that is already below the minimum is left alone.
    """
    gap = distance_outside_rings(route, rings)
    if gap is None:
        return default
    limited = max(MIN_ENGAGE_RANGE, gap - ENGAGE_RANGE_BUFFER)
    return min(default, limited)


def engage_range_for_flight(
    flight: Flight, default: Distance, route: Sequence[Point]
) -> Distance:
    """The commit range for a fixed-wing AI fighter flying route."""
    if flight.is_helo:
        return default
    if not sam_leash_enabled(flight.coalition.game.settings):
        return default
    return threat_aware_engage_range(
        default, route, enemy_leash_rings(flight.coalition)
    )


def escort_route(flight: Flight) -> list[Point]:
    """The part of an escort's route where it escorts: join point to split point."""
    from game.ato.flightwaypointtype import FlightWaypointType

    points: list[Point] = []
    escorting = False
    for waypoint in flight.flight_plan.waypoints:
        if waypoint.waypoint_type is FlightWaypointType.JOIN:
            escorting = True
        if escorting:
            points.append(waypoint.position)
        if escorting and waypoint.waypoint_type is FlightWaypointType.SPLIT:
            break
    if not points:
        points = [w.position for w in flight.flight_plan.waypoints]
    return points


def escort_engage_range(flight: Flight, default: Distance) -> Distance:
    """Escort commit range, measured from the escorted part of its route."""
    return engage_range_for_flight(flight, default, escort_route(flight))


def sweep_stop_ring_for(position: Point, threat_range: Distance) -> Optional[LeashRing]:
    """The ring a sweep leg stops at for one site, or None if it is flown over."""
    if threat_range <= SWEEP_STOP_MIN_SITE_RANGE or is_shot_only_site(threat_range):
        return None
    return LeashRing(position, threat_range + SWEEP_STOP_MARGIN)


def sweep_stop_rings(coalition: Coalition) -> list[LeashRing]:
    """Rings around the opponent's live medium and long-range SAMs."""
    enemy = coalition.opponent.player
    theater = coalition.game.theater
    rings = []
    for cp in theater.control_points_for(enemy):
        for ground_object in cp.ground_objects:
            for group in ground_object.groups:
                ring = sweep_stop_ring_for(
                    ground_object.position, group.max_threat_range()
                )
                if ring is not None:
                    rings.append(ring)
    return rings


def sweep_end_point(start: Point, target: Point, rings: Iterable[LeashRing]) -> Point:
    """Where a sweep leg from start towards target stops.

    The last point on the straight line before it enters any ring; the target
    if it never does; start if start is already inside one.
    """
    ring_list = list(rings)

    def inside(p: Point) -> bool:
        return any(p.distance_to_point(r.position) < r.radius.meters for r in ring_list)

    if inside(start):
        return start
    length = start.distance_to_point(target)
    steps = max(1, int(length // SWEEP_STOP_STEP.meters))
    last = start
    for i in range(1, steps + 1):
        fraction = i / steps
        here = start.new_in_same_map(
            start.x + (target.x - start.x) * fraction,
            start.y + (target.y - start.y) * fraction,
        )
        if inside(here):
            return last
        last = here
    return target


def pull_back_racetrack(
    start: Point, end: Point, rings: Iterable[LeashRing]
) -> tuple[Point, Point]:
    """Moves a racetrack away from the enemy until it is clear of every ring.

    end is the end nearest the enemy, so the track slides from end towards
    start, keeping its length and direction. If nowhere within
    TARCAP_MAX_PULL_BACK is clear, the position furthest out of the rings is
    used (the mission script then holds the flight at the edge).
    """
    ring_list = list(rings)
    length = end.distance_to_point(start)
    if not ring_list or length <= 0:
        return start, end
    back_x = (start.x - end.x) / length
    back_y = (start.y - end.y) / length

    def shifted(p: Point, metres: float) -> Point:
        return p.new_in_same_map(p.x + back_x * metres, p.y + back_y * metres)

    best = (start, end)
    best_gap: Optional[Distance] = None
    steps = int(TARCAP_MAX_PULL_BACK.meters // TARCAP_PULL_BACK_STEP.meters)
    for i in range(steps + 1):
        metres = i * TARCAP_PULL_BACK_STEP.meters
        track = (shifted(start, metres), shifted(end, metres))
        gap = distance_outside_rings(track, ring_list)
        if gap is None or gap.meters >= 0:
            return track
        if best_gap is None or gap > best_gap:
            best, best_gap = track, gap
    return best
