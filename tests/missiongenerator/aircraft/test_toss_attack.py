"""AI toss attacks: weapon classification, aim point, auto rules, save/load and the
waypoint builders swapping their unguided bomb run for a DCS Toss Attack."""

from __future__ import annotations

import pickle
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest
from dcs.mapping import Point, Vector2
from dcs.planes import B_52H, F_4E_45MC, Su_24M, Tu_22M3
from dcs.terrain import Caucasus
from dcs.task import AttackGroup, Bombing, CarpetBombing, WeaponType

from game.ato.flight import Flight
from game.ato.flighttype import FlightType
from game.ato.toss import (
    decide_toss,
    is_heavy_bomber,
    set_toss_checked,
    toss_checkbox_state,
)
from game.ato.tossmode import TossMode
from game.data.units import UnitClass
from game.data.weapons import Weapon, WeaponGroup
from game.missiongenerator.aircraft.waypoints.baiingress import BaiIngressBuilder
from game.missiongenerator.aircraft.waypoints.deadingress import DeadIngressBuilder
from game.missiongenerator.aircraft.waypoints.seadingress import SeadIngressBuilder
from game.missiongenerator.aircraft.waypoints.strikeingress import (
    StrikeIngressBuilder,
)
from game.missiongenerator.aircraft.waypoints.tossattack import (
    TOSS_WEAPON_FLAGS,
    UNGUIDED_EXCEPT_BOMBS,
    TossAttack,
    toss_aim_point,
)
from game.theater import TheaterGroundObject


def weapon(group_name: str) -> Weapon:
    return WeaponGroup.named(group_name).weapons[0]


FAB_500 = "FAB-500 M62"
KH_58 = "Kh-58U"
GBU_12 = "GBU-12"


# --- Weapon classification -----------------------------------------------------


@pytest.mark.parametrize(
    "group_name,expected",
    [
        ("FAB-500 M62", True),
        ("CBU-87", True),
        ("BetAB-500", True),
        ("GBU-12", False),  # laser guided (type LGB)
        ("GBU-38", False),  # GPS guided (guided: true)
        ("KAB-500Kr", False),  # TV guided (guided: true)
        ("BLU-107 Durandal", False),  # rocket-boosted (toss: false)
        ("Kh-58U", False),  # missile
        ("LAU-131 7xMPP APKWS", False),  # rockets
    ],
)
def test_unguided_bomb_classification(group_name: str, expected: bool) -> None:
    assert weapon(group_name).is_unguided_bomb is expected


def test_bombs_without_a_weapon_group_use_their_dcs_name() -> None:
    ungrouped = [w for w in WeaponGroup.named("Unknown").weapons]
    by_name = {w.name: w for w in ungrouped}
    assert by_name["12 x BetAB-500 - 500kg Concrete Piercing Bombs LD"].is_unguided_bomb
    assert not by_name[
        "(Special Weapons Adapter) BDU-45 LG - 500lb Practice Laser Guided Bomb"
    ].is_unguided_bomb


# --- Aim point -----------------------------------------------------------------


def unit(unit_class: Optional[UnitClass], x: float, alive: bool = True) -> MagicMock:
    u = MagicMock()
    u.alive = alive
    u.position = Vector2(x, 0)
    if unit_class is None:
        u.unit_type = None
    else:
        u.unit_type.unit_class = unit_class
    return u


def site(*groups: list[MagicMock]) -> MagicMock:
    tgo = MagicMock(spec=TheaterGroundObject)
    tgo.position = Vector2(999, 999)
    tgo.groups = [MagicMock(units=units) for units in groups]
    return tgo


def test_aim_point_prefers_str_then_tr_then_sr() -> None:
    sr = unit(UnitClass.SEARCH_RADAR, 1)
    tr = unit(UnitClass.TRACK_RADAR, 2)
    st = unit(UnitClass.SEARCH_TRACK_RADAR, 3)
    launcher = unit(UnitClass.LAUNCHER, 4)
    # The STR is in a second group: one aim point covers the whole site.
    assert toss_aim_point(site([launcher, sr, tr], [st])).x == 3
    assert toss_aim_point(site([launcher, sr, tr])).x == 2
    assert toss_aim_point(site([launcher, sr])).x == 1


def test_aim_point_skips_dead_radars() -> None:
    dead_str = unit(UnitClass.SEARCH_TRACK_RADAR, 3, alive=False)
    tr = unit(UnitClass.TRACK_RADAR, 2)
    assert toss_aim_point(site([dead_str, tr])).x == 2


def test_aim_point_falls_back_to_guns_then_any_unit_then_centre() -> None:
    truck = unit(UnitClass.LOGISTICS, 5)
    aaa = unit(UnitClass.AAA, 6)
    assert toss_aim_point(site([truck, aaa])).x == 6
    assert toss_aim_point(site([unit(None, 7), truck])).x == 7
    dead = unit(UnitClass.TRACK_RADAR, 8, alive=False)
    assert toss_aim_point(site([dead])).x == 999


# --- Auto rules ----------------------------------------------------------------


def flight(
    flight_type: FlightType,
    aircraft: Any = Su_24M,
    mode: TossMode = TossMode.AUTO,
    in_sam_range: bool = False,
    weapons: tuple[str, ...] = (),
) -> MagicMock:
    f = MagicMock()
    f.flight_type = flight_type
    f.unit_type.dcs_unit_type = aircraft
    f.is_helo = False
    f.toss_mode = mode
    f.coalition.opponent.threat_zone.threatened_by_radar_sam.return_value = in_sam_range
    member = MagicMock()
    member.loadout.pylons = {i: weapon(n) for i, n in enumerate(weapons, start=1)}
    f.iter_members.return_value = [member]
    return f


def test_dead_with_unguided_bombs_tosses() -> None:
    assert decide_toss(flight(FlightType.DEAD, weapons=(FAB_500, KH_58))).toss


def test_dead_with_only_missiles_does_not_toss() -> None:
    assert not decide_toss(flight(FlightType.DEAD, weapons=(KH_58,))).toss


def test_sead_with_unguided_bombs_tosses() -> None:
    assert decide_toss(flight(FlightType.SEAD, weapons=(FAB_500,))).toss


def test_strike_inside_sam_range_tosses() -> None:
    f = flight(FlightType.STRIKE, in_sam_range=True, weapons=(FAB_500,))
    assert decide_toss(f).toss


def test_strike_outside_sam_range_does_not_toss() -> None:
    f = flight(FlightType.STRIKE, in_sam_range=False, weapons=(FAB_500,))
    assert not decide_toss(f).toss


def test_bai_only_tosses_when_forced_on() -> None:
    assert not decide_toss(flight(FlightType.BAI, weapons=(FAB_500,))).toss
    forced = flight(FlightType.BAI, mode=TossMode.ON, weapons=(FAB_500,))
    assert decide_toss(forced).toss


def test_forced_on_needs_unguided_bombs() -> None:
    f = flight(FlightType.BAI, mode=TossMode.ON, weapons=(GBU_12,))
    assert not decide_toss(f).toss


def test_forced_off_beats_auto() -> None:
    f = flight(FlightType.DEAD, mode=TossMode.OFF, weapons=(FAB_500,))
    assert not decide_toss(f).toss


def test_flight_types_without_a_bomb_run_never_toss() -> None:
    for flight_type in (FlightType.CAS, FlightType.SEAD_ESCORT, FlightType.ANTISHIP):
        f = flight(flight_type, mode=TossMode.ON, weapons=(FAB_500,))
        decision = decide_toss(f)
        assert not decision.toss
        assert not decision.applicable


@pytest.mark.parametrize("bomber", [B_52H, Tu_22M3])
def test_heavy_bombers_never_toss(bomber: Any) -> None:
    assert is_heavy_bomber(bomber)
    f = flight(
        FlightType.STRIKE,
        aircraft=bomber,
        mode=TossMode.ON,
        in_sam_range=True,
        weapons=(FAB_500,),
    )
    assert not decide_toss(f).toss
    state = toss_checkbox_state(f)
    assert not state.enabled and not state.checked


def test_fast_jets_are_not_heavy_bombers() -> None:
    assert not is_heavy_bomber(Su_24M)
    assert not is_heavy_bomber(F_4E_45MC)


def test_checkbox_shows_auto_choice_until_clicked() -> None:
    auto_on = toss_checkbox_state(flight(FlightType.DEAD, weapons=(FAB_500,)))
    assert auto_on.checked and auto_on.enabled
    assert auto_on.text == "Toss attack (auto)"
    auto_off = toss_checkbox_state(flight(FlightType.DEAD, weapons=(KH_58,)))
    assert not auto_off.checked and auto_off.enabled
    assert auto_off.text == "Toss attack (auto)"


def test_checkbox_shows_players_choice() -> None:
    on = toss_checkbox_state(flight(FlightType.DEAD, mode=TossMode.ON))
    assert on.checked and on.text == "Toss attack"
    off = toss_checkbox_state(
        flight(FlightType.DEAD, mode=TossMode.OFF, weapons=(FAB_500,))
    )
    assert not off.checked and off.text == "Toss attack"


def test_checkbox_disabled_where_toss_cannot_apply() -> None:
    state = toss_checkbox_state(flight(FlightType.SEAD_ESCORT))
    assert not state.enabled and not state.checked
    assert state.text == "Toss attack (n/a)"


def test_ticking_and_unticking_set_on_and_off() -> None:
    f = flight(FlightType.DEAD, weapons=(KH_58,))
    set_toss_checked(f, True)
    assert f.toss_mode is TossMode.ON
    set_toss_checked(f, False)
    assert f.toss_mode is TossMode.OFF


# --- Save / load ---------------------------------------------------------------


def test_toss_mode_cycles_auto_on_off() -> None:
    assert TossMode.AUTO.next() is TossMode.ON
    assert TossMode.ON.next() is TossMode.OFF
    assert TossMode.OFF.next() is TossMode.AUTO


@pytest.mark.parametrize("mode", list(TossMode))
def test_toss_mode_survives_save_and_load(mode: TossMode) -> None:
    state = {"squadron": MagicMock(), "roster": None, "toss_mode": mode}
    loaded: Any = object.__new__(Flight)
    loaded.__setstate__(pickle.loads(pickle.dumps({"toss_mode": mode})) | state)
    assert loaded.toss_mode is mode
    assert pickle.loads(pickle.dumps(mode)) is mode


def test_old_saves_load_as_auto() -> None:
    loaded: Any = object.__new__(Flight)
    loaded.__setstate__({"squadron": MagicMock(), "roster": None})
    assert loaded.toss_mode is TossMode.AUTO


# --- Waypoint builders ---------------------------------------------------------


def dcs_group(dcs_task: str, *weapon_names: str, aircraft: Any = Su_24M) -> MagicMock:
    group = MagicMock()
    group.task = dcs_task
    unit_ = MagicMock()
    unit_.unit_type = aircraft
    unit_.pylons = {
        i: {"CLSID": weapon(n).clsid} for i, n in enumerate(weapon_names, start=1)
    }
    group.units = [unit_]
    return group


def make_builder(
    cls: Any, f: MagicMock, group: MagicMock, target: Any, targets: list[Any]
) -> tuple[Any, MagicMock]:
    builder: Any = object.__new__(cls)
    builder.register_special_ingress_points = MagicMock()
    builder.register_special_strike_points = MagicMock()
    builder.flight = f
    builder.group = group
    builder.package = MagicMock()
    builder.package.target = target
    builder.waypoint = MagicMock()
    builder.waypoint.targets = targets
    builder.mission = MagicMock()
    miz_group = MagicMock()
    miz_group.id = 7
    builder.mission.find_group.return_value = miz_group
    waypoint = MagicMock()
    waypoint.tasks = []
    waypoint.alt = 1000
    return builder, waypoint


def sam_site() -> MagicMock:
    tgo = site(
        [unit(UnitClass.LAUNCHER, 1), unit(UnitClass.SEARCH_TRACK_RADAR, 42)],
        [unit(UnitClass.LAUNCHER, 2)],
    )
    tgo.position = MagicMock()
    tgo.position.heading_between_point.return_value = 90.0
    return tgo


def attack_weapon_types(tasks: list[Any]) -> list[int]:
    return [t.params["weaponType"] for t in tasks if isinstance(t, AttackGroup)]


@pytest.mark.parametrize("cls", [DeadIngressBuilder, SeadIngressBuilder])
def test_sam_attack_replaces_unguided_bombs_and_keeps_guided(cls: Any) -> None:
    flight_type = FlightType.DEAD if cls is DeadIngressBuilder else FlightType.SEAD
    f = flight(flight_type)
    group = dcs_group("SEAD", FAB_500, KH_58)
    builder, waypoint = make_builder(cls, f, group, sam_site(), [])
    builder.add_tasks(waypoint)

    tosses = [t for t in waypoint.tasks if isinstance(t, TossAttack)]
    assert len(tosses) == 1, "one toss for the whole site"
    assert tosses[0].params["x"] == 42, "aimed at the search-and-track radar"
    assert tosses[0].params["weaponType"] == TOSS_WEAPON_FLAGS

    types = attack_weapon_types(waypoint.tasks)
    assert WeaponType.Unguided.value not in types
    assert WeaponType.ARM.value in types
    assert WeaponType.ASM.value in types
    assert WeaponType.GuidedBombs.value in types
    # Rockets and guns keep their normal attack, without the bombs.
    assert UNGUIDED_EXCEPT_BOMBS in types


@pytest.mark.parametrize(
    "mode,dcs_task,weapons",
    [
        (TossMode.OFF, "SEAD", (FAB_500,)),  # forced off
        (TossMode.AUTO, "SEAD", (KH_58,)),  # no unguided bombs
        (TossMode.ON, "Antiship Strike", (FAB_500,)),  # DCS task can't toss
    ],
)
def test_dead_keeps_normal_bomb_run_without_toss(
    mode: TossMode, dcs_task: str, weapons: tuple[str, ...]
) -> None:
    f = flight(FlightType.DEAD, mode=mode)
    group = dcs_group(dcs_task, *weapons)
    builder, waypoint = make_builder(DeadIngressBuilder, f, group, sam_site(), [])
    builder.add_tasks(waypoint)

    assert not [t for t in waypoint.tasks if isinstance(t, TossAttack)]
    assert WeaponType.Unguided.value in attack_weapon_types(waypoint.tasks)


def strike_targets() -> list[MagicMock]:
    terrain = Caucasus()
    return [
        MagicMock(position=Point(100, 0, terrain)),
        MagicMock(position=Point(200, 0, terrain)),
    ]


def test_strike_inside_sam_range_tosses_at_each_building() -> None:
    f = flight(FlightType.STRIKE, in_sam_range=True)
    group = dcs_group("Ground Attack", FAB_500)
    builder, waypoint = make_builder(
        StrikeIngressBuilder, f, group, MagicMock(), strike_targets()
    )
    builder.add_tasks(waypoint)

    tosses = [t for t in waypoint.tasks if isinstance(t, TossAttack)]
    assert sorted(t.params["x"] for t in tosses) == [100, 200]
    assert not [t for t in waypoint.tasks if isinstance(t, CarpetBombing)]
    bombing_types = [
        t.params["weaponType"] for t in waypoint.tasks if type(t) is Bombing
    ]
    assert WeaponType.Bombs.value not in bombing_types
    # The guided-weapon strike tasks are untouched.
    assert WeaponType.ASM.value in bombing_types
    assert WeaponType.GuidedBombs.value in bombing_types


def test_strike_outside_sam_range_bombs_normally() -> None:
    f = flight(FlightType.STRIKE, in_sam_range=False)
    group = dcs_group("Ground Attack", FAB_500)
    builder, waypoint = make_builder(
        StrikeIngressBuilder, f, group, MagicMock(), strike_targets()
    )
    builder.add_tasks(waypoint)

    assert not [t for t in waypoint.tasks if isinstance(t, TossAttack)]
    assert [t for t in waypoint.tasks if isinstance(t, CarpetBombing)]


def test_heavy_bomber_strike_bombs_normally_even_when_forced_on() -> None:
    f = flight(FlightType.STRIKE, aircraft=B_52H, mode=TossMode.ON, in_sam_range=True)
    group = dcs_group("Ground Attack", FAB_500, aircraft=B_52H)
    builder, waypoint = make_builder(
        StrikeIngressBuilder, f, group, MagicMock(), strike_targets()
    )
    builder.add_tasks(waypoint)

    assert not [t for t in waypoint.tasks if isinstance(t, TossAttack)]
    assert [t for t in waypoint.tasks if isinstance(t, CarpetBombing)]


def test_bai_forced_on_tosses_before_the_auto_attack() -> None:
    f = flight(FlightType.BAI, mode=TossMode.ON)
    group = dcs_group("CAS", FAB_500)
    group.units[0].unit_type = Su_24M
    builder, waypoint = make_builder(BaiIngressBuilder, f, group, sam_site(), [])
    f.is_helo = False
    builder.add_tasks(waypoint)

    kinds = [type(t) for t in waypoint.tasks if type(t) in (TossAttack, AttackGroup)]
    assert kinds[0] is TossAttack
    assert AttackGroup in kinds


def test_radar_sam_range_check_on_real_threat_zones() -> None:
    from shapely.geometry import Point as ShapelyPoint

    from game.threatzones import ThreatZones

    terrain = Caucasus()
    empty = ShapelyPoint(0, 0).buffer(0)
    zones = ThreatZones(MagicMock(), empty, empty, ShapelyPoint(0, 0).buffer(10_000))
    assert zones.threatened_by_radar_sam(Point(5_000, 0, terrain))
    assert not zones.threatened_by_radar_sam(Point(20_000, 0, terrain))


# --- Descent before the toss -----------------------------------------------------


def build_ingress(mode: TossMode, client_count: int = 0) -> MagicMock:
    """Build a DEAD ingress waypoint and return the DCS point it made."""
    from unittest.mock import patch

    f = flight(FlightType.DEAD, mode=mode)
    f.client_count = client_count
    f.flight_plan.tot_for_waypoint.return_value = None
    group = dcs_group("SEAD", FAB_500)
    point = MagicMock()
    point.alt = 6096
    point.alt_type = "BARO"
    point.tasks = []
    group.add_waypoint.return_value = point
    builder, _ = make_builder(DeadIngressBuilder, f, group, sam_site(), [])
    builder.waypoint.flyover = False
    builder.waypoint.alt_type = "BARO"
    builder.waypoint.custom_name = None
    builder.waypoint.name = "INGRESS"
    builder.now = MagicMock()
    builder.mission_data = MagicMock()
    with patch(
        "game.missiongenerator.aircraft.waypoints.pydcswaypointbuilder.GroundSpeed"
    ), patch.object(DeadIngressBuilder, "ai_despawn", return_value=False):
        built = builder.build()
    return built


def test_tossing_ai_flight_ingresses_at_1000_ft_agl() -> None:
    point = build_ingress(TossMode.AUTO)
    assert point.alt == 305  # 1,000 ft
    assert point.alt_type == "RADIO"
    tosses = [t for t in point.tasks if isinstance(t, TossAttack)]
    assert tosses


def test_loft_run_in_is_200_ft_agl_at_600_kt() -> None:
    task = TossAttack(Point(0, 0, Caucasus()))
    assert task.params["altitude"] == 61  # 200 ft, in metres AGL
    assert task.params["altitudeEnabled"] is True
    assert task.params["speed"] == 309  # 600 kt, m/s
    assert task.params["speedEdited"] is True


def test_ingress_stays_at_cruise_height_without_toss() -> None:
    point = build_ingress(TossMode.OFF)
    assert point.alt == 6096
    assert point.alt_type == "BARO"


def test_player_flights_keep_their_planned_ingress_height() -> None:
    point = build_ingress(TossMode.AUTO, client_count=1)
    assert point.alt == 6096
    assert point.alt_type == "BARO"


def test_toss_uses_a_45_degree_pull_up() -> None:
    task = TossAttack(Point(0, 0, Caucasus()))
    assert task.params["desiredAngle"] == 45


# --- Low-level route shown on the flight plan -----------------------------------


def planned_flight(
    mode: TossMode, client_count: int = 0
) -> tuple[MagicMock, dict[str, Any]]:
    from game.ato.flightwaypoint import FlightWaypoint
    from game.ato.flightwaypointtype import FlightWaypointType as T
    from game.utils import feet

    f = flight(FlightType.DEAD, mode=mode, weapons=(FAB_500,))
    f.client_count = client_count
    here = Point(0, 0, Caucasus())
    points = {
        "takeoff": FlightWaypoint("TAKEOFF", T.TAKEOFF, here, feet(0), "RADIO"),
        "hold": FlightWaypoint("HOLD", T.LOITER, here, feet(20000)),
        "join": FlightWaypoint("JOIN", T.JOIN, here, feet(20000)),
        "ingress": FlightWaypoint("INGRESS", T.INGRESS_DEAD, here, feet(20000)),
        "target": FlightWaypoint("DEAD", T.TARGET_GROUP_LOC, here, feet(0), "RADIO"),
        "split": FlightWaypoint("SPLIT", T.SPLIT, here, feet(20000)),
        "refuel": FlightWaypoint("REFUEL", T.REFUEL, here, feet(20000)),
        "land": FlightWaypoint("LAND", T.LANDING_POINT, here, feet(0), "RADIO"),
    }
    f.flight_plan.waypoints = list(points.values())
    return f, points


LOW = ("hold", "join", "ingress", "split")


def test_tossing_flight_route_is_1000_ft_agl() -> None:
    from game.ato.toss import sync_toss_altitudes
    from game.utils import feet

    f, points = planned_flight(TossMode.AUTO)
    assert sync_toss_altitudes(f)
    for name in LOW:
        assert points[name].alt == feet(1000), name
        assert points[name].alt_type == "RADIO", name
    # Tanker, take-off, target and landing keep their heights.
    assert points["refuel"].alt == feet(20000)
    assert points["refuel"].alt_type == "BARO"
    assert points["target"].alt == feet(0)
    assert points["land"].alt == feet(0)
    # Already there: nothing to change.
    assert not sync_toss_altitudes(f)


def test_route_goes_back_when_toss_is_unticked() -> None:
    from game.ato.toss import sync_toss_altitudes
    from game.utils import feet

    f, points = planned_flight(TossMode.AUTO)
    sync_toss_altitudes(f)
    set_toss_checked(f, False)
    assert sync_toss_altitudes(f)
    for name in LOW:
        assert points[name].alt == feet(20000), name
        assert points[name].alt_type == "BARO", name
        assert points[name].pre_toss_altitude is None


def test_players_edit_is_kept_for_later() -> None:
    from game.ato.toss import sync_toss_altitudes
    from game.utils import feet

    f, points = planned_flight(TossMode.AUTO)
    sync_toss_altitudes(f)
    points["join"].alt = feet(15000)
    points["join"].alt_type = "BARO"
    assert sync_toss_altitudes(f)
    assert points["join"].alt == feet(1000)
    set_toss_checked(f, False)
    sync_toss_altitudes(f)
    assert points["join"].alt == feet(15000)


def test_player_flight_keeps_its_route() -> None:
    from game.ato.toss import sync_toss_altitudes
    from game.utils import feet

    f, points = planned_flight(TossMode.AUTO, client_count=1)
    assert not sync_toss_altitudes(f)
    assert points["ingress"].alt == feet(20000)


def test_final_loadout_decides_at_generation() -> None:
    from game.ato.toss import sync_toss_altitudes
    from game.utils import feet

    f, points = planned_flight(TossMode.AUTO)
    # Planned with bombs, but the generated group carries only missiles.
    assert not sync_toss_altitudes(f, [weapon(KH_58)])
    assert points["ingress"].alt == feet(20000)


def test_old_saved_waypoints_have_no_pre_toss_altitude() -> None:
    from game.ato.flightwaypoint import FlightWaypoint

    waypoint = FlightWaypoint.__new__(FlightWaypoint)
    assert waypoint.pre_toss_altitude is None
