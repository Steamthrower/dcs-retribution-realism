"""Tests for the "Allow aircraft purchases (player/OPFOR)" campaign settings.

When a side's setting is off, that side must never gain aircraft by purchasing
them: the procurement AI must not buy aircraft, the manual purchase buttons must be
disabled, and any outstanding orders must be refunded rather than delivered. With
the settings on (the default), behaviour must be unchanged.
"""

from __future__ import annotations

from functools import partial
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from game.coalition import Coalition
from game.procurement import ProcurementAi
from game.purchaseadapter import AircraftPurchaseAdapter
from game.settings.settings import Settings
from game.squadrons import Squadron
from game.theater.player import Player

# --- Settings -----------------------------------------------------------------


def test_aircraft_purchase_settings_default_to_on() -> None:
    settings = Settings()
    assert settings.allow_aircraft_purchases_player is True
    assert settings.allow_aircraft_purchases_opfor is True


def test_aircraft_purchase_settings_are_user_visible() -> None:
    names = {
        name
        for page in Settings.pages()
        for section in Settings.sections(page)
        for name, _description in Settings.fields(page, section)
    }
    assert "allow_aircraft_purchases_player" in names
    assert "allow_aircraft_purchases_opfor" in names


def test_old_save_without_the_settings_loads_them_as_on() -> None:
    old_state = Settings().__dict__.copy()
    del old_state["allow_aircraft_purchases_player"]
    del old_state["allow_aircraft_purchases_opfor"]

    loaded = Settings.__new__(Settings)
    loaded.__setstate__(old_state)

    assert loaded.allow_aircraft_purchases_player is True
    assert loaded.allow_aircraft_purchases_opfor is True


# --- Coalition.aircraft_purchases_allowed / plan_procurement ---------------------


def _coalition(player: Player, settings: Settings) -> Coalition:
    coalition = Coalition.__new__(Coalition)
    coalition.player = player
    coalition.game = SimpleNamespace(settings=settings)  # type: ignore[assignment]
    coalition.faction = MagicMock()
    coalition.budget = 1000.0
    return coalition


def _settings(player: bool = True, opfor: bool = True, automate: bool = True) -> Any:
    settings = Settings()
    settings.allow_aircraft_purchases_player = player
    settings.allow_aircraft_purchases_opfor = opfor
    settings.automate_aircraft_reinforcements = automate
    return settings


def _plan_procurement(coalition: Coalition) -> tuple[bool, bool]:
    """Runs plan_procurement and returns (manage_aircraft, purchases_allowed)."""
    with patch("game.coalition.ProcurementAi") as procurement_ai:
        procurement_ai.return_value.spend_budget.return_value = 0.0
        coalition.plan_procurement()
    args, kwargs = procurement_ai.call_args
    manage_aircraft = args[5]
    return manage_aircraft, kwargs["aircraft_purchases_allowed"]


@pytest.mark.parametrize(
    "player, player_setting, opfor_setting, expected",
    [
        (Player.BLUE, True, True, True),
        (Player.BLUE, False, True, False),
        (Player.BLUE, True, False, True),
        (Player.RED, True, True, True),
        (Player.RED, True, False, False),
        (Player.RED, False, True, True),
        (Player.NEUTRAL, False, False, True),
    ],
)
def test_coalition_reads_its_own_side_setting(
    player: Player, player_setting: bool, opfor_setting: bool, expected: bool
) -> None:
    coalition = _coalition(player, _settings(player_setting, opfor_setting))
    assert coalition.aircraft_purchases_allowed is expected


def test_ai_does_not_buy_opfor_aircraft_when_opfor_setting_off() -> None:
    coalition = _coalition(Player.RED, _settings(opfor=False))
    assert _plan_procurement(coalition) == (False, False)


def test_ai_does_not_buy_player_aircraft_when_player_setting_off() -> None:
    # Even with automated aircraft purchasing turned on.
    coalition = _coalition(Player.BLUE, _settings(player=False, automate=True))
    assert _plan_procurement(coalition) == (False, False)


def test_settings_on_opfor_ai_buys_aircraft_as_before() -> None:
    coalition = _coalition(Player.RED, _settings())
    assert _plan_procurement(coalition) == (True, True)


@pytest.mark.parametrize("automate", [True, False])
def test_settings_on_player_ai_follows_automation_setting_as_before(
    automate: bool,
) -> None:
    coalition = _coalition(Player.BLUE, _settings(automate=automate))
    assert _plan_procurement(coalition) == (automate, True)


def test_disabling_one_side_does_not_affect_the_other() -> None:
    settings = _settings(player=False, opfor=True)
    assert _plan_procurement(_coalition(Player.RED, settings)) == (True, True)


# --- ProcurementAi.spend_budget -------------------------------------------------


def _procurement_ai(manage_aircraft: bool, purchases_allowed: bool) -> Any:
    ai = ProcurementAi.__new__(ProcurementAi)
    ai.manage_runways = False
    ai.manage_front_line = True
    ai.manage_aircraft = manage_aircraft
    ai.aircraft_purchases_allowed = purchases_allowed
    ai.calculate_ground_unit_budget_share = MagicMock(  # type: ignore[method-assign]
        return_value=0.25
    )
    # Pretend every unit of ground budget is spent.
    ai.reinforce_front_line = MagicMock(return_value=0.0)  # type: ignore[method-assign]
    ai.purchase_aircraft = MagicMock(  # type: ignore[method-assign]
        side_effect=lambda budget: budget
    )
    return ai


def test_spend_budget_skips_aircraft_and_spends_all_on_ground_when_disallowed() -> None:
    ai = _procurement_ai(manage_aircraft=False, purchases_allowed=False)
    remaining = ai.spend_budget(100.0)
    ai.purchase_aircraft.assert_not_called()
    ai.reinforce_front_line.assert_called_once_with(100.0)
    assert remaining == 0.0


def test_spend_budget_unchanged_when_allowed() -> None:
    ai = _procurement_ai(manage_aircraft=True, purchases_allowed=True)
    ai.spend_budget(100.0)
    ai.reinforce_front_line.assert_called_once_with(25.0)
    ai.purchase_aircraft.assert_called_once_with(75.0)


def test_spend_budget_unchanged_when_allowed_but_not_automated() -> None:
    # The player's normal "automate front line but not aircraft" case: the aircraft
    # share is left in the bank for the player to spend.
    ai = _procurement_ai(manage_aircraft=False, purchases_allowed=True)
    remaining = ai.spend_budget(100.0)
    ai.reinforce_front_line.assert_called_once_with(25.0)
    ai.purchase_aircraft.assert_not_called()
    assert remaining == 75.0


# --- AircraftPurchaseAdapter.can_buy ---------------------------------------------


def _adapter(purchases_allowed: bool, budget: float = 1000.0) -> Any:
    coalition = MagicMock()
    coalition.budget = budget
    coalition.aircraft_purchases_allowed = purchases_allowed
    control_point = MagicMock()
    control_point.coalition = coalition
    control_point.unclaimed_parking.return_value = 10
    return AircraftPurchaseAdapter(control_point)


def _squadron() -> Any:
    squadron = MagicMock()
    squadron.aircraft.price = 20
    squadron.has_aircraft_capacity_for.return_value = True
    return squadron


@patch("game.purchaseadapter.ParkingType")
def test_can_buy_false_when_purchases_disabled(_parking: MagicMock) -> None:
    assert _adapter(purchases_allowed=False).can_buy(_squadron()) is False


@patch("game.purchaseadapter.ParkingType")
def test_can_buy_true_when_purchases_enabled(_parking: MagicMock) -> None:
    assert _adapter(purchases_allowed=True).can_buy(_squadron()) is True


@patch("game.purchaseadapter.ParkingType")
def test_can_buy_still_checks_budget_when_enabled(_parking: MagicMock) -> None:
    adapter = _adapter(purchases_allowed=True, budget=10.0)
    assert adapter.can_buy(_squadron()) is False


@patch("game.purchaseadapter.ParkingType")
def test_selling_still_allowed_when_purchases_disabled(_parking: MagicMock) -> None:
    squadron = _squadron()
    squadron.untasked_aircraft = 2
    assert _adapter(purchases_allowed=False).can_sell(squadron) is True


# --- Squadron.deliver_orders -----------------------------------------------------


def _squadron_stub(pending: int, purchases_allowed: bool) -> Any:
    coalition = MagicMock()
    coalition.aircraft_purchases_allowed = purchases_allowed
    stub = SimpleNamespace(
        pending_deliveries=pending,
        owned_aircraft=4,
        purchased_aircraft=0,
        coalition=coalition,
        aircraft=SimpleNamespace(price=10),
    )
    stub.refund_orders = partial(Squadron.refund_orders, stub)  # type: ignore[arg-type]
    stub.cancel_overflow_orders = lambda: None
    return stub


def test_orders_refunded_not_delivered_when_purchases_disabled() -> None:
    stub = _squadron_stub(pending=2, purchases_allowed=False)
    Squadron.deliver_orders(stub)
    assert stub.owned_aircraft == 4
    assert stub.pending_deliveries == 0
    stub.coalition.adjust_budget.assert_called_once_with(20)


def test_orders_delivered_when_purchases_enabled() -> None:
    stub = _squadron_stub(pending=2, purchases_allowed=True)
    Squadron.deliver_orders(stub)
    assert stub.owned_aircraft == 6
    assert stub.pending_deliveries == 0
    stub.coalition.adjust_budget.assert_not_called()


def test_pending_sales_still_processed_when_purchases_disabled() -> None:
    stub = _squadron_stub(pending=-1, purchases_allowed=False)
    Squadron.deliver_orders(stub)
    assert stub.owned_aircraft == 3
    assert stub.pending_deliveries == 0
