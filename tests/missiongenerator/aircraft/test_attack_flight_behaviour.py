"""AI attack flights fly "Only Designated" and 3/4-ships RTB after losing 2 aircraft."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from dcs.task import OptReactOnThreat, OptROE

from game.ato.flighttype import FlightType
from game.missiongenerator.aircraft.aircraftbehavior import (
    ATTACK_TASKS,
    AircraftBehavior,
    OptDisengageAndRtbOnLosses,
)

ONLY_DESIGNATED = OptROE.Values.OpenFire

ATTACK = sorted(ATTACK_TASKS, key=lambda t: t.value)
NOT_ATTACK = [
    FlightType.BARCAP,
    FlightType.TARCAP,
    FlightType.INTERCEPTION,
    FlightType.SWEEP,
    FlightType.ESCORT,
    FlightType.TRANSPORT,
    FlightType.AIR_ASSAULT,
    FlightType.FERRY,
]


def behaviour_for(task: FlightType) -> dict[str, Any]:
    """The keyword arguments apply_to passes to configure_behavior for a task."""
    flight = MagicMock()
    flight.is_hercules = False
    with (
        patch.object(AircraftBehavior, "configure_behavior") as configure,
        patch.object(AircraftBehavior, "configure_task"),
        patch.object(AircraftBehavior, "configure_eplrs"),
        patch.object(AircraftBehavior, "configure_rtb_on_losses"),
    ):
        AircraftBehavior(task, MagicMock()).apply_to(flight, MagicMock())
    configure.assert_called_once()
    return configure.call_args.kwargs


def loss_options(task: FlightType, count: int, clients: int = 0) -> list[Any]:
    """The RTB-on-losses options added to a flight's first waypoint."""
    flight = SimpleNamespace(count=count, client_count=clients)
    group = SimpleNamespace(points=[SimpleNamespace(tasks=[])])
    behaviour = AircraftBehavior(task, MagicMock())
    behaviour.configure_rtb_on_losses(group, flight)  # type: ignore[arg-type]
    return [
        t for t in group.points[0].tasks if isinstance(t, OptDisengageAndRtbOnLosses)
    ]


@pytest.mark.parametrize("task", ATTACK)
def test_attack_flights_fly_only_designated(task: FlightType) -> None:
    kwargs = behaviour_for(task)
    assert kwargs["roe"] == ONLY_DESIGNATED
    # Evade Fire, passed explicitly or as configure_behavior's default.
    evade = OptReactOnThreat.Values.EvadeFire
    assert kwargs.get("react_on_threat", evade) == evade


def test_dead_still_loses_its_gun() -> None:
    assert behaviour_for(FlightType.DEAD)["mission_uses_gun"] is False


@pytest.mark.parametrize("task", ATTACK)
@pytest.mark.parametrize("count", [3, 4])
def test_three_and_four_ship_attack_flights_rtb_after_two_losses(
    task: FlightType, count: int
) -> None:
    [option] = loss_options(task, count)
    assert option.params == {
        "action": {"id": "Option", "params": {"name": 38, "value": 2}}
    }


@pytest.mark.parametrize("task", ATTACK)
@pytest.mark.parametrize("count", [1, 2])
def test_one_and_two_ship_attack_flights_never_rtb_on_losses(
    task: FlightType, count: int
) -> None:
    assert loss_options(task, count) == []


@pytest.mark.parametrize("task", NOT_ATTACK)
def test_fighters_and_support_never_rtb_on_losses(task: FlightType) -> None:
    assert loss_options(task, 4) == []


def test_player_flights_are_left_to_the_player() -> None:
    assert loss_options(FlightType.STRIKE, 4, clients=1) == []
