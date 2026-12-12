"""When AI flights toss (loft) their unguided bombs instead of overflying a target.

DCS 2.9.27 added a "Toss Attack" waypoint action. A flight tosses when its
``toss_mode`` is On, or when it is Auto and the automatic rules below say so. The
waypoint builders (game/missiongenerator/aircraft/waypoints) then swap their unguided
bomb attack for a toss.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Optional, TYPE_CHECKING, Type

from dcs.planes import A_20G, B_17G, Ju_88A4
from dcs.unittype import FlyingType

from game.ato.flighttype import FlightType
from game.ato.flightwaypointtype import FlightWaypointType
from game.ato.tossmode import TossMode
from game.data.weapons import Weapon
from game.utils import feet

if TYPE_CHECKING:
    from dcs.unitgroup import FlyingGroup

    from game.ato.flight import Flight
    from game.ato.flightwaypoint import FlightWaypoint


#: Flight types whose ingress builder has a bomb attack that a toss can replace.
TOSS_CAPABLE_FLIGHT_TYPES = {
    FlightType.DEAD,
    FlightType.SEAD,
    FlightType.STRIKE,
    FlightType.BAI,
}

#: Flight types that toss automatically whenever they carry unguided bombs.
ALWAYS_TOSS_FLIGHT_TYPES = {
    FlightType.DEAD,
    FlightType.SEAD,
    FlightType.SEAD_ESCORT,
    FlightType.SEAD_SWEEP,
}

#: Bombers that lack pydcs's large_parking_slot flag but still bomb level from
#: altitude. The flag covers the B-52H, B-1B, Tu-95MS, Tu-160 and Tu-22M3.
_EXTRA_HEAVY_BOMBERS: set[Type[FlyingType]] = {B_17G, Ju_88A4, A_20G}


def is_heavy_bomber(dcs_type: Type[FlyingType]) -> bool:
    """Heavy/level bombers, which keep bombing from altitude and never toss."""
    if dcs_type in _EXTRA_HEAVY_BOMBERS:
        return True
    return bool(getattr(dcs_type, "large_parking_slot", False))


def carries_unguided_bombs(weapons: Iterable[Optional[Weapon]]) -> bool:
    return any(w is not None and w.is_unguided_bomb for w in weapons)


def planned_weapons(flight: Flight) -> list[Weapon]:
    """Weapons on the flight's planned loadouts (before generation fallbacks)."""
    return [
        weapon
        for member in flight.iter_members()
        for weapon in member.loadout.pylons.values()
        if weapon is not None
    ]


def generated_weapons(group: FlyingGroup[Any]) -> list[Weapon]:
    """Weapons actually fitted to a generated DCS group, after all fallbacks."""
    weapons = []
    for unit in group.units:
        for pylon in unit.pylons.values():
            clsid = pylon.get("CLSID") if isinstance(pylon, dict) else None
            if clsid is None:
                continue
            weapon = Weapon.with_clsid(clsid)
            if weapon is not None:
                weapons.append(weapon)
    return weapons


@dataclass(frozen=True)
class TossDecision:
    #: True when the flight's bomb attack becomes a toss.
    toss: bool
    #: False when toss can't change anything for this flight (wrong flight type,
    #: helicopter, heavy bomber).
    applicable: bool
    #: Plain-English reason, shown as the Waypoints tab button's tooltip.
    reason: str


def target_inside_radar_sam_range(flight: Flight) -> bool:
    threat_zones = flight.coalition.opponent.threat_zone
    return threat_zones.threatened_by_radar_sam(flight.package.target.position)


def auto_toss_wanted(
    flight: Flight, weapons: Iterable[Optional[Weapon]]
) -> TossDecision:
    """What Auto means for this flight with these weapons."""
    if not carries_unguided_bombs(weapons):
        return TossDecision(False, True, "carries no unguided bombs")
    if flight.flight_type in ALWAYS_TOSS_FLIGHT_TYPES:
        return TossDecision(
            True, True, f"carries unguided bombs on a {flight.flight_type.value}"
        )
    if flight.flight_type is FlightType.STRIKE:
        if target_inside_radar_sam_range(flight):
            return TossDecision(
                True, True, "carries unguided bombs; target is inside enemy SAM range"
            )
        return TossDecision(False, True, "target is outside enemy SAM range")
    return TossDecision(
        False, True, f"{flight.flight_type.value} doesn't toss automatically"
    )


def decide_toss(
    flight: Flight, weapons: Optional[Iterable[Optional[Weapon]]] = None
) -> TossDecision:
    """Whether this flight tosses its unguided bombs.

    ``weapons`` defaults to the planned loadouts. Mission generation passes the
    weapons actually fitted to the DCS group instead.
    """
    if weapons is None:
        weapons = planned_weapons(flight)
    weapons = list(weapons)
    if is_heavy_bomber(flight.unit_type.dcs_unit_type):
        return TossDecision(False, False, "heavy bombers bomb level from altitude")
    if flight.is_helo:
        return TossDecision(False, False, "DCS doesn't offer toss for helicopters")

    mode = getattr(flight, "toss_mode", TossMode.AUTO)
    if mode is TossMode.OFF:
        decision = TossDecision(False, True, "set to Off for this flight")
    elif mode is TossMode.ON:
        if carries_unguided_bombs(weapons):
            decision = TossDecision(True, True, "forced On for this flight")
        else:
            decision = TossDecision(
                False, True, "forced On, but carries no unguided bombs"
            )
    else:
        decision = auto_toss_wanted(flight, weapons)

    if flight.flight_type not in TOSS_CAPABLE_FLIGHT_TYPES:
        return TossDecision(
            False,
            False,
            f"{flight.flight_type.value} has no bombing run that a toss can replace",
        )
    return decision


@dataclass(frozen=True)
class TossCheckboxState:
    text: str
    checked: bool
    tooltip: str
    enabled: bool


def toss_checkbox_state(flight: Flight) -> TossCheckboxState:
    """The Waypoints tab's "Toss attack" checkbox, from the planned loadout.

    Until the player clicks it, the box shows Auto's choice and its label says
    "(auto)". Ticking or unticking it sets the flight to On or Off.
    """
    decision = decide_toss(flight)
    intro = "Toss (loft) unguided bombs at the target instead of overflying it.\n\n"
    if not decision.applicable:
        return TossCheckboxState(
            "Toss attack (n/a)",
            False,
            intro + decision.reason.capitalize() + ".",
            False,
        )
    mode = getattr(flight, "toss_mode", TossMode.AUTO)
    if mode is TossMode.AUTO:
        text = "Toss attack (auto)"
        checked = decision.toss
    else:
        text = "Toss attack"
        checked = mode is TossMode.ON
    tooltip = intro + decision.reason.capitalize() + "."
    if mode is TossMode.AUTO:
        tooltip += (
            "\n\nAuto: on for SEAD and DEAD carrying unguided bombs, and for strike "
            "inside enemy radar SAM range. Tick or untick to choose yourself."
        )
    tooltip += (
        "\n\nDecided from the planned loadout. At mission generation the final "
        "loadout (after date or stock fallbacks) is used."
    )
    return TossCheckboxState(text, checked, tooltip, True)


def set_toss_checked(flight: Flight, checked: bool) -> None:
    """The player ticked or unticked the box: their choice replaces Auto."""
    flight.toss_mode = TossMode.ON if checked else TossMode.OFF


#: AI flights that toss fly their route (hold, join, ingress, split and other
#: en-route points) at this height above ground, to stay under the radar.
#: 350 ft was tried: wingmen sank into the sea in the turn to the ingress point.
TOSS_ROUTE_ALTITUDE = feet(1000)

#: Ingress waypoints whose mission builders swap the bomb run for a toss.
TOSS_INGRESS_TYPES = {
    FlightWaypointType.INGRESS_DEAD,
    FlightWaypointType.INGRESS_SEAD,
    FlightWaypointType.INGRESS_STRIKE,
    FlightWaypointType.INGRESS_BAI,
}

#: En-route waypoints flown low. Take-off, landing, divert, the target points,
#: refuelling (the tanker is at altitude) and bullseye keep their planned height.
TOSS_ROUTE_TYPES = TOSS_INGRESS_TYPES | {
    FlightWaypointType.ASCEND_POINT,
    FlightWaypointType.NAV,
    FlightWaypointType.LOITER,
    FlightWaypointType.JOIN,
    FlightWaypointType.SPLIT,
    FlightWaypointType.EGRESS,
    FlightWaypointType.CUSTOM,
}


def toss_route_waypoints(flight: Flight) -> list[FlightWaypoint]:
    try:
        waypoints = flight.flight_plan.waypoints
    except Exception:
        # No flight plan yet (or it can't be built right now).
        return []
    if not any(w.waypoint_type in TOSS_INGRESS_TYPES for w in waypoints):
        return []
    return [w for w in waypoints if w.waypoint_type in TOSS_ROUTE_TYPES]


def sync_toss_altitudes(
    flight: Flight, weapons: Optional[Iterable[Optional[Weapon]]] = None
) -> bool:
    """Put a tossing AI flight's route at 1,000 ft AGL. Returns True if changed.

    Each waypoint's planned altitude is kept so it can go back if the flight
    stops tossing (toss unticked, or no unguided bombs any more). Player flights
    keep their planned altitudes. ``weapons``: as for decide_toss; mission
    generation passes the final loadout.
    """
    waypoints = toss_route_waypoints(flight)
    if not waypoints:
        return False
    wanted = flight.client_count == 0 and decide_toss(flight, weapons).toss
    changed = False
    for waypoint in waypoints:
        saved = getattr(waypoint, "pre_toss_altitude", None)
        if wanted:
            low = waypoint.alt == TOSS_ROUTE_ALTITUDE and waypoint.alt_type == "RADIO"
            if saved is not None and low:
                continue
            if not low:
                # Not lowered yet, or the player changed it since: keep their
                # altitude to go back to.
                waypoint.pre_toss_altitude = (waypoint.alt, waypoint.alt_type)
            waypoint.alt = TOSS_ROUTE_ALTITUDE
            waypoint.alt_type = "RADIO"
            changed = True
        elif saved is not None:
            waypoint.alt, waypoint.alt_type = saved
            waypoint.pre_toss_altitude = None
            changed = True
    return changed
