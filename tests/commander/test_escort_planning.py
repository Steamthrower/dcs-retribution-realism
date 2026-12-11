"""Air-to-air escorts are always planned for attack packages, sized to the package."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock, patch

import pytest

from game.ato.flighttype import FlightType
from game.commander.missionproposals import EscortType, ProposedFlight, ProposedMission
from game.commander.packagefulfiller import (
    PackageFulfiller,
    escort_aircraft_needed,
    escort_flight_sizes,
)
from game.procurement import AircraftProcurementRequest
from game.theater.player import Player


class AirThreatZones:
    """Threat zones where nothing is threatened by enemy aircraft.

    The air threat check must not be consulted for attack packages, so asking
    fails the test unless allowed.
    """

    def __init__(self, allow_air_check: bool = False, radar_sam: bool = False):
        self.allow_air_check = allow_air_check
        self.radar_sam = radar_sam
        self.air_checks = 0

    def waypoints_threatened_by_aircraft(self, _waypoints: Any) -> bool:
        if not self.allow_air_check:
            pytest.fail("Air-to-air escort planning asked for the air threat zone")
        self.air_checks += 1
        return False

    def waypoints_threatened_by_radar_sam(self, _waypoints: Any) -> bool:
        return self.radar_sam


def fake_flight(task: FlightType, count: int) -> MagicMock:
    flight = MagicMock()
    flight.flight_type = task
    flight.count = count
    flight.is_helo = False
    flight.flight_plan.waypoints = [object()]
    return flight


class FakeBuilder:
    """A PackageBuilder backed by a pool of free aircraft per task."""

    def __init__(self, free: dict[FlightType, int]) -> None:
        self.free = dict(free)
        self.package = MagicMock()
        self.package.flights = []
        self.package.primary_flight = None
        self.package.has_players = False

    def plan_flight(self, plan: ProposedFlight, ignore_range: bool = False) -> bool:
        if self.free.get(plan.task, 0) < plan.num_aircraft:
            return False
        self.free[plan.task] -= plan.num_aircraft
        self.package.flights.append(fake_flight(plan.task, plan.num_aircraft))
        return True

    def release_planned_aircraft(self) -> None:
        self.package.flights.clear()

    def build(self) -> MagicMock:
        return self.package

    def sizes(self, task: FlightType) -> list[int]:
        return [f.count for f in self.package.flights if f.flight_type is task]


def make_fulfiller(
    zones: Optional[AirThreatZones] = None, can_plan: bool = True
) -> tuple[PackageFulfiller, list[AircraftProcurementRequest]]:
    requests: list[AircraftProcurementRequest] = []
    fulfiller = PackageFulfiller.__new__(PackageFulfiller)
    fulfiller.coalition = SimpleNamespace(  # type: ignore[assignment]
        player=Player.RED,
        air_wing=SimpleNamespace(can_auto_plan=lambda _task: can_plan),
        opponent=SimpleNamespace(threat_zone=zones or AirThreatZones()),
        add_procurement_request=requests.append,
        laser_code_registry=None,
    )
    fulfiller.theater = None  # type: ignore[assignment]
    fulfiller.flight_db = None  # type: ignore[assignment]
    fulfiller.player_missions_asap = False
    fulfiller.default_start_type = None  # type: ignore[assignment]
    return fulfiller, requests


def mission(*flights: ProposedFlight) -> ProposedMission:
    return ProposedMission(SimpleNamespace(name="Target"), list(flights))  # type: ignore[arg-type]


def plan(
    fulfiller: PackageFulfiller, builder: FakeBuilder, proposed: ProposedMission
) -> Any:
    with (
        patch("game.commander.packagefulfiller.PackageBuilder", lambda *_a: builder),
        patch("game.commander.packagefulfiller.ObjectiveDistanceCache"),
    ):
        return fulfiller.plan_mission(proposed, 1, datetime(2000, 1, 1), MagicMock())


def strike(*sizes: int) -> list[ProposedFlight]:
    return [ProposedFlight(FlightType.STRIKE, n) for n in sizes]


def common_escorts() -> list[ProposedFlight]:
    return [
        ProposedFlight(FlightType.SEAD_ESCORT, 2, EscortType.Sead),
        ProposedFlight(FlightType.ESCORT, 2, EscortType.AirToAir),
        ProposedFlight(FlightType.SEAD_SWEEP, 2, EscortType.Sead),
    ]


@pytest.mark.parametrize(
    "attackers,escorts",
    [(1, 2), (2, 2), (4, 2), (5, 4), (6, 4), (8, 4), (9, 6), (12, 6)],
)
def test_escort_aircraft_needed(attackers: int, escorts: int) -> None:
    assert escort_aircraft_needed(attackers) == escorts


@pytest.mark.parametrize(
    "aircraft,sizes", [(2, [2]), (4, [4]), (6, [4, 2]), (8, [4, 4])]
)
def test_escort_flight_sizes(aircraft: int, sizes: list[int]) -> None:
    assert escort_flight_sizes(aircraft) == sizes


def test_escort_planned_when_route_is_outside_air_threat_zone() -> None:
    # AirThreatZones fails the test if the air threat is consulted at all.
    fulfiller, requests = make_fulfiller()
    builder = FakeBuilder({FlightType.STRIKE: 4, FlightType.ESCORT: 8})
    package = plan(fulfiller, builder, mission(*strike(4), *common_escorts()))
    assert package is not None
    assert builder.sizes(FlightType.ESCORT) == [2]
    # No SAM threat, so no SEAD escort or sweep.
    assert builder.sizes(FlightType.SEAD_ESCORT) == []
    assert builder.sizes(FlightType.SEAD_SWEEP) == []
    assert requests == []


@pytest.mark.parametrize(
    "attack_flights,escort_flights",
    [((4,), [2]), ((2, 4), [4]), ((4, 4), [4]), ((4, 4, 4), [4, 2])],
)
def test_escort_scales_with_attack_aircraft(
    attack_flights: tuple[int, ...], escort_flights: list[int]
) -> None:
    fulfiller, requests = make_fulfiller()
    builder = FakeBuilder({FlightType.STRIKE: 12, FlightType.ESCORT: 12})
    package = plan(
        fulfiller, builder, mission(*strike(*attack_flights), *common_escorts())
    )
    assert package is not None
    assert builder.sizes(FlightType.ESCORT) == escort_flights
    assert requests == []


def test_two_anti_ship_escort_proposals_merge_into_one_sized_escort() -> None:
    fulfiller, _ = make_fulfiller()
    builder = FakeBuilder({FlightType.ANTISHIP: 8, FlightType.ESCORT: 8})
    proposed = mission(
        ProposedFlight(FlightType.ANTISHIP, 4),
        ProposedFlight(FlightType.ESCORT, 2, EscortType.AirToAir),
        ProposedFlight(FlightType.ANTISHIP, 4),
        ProposedFlight(FlightType.ESCORT, 2, EscortType.AirToAir),
    )
    assert plan(fulfiller, builder, proposed) is not None
    assert builder.sizes(FlightType.ESCORT) == [4]


def test_cas_gets_tarcap_and_sead_sweep_is_counted() -> None:
    fulfiller, _ = make_fulfiller()
    builder = FakeBuilder(
        {FlightType.CAS: 4, FlightType.TARCAP: 8, FlightType.SEAD_SWEEP: 2}
    )
    proposed = mission(
        ProposedFlight(FlightType.CAS, 4),
        ProposedFlight(FlightType.TARCAP, 2, EscortType.AirToAir),
        ProposedFlight(FlightType.SEAD_SWEEP, 2),
    )
    assert plan(fulfiller, builder, proposed) is not None
    # 4 CAS + the 2-ship SEAD sweep = 6 needing cover -> one 4-ship TARCAP.
    assert builder.sizes(FlightType.TARCAP) == [4]
    assert builder.sizes(FlightType.ESCORT) == []


def test_dead_package_counts_its_sead_flights() -> None:
    # The in-game WEEVIL package: 4 DEAD + 2 SEAD escort + 2 SEAD sweep + 2 SEAD
    # = 10 bombers -> 6 fighters, as a 4-ship and a 2-ship.
    fulfiller, requests = make_fulfiller(AirThreatZones(radar_sam=True))
    builder = FakeBuilder(
        {
            FlightType.DEAD: 4,
            FlightType.SEAD_ESCORT: 2,
            FlightType.SEAD_SWEEP: 2,
            FlightType.SEAD: 2,
            FlightType.ESCORT: 8,
        }
    )
    proposed = mission(
        ProposedFlight(FlightType.DEAD, 4),
        *common_escorts(),
        ProposedFlight(FlightType.SEAD, 2, EscortType.Sead),
    )
    assert plan(fulfiller, builder, proposed) is not None
    assert builder.sizes(FlightType.SEAD_ESCORT) == [2]
    assert builder.sizes(FlightType.SEAD_SWEEP) == [2]
    assert builder.sizes(FlightType.SEAD) == [2]
    assert builder.sizes(FlightType.ESCORT) == [4, 2]
    assert requests == []


def test_tanker_is_not_counted_as_attacker() -> None:
    fulfiller, _ = make_fulfiller()
    builder = FakeBuilder(
        {FlightType.STRIKE: 4, FlightType.REFUELING: 1, FlightType.ESCORT: 8}
    )
    proposed = mission(
        *strike(4),
        ProposedFlight(FlightType.REFUELING, 1),
        *common_escorts(),
    )
    assert plan(fulfiller, builder, proposed) is not None
    assert builder.sizes(FlightType.ESCORT) == [2]


def test_package_still_plans_without_escort_fighters_and_orders_more() -> None:
    fulfiller, requests = make_fulfiller()
    builder = FakeBuilder({FlightType.STRIKE: 4, FlightType.ESCORT: 0})
    package = plan(fulfiller, builder, mission(*strike(4), *common_escorts()))
    assert package is not None
    assert builder.sizes(FlightType.STRIKE) == [4]
    assert builder.sizes(FlightType.ESCORT) == []
    [request] = requests
    assert request.task_capability is FlightType.ESCORT
    assert request.number == 2


def test_short_of_fighters_plans_what_is_free_and_orders_the_rest() -> None:
    fulfiller, requests = make_fulfiller()
    builder = FakeBuilder({FlightType.STRIKE: 8, FlightType.ESCORT: 3})
    package = plan(fulfiller, builder, mission(*strike(4, 4), *common_escorts()))
    assert package is not None
    assert builder.sizes(FlightType.ESCORT) == [3]
    [request] = requests
    assert request.number == 1


def test_one_spare_fighter_is_not_sent_alone() -> None:
    fulfiller, requests = make_fulfiller()
    builder = FakeBuilder({FlightType.STRIKE: 4, FlightType.ESCORT: 1})
    assert plan(fulfiller, builder, mission(*strike(4), *common_escorts())) is not None
    assert builder.sizes(FlightType.ESCORT) == []
    assert requests[0].number == 2


def test_no_purchase_request_when_no_squadron_can_ever_escort() -> None:
    fulfiller, requests = make_fulfiller(can_plan=False)
    builder = FakeBuilder({FlightType.STRIKE: 4})
    with patch.object(
        PackageFulfiller, "air_wing_can_plan", lambda _s, t: t is FlightType.STRIKE
    ):
        package = plan(fulfiller, builder, mission(*strike(4), *common_escorts()))
    assert package is not None
    assert builder.sizes(FlightType.ESCORT) == []
    assert requests == []


def test_air_assault_keeps_threat_checked_escort() -> None:
    zones = AirThreatZones(allow_air_check=True)
    fulfiller, requests = make_fulfiller(zones)
    builder = FakeBuilder({FlightType.AIR_ASSAULT: 2, FlightType.ESCORT: 4})
    proposed = mission(ProposedFlight(FlightType.AIR_ASSAULT, 2), *common_escorts())
    assert plan(fulfiller, builder, proposed) is not None
    assert zones.air_checks > 0
    # The route isn't threatened by aircraft, so no escort, as before.
    assert builder.sizes(FlightType.ESCORT) == []
    assert requests == []


def test_missing_sead_escort_still_scrubs_the_package() -> None:
    fulfiller, requests = make_fulfiller(AirThreatZones(radar_sam=True))
    builder = FakeBuilder({FlightType.STRIKE: 4, FlightType.ESCORT: 2})
    assert plan(fulfiller, builder, mission(*strike(4), *common_escorts())) is None
    assert builder.package.flights == []
    assert any(r.task_capability is FlightType.SEAD_ESCORT for r in requests)
