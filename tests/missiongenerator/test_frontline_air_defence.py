"""Front-line air defence: AAA sits just behind the armour, SHORAD within 1.5 km
behind the AAA, and both follow (and fall back with) the armour."""

from __future__ import annotations

import math
import random
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, List, Tuple, cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from dcs import Mission
from dcs.action import AITaskPush
from dcs.mapping import Point
from dcs.point import PointAction
from dcs.unitgroup import VehicleGroup
from dcs.vehicles import AirDefence, Armor

from game.data.units import UnitClass
from game.dcs.groundunittype import GroundUnitType
from game.ground_forces.ai_ground_planner import (
    CombatGroup,
    CombatGroupRole,
    GroundPlanner,
)
from game.ground_forces.combat_stance import CombatStance
from game.missiongenerator import flotgenerator
from game.missiongenerator.flotgenerator import FlotGenerator
from game.theater.player import Player
from game.utils import Heading

Placed = List[Tuple[VehicleGroup, CombatGroup]]

FRONT_HEADING = Heading.from_degrees(0)
ENEMY_ID = uuid4()
ADVANCING_STANCES = [
    CombatStance.AGGRESSIVE,
    CombatStance.BREAKTHROUGH,
    CombatStance.ELIMINATION,
]


def _unit(dcs_type: Any) -> GroundUnitType:
    return next(GroundUnitType.for_dcs_type(dcs_type))


TANK = _unit(Armor.M_60)
IFV = _unit(Armor.M_2_Bradley)
APC = _unit(Armor.M_113)
RECON = _unit(Armor.BRDM_2)
VULCAN = _unit(AirDefence.Vulcan)
SHILKA = _unit(AirDefence.ZSU_23_4_Shilka)
CHAPARRAL = _unit(AirDefence.M48_Chaparral)
SA9 = _unit(AirDefence.Strela_1_9P31)


@pytest.fixture(autouse=True)
def _no_liveries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(flotgenerator, "GroundForcePainter", MagicMock())


def _generator(moving_units: bool = True) -> FlotGenerator:
    mission = Mission()
    origin = Point(0, 0, mission.terrain)
    theater = SimpleNamespace(
        landmap=None, is_on_land=lambda p: True, nearest_land_pos=lambda p: p
    )
    # CPs far away so the "enemy base is close" branches never trigger.
    blue_cp = SimpleNamespace(
        position=origin.point_from_heading(FRONT_HEADING.left.degrees, 100000),
        coalition=SimpleNamespace(player=Player.BLUE),
    )
    red_cp = SimpleNamespace(
        position=origin.point_from_heading(FRONT_HEADING.right.degrees, 100000),
        coalition=SimpleNamespace(player=Player.RED),
    )
    conflict = SimpleNamespace(
        heading=FRONT_HEADING,
        position=origin,
        size=5000,
        theater=theater,
        front_line=SimpleNamespace(control_point_friendly_to=lambda p: MagicMock()),
        blue_cp=blue_cp,
        red_cp=red_cp,
        find_ground_position=lambda initial, *args: initial,
    )
    settings = SimpleNamespace(
        perf_red_alert_state=False,
        player_skill="Average",
        enemy_vehicle_skill="Average",
        perf_infantry=False,
        manpads=False,
        perf_moving_units=moving_units,
        perf_artillery=False,
    )
    countries = {Player.BLUE: "USA", Player.RED: "Russia"}
    game = SimpleNamespace(
        settings=settings,
        coalition_for=lambda p: SimpleNamespace(
            faction=SimpleNamespace(country=SimpleNamespace(name=countries[p]))
        ),
        faction_for=lambda p: MagicMock(),
        ato_for=lambda p: SimpleNamespace(packages=[]),
    )
    gen = FlotGenerator(
        mission,
        conflict,  # type: ignore[arg-type]
        game,  # type: ignore[arg-type]
        [],
        [],
        CombatStance.DEFENSIVE,
        CombatStance.DEFENSIVE,
        MagicMock(),
        MagicMock(),
        MagicMock(),
    )
    gen.wpt_pointaction = PointAction.OffRoad
    return gen


def _groups(*spec: Tuple[CombatGroupRole, GroundUnitType, int]) -> list[CombatGroup]:
    return [CombatGroup(role, unit, size) for role, unit, size in spec]


def _spawn_heading(player: Player) -> Heading:
    return FRONT_HEADING.left if player.is_blue else FRONT_HEADING.right


def _forward_heading(player: Player) -> Heading:
    return FRONT_HEADING.right if player.is_blue else FRONT_HEADING.left


def _components(point: Point, ref: Point, back: Heading) -> Tuple[float, float]:
    """(depth behind ref along `back`, sideways offset along the front)."""
    origin = Point(0, 0, point._terrain)
    u = origin.point_from_heading(back.degrees, 1)
    v = origin.point_from_heading(FRONT_HEADING.degrees, 1)
    dx, dy = point.x - ref.x, point.y - ref.y
    return dx * u.x + dy * u.y, dx * v.x + dy * v.y


def _of_role(placed: Placed, role: CombatGroupRole) -> List[VehicleGroup]:
    return [g for g, cg in placed if cg.role == role]


def _by_id(placed: Placed, group_id: int) -> VehicleGroup:
    return next(g for g, _ in placed if g.id == group_id)


def _standard_side() -> list[CombatGroup]:
    return _groups(
        (CombatGroupRole.TANK, TANK, 4),
        (CombatGroupRole.APC, APC, 2),
        (CombatGroupRole.AAA, VULCAN, 1),
        (CombatGroupRole.SHORAD, CHAPARRAL, 1),
        (CombatGroupRole.TANK, TANK, 2),
        (CombatGroupRole.AAA, SHILKA, 1),
        (CombatGroupRole.SHORAD, SA9, 1),
        (CombatGroupRole.SHORAD, CHAPARRAL, 1),
    )


# --- Roles ---------------------------------------------------------------


def _planner_for(units: dict[GroundUnitType, int]) -> GroundPlanner:
    enemy = SimpleNamespace(captured=object(), id=ENEMY_ID)
    cp = SimpleNamespace(
        name="Home",
        captured=object(),
        connected_points=[enemy],
        stances={ENEMY_ID: CombatStance.AGGRESSIVE},
        frontline_unit_count_limit=100,
        base=SimpleNamespace(armor=units, total_armor=sum(units.values())),
    )
    planner = GroundPlanner(cp, MagicMock())  # type: ignore[arg-type]
    planner.plan_groundwar()
    return planner


def test_aaa_class_gets_aaa_role_and_shorad_class_gets_shorad_role() -> None:
    assert VULCAN.unit_class is UnitClass.AAA
    assert CHAPARRAL.unit_class is UnitClass.SHORAD
    planner = _planner_for({VULCAN: 3, SHILKA: 2, CHAPARRAL: 2, SA9: 1})
    groups = planner.units_per_cp[ENEMY_ID]
    roles = {g.unit_type: g.role for g in groups}
    assert roles[VULCAN] is CombatGroupRole.AAA
    assert roles[SHILKA] is CombatGroupRole.AAA
    assert roles[CHAPARRAL] is CombatGroupRole.SHORAD
    assert roles[SA9] is CombatGroupRole.SHORAD
    # Still one vehicle per air-defence group.
    assert all(g.size == 1 for g in groups)
    assert len(groups) == 8


def test_other_roles_unchanged() -> None:
    planner = _planner_for({TANK: 4, IFV: 4, APC: 4, RECON: 2})
    roles = {g.unit_type: g.role for g in planner.units_per_cp[ENEMY_ID]}
    assert roles == {
        TANK: CombatGroupRole.TANK,
        IFV: CombatGroupRole.IFV,
        APC: CombatGroupRole.APC,
        RECON: CombatGroupRole.RECON,
    }


def test_existing_role_numbers_unchanged_for_old_saves() -> None:
    assert CombatGroupRole.SHORAD.value == 5
    assert CombatGroupRole.RECON.value == 9
    assert CombatGroupRole.AAA.value == 10


# --- Spawning -------------------------------------------------------------


@pytest.mark.parametrize("player", [Player.BLUE, Player.RED])
def test_aaa_spawns_just_behind_a_tank_and_shorad_close_behind_aaa(
    player: Player,
) -> None:
    for _ in range(20):
        gen = _generator()
        placed = gen._generate_groups(_standard_side(), player)
        back = _spawn_heading(player)
        tank_ids = {g.id for g in _of_role(placed, CombatGroupRole.TANK)}
        aaa_groups = _of_role(placed, CombatGroupRole.AAA)
        assert len(aaa_groups) == 2
        for aaa in aaa_groups:
            anchor_id, _ = gen._air_defence_anchors[aaa.id]
            assert anchor_id in tank_ids
            tank = _by_id(placed, anchor_id)
            depth, lateral = _components(aaa.position, tank.position, back)
            assert 200 <= depth <= 500
            assert abs(lateral) <= 150
        aaa_ids = {g.id for g in aaa_groups}
        shorad_groups = _of_role(placed, CombatGroupRole.SHORAD)
        assert len(shorad_groups) == 3
        for shorad in shorad_groups:
            anchor_id, _ = gen._air_defence_anchors[shorad.id]
            assert anchor_id in aaa_ids
            aaa = _by_id(placed, anchor_id)
            depth, _ = _components(shorad.position, aaa.position, back)
            assert depth >= 500
            assert shorad.position.distance_to_point(aaa.position) <= 1500


def test_aaa_spread_across_tank_groups() -> None:
    gen = _generator()
    groups = _groups(
        (CombatGroupRole.TANK, TANK, 2),
        (CombatGroupRole.TANK, TANK, 2),
        (CombatGroupRole.AAA, VULCAN, 1),
        (CombatGroupRole.AAA, VULCAN, 1),
    )
    placed = gen._generate_groups(groups, Player.BLUE)
    anchors = {
        gen._air_defence_anchors[g.id][0] for g in _of_role(placed, CombatGroupRole.AAA)
    }
    assert len(anchors) == 2


def test_aaa_anchors_to_ifv_when_no_tanks() -> None:
    gen = _generator()
    groups = _groups(
        (CombatGroupRole.RECON, RECON, 2),
        (CombatGroupRole.IFV, IFV, 2),
        (CombatGroupRole.AAA, VULCAN, 1),
    )
    placed = gen._generate_groups(groups, Player.BLUE)
    (aaa,) = _of_role(placed, CombatGroupRole.AAA)
    (ifv,) = _of_role(placed, CombatGroupRole.IFV)
    assert gen._air_defence_anchors[aaa.id][0] == ifv.id


def test_shorad_without_aaa_goes_behind_tanks() -> None:
    gen = _generator()
    groups = _groups(
        (CombatGroupRole.TANK, TANK, 2),
        (CombatGroupRole.SHORAD, CHAPARRAL, 1),
    )
    placed = gen._generate_groups(groups, Player.BLUE)
    (tank,) = _of_role(placed, CombatGroupRole.TANK)
    (shorad,) = _of_role(placed, CombatGroupRole.SHORAD)
    depth, _ = _components(shorad.position, tank.position, FRONT_HEADING.left)
    assert 700 <= depth <= 2000


def test_no_armour_uses_fallback_bands_not_old_distance() -> None:
    gen = _generator()
    groups = _groups(
        (CombatGroupRole.AAA, VULCAN, 1),
        (CombatGroupRole.SHORAD, CHAPARRAL, 1),
    )
    placed = gen._generate_groups(groups, Player.BLUE)
    (aaa,) = _of_role(placed, CombatGroupRole.AAA)
    (shorad,) = _of_role(placed, CombatGroupRole.SHORAD)
    assert aaa.id not in gen._air_defence_anchors
    # SHORAD still follows the AAA.
    assert gen._air_defence_anchors[shorad.id][0] == aaa.id
    origin = Point(0, 0, aaa.position._terrain)
    depth, _ = _components(aaa.position, origin, FRONT_HEADING.left)
    assert 2400 <= depth <= 3700
    assert shorad.position.distance_to_point(aaa.position) <= 1500


def test_old_save_gun_labelled_shorad_is_treated_as_aaa() -> None:
    gen = _generator()
    legacy = CombatGroup(CombatGroupRole.SHORAD, VULCAN, 1)
    groups = [CombatGroup(CombatGroupRole.TANK, TANK, 2), legacy]
    placed = gen._generate_groups(groups, Player.BLUE)
    assert legacy.role is CombatGroupRole.AAA
    (aaa,) = _of_role(placed, CombatGroupRole.AAA)
    (tank,) = _of_role(placed, CombatGroupRole.TANK)
    depth, _ = _components(aaa.position, tank.position, FRONT_HEADING.left)
    assert 200 <= depth <= 500


# --- Movement -------------------------------------------------------------


def _plan(
    stance: CombatStance, player: Player, moving_units: bool = True
) -> Tuple[FlotGenerator, Placed]:
    gen = _generator(moving_units)
    ally = gen._generate_groups(_standard_side(), player)
    enemy = gen._generate_groups(_standard_side(), player.opponent)
    conflict = cast(Any, gen.conflict)
    from_cp, to_cp = (
        (conflict.blue_cp, conflict.red_cp)
        if player.is_blue
        else (conflict.red_cp, conflict.blue_cp)
    )
    gen.plan_action_for_groups(
        stance, ally, enemy, _forward_heading(player), from_cp, to_cp
    )
    return gen, ally


@pytest.mark.parametrize("player", [Player.BLUE, Player.RED])
@pytest.mark.parametrize("stance", ADVANCING_STANCES)
def test_air_defence_follows_tanks_when_they_advance(
    stance: CombatStance, player: Player
) -> None:
    gen, ally = _plan(stance, player)
    forward = _forward_heading(player)
    for aaa in _of_role(ally, CombatGroupRole.AAA):
        tank_id, _ = gen._air_defence_anchors[aaa.id]
        tank_route = gen._advance_routes[tank_id][1]
        aaa_route = gen._advance_routes[aaa.id][1]
        # Same number of advance waypoints: the morale fall-back isn't copied.
        assert len(aaa_route) == len(tank_route) >= 2
        assert gen._reform_holds[aaa.id] == gen._reform_holds[tank_id]
        tank_end, aaa_end = tank_route[-1][0], aaa_route[-1][0]
        # Ends up behind the tank (not in front), and close to it.
        ahead, _ = _components(aaa_end, tank_end, forward)
        assert ahead < 0
        assert aaa_end.distance_to_point(tank_end) <= 525
        # And it actually moved forward from where it spawned.
        moved, _ = _components(aaa_end, aaa.position, forward)
        assert moved > 1000

    for shorad in _of_role(ally, CombatGroupRole.SHORAD):
        aaa_id, _ = gen._air_defence_anchors[shorad.id]
        aaa_end = gen._advance_routes[aaa_id][1][-1][0]
        shorad_route = gen._advance_routes[shorad.id][1]
        assert len(shorad_route) >= 2
        shorad_end = shorad_route[-1][0]
        ahead, _ = _components(shorad_end, aaa_end, forward)
        assert ahead < 0
        assert shorad_end.distance_to_point(aaa_end) <= 1500
        assert gen._reform_holds[shorad.id] == gen._reform_holds[aaa_id]


@pytest.mark.parametrize("player", [Player.BLUE, Player.RED])
def test_air_defence_falls_back_with_its_tanks(player: Player) -> None:
    gen, ally = _plan(CombatStance.AGGRESSIVE, player)
    back = _spawn_heading(player)
    for group in _of_role(ally, CombatGroupRole.AAA) + _of_role(
        ally, CombatGroupRole.SHORAD
    ):
        trigger = gen._morale_triggers[group.id]
        pushes = [a for a in trigger.actions if isinstance(a, AITaskPush)]
        assert any(p.groupid == group.id for p in pushes)
        assert trigger in gen.mission.triggerrules.triggers
        # Fall-back waypoint is behind where the group spawned.
        depth, _ = _components(group.points[-1].position, group.position, back)
        assert depth > 2000


def test_shorad_falls_back_on_the_same_trigger_as_its_tank() -> None:
    gen, ally = _plan(CombatStance.AGGRESSIVE, Player.BLUE)
    for shorad in _of_role(ally, CombatGroupRole.SHORAD):
        aaa_id, _ = gen._air_defence_anchors[shorad.id]
        tank_id, _ = gen._air_defence_anchors[aaa_id]
        trigger = gen._morale_triggers[tank_id]
        ids = {a.groupid for a in trigger.actions if isinstance(a, AITaskPush)}
        assert {tank_id, aaa_id, shorad.id} <= ids


@pytest.mark.parametrize("player", [Player.BLUE, Player.RED])
def test_defensive_air_defence_holds_near_spawn(player: Player) -> None:
    gen, ally = _plan(CombatStance.DEFENSIVE, player)
    for group in _of_role(ally, CombatGroupRole.AAA) + _of_role(
        ally, CombatGroupRole.SHORAD
    ):
        route = gen._advance_routes[group.id][1]
        assert len(route) == 1  # just the reform point
        assert route[0][0].distance_to_point(group.position) <= 60


def test_retreat_air_defence_uses_existing_retreat_waypoints() -> None:
    gen, ally = _plan(CombatStance.RETREAT, Player.BLUE)
    for group in _of_role(ally, CombatGroupRole.AAA) + _of_role(
        ally, CombatGroupRole.SHORAD
    ):
        assert len(group.points) == 3  # spawn, retreat, face the enemy
        assert group.id not in gen._advance_routes
        depth, _ = _components(
            group.points[1].position, group.position, FRONT_HEADING.left
        )
        assert depth > 10000


@pytest.mark.parametrize("stance", ADVANCING_STANCES)
def test_nothing_moves_with_moving_units_off(stance: CombatStance) -> None:
    gen, ally = _plan(stance, Player.BLUE, moving_units=False)
    assert all(len(g.points) == 1 for g, _ in ally)
    assert gen.mission.triggerrules.triggers == []


@pytest.mark.parametrize("stance", ADVANCING_STANCES + [CombatStance.DEFENSIVE])
def test_other_groups_unaffected_by_air_defence(stance: CombatStance) -> None:
    """Tank/APC spawn points and orders are the same with or without AAA and
    SHORAD present (the air defence uses its own random numbers)."""

    def armour_only() -> list[CombatGroup]:
        return [
            g
            for g in _standard_side()
            if g.role not in (CombatGroupRole.AAA, CombatGroupRole.SHORAD)
        ]

    def run(with_air_defence: bool) -> list[list[Tuple[float, float]]]:
        random.seed(1234)
        gen = _generator()
        side = _standard_side() if with_air_defence else armour_only()
        ally = gen._generate_groups(side, Player.BLUE)
        # Same enemy both times (elimination targets the nearest enemy groups).
        enemy = gen._generate_groups(armour_only(), Player.RED)
        conflict = cast(Any, gen.conflict)
        gen.plan_action_for_groups(
            stance,
            ally,
            enemy,
            FRONT_HEADING.right,
            conflict.blue_cp,
            conflict.red_cp,
        )
        return [
            [(p.position.x, p.position.y) for p in g.points]
            for g, cg in ally
            if cg.role in (CombatGroupRole.TANK, CombatGroupRole.APC)
        ]

    assert run(True) == run(False)


def test_hold_time_matches_tank_even_when_random() -> None:
    # With no CAS planned the tanks' hold time is random per group; the AAA must
    # copy its own tank's, not roll a new one.
    gen, ally = _plan(CombatStance.AGGRESSIVE, Player.BLUE)
    holds = {gen._reform_holds[g.id] for g in _of_role(ally, CombatGroupRole.TANK)}
    assert all(isinstance(h, timedelta) for h in holds)
    for aaa in _of_role(ally, CombatGroupRole.AAA):
        tank_id, _ = gen._air_defence_anchors[aaa.id]
        assert gen._reform_holds[aaa.id] == gen._reform_holds[tank_id]
