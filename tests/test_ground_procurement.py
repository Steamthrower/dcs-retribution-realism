"""Tests for armour-heavy front-line buying and the random-unit fallback fix.

Every doctrine buys front-line units with one shared, armour-heavy set of ratios
(by cost), and the procurement AI only ever buys units of a class it wanted: when
a wanted class can't be bought it moves on to the next most-needed class instead
of buying a random unit.
"""

from __future__ import annotations

import dataclasses
import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, Iterable, Optional

import pytest

from game.data.doctrine import (
    ALL_DOCTRINES,
    ARMOUR_HEAVY_GROUND_UNIT_PROCUREMENT_RATIOS,
    COLDWAR_DOCTRINE,
    GroundUnitProcurementRatios,
    MODERN_DOCTRINE,
    WWII_DOCTRINE,
)
from game.data.units import UnitClass
from game.migrator import Migrator
from game.procurement import ProcurementAi
from game.utils import feet, knots, nautical_miles

# --- Fakes ------------------------------------------------------------------------


@dataclass(frozen=True)
class FakeUnit:
    name: str
    price: int
    unit_class: UnitClass


T72 = FakeUnit("T-72B", 20, UnitClass.TANK)
BMP2 = FakeUnit("BMP-2", 16, UnitClass.IFV)
BTR80 = FakeUnit("BTR-80", 8, UnitClass.APC)
SHILKA = FakeUnit("ZSU-23-4 Shilka", 10, UnitClass.AAA)
ZSU57 = FakeUnit("ZSU-57-2", 12, UnitClass.AAA)
SA9 = FakeUnit("SA-9", 12, UnitClass.SHORAD)
SA13 = FakeUnit("SA-13", 16, UnitClass.SHORAD)
GRAD = FakeUnit("BM-21 Grad", 15, UnitClass.ARTILLERY)

RUSSIAN_FRONTLINE = [T72, BMP2, BTR80, SHILKA, ZSU57, SA9, SA13]
RUSSIAN_ARTILLERY = [GRAD]


class FakeOrders:
    def __init__(self, units: dict[Any, int]) -> None:
        self.units = units

    def order(self, units: dict[Any, int]) -> None:
        for unit, count in units.items():
            self.units[unit] = self.units.get(unit, 0) + count


@dataclass
class FakeControlPoint:
    units: dict[Any, int] = field(default_factory=dict)

    @property
    def ground_unit_orders(self) -> FakeOrders:
        return FakeOrders(self.units)

    def allocated_ground_units(self, _transfers: Any) -> Any:
        return SimpleNamespace(all=dict(self.units))

    def bought(self) -> Counter[UnitClass]:
        counts: Counter[UnitClass] = Counter()
        for unit, count in self.units.items():
            counts[unit.unit_class] += count
        return counts


def _procurement_ai(
    frontline: Iterable[FakeUnit],
    artillery: Iterable[FakeUnit] = (),
    air_defense: Iterable[FakeUnit] = (),
    doctrine: Any = COLDWAR_DOCTRINE,
    cp: Optional[FakeControlPoint] = None,
) -> tuple[Any, FakeControlPoint]:
    control_point = cp if cp is not None else FakeControlPoint()
    ai = ProcurementAi.__new__(ProcurementAi)
    ai.faction = SimpleNamespace(  # type: ignore[assignment]
        frontline_units=set(frontline),
        artillery_units=set(artillery),
        air_defense_units=set(air_defense),
        doctrine=doctrine,
    )
    ai.is_player = None  # type: ignore[assignment]
    ai.game = SimpleNamespace(  # type: ignore[assignment]
        coalition_for=lambda _player: SimpleNamespace(transfers=None)
    )
    fake_candidate: Any = lambda: control_point
    ai.ground_reinforcement_candidate = fake_candidate  # type: ignore[method-assign]
    return ai, control_point


def _all_buyable(ai: Any) -> set[FakeUnit]:
    return set(ai.faction.frontline_units) | set(ai.faction.artillery_units)


# --- Change 1: shared ratios ---------------------------------------------------------


def test_all_doctrines_use_the_same_shared_ratios() -> None:
    for doctrine in ALL_DOCTRINES:
        assert (
            doctrine.ground_unit_procurement_ratios
            is ARMOUR_HEAVY_GROUND_UNIT_PROCUREMENT_RATIOS
        )


def test_shared_ratios_shares_by_cost() -> None:
    ratios = ARMOUR_HEAVY_GROUND_UNIT_PROCUREMENT_RATIOS

    def share(*classes: UnitClass) -> float:
        return sum(ratios.for_unit_class(c) for c in classes)

    assert share(UnitClass.TANK) == pytest.approx(0.55)
    assert share(UnitClass.APC, UnitClass.IFV) == pytest.approx(0.15)
    assert share(UnitClass.AAA, UnitClass.SHORAD) == pytest.approx(0.20)
    assert share(UnitClass.ARTILLERY, UnitClass.ATGM, UnitClass.RECON) == pytest.approx(
        0.10
    )
    assert ratios.for_unit_class(UnitClass.AAA) > 0


_UNCHANGED_DOCTRINE_FIELDS = {
    "modern": dict(
        cap=True,
        cas=True,
        sead=True,
        strike=True,
        antiship=True,
        hold_distance=nautical_miles(25),
        push_distance=nautical_miles(20),
        join_distance=nautical_miles(20),
        max_ingress_distance=nautical_miles(45),
        min_ingress_distance=nautical_miles(10),
        min_patrol_altitude=feet(15000),
        max_patrol_altitude=feet(33000),
        min_cruise_altitude=feet(10000),
        max_cruise_altitude=feet(40000),
        min_combat_altitude=feet(1000),
        max_combat_altitude=feet(35000),
        cap_duration=timedelta(minutes=30),
        cap_min_track_length=nautical_miles(15),
        cap_max_track_length=nautical_miles(40),
        cap_min_distance_from_cp=nautical_miles(10),
        cap_max_distance_from_cp=nautical_miles(40),
        cap_engagement_range=nautical_miles(50),
        cas_duration=timedelta(minutes=30),
        sweep_distance=nautical_miles(60),
        rtb_speed=knots(500),
        sead_escort_spacing=feet(1000),
        escort_spacing=feet(2000),
        sead_escort_engagement_range=nautical_miles(40),
        escort_engagement_range=nautical_miles(30),
    ),
    "coldwar": dict(
        cap=True,
        cas=True,
        sead=True,
        strike=True,
        antiship=True,
        hold_distance=nautical_miles(15),
        push_distance=nautical_miles(10),
        join_distance=nautical_miles(10),
        max_ingress_distance=nautical_miles(30),
        min_ingress_distance=nautical_miles(10),
        min_patrol_altitude=feet(10000),
        max_patrol_altitude=feet(24000),
        min_cruise_altitude=feet(10000),
        max_cruise_altitude=feet(30000),
        min_combat_altitude=feet(1000),
        max_combat_altitude=feet(25000),
        cap_duration=timedelta(minutes=30),
        cap_min_track_length=nautical_miles(12),
        cap_max_track_length=nautical_miles(24),
        cap_min_distance_from_cp=nautical_miles(8),
        cap_max_distance_from_cp=nautical_miles(25),
        cap_engagement_range=nautical_miles(35),
        cas_duration=timedelta(minutes=30),
        sweep_distance=nautical_miles(40),
        rtb_speed=knots(450),
        sead_escort_spacing=feet(500),
        escort_spacing=feet(1000),
        sead_escort_engagement_range=nautical_miles(25),
        escort_engagement_range=nautical_miles(20),
    ),
    "ww2": dict(
        cap=True,
        cas=True,
        sead=False,
        strike=True,
        antiship=True,
        hold_distance=nautical_miles(10),
        push_distance=nautical_miles(5),
        join_distance=nautical_miles(5),
        max_ingress_distance=nautical_miles(7),
        min_ingress_distance=nautical_miles(5),
        min_patrol_altitude=feet(4000),
        max_patrol_altitude=feet(15000),
        min_cruise_altitude=feet(5000),
        max_cruise_altitude=feet(30000),
        min_combat_altitude=feet(1000),
        max_combat_altitude=feet(10000),
        cap_duration=timedelta(minutes=30),
        cap_min_track_length=nautical_miles(8),
        cap_max_track_length=nautical_miles(18),
        cap_min_distance_from_cp=nautical_miles(0),
        cap_max_distance_from_cp=nautical_miles(5),
        cap_engagement_range=nautical_miles(20),
        cas_duration=timedelta(minutes=30),
        sweep_distance=nautical_miles(10),
        rtb_speed=knots(300),
        sead_escort_spacing=feet(100),
        escort_spacing=feet(200),
        sead_escort_engagement_range=nautical_miles(10),
        escort_engagement_range=nautical_miles(5),
    ),
}


@pytest.mark.parametrize("doctrine", ALL_DOCTRINES, ids=lambda d: d.name)
def test_nothing_else_in_the_doctrines_changed(doctrine: Any) -> None:
    expected = _UNCHANGED_DOCTRINE_FIELDS[doctrine.name]
    other_fields = {
        f.name
        for f in dataclasses.fields(doctrine)
        if f.name not in ("name", "ground_unit_procurement_ratios")
    }
    assert other_fields == set(expected)
    for name, value in expected.items():
        assert getattr(doctrine, name) == value, name


def test_old_save_doctrine_is_migrated_to_the_new_ratios() -> None:
    old_coldwar = dataclasses.replace(
        COLDWAR_DOCTRINE,
        ground_unit_procurement_ratios=GroundUnitProcurementRatios(
            {
                UnitClass.TANK: 4,
                UnitClass.ATGM: 2,
                UnitClass.APC: 3,
                UnitClass.IFV: 2,
                UnitClass.ARTILLERY: 1,
                UnitClass.SHORAD: 2,
                UnitClass.RECON: 1,
            }
        ),
    )
    faction = SimpleNamespace(doctrine=old_coldwar)
    migrator = Migrator.__new__(Migrator)
    migrator.game = SimpleNamespace(  # type: ignore[assignment]
        coalitions=[SimpleNamespace(faction=faction)]
    )
    migrator._update_doctrine()
    assert faction.doctrine is COLDWAR_DOCTRINE


# --- Change 2 + expected mix ----------------------------------------------------------


def _run_budget(ai: Any, budget: float) -> float:
    return ai.reinforce_front_line(budget)


def test_russian_faction_buys_an_armour_heavy_mix_with_aaa() -> None:
    random.seed(1234)
    runs = 300
    totals: Counter[UnitClass] = Counter()
    tank_cost_share = 0.0
    for _ in range(runs):
        ai, cp = _procurement_ai(RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY)
        _run_budget(ai, 300)
        bought = cp.bought()
        totals.update(bought)
        spent = sum(u.price * n for u, n in cp.units.items())
        tank_cost_share += bought[UnitClass.TANK] * T72.price / spent
    average = {c: totals[c] / runs for c in totals}
    tank_cost_share /= runs

    # Brief's expected "New" mix at budget 300: ~8 tanks, 3 APC, 2 IFV, 3 AAA,
    # ~2 SHORAD, 1 artillery.
    assert 7 <= average[UnitClass.TANK] <= 9
    assert 2 <= average[UnitClass.APC] <= 4
    assert 1 <= average[UnitClass.IFV] <= 3
    assert 2 <= average[UnitClass.AAA] <= 4
    assert 1 <= average[UnitClass.SHORAD] <= 3
    assert 0.5 <= average[UnitClass.ARTILLERY] <= 1.5
    assert tank_cost_share >= 0.5
    assert set(average) <= {
        UnitClass.TANK,
        UnitClass.APC,
        UnitClass.IFV,
        UnitClass.AAA,
        UnitClass.SHORAD,
        UnitClass.ARTILLERY,
    }


@pytest.mark.parametrize("doctrine", ALL_DOCTRINES, ids=lambda d: d.name)
def test_every_doctrine_buys_mostly_tanks(doctrine: Any) -> None:
    random.seed(99)
    ai, cp = _procurement_ai(RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY, doctrine=doctrine)
    _run_budget(ai, 1000)
    bought = cp.bought()
    assert bought.most_common(1)[0][0] is UnitClass.TANK
    assert bought[UnitClass.AAA] > 0


def test_ww2_style_faction_without_shorad_or_ifv_buys_mostly_tanks() -> None:
    random.seed(7)
    panzer = FakeUnit("Panzer IV", 20, UnitClass.TANK)
    halftrack = FakeUnit("Sd.Kfz.251", 8, UnitClass.APC)
    flak = FakeUnit("Flak 38", 6, UnitClass.AAA)
    howitzer = FakeUnit("LeFH 18", 12, UnitClass.ARTILLERY)
    ai, cp = _procurement_ai(
        [panzer, halftrack, flak], [howitzer], doctrine=WWII_DOCTRINE
    )
    _run_budget(ai, 1000)
    bought = cp.bought()
    spent = sum(u.price * n for u, n in cp.units.items())
    assert bought[UnitClass.TANK] * panzer.price / spent >= 0.55
    assert bought[UnitClass.AAA] > 0
    assert set(bought) <= {
        UnitClass.TANK,
        UnitClass.APC,
        UnitClass.AAA,
        UnitClass.ARTILLERY,
    }
    # The missing SHORAD/IFV/ATGM/recon share is spread over what it can buy, so
    # each class ends up close to its share of the buyable classes' weights.
    assert UnitClass.SHORAD not in ai.unit_classes_by_need(cp)
    assert UnitClass.IFV not in ai.unit_classes_by_need(cp)


def test_shorad_only_in_air_defence_units_never_triggers_a_random_buy() -> None:
    random.seed(3)
    ai, cp = _procurement_ai(
        [T72, BMP2, BTR80, SHILKA], [GRAD], air_defense=[SA9, SA13]
    )
    assert UnitClass.SHORAD not in ai.unit_classes_by_need(cp)

    calls: list[UnitClass] = []
    original = ai.affordable_ground_unit_of_class

    def spy(budget: float, unit_class: UnitClass) -> Optional[Any]:
        calls.append(unit_class)
        unit = original(budget, unit_class)
        # Never a unit of a different class than asked for.
        assert unit is None or unit.unit_class is unit_class
        return unit

    ai.affordable_ground_unit_of_class = spy
    _run_budget(ai, 500)
    assert UnitClass.SHORAD not in calls
    assert UnitClass.SHORAD not in cp.bought()


def test_no_random_unit_when_the_class_is_missing() -> None:
    ai, _ = _procurement_ai([T72], [GRAD])
    assert ai.affordable_ground_unit_of_class(1000, UnitClass.SHORAD) is None


def test_next_most_needed_class_is_bought_when_wanted_class_unaffordable() -> None:
    # Empty base: tanks are most needed, but 18 can't buy a 20-cost T-72B.
    ai, cp = _procurement_ai(RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY)
    assert ai.most_needed_unit_class(cp) is UnitClass.TANK
    remaining = _run_budget(ai, 18)
    bought = cp.bought()
    assert UnitClass.TANK not in bought
    assert sum(bought.values()) >= 1
    assert remaining < 18


def test_tanks_are_the_last_resort_for_weighted_classes() -> None:
    ai, cp = _procurement_ai(RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY)
    # Overfill tanks; they drop to the bottom of the weighted classes.
    cp.units[T72] = 50
    order = ai.unit_classes_by_need(cp)
    assert order[-1] is UnitClass.TANK
    assert set(order) == {u.unit_class for u in _all_buyable(ai)}


@pytest.mark.parametrize(
    "frontline, artillery, budget",
    [
        (RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY, 5),  # nothing affordable
        (RUSSIAN_FRONTLINE, RUSSIAN_ARTILLERY, 0),  # no money
        ([FakeUnit("Truck", 3, UnitClass.LOGISTICS)], [], 100),  # unweighted only
        ([FakeUnit("Tank", 1000, UnitClass.TANK)], [], 100),  # too expensive
        ([], [], 100),  # nothing to buy at all
    ],
)
def test_buying_never_gets_stuck(
    frontline: list[FakeUnit], artillery: list[FakeUnit], budget: float
) -> None:
    ai, cp = _procurement_ai(frontline, artillery)
    remaining = _run_budget(ai, budget)
    assert 0 <= remaining <= budget
    for unit in cp.units:
        assert unit in _all_buyable(ai)


def test_unweighted_classes_are_still_bought_as_a_last_resort() -> None:
    truck = FakeUnit("Truck", 3, UnitClass.LOGISTICS)
    ai, cp = _procurement_ai([truck])
    remaining = _run_budget(ai, 100)
    assert cp.units[truck] == 33
    assert remaining == 1
