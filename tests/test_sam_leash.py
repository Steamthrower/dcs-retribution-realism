from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from unittest.mock import MagicMock

from dcs import Mission, Point
from dcs.planes import F_4E_45MC
from dcs.task import ControlledTask, EscortTaskAction, OptROE, OrbitAction
from dcs.terrain import Terrain

from game.ato import FlightType
from game.ato.flightplans import capbuilder
from game.missiongenerator.luagenerator import LuaData, LuaGenerator
from game.missiongenerator.missiondata import MissionData
from game.missiongenerator.aircraft.waypoints.barriercap import BarrierCapAction
from game.missiongenerator.aircraft.waypoints.racetrack import cap_engage_tasks
from game.missiongenerator.aircraft.waypoints.sweepingress import sweep_roe
from game.missiongenerator.samleashdata import (
    DEPTH_LIMITED_FLIGHT_TYPES,
    LEASHED_FLIGHT_TYPES,
    leash_flight_info,
    target_group_names,
)
from game.plugins import LuaPluginManager
from game.samleash import (
    LeashRing,
    MIN_ENGAGE_RANGE,
    engage_range_for_flight,
    is_leash_site,
    is_shot_only_site,
    leash_range,
    pull_back_racetrack,
    ring_for,
    sweep_end_point,
    sweep_stop_ring_for,
    threat_aware_engage_range,
)
from game.theater import TheaterGroundObject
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

    sam_site = MagicMock(spec=TheaterGroundObject)
    sam_site.groups = [
        SimpleNamespace(group_name="0055 | SAM"),
        SimpleNamespace(group_name="0056 | PD"),
    ]

    def flight(flight_type: FlightType, name: str, clients: list[Any]) -> Any:
        return SimpleNamespace(
            flight_type=flight_type,
            client_units=clients,
            aircraft_type=SimpleNamespace(helicopter=False),
            group_name=name,
            friendly=Player.BLUE,
            package=SimpleNamespace(target=sam_site),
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
    assert 'targetGroups = {"0055 | SAM", "0056 | PD"}' in text


def test_only_ground_objects_give_target_groups() -> None:
    # A front line (CAS) or airfield (OCA) is not a SAM site.
    assert target_group_names(cast(Any, SimpleNamespace())) == []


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


def test_escorts_are_depth_limited_with_their_package_strikers() -> None:
    """Escorts are not leashed, only kept within reach of their own strikers."""
    mission = Mission()
    group = _cap_group(mission, True)
    package = SimpleNamespace(primary_flight=SimpleNamespace(group_id=77), target=None)
    other_package = SimpleNamespace(primary_flight=None, target=None)

    def flight(flight_type: FlightType, name: str, pkg: Any, players: list[Any]) -> Any:
        return SimpleNamespace(
            flight_type=flight_type,
            client_units=players,
            aircraft_type=SimpleNamespace(helicopter=False),
            group_name=name,
            friendly=Player.RED,
            package=pkg,
        )

    mission_data = MissionData()
    mission_data.flights = [
        flight(FlightType.ESCORT, str(group.name), package, []),
        flight(FlightType.ANTISHIP, "Anti-ship 1", package, [object()]),  # player
        flight(FlightType.SEAD_ESCORT, "SEAD escort 1", package, []),
        flight(FlightType.TARCAP, "TARCAP 1", package, []),
        flight(FlightType.STRIKE, "Other strike", other_package, []),
    ]
    generator = LuaGenerator(cast(Any, None), mission, mission_data)
    lua = LuaData("dcsRetribution")
    generator.generate_sam_leash_data(lua)
    text = lua.create_operations_lua()
    assert FlightType.ESCORT not in LEASHED_FLIGHT_TYPES
    assert FlightType.ESCORT in DEPTH_LIMITED_FLIGHT_TYPES
    assert 'flightType = "Escort"' in text
    assert 'escortedGroupId = "77"' in text
    assert 'packageStrikers = {"Anti-ship 1", "SEAD escort 1"}' in text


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


# Sweep legs ---------------------------------------------------------------


def stop_ring_at(x_nm: float, threat_nm: float, y_nm: float = 0.0) -> Any:
    return sweep_stop_ring_for(point(x_nm, y_nm), nautical_miles(threat_nm))


def test_sweep_stop_rings_skip_shorads_and_the_sa5() -> None:
    assert stop_ring_at(0, 5.4) is None  # SA-8
    assert stop_ring_at(0, 8) is None
    assert stop_ring_at(0, 138) is None  # SA-5: shot only
    ring = stop_ring_at(0, 13.5)  # SA-6
    assert ring is not None
    assert ring.radius.nautical_miles == pytest.approx(20.5)


def test_sweep_reaches_the_target_with_no_sam_in_the_way() -> None:
    end = sweep_end_point(point(0), point(40), [])
    assert end.x == pytest.approx(40 * NM)


def test_sweep_stops_7nm_outside_the_wez() -> None:
    # SA-6 (WEZ 13.5 NM) at the target, 40 NM from the IP.
    end = sweep_end_point(point(0), point(40), [stop_ring_at(40, 13.5)])
    assert (40 * NM - end.x) / NM == pytest.approx(20.5, abs=0.3)
    assert (40 * NM - end.x) / NM >= 20.5


def test_sweep_ignores_a_sam_off_to_the_side() -> None:
    end = sweep_end_point(point(0), point(40), [stop_ring_at(20, 13.5, y_nm=30)])
    assert end.x == pytest.approx(40 * NM)


def test_sweep_starting_inside_a_ring_stays_at_its_start() -> None:
    end = sweep_end_point(point(0), point(40), [stop_ring_at(5, 13.5)])
    assert end.x == pytest.approx(0)


def test_sweeps_fly_only_designated_with_the_leash_on() -> None:
    assert sweep_roe(True) == 2
    assert sweep_roe(False) == 1


# TARCAP placement ---------------------------------------------------------


def test_racetrack_clear_of_sams_is_not_moved() -> None:
    start, end = point(0), point(12)
    assert pull_back_racetrack(start, end, []) == (start, end)
    moved = pull_back_racetrack(start, end, [stop_ring_at(40, 13.5)])
    assert moved[0].x == pytest.approx(start.x)
    assert moved[1].x == pytest.approx(end.x)


def test_racetrack_is_pulled_back_just_out_of_the_ring() -> None:
    # SA-6 5 NM past the enemy end: the track must back off to 20.5 NM from it.
    start, end = pull_back_racetrack(point(0), point(12), [stop_ring_at(17, 13.5)])
    assert 20.5 <= 17 - end.x / NM <= 21.0
    assert (end.x - start.x) / NM == pytest.approx(12)  # same length


def test_racetrack_with_nowhere_clear_takes_the_best_position() -> None:
    # A ring too big to leave within the 50 NM limit: as far back as allowed.
    start, end = pull_back_racetrack(point(0), point(12), [stop_ring_at(17, 100)])
    assert end.x / NM == pytest.approx(12 - 50)
    assert start.x / NM == pytest.approx(-50)


@pytest.mark.parametrize("enabled", [True, False])
def test_tarcap_is_planned_outside_sam_cover(
    monkeypatch: pytest.MonkeyPatch, enabled: bool
) -> None:
    # Front line at 0, enemy airfield at 40 NM, SA-6 at 20 NM.
    ring = stop_ring_at(20, 13.5)
    airfield = SimpleNamespace(captured=Player.RED, position=point(40))
    cache = SimpleNamespace(
        operational_airfields=[airfield], closest_airfields=[airfield]
    )
    monkeypatch.setattr(
        capbuilder.ObjectiveDistanceCache, "get_closest_airfields", lambda _: cache
    )
    monkeypatch.setattr(capbuilder, "sweep_stop_rings", lambda _: [ring])
    target = SimpleNamespace(position=point(0))
    builder = SimpleNamespace(
        package=SimpleNamespace(target=target),
        is_player=Player.BLUE,
        doctrine=SimpleNamespace(
            cap_min_track_length=nautical_miles(10),
            cap_max_track_length=nautical_miles(20),
            cap_min_distance_from_cp=nautical_miles(8),
            cap_max_distance_from_cp=nautical_miles(12),
        ),
        coalition=SimpleNamespace(
            game=SimpleNamespace(
                settings=SimpleNamespace(
                    plugins={"samleash": enabled}, tarcap_threat_buffer_min_distance=10
                )
            )
        ),
    )
    start, end = capbuilder.CapBuilder.cap_racetrack_for_objective(
        cast(Any, builder), cast(Any, target), barcap=False
    )
    clear = end.distance_to_point(ring.position) >= ring.radius.meters
    assert clear is enabled
    assert start.x < end.x
