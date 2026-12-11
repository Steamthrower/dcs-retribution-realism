"""The player's limited-munitions stock, HQ deliveries and the campaign block."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from game.coalition import Coalition
from game.munitions.catalog import Munition, MunitionCatalog
from game.munitions.stock import (
    MunitionLine,
    MunitionsCampaignConfig,
    MunitionsStock,
    MunitionsSummary,
    deliver_if_due,
    delivery_due,
    delivery_message,
    reserved_munitions,
    turns_until_delivery,
)
from game.settings.settings import Settings
from game.theater.player import Player
from game.theater.start_generator import GeneratorSettings

MAV_RAIL, MAV_X3 = "{mav-rail}", "{mav-x3}"


def _catalog() -> MunitionCatalog:
    return MunitionCatalog(
        [
            Munition(
                "AGM-65D",
                groups=("AGM-65D", "3xAGM-65D"),
                dcs_names=("AGM_65D",),
                counts={MAV_X3: 3},
            ),
            Munition("AGM-45A Shrike ARM", groups=("AGM-45A",), dcs_names=("X",)),
            Munition("GBU-12", groups=("GBU-12",), dcs_names=("GBU_12",)),
        ]
    )


def _settings(**overrides: Any) -> Settings:
    return Settings(**overrides)


def test_settings_default_off_with_plan_defaults() -> None:
    settings = Settings()
    assert settings.limited_precision_munitions is False
    assert settings.munitions_delivery_interval == 5
    assert settings.munitions_default_starting_stock == 16
    assert settings.munitions_default_delivery == 4


def test_campaign_block_matches_names_loosely(caplog: Any) -> None:
    data = {
        "starting_stock": {"agm-65d": 6, "AGM-45A": 12, "Kh-999": 4, "GBU-12": -1},
        "delivery": {"GBU-12": "6", "AGM-65D": "lots"},
    }
    with caplog.at_level(logging.WARNING):
        config = MunitionsCampaignConfig.from_campaign_data(data, _catalog())
    # Case-insensitive, and a unique prefix finds "AGM-45A Shrike ARM".
    assert config.starting_stock == {"AGM-65D": 6, "AGM-45A Shrike ARM": 12}
    assert config.delivery == {"GBU-12": 6}
    assert "Kh-999" in caplog.text
    assert "lots" in caplog.text


@pytest.mark.parametrize("data", [None, {}, [], "nonsense"])
def test_campaign_block_missing_or_malformed(data: Any) -> None:
    config = MunitionsCampaignConfig.from_campaign_data(data, _catalog())
    assert config == MunitionsCampaignConfig()


def test_generator_settings_default_to_no_campaign_block() -> None:
    settings = GeneratorSettings(
        start_date=MagicMock(),
        start_time=None,
        player_budget=0,
        enemy_budget=0,
        inverted=False,
        advanced_iads=False,
        no_carrier=False,
        no_lha=False,
        no_player_navy=False,
        no_enemy_navy=False,
        tgo_config=MagicMock(),
        carrier_config=MagicMock(),
        squadrons_start_full=False,
    )
    assert settings.munitions_config == MunitionsCampaignConfig()


@pytest.mark.parametrize(
    "turn, interval, due, until",
    [
        (0, 5, False, 5),
        (1, 5, False, 4),
        (4, 5, False, 1),
        (5, 5, True, 5),
        (6, 5, False, 4),
        (10, 5, True, 5),
        (3, 1, True, 1),
        (7, 0, True, 1),  # a bad interval is treated as every turn
    ],
)
def test_delivery_schedule(turn: int, interval: int, due: bool, until: int) -> None:
    assert delivery_due(turn, interval) is due
    assert turns_until_delivery(turn, interval) == until


def test_stock_uses_campaign_amounts_then_settings_defaults() -> None:
    config = MunitionsCampaignConfig({"AGM-65D": 6}, {"AGM-65D": 2, "GBU-12": 0})
    stock = MunitionsStock(config)
    settings = _settings(
        munitions_default_starting_stock=16, munitions_default_delivery=4
    )
    stock.sync(_catalog(), settings)
    assert stock.counts == {"AGM-65D": 6, "AGM-45A Shrike ARM": 16, "GBU-12": 16}

    delivered = stock.deliver(_catalog(), settings, turn=5)
    assert delivered == {"AGM-65D": 2, "AGM-45A Shrike ARM": 4}
    assert stock.counts == {"AGM-65D": 8, "AGM-45A Shrike ARM": 20, "GBU-12": 16}
    assert stock.last_delivery_turn == 5

    # No cap: deliveries keep adding.
    for turn in range(10, 60, 5):
        stock.deliver(_catalog(), settings, turn=turn)
    assert stock.count("AGM-65D") == 8 + 10 * 2


def test_sync_keeps_existing_counts_and_adds_new_weapons() -> None:
    stock = MunitionsStock()
    stock.counts = {"AGM-65D": 1}
    stock.sync(_catalog(), _settings(munitions_default_starting_stock=3))
    assert stock.counts == {"AGM-65D": 1, "AGM-45A Shrike ARM": 3, "GBU-12": 3}


def _game(turn: int, enabled: bool = True, interval: int = 5) -> Any:
    return SimpleNamespace(
        turn=turn,
        settings=_settings(
            limited_precision_munitions=enabled, munitions_delivery_interval=interval
        ),
        blue=SimpleNamespace(munitions=MunitionsStock()),
        message=MagicMock(),
    )


@patch("game.munitions.stock.munition_catalog", _catalog)
@patch(
    "game.munitions.stock.carryable_munitions",
    lambda game, catalog: {"AGM-65D", "AGM-45A Shrike ARM", "GBU-12"},
)
def test_delivery_arrives_on_schedule_with_a_message() -> None:
    game = _game(turn=5)
    delivered = deliver_if_due(game)
    assert delivered == {"AGM-65D": 4, "AGM-45A Shrike ARM": 4, "GBU-12": 4}
    assert game.blue.munitions.count("AGM-65D") == 16 + 4
    title, text = game.message.call_args.args
    assert title == "HQ resupply"
    assert text == (
        "AGM-45A Shrike ARM +4, AGM-65D +4, GBU-12 +4. Next delivery in 5 turns."
    )


@patch("game.munitions.stock.munition_catalog", _catalog)
def test_no_delivery_off_schedule_or_when_off() -> None:
    for game in [_game(turn=4), _game(turn=5, enabled=False)]:
        assert deliver_if_due(game) is None
        assert game.blue.munitions.counts == {}
        game.message.assert_not_called()


def test_delivery_message_wording() -> None:
    assert delivery_message({}, 1) == "nothing this time. Next delivery next turn."
    delivered = {"AGM-65D": 4, "Kh-101": 4, "9M114 Shturm": 4}
    assert delivery_message(delivered, 5, {"AGM-65D"}) == (
        "AGM-65D +4 (and 2 weapon types your aircraft can't carry). "
        "Next delivery in 5 turns."
    )
    assert delivery_message(delivered, 5, set()) == (
        "3 weapon types, none of which your aircraft can carry. "
        "Next delivery in 5 turns."
    )


def _coalition(player: Player) -> Coalition:
    coalition = Coalition.__new__(Coalition)
    coalition.player = player
    coalition.game = MagicMock()
    coalition.air_wing = MagicMock()
    coalition.budget = 0
    coalition.transfers = MagicMock()
    coalition.update_transit_network = MagicMock()  # type: ignore[method-assign]
    return coalition


@pytest.mark.parametrize("player, called", [(Player.BLUE, True), (Player.RED, False)])
def test_only_the_player_side_gets_deliveries(player: Player, called: bool) -> None:
    coalition = _coalition(player)
    with (
        patch("game.coalition.Income") as income,
        patch("game.coalition.deliver_if_due") as deliver,
    ):
        income.return_value.total = 0
        coalition.end_turn()
    assert deliver.called is called


@pytest.mark.parametrize(
    "player, has_stock", [(Player.BLUE, True), (Player.RED, False)]
)
def test_old_saves_get_an_empty_stock(player: Player, has_stock: bool) -> None:
    coalition = Coalition.__new__(Coalition)
    coalition.__setstate__({"player": player})
    assert isinstance(coalition.munitions, MunitionsStock) is has_stock
    if has_stock:
        assert coalition.munitions is not None
        assert coalition.munitions.counts == {}


def test_saved_stock_is_kept_on_load() -> None:
    stock = MunitionsStock()
    stock.counts = {"AGM-65D": 3}
    coalition = Coalition.__new__(Coalition)
    coalition.__setstate__({"player": Player.BLUE, "munitions": stock})
    assert coalition.munitions is stock


def _weapon(group: str, clsid: str) -> Any:
    return SimpleNamespace(clsid=clsid, weapon_group=SimpleNamespace(name=group))


def _flight(members: int, pylons: dict[int, Any]) -> Any:
    loadout = SimpleNamespace(pylons=pylons)
    return SimpleNamespace(
        roster=SimpleNamespace(
            members=[SimpleNamespace(loadout=loadout) for _ in range(members)]
        )
    )


def test_reserved_counts_every_aircraft_and_rack_rounds() -> None:
    mav_x3 = _weapon("3xAGM-65D", MAV_X3)
    ato: Any = SimpleNamespace(
        packages=[
            SimpleNamespace(
                flights=[
                    # Two aircraft, each with a 3-round rack and a single rail.
                    _flight(2, {1: mav_x3, 2: _weapon("AGM-65D", MAV_RAIL), 3: None}),
                    _flight(1, {4: _weapon("Mk 82", "{mk82}")}),
                ]
            ),
            SimpleNamespace(flights=[_flight(4, {1: _weapon("GBU-12", "{gbu}")})]),
        ]
    )
    reserved = reserved_munitions(ato, _catalog())
    assert reserved == {"AGM-65D": 8, "GBU-12": 4}


def test_summary_texts() -> None:
    lines = (MunitionLine("AGM-65D", 6, 8, 4), MunitionLine("GBU-12", 10, 3, 4))
    summary = MunitionsSummary(lines, turns_to_delivery=3, delivery_arrived=False)
    assert summary.delivery_text == "HQ delivery in 3 turns"
    # Overdrawn weapons don't take away from others.
    assert summary.total_available == 7
    assert summary.total_reserved == 11
    assert MunitionsSummary(lines, 1, False).delivery_text == "HQ delivery next turn"
    assert MunitionsSummary(lines, 5, True).delivery_text == "HQ delivery arrived"
