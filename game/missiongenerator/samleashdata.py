"""Data the samleash plugin's mission script needs, worked out from pydcs groups."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

from dcs.task import OptROE, Task
from dcs.unitgroup import FlyingGroup

from game.ato import FlightType
from game.data.units import UnitClass
from game.theater import MissionTarget, TheaterGroundObject
from game.theater.theatergroup import TheaterGroup

#: Flight types the script leashes. Escorts are left out: they stay with their
#: package wherever it goes, SAM cover included, so the strikers are never left
#: alone.
LEASHED_FLIGHT_TYPES = frozenset(
    {
        FlightType.BARCAP,
        FlightType.TARCAP,
        FlightType.SWEEP,
        FlightType.INTERCEPTION,
    }
)

#: Flight types the script only depth-limits: they may follow their package's
#: strikers into SAM cover, but never get more than a set distance deeper into a
#: SAM's ring than the deepest of them.
DEPTH_LIMITED_FLIGHT_TYPES = frozenset({FlightType.ESCORT})

#: Air-to-ground flights. While one of these is attacking a SAM site (its
#: package's target) and is closer to it than a leashed fighter flight, that
#: fighter may fight anywhere inside that SAM's ring to cover it.
STRIKER_FLIGHT_TYPES = frozenset(
    {
        FlightType.STRIKE,
        FlightType.SEAD,
        FlightType.DEAD,
        FlightType.SEAD_ESCORT,
        FlightType.SEAD_SWEEP,
        FlightType.BAI,
        FlightType.CAS,
        FlightType.ANTISHIP,
        FlightType.OCA_RUNWAY,
        FlightType.OCA_AIRCRAFT,
        FlightType.ARMED_RECON,
    }
)

#: Units whose loss takes a site's radar away. When all are dead the ring goes.
RADAR_UNIT_CLASSES = frozenset(
    {
        UnitClass.SEARCH_RADAR,
        UnitClass.TRACK_RADAR,
        UnitClass.SEARCH_TRACK_RADAR,
        UnitClass.TELAR,
    }
)

#: DCS AI.Option.Air.val.ROE.WEAPON_FREE: the ROE an aircraft has when none is set.
DCS_DEFAULT_AIR_ROE = 0


@dataclass(frozen=True)
class LeashFlightInfo:
    #: The ROE the flight fights with, restored after a bug-out.
    roe: int
    #: How the flight goes back to work: "station", "escort", "after" or "time".
    resume_mode: str
    #: DCS (1-based) waypoint number the resumed route starts from; 0 for "time".
    resume_index: int


def radar_unit_names(group: TheaterGroup) -> list[str]:
    names = []
    for unit in group.units:
        unit_type = unit.unit_type
        if not unit.alive or unit_type is None:
            continue
        if unit_type.unit_class in RADAR_UNIT_CLASSES:
            names.append(unit.unit_name)
    return names


def target_group_names(target: MissionTarget) -> list[str]:
    """DCS groups of the ground object a package attacks; none for other targets."""
    if not isinstance(target, TheaterGroundObject):
        return []
    return [group.group_name for group in target.groups]


def _task_ids(task: Task) -> set[str]:
    data = task.dict()
    ids = {str(data.get("id"))}
    inner = data.get("params", {}).get("task")
    if isinstance(inner, dict):
        ids.add(str(inner.get("id")))
    return ids


def _first_point_with(points: list[Any], *task_ids: str) -> Optional[int]:
    for index, point in enumerate(points):
        if any(set(task_ids) & _task_ids(task) for task in point.tasks):
            return index
    return None


def _last_roe(points: Iterable[Any]) -> int:
    roe = DCS_DEFAULT_AIR_ROE
    for point in points:
        for task in point.tasks:
            if isinstance(task, OptROE):
                roe = int(task.params["action"]["params"]["value"])
    return roe


def leash_flight_info(
    flight_type: FlightType, group: FlyingGroup[Any]
) -> LeashFlightInfo:
    points = list(group.points)
    roe = _last_roe(points)

    if flight_type is FlightType.ESCORT:
        index = _first_point_with(points, "Escort")
        if index is not None:
            return LeashFlightInfo(roe, "escort", index + 1)
    elif flight_type is FlightType.SWEEP:
        index = _first_point_with(points, "EngageTargets")
        if index is not None:
            # The sweep ends at the next waypoint; resume after it, homeward.
            return LeashFlightInfo(roe, "after", min(index + 3, len(points)))
    else:
        # BARCAP/TARCAP racetracks use DCS's Barrier CAP task ("Barcap").
        index = _first_point_with(points, "Barcap", "Orbit")
        if index is not None:
            return LeashFlightInfo(roe, "station", index + 1)
    # Unknown layout: resume at the first waypoint still ahead by its ETA.
    return LeashFlightInfo(roe, "time", 0)
