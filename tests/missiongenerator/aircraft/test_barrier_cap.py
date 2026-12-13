"""BARCAP/TARCAP racetracks fly DCS's Barrier CAP task; other racetracks don't."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from dcs import Mission, Point
from dcs.point import MovingPoint
from dcs.task import ControlledTask, EngageTargets, OrbitAction, Task

from game.ato import FlightType
from game.ato.flightplans.patrolling import PatrollingFlightPlan
from game.missiongenerator.aircraft.waypoints.barriercap import BarrierCapAction
from game.missiongenerator.aircraft.waypoints.racetrack import RaceTrackBuilder
from game.utils import feet, knots, nautical_miles

NOW = datetime(2026, 1, 1, 12, 0, 0)
PATROL_START = NOW + timedelta(minutes=20)
PATROL_END = NOW + timedelta(minutes=50)
ALTITUDE_M = int(feet(25000).meters)
PATROL_SPEED = knots(450)


def _builder(
    flight_type: FlightType,
    engage_range: Any = nautical_miles(35),
    doctrine_range: Any = nautical_miles(35),
) -> tuple[RaceTrackBuilder, Mission]:
    mission = Mission()
    flight_plan = Mock(spec=PatrollingFlightPlan)
    flight_plan.engagement_distance = engage_range
    flight_plan.patrol_speed = PATROL_SPEED
    flight_plan.patrol_start_time = PATROL_START
    flight_plan.patrol_end_time = PATROL_END
    settings = SimpleNamespace(
        ai_unlimited_fuel=False,
        plugins={},
        plugin_option=lambda _name: False,
    )
    game = SimpleNamespace(settings=settings)
    coalition = SimpleNamespace(
        game=game, doctrine=SimpleNamespace(cap_engagement_range=doctrine_range)
    )
    flight = SimpleNamespace(
        flight_type=flight_type,
        flight_plan=flight_plan,
        squadron=SimpleNamespace(coalition=coalition),
        coalition=coalition,
        client_count=0,
        unit_type=SimpleNamespace(dcs_unit_type=None),
    )
    builder = RaceTrackBuilder.__new__(RaceTrackBuilder)
    builder.flight = flight  # type: ignore[assignment]
    builder.package = object()  # type: ignore[assignment]
    builder.mission = mission
    builder.now = NOW
    builder.waypoint = SimpleNamespace(tot=None)  # type: ignore[assignment]
    # Tankers' TACAN setup needs mission data; only the orbit is under test.
    builder.configure_refueling_actions = lambda waypoint: None  # type: ignore[method-assign]
    return builder, mission


def _racetrack_point(builder: RaceTrackBuilder) -> MovingPoint:
    point = MovingPoint(Point(0, 0, builder.mission.terrain))
    point.alt = ALTITUDE_M
    builder.add_tasks(point)
    return point


def _orbit(point: MovingPoint) -> ControlledTask:
    controlled = [t for t in point.tasks if isinstance(t, ControlledTask)]
    assert len(controlled) == 1
    return controlled[0]


def test_barrier_cap_task_matches_the_mission_editor() -> None:
    task = BarrierCapAction(
        altitude=7620, speed=900, pattern=OrbitAction.OrbitPattern.RaceTrack
    )
    data = task.dict()
    assert data["id"] == "Barcap"
    assert data["params"] == {
        "altitude": 7620,
        "altitudeEdited": True,
        "pattern": "Race-Track",
        "speed": pytest.approx(250.0),
        "speedEdited": True,
    }


@pytest.mark.parametrize("flight_type", [FlightType.BARCAP, FlightType.TARCAP])
def test_cap_racetrack_engages_then_flies_barrier_cap(flight_type: FlightType) -> None:
    builder, mission = _builder(flight_type)
    point = _racetrack_point(builder)

    engage = [t for t in point.tasks if isinstance(t, EngageTargets)]
    assert len(engage) == 1
    assert engage[0].params["maxDist"] == int(nautical_miles(35).meters)

    orbit = _orbit(point)
    # Engage tasks first, so the flight fights instead of only orbiting.
    assert point.tasks.index(engage[0]) < point.tasks.index(orbit)

    inner = orbit.params["task"]
    assert inner["id"] == "Barcap"
    assert inner["params"]["pattern"] == "Race-Track"
    assert inner["params"]["altitude"] == ALTITUDE_M
    assert inner["params"]["speed"] == pytest.approx(int(PATROL_SPEED.kph) / 3.6)

    stop = orbit.params["stopCondition"]
    assert stop["time"] == int((PATROL_END - NOW).total_seconds())
    assert stop["userFlag"] == str(id(builder.package))
    assert any(
        t.comment == f"StopOrbit{id(builder.package)}"
        for t in mission.triggerrules.triggers
    )
    assert point.ETA == int((PATROL_START - NOW).total_seconds())


def test_sam_shortened_cap_keeps_bomber_range_with_barrier_cap() -> None:
    builder, _ = _builder(
        FlightType.BARCAP,
        engage_range=nautical_miles(20),
        doctrine_range=nautical_miles(35),
    )
    point = _racetrack_point(builder)
    ranges = sorted(
        t.params["maxDist"] for t in point.tasks if isinstance(t, EngageTargets)
    )
    assert ranges == [
        int(nautical_miles(20).meters),
        int(nautical_miles(35).meters),
    ]
    assert _orbit(point).params["task"]["id"] == "Barcap"


@pytest.mark.parametrize("flight_type", [FlightType.AEWC, FlightType.REFUELING])
def test_support_racetracks_keep_plain_orbit(flight_type: FlightType) -> None:
    builder, _ = _builder(flight_type)
    point = _racetrack_point(builder)
    assert not any(isinstance(t, EngageTargets) for t in point.tasks)
    assert not any(_ids(t) & {"Barcap"} for t in point.tasks)
    inner = _orbit(point).params["task"]
    assert inner["id"] == "Orbit"
    assert inner["params"]["pattern"] == "Race-Track"


def _ids(task: Task) -> set[str]:
    data = task.dict()
    inner = data["params"].get("task")
    return {data["id"], inner["id"]} if isinstance(inner, dict) else {data["id"]}
