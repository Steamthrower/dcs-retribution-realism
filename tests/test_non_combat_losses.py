"""Tests for "Non-combat aircraft losses don't count" and the parked-aircraft fix.

A loss counts if the aircraft was hit by any weapon during the mission (friendly
fire too), a kill was credited, the aircraft was human-flown, or the setting is
off. An AI aircraft lost with none of those is forgiven: aircraft and pilot stay
with the squadron. Separately, an aircraft hit on the ground whose health ends at
or below 1 is destroyed even if DCS never reported it dead.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional, cast

import pytest

from game.debriefing import (
    PARKED_AIRCRAFT_DEAD_HEALTH,
    Debriefing,
    StateData,
)
from game.settings import Settings
from game.sim.missionresultsprocessor import MissionResultsProcessor
from game.squadrons import Pilot
from game.theater import Player
from game.unitmap import FlyingUnit

BOTH_SIDES = [Player.BLUE, Player.RED]


class FakeUnitMap:
    """Only aircraft (and optionally airlifts) are known; every other lookup the
    debriefing makes finds nothing."""

    def __init__(
        self, aircraft: dict[str, FlyingUnit], airlifts: Optional[dict[str, Any]] = None
    ) -> None:
        self.aircraft = aircraft
        self.airlifts = airlifts or {}

    def flight(self, name: str) -> Optional[FlyingUnit]:
        return self.aircraft.get(name)

    def airlift_unit(self, name: str) -> Any:
        return self.airlifts.get(name)

    def __getattr__(self, _name: str) -> Any:
        return lambda *_args: None


def _squadron(base: str = "Novorossiysk") -> Any:
    return SimpleNamespace(
        owned_aircraft=4,
        destroyed_aircraft=0,
        location=SimpleNamespace(name=base),
    )


def _aircraft(
    side: Player,
    *,
    human: bool = False,
    type_name: str = "MiG-23MLD",
    squadron: Any = None,
) -> FlyingUnit:
    flight = SimpleNamespace(
        departure=SimpleNamespace(captured=side),
        squadron=squadron if squadron is not None else _squadron(),
        unit_type=SimpleNamespace(display_name=type_name),
    )
    return FlyingUnit(cast(Any, flight), Pilot("Pilot", player=human))


def _game(forgive: bool) -> Any:
    def side(country: str) -> Any:
        return SimpleNamespace(
            faction=SimpleNamespace(country=SimpleNamespace(name=country))
        )

    return SimpleNamespace(
        blue=side("USA"),
        red=side("Russia"),
        settings=SimpleNamespace(
            forgive_non_combat_aircraft_losses=forgive,
            invulnerable_player_pilots=False,
        ),
    )


def _debrief(
    state: dict[str, Any],
    aircraft: dict[str, FlyingUnit],
    forgive: bool = True,
    airlifts: Optional[dict[str, Any]] = None,
) -> Debriefing:
    unit_map = FakeUnitMap(aircraft, airlifts)
    return Debriefing(state, cast(Any, _game(forgive)), cast(Any, unit_map))


def _counted(debriefing: Debriefing) -> list[FlyingUnit]:
    return list(debriefing.air_losses.losses)


# --- Classification -------------------------------------------------------


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_setting_off_everything_counts(side: Player) -> None:
    jet = _aircraft(side)
    debriefing = _debrief(
        {"crash_events": ["Jet"], "hit_aircraft": []}, {"Jet": jet}, forgive=False
    )
    assert _counted(debriefing) == [jet]
    assert not debriefing.air_losses.non_combat


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_hit_then_crashed_counts(side: Player) -> None:
    # Damaged early in the mission, crashed (or ejected) much later with no kill
    # credit: still a combat loss.
    jet = _aircraft(side)
    debriefing = _debrief(
        {"crash_events": ["Jet"], "hit_aircraft": {"Jet": True}}, {"Jet": jet}
    )
    assert _counted(debriefing) == [jet]
    assert not debriefing.forgiven_aircraft


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_friendly_fire_counts(side: Player) -> None:
    # The script flags every weapon hit whoever fired it, so a friendly-fire
    # hit looks the same as any other hit.
    jet = _aircraft(side)
    debriefing = _debrief(
        {"dead_events": ["Jet"], "hit_aircraft": {"Jet": True}}, {"Jet": jet}
    )
    assert _counted(debriefing) == [jet]


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_kill_credit_counts_without_hit(side: Player) -> None:
    jet = _aircraft(side)
    debriefing = _debrief(
        {"kill_events": ["Jet"], "crash_events": ["Jet"], "hit_aircraft": []},
        {"Jet": jet},
    )
    assert _counted(debriefing) == [jet]


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_no_hit_and_no_kill_is_forgiven(side: Player) -> None:
    jet = _aircraft(side)
    debriefing = _debrief(
        {"crash_events": ["Jet"], "unit_lost_events": ["Jet"], "hit_aircraft": []},
        {"Jet": jet},
    )
    assert _counted(debriefing) == []
    assert debriefing.air_losses.non_combat == [jet]
    assert debriefing.forgiven_aircraft == {"Jet"}
    assert debriefing.loss_counts(side).aircraft == 0


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_collision_is_forgiven(side: Player) -> None:
    # A deck collision: the script records no hit and files the kill as a
    # collision kill, so the aircraft is dead but no kill is credited.
    jet = _aircraft(side)
    debriefing = _debrief(
        {
            "collision_kill_events": ["Jet"],
            "unit_lost_events": ["Jet"],
            "hit_aircraft": [],
        },
        {"Jet": jet},
    )
    assert _counted(debriefing) == []
    assert debriefing.air_losses.non_combat == [jet]


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_collision_after_weapon_hit_counts(side: Player) -> None:
    jet = _aircraft(side)
    debriefing = _debrief(
        {"collision_kill_events": ["Jet"], "hit_aircraft": {"Jet": True}},
        {"Jet": jet},
    )
    assert _counted(debriefing) == [jet]


def test_collision_kill_alone_is_a_death() -> None:
    # Counted when the setting is off, even if DCS sent no other death event.
    jet = _aircraft(Player.BLUE)
    debriefing = _debrief(
        {"collision_kill_events": ["Jet"], "hit_aircraft": []},
        {"Jet": jet},
        forgive=False,
    )
    assert _counted(debriefing) == [jet]


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_human_with_no_hit_counts(side: Player) -> None:
    jet = _aircraft(side, human=True)
    debriefing = _debrief({"crash_events": ["Jet"], "hit_aircraft": []}, {"Jet": jet})
    assert _counted(debriefing) == [jet]


def test_both_sides_are_treated_the_same() -> None:
    blue_crash, red_crash = _aircraft(Player.BLUE), _aircraft(Player.RED)
    blue_hit, red_hit = _aircraft(Player.BLUE), _aircraft(Player.RED)
    debriefing = _debrief(
        {
            "crash_events": ["Blue crash", "Red crash", "Blue hit", "Red hit"],
            "hit_aircraft": {"Blue hit": True, "Red hit": True},
        },
        {
            "Blue crash": blue_crash,
            "Red crash": red_crash,
            "Blue hit": blue_hit,
            "Red hit": red_hit,
        },
    )
    assert debriefing.air_losses.player == [blue_hit]
    assert debriefing.air_losses.enemy == [red_hit]
    assert {id(u) for u in debriefing.air_losses.non_combat} == {
        id(blue_crash),
        id(red_crash),
    }


# --- Old data -------------------------------------------------------------


def test_old_state_without_hit_data_falls_back_to_kill_credit() -> None:
    shot_down, crashed = _aircraft(Player.RED), _aircraft(Player.RED)
    state = {
        "kill_events": ["Shot down"],
        "crash_events": ["Shot down", "Crashed"],
    }
    debriefing = _debrief(state, {"Shot down": shot_down, "Crashed": crashed})
    assert not debriefing.state_data.hit_data_available
    assert _counted(debriefing) == [shot_down]
    assert debriefing.air_losses.non_combat == [crashed]


def test_old_state_with_setting_off_counts_everything() -> None:
    crashed = _aircraft(Player.BLUE)
    debriefing = _debrief({"crash_events": ["Crashed"]}, {"Crashed": crashed}, False)
    assert _counted(debriefing) == [crashed]


def test_old_or_empty_data_does_not_crash() -> None:
    # Minimal state.json, and Lua's empty tables arriving as JSON lists.
    states: list[dict[str, Any]] = [
        {},
        {"hit_aircraft": [], "parked_health": []},
        {"hit_aircraft": None, "parked_health": {"Jet": "not a number"}},
    ]
    for state in states:
        debriefing = _debrief(state, {"Jet": _aircraft(Player.BLUE)})
        assert _counted(debriefing) == []


# --- Parked aircraft ------------------------------------------------------


@pytest.mark.parametrize("side", BOTH_SIDES)
@pytest.mark.parametrize("health", [0.0, 0.4, PARKED_AIRCRAFT_DEAD_HEALTH])
def test_parked_health_at_or_below_one_is_destroyed(
    side: Player, health: float
) -> None:
    jet = _aircraft(side)
    # Always a combat loss, even with the setting on and no death event.
    debriefing = _debrief(
        {"hit_aircraft": {"Jet": True}, "parked_health": {"Jet": health}},
        {"Jet": jet},
    )
    assert _counted(debriefing) == [jet]
    assert debriefing.units_killed_by_damage == {"Jet"}
    assert debriefing.combat_killed_aircraft == {"Jet"}


@pytest.mark.parametrize("health", [1.01, 5.0, 40.0])
def test_parked_health_above_one_survives(health: float) -> None:
    debriefing = _debrief(
        {"hit_aircraft": {"Jet": True}, "parked_health": {"Jet": health}},
        {"Jet": _aircraft(Player.RED)},
    )
    assert _counted(debriefing) == []
    assert not debriefing.units_killed_by_damage


def test_parked_helicopter_is_destroyed_too() -> None:
    heli = _aircraft(Player.RED, type_name="Mi-8MTV2")
    debriefing = _debrief(
        {"hit_aircraft": {"Heli": True}, "parked_health": {"Heli": 1}},
        {"Heli": heli},
    )
    assert _counted(debriefing) == [heli]


def test_no_double_counting() -> None:
    # Reported dead by several events AND wrecked by health: one loss.
    jet = _aircraft(Player.RED)
    debriefing = _debrief(
        {
            "dead_events": ["Jet"],
            "unit_lost_events": ["Jet"],
            "kill_events": ["Jet"],
            "hit_aircraft": {"Jet": True},
            "parked_health": {"Jet": 0},
        },
        {"Jet": jet},
    )
    assert _counted(debriefing) == [jet]
    assert not debriefing.units_killed_by_damage


def test_unknown_parked_aircraft_are_ignored() -> None:
    debriefing = _debrief({"parked_health": {"Not ours": 0}}, {})
    assert _counted(debriefing) == []


# --- Cargo and debrief text -----------------------------------------------


def test_forgiven_helicopter_keeps_its_airlift_cargo() -> None:
    cargo = SimpleNamespace(transfer=SimpleNamespace(player=Player.BLUE), cargo=[1])
    debriefing = _debrief(
        {"crash_events": ["Helo", "Shot helo"], "hit_aircraft": {"Shot helo": True}},
        {"Helo": _aircraft(Player.BLUE), "Shot helo": _aircraft(Player.BLUE)},
        airlifts={"Helo": cargo, "Shot helo": cargo},
    )
    # Only the shot-down helicopter's cargo is lost.
    assert debriefing.ground_losses.player_airlifts == [cargo]


def test_non_combat_summary_groups_by_type_and_base() -> None:
    novo, krymsk = _squadron("Novorossiysk"), _squadron("Krymsk")
    aircraft = {
        "A": _aircraft(Player.RED, squadron=novo),
        "B": _aircraft(Player.RED, squadron=novo),
        "C": _aircraft(Player.RED, type_name="Su-25", squadron=krymsk),
        "D": _aircraft(Player.BLUE, type_name="F-16C", squadron=_squadron("Batumi")),
    }
    debriefing = _debrief(
        {"crash_events": list(aircraft), "hit_aircraft": []}, aircraft
    )
    losses = debriefing.air_losses
    assert losses.non_combat_summary(Player.RED) == [
        "2× MiG-23MLD (Novorossiysk)",
        "1× Su-25 (Krymsk)",
    ]
    assert losses.non_combat_summary(Player.BLUE) == ["1× F-16C (Batumi)"]


# --- Committing results ---------------------------------------------------


@pytest.mark.parametrize("side", BOTH_SIDES)
def test_commit_keeps_forgiven_aircraft_and_pilot(side: Player) -> None:
    squadron = _squadron()
    crashed = _aircraft(side, squadron=squadron)
    shot_down = _aircraft(side, squadron=squadron)
    debriefing = _debrief(
        {"crash_events": ["Crashed", "Shot"], "hit_aircraft": {"Shot": True}},
        {"Crashed": crashed, "Shot": shot_down},
    )
    MissionResultsProcessor(cast(Any, debriefing.game)).commit_air_losses(debriefing)

    assert crashed.pilot is not None and crashed.pilot.alive
    assert shot_down.pilot is not None and not shot_down.pilot.alive
    # One aircraft lost, the forgiven one stays (this is also what keeps a
    # one-life campaign's forgiven aircraft: nothing was removed).
    assert squadron.owned_aircraft == 3
    assert squadron.destroyed_aircraft == 1


def test_commit_parked_wreck_removes_aircraft_and_pilot() -> None:
    squadron = _squadron()
    parked = _aircraft(Player.RED, squadron=squadron)
    debriefing = _debrief({"parked_health": {"Parked": 0.5}}, {"Parked": parked})
    MissionResultsProcessor(cast(Any, debriefing.game)).commit_air_losses(debriefing)
    assert squadron.owned_aircraft == 3
    assert parked.pilot is not None and not parked.pilot.alive


# --- Setting --------------------------------------------------------------


def test_setting_is_off_by_default() -> None:
    assert Settings().forgive_non_combat_aircraft_losses is False


def test_old_save_loads_with_setting_off() -> None:
    state = dict(Settings().__dict__)
    del state["forgive_non_combat_aircraft_losses"]
    loaded = Settings.__new__(Settings)
    loaded.__setstate__(state)
    assert loaded.forgive_non_combat_aircraft_losses is False


def test_campaign_file_can_enable_setting() -> None:
    state = Settings.deserialize_state_dict(
        {"forgive_non_combat_aircraft_losses": True}
    )
    assert state["forgive_non_combat_aircraft_losses"] is True


def test_state_data_keeps_sources_separate() -> None:
    unit_map = FakeUnitMap({"Jet": _aircraft(Player.RED)})
    data = StateData.from_json(
        {
            "kill_events": ["Jet", "SAM site"],
            "crash_events": ["Jet"],
            "hit_aircraft": {"Jet": True, "Other": True},
            "parked_health": {"Parked": 0.5},
        },
        cast(Any, unit_map),
    )
    assert data.killed_aircraft == ["Jet"]
    assert data.kill_credited_aircraft == frozenset({"Jet"})
    collided = StateData.from_json(
        {"collision_kill_events": ["Jet"]}, cast(Any, unit_map)
    )
    assert collided.killed_aircraft == ["Jet"]
    assert collided.kill_credited_aircraft == frozenset()
    assert data.hit_aircraft == frozenset({"Jet", "Other"})
    assert data.hit_data_available
    assert data.parked_health == {"Parked": 0.5}
