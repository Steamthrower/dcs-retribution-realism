"""Auto-planner rolls back the enemy IADS from the edge nearest our side."""

from __future__ import annotations

import copy
from types import SimpleNamespace
from typing import Any, Optional, Sequence, Union, cast
from unittest.mock import MagicMock

import pytest
from dcs.mapping import Point
from dcs.terrain import Terrain

from game.commander.objectivefinder import ObjectiveFinder
from game.commander.tasks.compound.attackairinfrastructure import (
    AttackAirInfrastructure,
)
from game.commander.tasks.compound.attackbattlepositions import AttackBattlePositions
from game.commander.tasks.compound.attackbuildings import AttackBuildings
from game.commander.tasks.compound.attackmotorpools import AttackMotorpools
from game.commander.tasks.compound.attackships import AttackShips
from game.commander.tasks.compound.capturebases import CaptureBases
from game.commander.tasks.compound.defendbases import DefendBases
from game.commander.tasks.compound.degradeiads import DegradeIads
from game.commander.tasks.compound.interdictreinforcements import (
    InterdictReinforcements,
)
from game.commander.tasks.compound.nextaction import PlanNextAction
from game.commander.tasks.compound.protectairspace import ProtectAirSpace
from game.commander.tasks.compound.recoverysupport import RecoverySupport
from game.commander.tasks.compound.theatersupport import TheaterSupport
from game.commander.tasks.packageplanningtask import PackagePlanningTask
from game.commander.tasks.primitive.antiship import PlanAntiShip
from game.commander.tasks.primitive.dead import PlanDead
from game.commander.tasks.primitive.strike import PlanStrike
from game.commander.theaterstate import MAX_DEAD_PACKAGES_PER_TURN
from game.data.groups import GroupTask
from game.htn import CompoundTask, Method, Planner
from game.settings import AutoAtoBehavior
from game.theater.controlpoint import ControlPoint
from game.theater.player import Player
from game.theater.presetlocation import PresetLocation
from game.theater.theatergroundobject import (
    IadsGroundObject,
    NavalGroundObject,
    SamGroundObject,
    ShipGroundObject,
)
from game.utils import Heading, meters, nautical_miles

AirDefence = Union[IadsGroundObject, NavalGroundObject]

_TERRAIN = MagicMock(spec=Terrain)


def _point(x_nm: float, y_nm: float = 0.0) -> Point:
    return Point(nautical_miles(x_nm).meters, nautical_miles(y_nm).meters, _TERRAIN)


def _cp(friendly: bool, x_nm: float = 0.0, name: str = "CP") -> ControlPoint:
    cp = MagicMock(spec=ControlPoint)
    cp.is_friendly = MagicMock(return_value=friendly)
    cp.captured = Player.BLUE if friendly else Player.RED
    cp.position = _point(x_nm)
    cp.name = name
    cp.ground_objects = []
    return cast(ControlPoint, cp)


_ENEMY_CP = _cp(False, 200, "Enemy")


def _sam(
    name: str,
    x_nm: float,
    threat_nm: float,
    task: GroupTask = GroupTask.MERAD,
    y_nm: float = 0.0,
) -> SamGroundObject:
    loc = PresetLocation(name, _point(x_nm, y_nm), Heading.from_degrees(0))
    sam = SamGroundObject(name, loc, _ENEMY_CP, task)
    setattr(sam, "max_threat_range", lambda: nautical_miles(threat_nm))
    setattr(sam, "max_detection_range", lambda: nautical_miles(threat_nm))
    return sam


def _ship(name: str, x_nm: float, threat_nm: float, y_nm: float = 0.0) -> Any:
    loc = PresetLocation(name, _point(x_nm, y_nm), Heading.from_degrees(0))
    ship = ShipGroundObject(name, loc, _ENEMY_CP)
    setattr(ship, "max_threat_range", lambda: nautical_miles(threat_nm))
    setattr(ship, "max_detection_range", lambda: nautical_miles(threat_nm))
    return ship


class FakeState:
    """Just enough of TheaterState for the IADS planning tasks."""

    def __init__(
        self,
        sites: Sequence[IadsGroundObject],
        ships: Optional[Sequence[NavalGroundObject]] = None,
        bases: Optional[list[ControlPoint]] = None,
        aggressiveness: int = 0,
    ) -> None:
        self.enemy_air_defenses = list(sites)
        self.enemy_ships = list(ships or [])
        self.threatening_air_defenses: list[AirDefence] = []
        self.detecting_air_defenses: list[AirDefence] = []
        self.our_bases = [_cp(True, 0)] if bases is None else bases
        self.iads_packages_planned = 0
        self.strike_targets: list[Any] = []
        settings = SimpleNamespace(
            ownfor_autoplanner_aggressiveness=aggressiveness,
            opfor_autoplanner_aggressiveness=aggressiveness,
            auto_ato_behavior=AutoAtoBehavior.Default,
        )
        self.context = SimpleNamespace(
            coalition=SimpleNamespace(
                player=Player.BLUE, game=SimpleNamespace(settings=settings)
            ),
            settings=settings,
        )

    def eliminate_air_defense(self, target: IadsGroundObject) -> None:
        for lst in (self.threatening_air_defenses, self.detecting_air_defenses):
            if target in lst:
                lst.remove(target)
        self.enemy_air_defenses.remove(target)

    def eliminate_ship(self, target: NavalGroundObject) -> None:
        for lst in (self.threatening_air_defenses, self.detecting_air_defenses):
            if target in lst:
                lst.remove(target)
        self.enemy_ships.remove(target)

    def clone(self) -> FakeState:
        clone = copy.copy(self)
        clone.enemy_air_defenses = list(self.enemy_air_defenses)
        clone.enemy_ships = list(self.enemy_ships)
        return clone


@pytest.fixture(autouse=True)
def _aircraft_always_available(monkeypatch: pytest.MonkeyPatch) -> None:
    """Package building is out of scope: every proposed package can be filled."""
    monkeypatch.setattr(PackagePlanningTask, "fulfill_mission", lambda s, st: True)


def _s(state: FakeState) -> Any:
    return state


# --- Nearest-first ordering ---------------------------------------------------


def _finder(enemy_objects: list[Any]) -> ObjectiveFinder:
    enemy_cp = _cp(False, 200, "Enemy")
    setattr(enemy_cp, "ground_objects", enemy_objects)
    for tgo in enemy_objects:
        tgo.groups = [cast(Any, SimpleNamespace(alive_units=1))]
    game = SimpleNamespace(
        theater=SimpleNamespace(controlpoints=[_cp(True, 0), enemy_cp])
    )
    return ObjectiveFinder(cast(Any, game), Player.BLUE)


def test_sams_are_ordered_nearest_first() -> None:
    far, near, mid = _sam("far", 120, 10), _sam("near", 30, 10), _sam("mid", 60, 10)
    sites = list(_finder([far, near, mid]).enemy_air_defenses())
    assert [s.name for s in sites] == ["near", "mid", "far"]


def test_ships_are_ordered_nearest_first() -> None:
    far, near = _ship("far", 116, 5), _ship("near", 33, 5)
    ships = list(_finder([far, near]).threatening_ships())
    assert [s.name for s in ships] == ["near", "far"]


def test_degrade_iads_tries_nearest_sam_first_not_the_sa5() -> None:
    sa5 = _sam("sa5", 170, 138, GroupTask.LORAD)
    near = _sam("near", 40, 20)
    mid = _sam("mid", 90, 13, y_nm=50)
    candidates = DegradeIads.candidates(_s(FakeState([sa5, mid, near])))
    assert [c.name for c in candidates] == ["near", "mid", "sa5"]


# --- Outer layer --------------------------------------------------------------


def test_sam_covered_by_another_merad_is_not_a_dead_target_until_it_dies() -> None:
    # The SA-6 at 80 NM sits under the SA-2 at 70 NM (23 NM ring) but cannot
    # reach back (8 NM ring), so the SA-2 protects it.
    sa2 = _sam("sa2", 70, 23)
    sa6 = _sam("sa6", 80, 8)
    state = FakeState([sa2, sa6])
    assert not PlanDead(sa6).preconditions_met(_s(state))
    assert sa2 in state.threatening_air_defenses
    assert PlanDead(sa2).preconditions_met(_s(state))

    PlanDead(sa2).apply_effects(_s(state))
    assert PlanDead(sa6).preconditions_met(_s(state))


def test_shorad_and_aaa_do_not_block() -> None:
    sa8 = _sam("sa8", 70, 6, GroupTask.SHORAD)
    aaa = _sam("aaa", 72, 3, GroupTask.AAA)
    sa3 = _sam("sa3", 71, 13)
    assert PlanDead(sa3).preconditions_met(_s(FakeState([sa8, aaa, sa3])))


def test_mutually_covering_sams_roll_back_from_the_near_end() -> None:
    near = _sam("near", 60, 13)
    far = _sam("far", 65, 13)
    state = FakeState([near, far])
    assert PlanDead(near).preconditions_met(_s(state))
    assert not PlanDead(far).preconditions_met(_s(state))


def test_a_ship_with_sams_covers_a_nearby_sam() -> None:
    rezky = _ship("rezky", 50, 8)
    sa3 = _sam("sa3", 55, 4)
    assert not PlanDead(sa3).preconditions_met(_s(FakeState([sa3], [rezky])))


# --- Long-range SAMs only block within 40% ------------------------------------


@pytest.mark.parametrize(
    "target_nm, blocked",
    [(50, True), (60, False), (100, False)],
)
def test_sa5_only_blocks_within_its_inner_ring(target_nm: float, blocked: bool) -> None:
    # SA-5: 138 NM threat range -> 55.2 NM blocking ring (aggressiveness 0).
    sa5 = _sam("sa5", 0, 138, GroupTask.LORAD)
    target = _sam("target", target_nm, 5, GroupTask.SHORAD)
    state = FakeState([sa5, target], bases=[_cp(True, 300)])
    assert (not PlanDead(target).target_in_outer_layer(_s(state))) is blocked


def test_sa10_sized_site_blocks_at_full_range() -> None:
    sa10 = _sam("sa10", 0, 65, GroupTask.LORAD)
    target = _sam("target", 60, 5, GroupTask.SHORAD)
    state = FakeState([sa10, target], bases=[_cp(True, 300)])
    assert not PlanDead(target).target_in_outer_layer(_s(state))


def test_strike_checks_use_the_sa5_inner_ring_and_margin() -> None:
    sa5 = _sam("sa5", 0, 138, GroupTask.LORAD)
    building = MagicMock()
    building.position = _point(60)
    building.distance_to = lambda other: building.position.distance_to_point(
        other.position
    )
    # Aggressiveness 20%: 138 x 0.4 x 0.8 = 44 NM; the building is 60 NM away.
    state = FakeState([sa5], aggressiveness=20)
    strike = PlanStrike(building)
    assert strike.target_area_preconditions_met(_s(state))
    weighted = strike._get_weighted_threat_range(sa5, _s(state))
    assert weighted == meters(
        nautical_miles(60).meters - nautical_miles(138 * 0.4 * 0.8).meters
    )


# --- Anti-ship ----------------------------------------------------------------


def test_anti_ship_skips_a_ship_inside_other_sam_cover() -> None:
    sa2 = _sam("sa2", 100, 23)
    rezky = _ship("rezky", 110, 8)
    state = FakeState([sa2], [rezky])
    state.threatening_air_defenses.append(rezky)  # found in the way
    assert not PlanAntiShip(rezky).preconditions_met(_s(state))

    state.eliminate_air_defense(sa2)
    assert PlanAntiShip(rezky).preconditions_met(_s(state))


# --- Cap ----------------------------------------------------------------------


def _plan_one(state: FakeState) -> Optional[str]:
    for method in DegradeIads().each_valid_method(_s(state)):
        task = method[0]
        assert isinstance(task, (PlanDead, PlanAntiShip))
        if task.preconditions_met(_s(state)):
            task.apply_effects(_s(state))
            return task.target.name
    return None


def test_dead_is_capped_per_turn() -> None:
    assert MAX_DEAD_PACKAGES_PER_TURN == 2
    sites = [_sam(f"s{i}", 40, 10, y_nm=i * 60) for i in range(4)]
    state = FakeState(sites)
    assert _plan_one(state) is not None
    assert _plan_one(state) is not None
    assert _plan_one(state) is None
    assert state.iads_packages_planned == 2
    assert not PlanDead(sites[3]).preconditions_met(_s(state))


def test_anti_ship_from_degrade_iads_counts_towards_the_cap() -> None:
    rezky = _ship("rezky", 30, 8)
    state = FakeState([_sam("sa2", 40, 10, y_nm=60)], [rezky])
    state.threatening_air_defenses.append(rezky)
    assert _plan_one(state) == "rezky"
    assert state.iads_packages_planned == 1
    # Anti-ship from AttackShips is not capped.
    state.iads_packages_planned = MAX_DEAD_PACKAGES_PER_TURN
    other = _ship("other", 30, 8, y_nm=-60)
    state.enemy_ships.append(other)
    state.threatening_air_defenses.append(other)
    assert PlanAntiShip(other).preconditions_met(_s(state))


# --- Priority order -----------------------------------------------------------


def test_degrade_iads_comes_straight_after_defend_bases() -> None:
    no_state: Any = None
    methods = list(
        PlanNextAction(aircraft_cold_start=False).each_valid_method(no_state)
    )
    assert [type(m[0]) for m in methods] == [
        TheaterSupport,
        ProtectAirSpace,
        DefendBases,
        DegradeIads,
        InterdictReinforcements,
        AttackBattlePositions,
        CaptureBases,
        AttackAirInfrastructure,
        AttackBuildings,
        AttackMotorpools,
        AttackShips,
        RecoverySupport,
    ]


# --- Nothing eligible ---------------------------------------------------------


class _AttackIadsAndShips(CompoundTask[Any]):
    def each_valid_method(self, state: Any) -> Any:
        yield [DegradeIads()]
        yield [AttackShips()]


def test_planner_finishes_when_every_target_is_covered() -> None:
    # Without a known "our side" there is no near end, so these two sites and
    # the ship between them all cover each other.
    a = _sam("a", 60, 13)
    b = _sam("b", 65, 13)
    ship = _ship("ship", 62, 8)
    state = FakeState([a, b], [ship], bases=[])
    state.threatening_air_defenses.append(ship)
    planner: Planner[Any, Any] = Planner(_AttackIadsAndShips())
    assert planner.plan(state) is None
    assert state.iads_packages_planned == 0


def _methods(task: CompoundTask[Any], state: Any) -> list[Method[Any]]:
    return list(task.each_valid_method(state))


def test_degrade_iads_yields_nothing_once_capped() -> None:
    state = FakeState([_sam("a", 40, 10)])
    state.iads_packages_planned = MAX_DEAD_PACKAGES_PER_TURN
    assert _methods(DegradeIads(), state) == []
