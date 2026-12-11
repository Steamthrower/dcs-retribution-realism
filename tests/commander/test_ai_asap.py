"""Auto-planned packages fly ASAP, except those with their own scheduling."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock, patch

import pytest

from game.ato.flighttype import FlightType
from game.ato.package import Package
from game.commander.missionscheduler import MissionScheduler
from game.commander.tasks.packageplanningtask import PackagePlanningTask
from game.commander.tasks.primitive.aewc import PlanAewc
from game.commander.tasks.primitive.airassault import PlanAirAssault
from game.commander.tasks.primitive.antiship import PlanAntiShip
from game.commander.tasks.primitive.antishipping import PlanAntiShipping
from game.commander.tasks.primitive.armedrecon import PlanArmedRecon
from game.commander.tasks.primitive.bai import PlanBai
from game.commander.tasks.primitive.barcap import PlanBarcap
from game.commander.tasks.primitive.cas import PlanCas
from game.commander.tasks.primitive.convoyinterdiction import PlanConvoyInterdiction
from game.commander.tasks.primitive.dead import PlanDead
from game.commander.tasks.primitive.motorpool import PlanMotorpoolAttack
from game.commander.tasks.primitive.oca import PlanOcaStrike
from game.commander.tasks.primitive.recovery import PlanRecovery
from game.commander.tasks.primitive.refueling import PlanRefueling
from game.commander.tasks.primitive.strike import PlanStrike

NOW = datetime(2000, 1, 1, 8, 0)


def minutes(m: float) -> timedelta:
    return timedelta(minutes=m)


# --- Planner: which auto-planned packages are created with ASAP ticked ------------


@pytest.mark.parametrize(
    "task_type",
    [
        PlanStrike,
        PlanDead,  # DEAD packages carry the SEAD flights
        PlanCas,
        PlanBai,
        PlanOcaStrike,
        PlanAntiShip,
        PlanAntiShipping,
        PlanConvoyInterdiction,
        PlanMotorpoolAttack,
        PlanArmedRecon,
        PlanAirAssault,
    ],
)
def test_attack_tasks_are_asap(task_type: type[PackagePlanningTask[Any]]) -> None:
    # The flag doesn't depend on the task's fields, so skip the constructor.
    assert object.__new__(task_type).asap is True


@pytest.mark.parametrize("task_type", [PlanRefueling, PlanRecovery, PlanAewc])
def test_self_scheduled_tasks_are_not_asap(
    task_type: type[PackagePlanningTask[Any]],
) -> None:
    assert task_type(MagicMock()).asap is False


def test_barcap_is_not_asap() -> None:
    assert PlanBarcap(MagicMock(), max_orders=1).asap is False


def planned_asap(task: PackagePlanningTask[Any], has_awacs: bool = True) -> bool:
    """Runs fulfill_mission and returns the ASAP flag it gave the package."""
    state = MagicMock()
    state.context.coalition.ato.has_awacs_package = has_awacs
    with patch(
        "game.commander.tasks.packageplanningtask.PackageFulfiller"
    ) as fulfiller:
        fulfiller.return_value.plan_mission.return_value = MagicMock()
        assert task.fulfill_mission(state)
        mission = fulfiller.return_value.plan_mission.call_args.args[0]
    return mission.asap


def test_fulfill_mission_plans_strike_asap() -> None:
    target = MagicMock()
    target.alive_unit_count = 4
    target.coalition.game.settings.autoplan_tankers_for_strike = False
    assert planned_asap(PlanStrike(target)) is True


def test_fulfill_mission_plans_tanker_unticked() -> None:
    assert planned_asap(PlanRefueling(MagicMock())) is False


def test_first_aewc_of_turn_still_asap_later_ones_chained() -> None:
    assert planned_asap(PlanAewc(MagicMock()), has_awacs=False) is True
    assert planned_asap(PlanAewc(MagicMock()), has_awacs=True) is False


# --- Scheduler -------------------------------------------------------------------


class FakePackage:
    """Just enough of a Package for MissionScheduler."""

    def __init__(
        self,
        task: FlightType,
        earliest: float,
        target: Any = None,
        asap: bool = False,
        on_station_for: float = 30,
        carrier: Optional[Any] = None,
        flight_time: float = 0,
    ) -> None:
        self.primary_task = task
        self.target = target if target is not None else object()
        self.auto_asap = asap
        self.earliest = NOW + minutes(earliest)
        self.on_station_for = minutes(on_station_for)
        self.time_over_target = datetime.min
        self.spread_delay: Optional[timedelta] = None
        self.flights: list[Any] = []
        if carrier is not None:
            # A carrier flight lands flight_time minutes after the package TOT.
            pkg = self

            class Plan:
                @property
                def landing_time(self) -> datetime:
                    return pkg.time_over_target + minutes(flight_time)

            self.flights.append(
                SimpleNamespace(departure=carrier, is_helo=False, flight_plan=Plan())
            )

    @property
    def mission_departure_time(self) -> datetime:
        return self.time_over_target + self.on_station_for

    def set_tot_asap(self, now: datetime) -> None:
        self.time_over_target = self.earliest


def schedule(packages: list[FakePackage]) -> None:
    coalition = MagicMock()
    coalition.ato.packages = packages
    coalition.game.settings.desired_tanker_on_station_time = minutes(60)
    with (
        patch(
            "game.commander.missionscheduler.TotEstimator",
            side_effect=lambda p: SimpleNamespace(earliest_tot=lambda now: p.earliest),
        ),
        patch("game.commander.missionscheduler.random.randint", return_value=0),
    ):
        MissionScheduler(coalition, minutes(60)).schedule_missions(NOW)


class Carrier:
    is_fleet = True


def test_scheduler() -> None:
    cap_target = object()
    aewc_target = object()
    carrier = Carrier()
    barcap_1 = FakePackage(FlightType.BARCAP, 10, cap_target, on_station_for=30)
    barcap_2 = FakePackage(FlightType.BARCAP, 5, cap_target, on_station_for=30)
    barcap_3 = FakePackage(FlightType.BARCAP, 60, cap_target)
    # The first AEW&C of the turn is planned ASAP, the next one chains after it.
    aewc_1 = FakePackage(FlightType.AEWC, 20, aewc_target, asap=True)
    aewc_2 = FakePackage(FlightType.AEWC, 15, aewc_target, on_station_for=40)
    aewc_3 = FakePackage(FlightType.AEWC, 10, aewc_target)
    tanker = FakePackage(FlightType.REFUELING, 30)
    strike = FakePackage(
        FlightType.STRIKE, 25, asap=True, carrier=carrier, flight_time=40
    )
    dead = FakePackage(FlightType.DEAD, 35, asap=True)
    cas = FakePackage(FlightType.CAS, 28, asap=True)
    recovery = FakePackage(FlightType.RECOVERY, 5, carrier)
    schedule(
        [
            barcap_1,
            barcap_2,
            barcap_3,
            aewc_1,
            aewc_2,
            aewc_3,
            tanker,
            strike,
            dead,
            cas,
            recovery,
        ]
    )

    # BARCAPs chain on station: each arrives when the previous one leaves, or as
    # soon as it can if it can't make it in time.
    assert barcap_1.time_over_target == NOW + minutes(10)
    assert barcap_2.time_over_target == NOW + minutes(40)
    assert barcap_3.time_over_target == NOW + minutes(70)

    # AEW&C: the first ASAP, later ones chained after each other.
    assert aewc_1.time_over_target == NOW + minutes(20)
    assert aewc_2.time_over_target == NOW + minutes(15)
    assert aewc_3.time_over_target == NOW + minutes(55)

    # Spread slots: 8 non-CAP packages over 5..60 minutes gives one every 412 s,
    # drawn in ATO order by the tanker, strike, DEAD and CAS (the same slots they
    # had before attack packages were ASAP). The tanker still uses its slot.
    interval = (3600 - 300) // 8
    slots = [timedelta(seconds=300 + i * interval) for i in range(4)]
    assert [p.spread_delay for p in (tanker, strike, dead, cas)] == slots
    assert tanker.time_over_target == NOW + minutes(30) + slots[0]

    # ASAP attack packages arrive at their earliest possible TOT.
    assert strike.time_over_target == strike.earliest
    assert dead.time_over_target == dead.earliest
    assert cas.time_over_target == cas.earliest

    # Recovery tankers follow carrier landing times, 10 minutes before landing.
    assert recovery.time_over_target == strike.time_over_target + minutes(30)


def test_unticked_attack_package_gets_spread_slot() -> None:
    tanker = FakePackage(FlightType.REFUELING, 30)
    strike = FakePackage(FlightType.STRIKE, 25, asap=False)
    schedule([tanker, strike])
    interval = (3600 - 300) // 2
    assert strike.time_over_target == NOW + minutes(25) + timedelta(
        seconds=300 + interval
    )


# --- Package window: ticking and unticking ASAP ----------------------------------


def make_package() -> Package:
    package = Package(MagicMock(), MagicMock())
    package.time_over_target = NOW + minutes(90)
    return package


@patch("game.ato.package.TotEstimator")
def test_untick_ai_package_restores_spread_slot(estimator: MagicMock) -> None:
    estimator.return_value.earliest_tot.return_value = NOW + minutes(25)
    package = make_package()
    package.auto_asap = True
    package.spread_delay = minutes(33)

    package.set_auto_asap(False, NOW)
    assert package.auto_asap is False
    assert package.time_over_target == NOW + minutes(58)

    package.set_auto_asap(True, NOW)
    # getattr: mypy still thinks auto_asap is False from the assert above.
    assert getattr(package, "auto_asap") is True
    assert package.time_over_target == NOW + minutes(25)


@patch("game.ato.package.TotEstimator")
def test_untick_hand_made_package_keeps_tot(estimator: MagicMock) -> None:
    estimator.return_value.earliest_tot.return_value = NOW + minutes(25)
    package = make_package()
    assert package.auto_asap is False
    assert package.spread_delay is None
    package.set_auto_asap(False, NOW)
    assert package.time_over_target == NOW + minutes(90)


def test_old_save_package_loads_without_spread_delay() -> None:
    package = Package.__new__(Package)
    package.__setstate__({"auto_asap": True, "time_over_target": NOW})
    assert package.spread_delay is None
    assert package.auto_asap is True
