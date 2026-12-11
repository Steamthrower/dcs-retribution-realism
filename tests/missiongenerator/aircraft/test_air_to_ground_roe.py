"""AI air-to-ground flights fly "Priority Designated"; other roles are unchanged."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from dcs.task import OptReactOnThreat, OptROE

from game.ato.flighttype import FlightType
from game.ato.flightplans.aewc import AewcFlightPlan
from game.ato.flightplans.theaterrefueling import TheaterRefuelingFlightPlan
from game.missiongenerator.aircraft.aircraftbehavior import (
    AIR_TO_GROUND_ROE,
    AircraftBehavior,
)

PRIORITY_DESIGNATED = OptROE.Values.OpenFireWeaponFree
ONLY_DESIGNATED = OptROE.Values.OpenFire
WEAPON_HOLD = OptROE.Values.WeaponHold


def behaviour_for(task: FlightType) -> dict[str, Any]:
    """The keyword arguments apply_to passes to configure_behavior for a task."""
    flight = MagicMock()
    flight.is_hercules = False
    if task is FlightType.AEWC:
        flight.flight_plan = MagicMock(spec=AewcFlightPlan)
    elif task is FlightType.REFUELING:
        flight.flight_plan = MagicMock(spec=TheaterRefuelingFlightPlan)
    with (
        patch.object(AircraftBehavior, "configure_behavior") as configure,
        patch.object(AircraftBehavior, "configure_task"),
        patch.object(AircraftBehavior, "configure_eplrs"),
    ):
        AircraftBehavior(task, MagicMock()).apply_to(flight, MagicMock())
    configure.assert_called_once()
    return configure.call_args.kwargs


def test_air_to_ground_roe_is_priority_designated() -> None:
    assert AIR_TO_GROUND_ROE == PRIORITY_DESIGNATED


@pytest.mark.parametrize(
    "task",
    [
        FlightType.CAS,
        FlightType.BAI,
        FlightType.ARMED_RECON,
        FlightType.DEAD,
        FlightType.SEAD,
        FlightType.SEAD_SWEEP,
        FlightType.SEAD_ESCORT,
        FlightType.STRIKE,
        FlightType.ANTISHIP,
        FlightType.OCA_RUNWAY,
        FlightType.OCA_AIRCRAFT,
    ],
)
def test_air_to_ground_flights_may_engage_aircraft(task: FlightType) -> None:
    kwargs = behaviour_for(task)
    assert kwargs["roe"] == PRIORITY_DESIGNATED
    # Evade Fire, passed explicitly or as configure_behavior's default.
    evade = OptReactOnThreat.Values.EvadeFire
    assert kwargs.get("react_on_threat", evade) == evade


@pytest.mark.parametrize(
    "task",
    [FlightType.BARCAP, FlightType.TARCAP, FlightType.INTERCEPTION, FlightType.SWEEP],
)
def test_fighters_keep_their_default_roe(task: FlightType) -> None:
    assert "roe" not in behaviour_for(task)


def test_escort_keeps_only_designated() -> None:
    assert behaviour_for(FlightType.ESCORT)["roe"] == ONLY_DESIGNATED


@pytest.mark.parametrize(
    "task",
    [
        FlightType.AEWC,
        FlightType.REFUELING,
        FlightType.TRANSPORT,
        FlightType.AIR_ASSAULT,
        FlightType.FERRY,
    ],
)
def test_support_flights_keep_weapon_hold(task: FlightType) -> None:
    assert behaviour_for(task)["roe"] == WEAPON_HOLD


def test_dead_still_loses_its_gun() -> None:
    assert behaviour_for(FlightType.DEAD)["mission_uses_gun"] is False
