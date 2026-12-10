"""Tests for the "Skip-turn penalty (realism)" campaign setting.

With the setting on, passing a turn without flying pushes the player's front lines
30% of the way back towards the player's bases and destroys 20-30% of the
front-line vehicles at those bases. With it off (the default), or when the turn was
flown, or on turn 0, nothing changes. The enemy is never affected.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest
from dcs.mapping import Point
from dcs.terrain import Terrain

from game.data.units import UnitClass
from game.dcs.groundunittype import GroundUnitType
from game.game import Game, PLAYER_BASE_STRENGTH_RECOVERY
from game.settings.settings import Settings
from game.sim import GameUpdateEvents
from game.skipturnpenalty import apply_skip_turn_penalty, skip_turn_penalty_applies
from game.theater.base import Base
from game.theater.frontline import FrontLine, FrontLineSegment
from game.theater.player import Player

ROUTE_LENGTH = 100_000.0


def _unit(unit_class: UnitClass) -> Any:
    unit = MagicMock(spec=GroundUnitType)
    unit.unit_class = unit_class
    return unit


TANK = _unit(UnitClass.TANK)
APC = _unit(UnitClass.APC)


def _point(x: float) -> Point:
    return Point(x, 0.0, MagicMock(spec=Terrain))


class _FakeControlPoint(SimpleNamespace):
    # Control points are used as dict keys (ControlPoint.front_lines).
    def __hash__(self) -> int:  # type: ignore[override]
        return id(self)


def _cp(name: str, x: float, player: Player, armor: dict[Any, int], limit: int) -> Any:
    base = Base()
    base.commission_units(armor)
    return _FakeControlPoint(
        name=name,
        position=_point(x),
        captured=player,
        base=base,
        front_lines={},
        frontline_unit_count_limit=limit,
    )


class _Scenario:
    """A player base and an enemy base joined by a 100 km, two-segment road."""

    def __init__(
        self,
        settings_on: bool = True,
        turn: int = 3,
        player_armor: dict[Any, int] | None = None,
        limit: int = 30,
    ) -> None:
        self.player_cp = _cp(
            "Sukhumi",
            0.0,
            Player.BLUE,
            player_armor if player_armor is not None else {TANK: 20, APC: 10},
            limit,
        )
        self.enemy_cp = _cp("Gudauta", ROUTE_LENGTH, Player.RED, {TANK: 15}, 30)

        front_line = FrontLine.__new__(FrontLine)
        front_line.blue_cp = self.player_cp
        front_line.red_cp = self.enemy_cp
        front_line.segments = [
            FrontLineSegment(_point(0.0), _point(40_000.0)),
            FrontLineSegment(_point(40_000.0), _point(ROUTE_LENGTH)),
        ]
        front_line.update_position()
        self.front_line = front_line
        self.player_cp.front_lines[self.enemy_cp] = front_line
        self.enemy_cp.front_lines[self.player_cp] = front_line

        settings = Settings()
        settings.skip_turn_penalty = settings_on
        self.messages: list[tuple[str, str]] = []
        self.game = SimpleNamespace(
            settings=settings,
            turn=turn,
            theater=SimpleNamespace(
                controlpoints=[],
                player_points=lambda: [self.player_cp],
            ),
            blue=MagicMock(),
            red=MagicMock(),
            message=lambda title, text="": self.messages.append((title, text)),
            generate_conditions=MagicMock(),
        )

    @property
    def line_progress(self) -> float:
        return self.front_line.drawn_route_progress

    def finish_turn(self, skipped: bool) -> GameUpdateEvents:
        events = GameUpdateEvents()
        Game.finish_turn(cast(Game, self.game), events, skipped)
        return events

    def penalty_messages(self) -> list[tuple[str, str]]:
        return [m for m in self.messages if m[0] == "Turn skipped"]


# --- Settings -----------------------------------------------------------------


def test_setting_defaults_to_off() -> None:
    assert Settings().skip_turn_penalty is False


def test_setting_is_user_visible() -> None:
    names = {
        name
        for page in Settings.pages()
        for section in Settings.sections(page)
        for name, _description in Settings.fields(page, section)
    }
    assert "skip_turn_penalty" in names


def test_old_save_without_the_setting_loads_it_as_off() -> None:
    old_state = Settings().__dict__.copy()
    del old_state["skip_turn_penalty"]

    loaded = Settings.__new__(Settings)
    loaded.__setstate__(old_state)

    assert loaded.skip_turn_penalty is False


# --- When the penalty applies ---------------------------------------------------


def test_setting_off_skipping_changes_nothing() -> None:
    scenario = _Scenario(settings_on=False)
    progress_before = scenario.line_progress

    scenario.finish_turn(skipped=True)

    assert scenario.player_cp.base.strength == 1.0
    assert scenario.line_progress == pytest.approx(progress_before)
    assert scenario.player_cp.base.armor == {TANK: 20, APC: 10}
    assert scenario.penalty_messages() == []


def test_flying_a_mission_is_not_penalised() -> None:
    scenario = _Scenario(settings_on=True)
    scenario.player_cp.base.strength = 0.5

    scenario.finish_turn(skipped=False)

    # Normal end of turn: line redrawn from strengths, then the usual recovery.
    assert scenario.player_cp.base.strength == pytest.approx(
        0.5 + PLAYER_BASE_STRENGTH_RECOVERY
    )
    assert scenario.player_cp.base.armor == {TANK: 20, APC: 10}
    assert scenario.penalty_messages() == []


def test_begin_campaign_turn_0_is_not_penalised() -> None:
    scenario = _Scenario(settings_on=True, turn=0)
    progress_before = scenario.line_progress

    scenario.finish_turn(skipped=True)

    assert scenario.line_progress == pytest.approx(progress_before)
    assert scenario.player_cp.base.armor == {TANK: 20, APC: 10}
    assert scenario.penalty_messages() == []


def test_skip_turn_penalty_applies() -> None:
    assert skip_turn_penalty_applies(_Scenario(settings_on=True).game)  # type: ignore
    assert not skip_turn_penalty_applies(_Scenario(settings_on=False).game)  # type: ignore
    assert not skip_turn_penalty_applies(
        _Scenario(settings_on=True, turn=0).game  # type: ignore
    )


# --- The penalty itself -----------------------------------------------------------


@pytest.mark.parametrize("roll, expected_lost", [(0.2, 6), (0.3, 9)])
def test_skipping_pushes_line_back_and_destroys_front_line_vehicles(
    roll: float, expected_lost: int
) -> None:
    scenario = _Scenario(settings_on=True)
    progress_before = scenario.line_progress
    assert progress_before == pytest.approx(50_000.0)

    with patch("game.skipturnpenalty.random.uniform", return_value=roll):
        events = scenario.finish_turn(skipped=True)

    # The line moved 30% of the way back towards the player base.
    assert scenario.line_progress == pytest.approx(0.7 * progress_before)
    assert scenario.front_line in events.updated_front_lines
    # 20-30% of the 30 front-line vehicles were lost.
    assert scenario.player_cp.base.total_armor == 30 - expected_lost
    assert scenario.penalty_messages() == [
        (
            "Turn skipped",
            "Front line between Sukhumi and Gudauta pushed back towards Sukhumi; "
            f"{expected_lost} vehicles lost at Sukhumi.",
        )
    ]


def test_push_back_is_measured_from_where_the_line_is_drawn() -> None:
    # The drawn line lags behind base strength (the end of turn recovery is added
    # after the line is redrawn). The 30% must come from the drawn position.
    scenario = _Scenario(settings_on=True)
    scenario.player_cp.base.strength = 0.3
    scenario.front_line.update_position()
    scenario.player_cp.base.strength = 0.5  # recovered, but not yet redrawn
    progress_before = scenario.line_progress

    scenario.finish_turn(skipped=True)

    assert scenario.line_progress == pytest.approx(0.7 * progress_before)


def test_only_front_line_vehicles_are_lost_not_reserves() -> None:
    # 40 vehicles, but only 20 go to the front. 20-30% of 20 is 4-6.
    scenario = _Scenario(settings_on=True, player_armor={TANK: 20, APC: 20}, limit=20)

    with patch("game.skipturnpenalty.random.uniform", return_value=0.3):
        scenario.finish_turn(skipped=True)

    assert scenario.player_cp.base.total_armor == 40 - 6


def test_losses_vary_between_20_and_30_percent() -> None:
    for _ in range(50):
        scenario = _Scenario(settings_on=True, player_armor={TANK: 60, APC: 40})
        scenario.player_cp.frontline_unit_count_limit = 100
        scenario.finish_turn(skipped=True)
        lost = 100 - scenario.player_cp.base.total_armor
        assert 20 <= lost <= 30


def test_enemy_is_unaffected() -> None:
    scenario = _Scenario(settings_on=True)
    enemy_strength_before = scenario.enemy_cp.base.strength

    scenario.finish_turn(skipped=True)

    assert scenario.enemy_cp.base.strength == enemy_strength_before
    assert scenario.enemy_cp.base.armor == {TANK: 15}


def test_line_pinned_at_enemy_base_still_loses_vehicles() -> None:
    scenario = _Scenario(settings_on=True)
    scenario.enemy_cp.base.strength = 0.0
    scenario.front_line.update_position()
    progress_before = scenario.line_progress

    with patch("game.skipturnpenalty.random.uniform", return_value=0.2):
        apply_skip_turn_penalty(cast(Game, scenario.game), GameUpdateEvents())

    assert scenario.line_progress == pytest.approx(progress_before)
    assert scenario.player_cp.base.total_armor == 24
    assert "held its ground" in scenario.penalty_messages()[0][1]


# --- Pass Turn confirmation pop-up --------------------------------------------


def _top_panel(settings_on: bool, turn: int, answer: bool) -> Any:
    settings = Settings()
    settings.skip_turn_penalty = settings_on
    game = SimpleNamespace(settings=settings, turn=turn, pass_turn=MagicMock())
    return SimpleNamespace(
        game=game,
        game_model=MagicMock(),
        proceedButton=MagicMock(),
        confirm_skip_turn=MagicMock(return_value=answer),
    )


def _click_pass_turn(panel: Any) -> None:
    from qt_ui.widgets.QTopPanel import QTopPanel

    with patch("qt_ui.widgets.QTopPanel.GameUpdateSignal"):
        QTopPanel.passTurn(panel)


def test_pressing_no_in_the_pop_up_cancels_the_skip() -> None:
    panel = _top_panel(settings_on=True, turn=3, answer=False)

    _click_pass_turn(panel)

    panel.confirm_skip_turn.assert_called_once()
    panel.game.pass_turn.assert_not_called()


def test_pressing_yes_in_the_pop_up_skips_the_turn() -> None:
    panel = _top_panel(settings_on=True, turn=3, answer=True)

    _click_pass_turn(panel)

    panel.confirm_skip_turn.assert_called_once()
    panel.game.pass_turn.assert_called_once_with(no_action=True)


@pytest.mark.parametrize("settings_on, turn", [(False, 3), (True, 0)])
def test_no_pop_up_when_setting_off_or_beginning_campaign(
    settings_on: bool, turn: int
) -> None:
    panel = _top_panel(settings_on=settings_on, turn=turn, answer=False)

    _click_pass_turn(panel)

    panel.confirm_skip_turn.assert_not_called()
    panel.game.pass_turn.assert_called_once_with(no_action=True)
