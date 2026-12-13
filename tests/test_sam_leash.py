from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

from dcs import Mission, Point
from dcs.planes import F_4E_45MC
from dcs.task import ControlledTask, EscortTaskAction, OptROE, OrbitAction
from dcs.terrain import Terrain

from game.ato import FlightType
from game.missiongenerator.luagenerator import LuaData, LuaGenerator
from game.missiongenerator.missiondata import MissionData
from game.missiongenerator.aircraft.waypoints.barriercap import BarrierCapAction
from game.missiongenerator.aircraft.waypoints.racetrack import cap_engage_tasks
from game.missiongenerator.samleashdata import LEASHED_FLIGHT_TYPES, leash_flight_info
from game.plugins import LuaPluginManager
from game.samleash import (
    LeashRing,
    MIN_ENGAGE_RANGE,
    engage_range_for_flight,
    is_leash_site,
    is_shot_only_site,
    leash_range,
    ring_for,
    threat_aware_engage_range,
)
from game.theater.player import Player
from game.utils import nautical_miles

DOCTRINE_RANGE = nautical_miles(50)
NM = nautical_miles(1).meters


def point(x_nm: float, y_nm: float = 0.0) -> Point:
    return Point(x_nm * NM, y_nm * NM, MagicMock(spec=Terrain))


def ring_at(x_nm: float, threat_nm: float) -> LeashRing:
    ring = ring_for(point(x_nm), nautical_miles(threat_nm))
    assert ring is not None
    return ring


# Engage-range maths -------------------------------------------------------


def test_full_range_with_no_sams() -> None:
    route = [point(0), point(20)]
    assert threat_aware_engage_range(DOCTRINE_RANGE, route, []) == DOCTRINE_RANGE


def test_full_range_when_sams_are_far_away() -> None:
    # SA-6 (~13 NM) 200 NM away: ring 18 NM, gap ~162 NM.
    route = [point(0), point(20)]
    rings = [ring_at(220, 13)]
    assert threat_aware_engage_range(DOCTRINE_RANGE, route, rings) == DOCTRINE_RANGE


def test_shortened_near_a_sam() -> None:
    # Hawk (24 NM) centred 60 NM past the end of the route: ring 29 NM,
    # gap 31 NM, minus the 5 NM buffer = 26 NM.
    route = [point(0), point(20)]
    rings = [ring_at(80, 24)]
    result = threat_aware_engage_range(DOCTRINE_RANGE, route, rings)
    assert abs(result.nautical_miles - 26) < 0.01


def test_never_below_the_minimum() -> None:
    # The route passes straight through the ring.
    route = [point(0), point(100)]
    rings = [ring_at(50, 24)]
    assert threat_aware_engage_range(DOCTRINE_RANGE, route, rings) == MIN_ENGAGE_RANGE


def test_small_default_is_not_raised_to_the_minimum() -> None:
    route = [point(0), point(100)]
    rings = [ring_at(50, 24)]
    small = nautical_miles(5)
    assert threat_aware_engage_range(small, route, rings) == small


def test_sa5_is_shot_only_with_no_ring() -> None:
    sa5 = nautical_miles(137.7)
    assert is_shot_only_site(sa5)
    assert leash_range(sa5) == sa5
    assert ring_for(point(0), sa5) is None
    assert not is_shot_only_site(nautical_miles(102.6))  # Kirov keeps a ring


def test_sa10_and_patriot_keep_full_rings() -> None:
    assert leash_range(nautical_miles(64.8)) == nautical_miles(64.8)
    assert leash_range(nautical_miles(54)) == nautical_miles(54)
    assert leash_range(nautical_miles(102.6)) == nautical_miles(102.6)


def test_short_range_sites_are_ignored() -> None:
    assert not is_leash_site(nautical_miles(2))
    assert not is_leash_site(nautical_miles(1.1))  # ZU-23 / Vulcan
    assert is_leash_site(nautical_miles(2.3))  # SA-9
    assert is_leash_site(nautical_miles(3.1))
    assert ring_for(point(0), nautical_miles(2)) is None


def _fake_flight(plugins: dict[str, Any], is_helo: bool = False) -> Any:
    settings = SimpleNamespace(plugins=plugins)
    game = SimpleNamespace(settings=settings)
    return SimpleNamespace(is_helo=is_helo, coalition=SimpleNamespace(game=game))


def test_plugin_off_gives_plain_doctrine_range() -> None:
    flight = _fake_flight({"samleash": False})
    route = [point(0), point(100)]
    assert engage_range_for_flight(flight, DOCTRINE_RANGE, route) == DOCTRINE_RANGE


def test_helicopters_keep_their_range() -> None:
    flight = _fake_flight({"samleash": True}, is_helo=True)
    route = [point(0), point(100)]
    assert engage_range_for_flight(flight, DOCTRINE_RANGE, route) == DOCTRINE_RANGE


# Lua export ---------------------------------------------------------------


def _fake_unit(name: str, unit_class: Any, alive: bool = True) -> Any:
    from game.data.units import UnitClass

    return SimpleNamespace(
        unit_name=name,
        alive=alive,
        is_ship=False,
        unit_type=SimpleNamespace(unit_class=getattr(UnitClass, unit_class)),
    )


def test_air_defence_entry_has_leash_fields() -> None:
    group = SimpleNamespace(
        group_name="0042 | SA-6 group",
        units=[
            _fake_unit("0043 | Straight Flush", "SEARCH_TRACK_RADAR"),
            _fake_unit("0044 | Launcher", "LAUNCHER"),
            _fake_unit("0045 | Dead radar", "SEARCH_RADAR", alive=False),
        ],
    )
    ground_object = SimpleNamespace(
        name="SA-6 site",
        position=point(10, 20),
        control_point=SimpleNamespace(captured=Player.RED),
    )
    lua = LuaData("dcsRetribution")
    red = lua.add_item("RedAA")
    LuaGenerator.add_air_defence_item(
        red, cast(Any, ground_object), cast(Any, group), nautical_miles(137.7)
    )
    text = lua.create_operations_lua()

    assert 'name = "SA-6 site"' in text
    assert 'dcsGroupName = "0042 | SA-6 group"' in text
    assert 'coalition = "red"' in text
    assert 'leash = "true"' in text
    assert 'isShip = "false"' in text
    assert 'radarUnits = {"0043 | Straight Flush"}' in text
    assert f'leashRange = "{nautical_miles(137.7).meters}"' in text
    assert 'shotOnly = "true"' in text


def _cap_group(mission: Mission, with_roe: bool) -> Any:
    group = mission.flight_group_inflight(
        mission.country("USA"), "CAP 1", F_4E_45MC, point(0), 6000
    )
    group.add_waypoint(point(10), 6000)
    orbit_point = group.add_waypoint(point(20), 6000)
    orbit = ControlledTask(OrbitAction(altitude=6000, speed=800))
    orbit.stop_after_time(3600)
    orbit_point.tasks.append(orbit)
    group.add_waypoint(point(30), 6000)
    if with_roe:
        group.points[0].tasks.append(OptROE(OptROE.Values.OpenFire))
    return group


def test_cap_resumes_at_its_racetrack_point() -> None:
    info = leash_flight_info(FlightType.BARCAP, _cap_group(Mission(), False))
    assert info.resume_mode == "station"
    assert info.resume_index == 3  # DCS waypoints count from 1
    assert info.roe == 0  # none set: DCS air default, weapon free


def test_cap_resumes_at_its_barrier_cap_racetrack_point() -> None:
    mission = Mission()
    group = mission.flight_group_inflight(
        mission.country("USA"), "CAP 1", F_4E_45MC, point(0), 6000
    )
    group.add_waypoint(point(10), 6000)
    orbit_point = group.add_waypoint(point(20), 6000)
    orbit = ControlledTask(BarrierCapAction(altitude=6000, speed=800))
    orbit.stop_after_time(3600)
    orbit_point.tasks.append(orbit)
    group.add_waypoint(point(30), 6000)
    info = leash_flight_info(FlightType.BARCAP, group)
    assert info.resume_mode == "station"
    assert info.resume_index == 3


def test_flight_roe_is_exported() -> None:
    info = leash_flight_info(FlightType.TARCAP, _cap_group(Mission(), True))
    assert info.roe == OptROE.Values.OpenFire


def test_escort_resumes_with_its_escort_task() -> None:
    mission = Mission()
    group = mission.flight_group_inflight(
        mission.country("USA"), "Escort 1", F_4E_45MC, point(0), 6000
    )
    join = group.add_waypoint(point(10), 6000)
    join.tasks.append(ControlledTask(EscortTaskAction(group_id=1)))
    group.add_waypoint(point(20), 6000)
    info = leash_flight_info(FlightType.ESCORT, group)
    assert info.resume_mode == "escort"
    assert info.resume_index == 2


def test_unknown_layout_falls_back_to_time() -> None:
    mission = Mission()
    group = mission.flight_group_inflight(
        mission.country("USA"), "Sweep 1", F_4E_45MC, point(0), 6000
    )
    # Retribution clears pydcs's default first-waypoint tasks.
    group.points[0].tasks.clear()
    info = leash_flight_info(FlightType.SWEEP, group)
    assert info.resume_mode == "time"


def test_flight_list_exported() -> None:
    mission = Mission()
    group = _cap_group(mission, True)

    def flight(flight_type: FlightType, name: str, clients: list[Any]) -> Any:
        return SimpleNamespace(
            flight_type=flight_type,
            client_units=clients,
            aircraft_type=SimpleNamespace(helicopter=False),
            group_name=name,
            friendly=Player.BLUE,
        )

    mission_data = MissionData()
    mission_data.flights = [
        flight(FlightType.BARCAP, str(group.name), []),
        flight(FlightType.STRIKE, str(group.name), []),
        flight(FlightType.TARCAP, str(group.name), [object()]),
    ]
    generator = LuaGenerator(cast(Any, None), mission, mission_data)
    lua = LuaData("dcsRetribution")
    generator.generate_sam_leash_data(lua)
    text = lua.create_operations_lua()

    assert "SamLeashSettings" in text
    assert f'marginMeters = "{nautical_miles(5).meters}"' in text
    assert text.count("dcsGroupName") == 1  # strike and player flights skipped
    assert 'flightType = "BARCAP"' in text
    assert 'coalition = "blue"' in text
    assert 'roe = "2"' in text
    assert 'resumeMode = "station"' in text
    assert 'resumeIndex = "3"' in text
    # The strike flight is exported as a striker; fighters are not.
    assert "SamLeashStrikers" in text
    assert text.count("groupName = ") == 1
    assert text.count(f'groupName = "{group.name}"') == 1


# Plugin -------------------------------------------------------------------


def test_plugin_listed_after_base_and_on_by_default() -> None:
    order = json.loads(Path("resources/plugins/plugins.json").read_text())
    assert order.index("samleash") > order.index("base")
    plugin = next(
        p for p in LuaPluginManager.plugins() if p.definition.identifier == "samleash"
    )
    assert plugin.definition.enabled_by_default
    assert plugin.show_in_ui
    assert [w.filename for w in plugin.definition.work_orders] == ["sam_leash.lua"]


def test_escort_flights_are_not_leashed() -> None:
    """Escorts stay with their package, SAM cover included."""
    mission = Mission()
    group = _cap_group(mission, True)
    escort = SimpleNamespace(
        flight_type=FlightType.ESCORT,
        client_units=[],
        aircraft_type=SimpleNamespace(helicopter=False),
        group_name=str(group.name),
        friendly=Player.RED,
        package=SimpleNamespace(primary_flight=SimpleNamespace(group_id=77)),
    )
    mission_data = MissionData()
    mission_data.flights = [cast(Any, escort)]
    generator = LuaGenerator(cast(Any, None), mission, mission_data)
    lua = LuaData("dcsRetribution")
    generator.generate_sam_leash_data(lua)
    text = lua.create_operations_lua()
    assert FlightType.ESCORT not in LEASHED_FLIGHT_TYPES
    assert "dcsGroupName" not in text
    assert "escortedGroupId" not in text


def _engage_ids(task: Any) -> tuple[int, list[str]]:
    params = task.dict()["params"]
    return params["maxDist"], [
        getattr(t, "id", t) for t in params["targetTypes"].values()
    ]


def test_cap_engages_bombers_at_full_range_when_shortened() -> None:
    tasks = cap_engage_tasks(nautical_miles(10), nautical_miles(35))
    assert [_engage_ids(t) for t in tasks] == [
        (
            int(nautical_miles(10).meters),
            ["Air", "Antiship Missiles", "Cruise missiles"],
        ),
        (int(nautical_miles(35).meters), ["Bombers"]),
    ]


def test_cap_has_one_engage_task_at_full_range() -> None:
    tasks = cap_engage_tasks(nautical_miles(35), nautical_miles(35))
    assert len(tasks) == 1
    assert _engage_ids(tasks[0])[0] == int(nautical_miles(35).meters)
