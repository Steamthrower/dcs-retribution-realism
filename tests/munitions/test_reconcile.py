"""Stage 4: tracking munitions through a mission and reconciling the stock."""

from __future__ import annotations

from collections import Counter
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import patch

import pytest

from game.ato.loadouts import Loadout
from game.data.weapons import Weapon, WeaponGroup
from game.debriefing import parse_ammo_reports
from game.missiongenerator.aircraft.flightgroupconfigurator import (
    FlightGroupConfigurator,
)
from game.missiongenerator.missiondata import MissionData
from game.munitions.catalog import Munition, MunitionCatalog
from game.munitions.reconcile import (
    MunitionsDebrief,
    commit_munitions,
    debrief_lines,
    munitions_debrief,
)
from game.munitions.stock import MunitionsCampaignConfig, MunitionsStock
from game.settings.settings import Settings
from game.theater.player import Player

MAV_X3 = "{DAC53A2F-79CA-42FF-A77A-F5649B601308}"
MK82 = "{BCE4E030-38E9-423E-98ED-24BE3DA87C32}"


def _catalog() -> MunitionCatalog:
    return MunitionCatalog(
        [
            Munition("AGM-65D", groups=("3xAGM-65D",), dcs_names=("AGM_65D",)),
            Munition("GBU-12", groups=("GBU-12",), dcs_names=("GBU_12",)),
            # Not confirmed in DCS: no names to match.
            Munition("Kh-999", groups=("Kh-999",), dcs_names=()),
        ]
    )


def _debriefing(
    loaded: dict[str, dict[str, int]],
    killed: Optional[list[str]] = None,
    reports: Optional[dict[str, dict[str, int]]] = None,
    sim_losses: Optional[list[Any]] = None,
    spawned: Optional[dict[str, Any]] = None,
    forgiven: Optional[list[str]] = None,
) -> Any:
    return SimpleNamespace(
        unit_map=SimpleNamespace(munitions_loaded=loaded, aircraft=spawned or {}),
        state_data=SimpleNamespace(
            killed_aircraft=(killed or []) + (forgiven or []),
            ammo_reports=reports or {},
        ),
        combat_killed_aircraft=set(killed or []),
        forgiven_aircraft=set(forgiven or []),
        air_losses=SimpleNamespace(player=sim_losses or []),
        munitions=None,
    )


def test_reported_aircraft_return_what_they_still_carry() -> None:
    debriefing = _debriefing(
        {"Uzi 1-1": {"AGM-65D": 6, "GBU-12": 2}, "Uzi 1-2": {"AGM-65D": 6}},
        reports={
            # Short and long DCS names both match; other weapons are ignored.
            "Uzi 1-1": {"AGM_65D": 4, "AIM_7M": 3},
            "Uzi 1-2": {"weapons.missiles.AGM_65D": 6},
        },
    )
    result = munitions_debrief(debriefing, _catalog())
    assert result.expended == Counter({"AGM-65D": 2, "GBU-12": 2})
    assert result.returned == Counter({"AGM-65D": 10})
    assert not result.lost_with_aircraft and not result.not_reported
    assert not result.unknown_dcs_names  # only listed for unmatched munitions


def test_lost_aircraft_use_up_everything() -> None:
    debriefing = _debriefing(
        {"Uzi 1-1": {"AGM-65D": 6}},
        killed=["Uzi 1-1"],
        # Landed earlier, then lost: the loss wins.
        reports={"Uzi 1-1": {"AGM_65D": 6}},
    )
    result = munitions_debrief(debriefing, _catalog())
    assert result.expended == Counter({"AGM-65D": 6})
    assert result.lost_with_aircraft == Counter({"AGM-65D": 6})
    assert not result.returned


def test_unreported_aircraft_keep_their_munitions() -> None:
    result = munitions_debrief(_debriefing({"Uzi 1-1": {"GBU-12": 4}}), _catalog())
    assert not result.expended
    assert result.returned == Counter({"GBU-12": 4})
    # No flight in this fake unit map, so the unit name is used.
    assert result.not_reported == Counter({"Uzi 1-1": 1})


def test_forgiven_non_combat_loss_returns_its_munitions() -> None:
    # Crashed with no weapon hit and no kill credit, with "Non-combat aircraft
    # losses don't count" on: the weapons come back with the aircraft.
    debriefing = _debriefing(
        {"Uzi 1-1": {"AGM-65D": 6}, "Uzi 1-2": {"GBU-12": 2}},
        killed=["Uzi 1-2"],
        forgiven=["Uzi 1-1"],
    )
    result = munitions_debrief(debriefing, _catalog())
    assert result.returned == Counter({"AGM-65D": 6})
    assert result.lost_with_aircraft == Counter({"GBU-12": 2})
    assert not result.not_reported


def test_unmatched_munitions_count_as_used_and_list_dcs_names() -> None:
    debriefing = _debriefing(
        {"Uzi 1-1": {"Kh-999": 2, "AGM-65D": 3}},
        reports={"Uzi 1-1": {"KH_999_NEW": 2, "AGM_65D": 3}},
    )
    result = munitions_debrief(debriefing, _catalog())
    assert result.unmatched == Counter({"Kh-999": 2})
    assert result.expended == Counter({"Kh-999": 2})
    assert result.returned == Counter({"AGM-65D": 3})
    assert result.unknown_dcs_names == {"KH_999_NEW"}


@pytest.fixture
def weapons() -> None:
    WeaponGroup.load_all()


def _w(clsid: str) -> Weapon:
    weapon = Weapon.with_clsid(clsid)
    assert weapon is not None
    return weapon


def _flight(*members: Any) -> Any:
    return SimpleNamespace(
        coalition=SimpleNamespace(player=Player.BLUE),
        roster=SimpleNamespace(members=list(members)),
    )


def test_fast_forward_losses_use_up_their_loadout(weapons: None) -> None:
    pilot, other_pilot = object(), object()
    loadout = Loadout("Preset", {1: _w(MAV_X3), 2: _w(MK82)}, date=None)
    killed = SimpleNamespace(pilot=pilot, loadout=loadout)
    flight = _flight(killed, SimpleNamespace(pilot=other_pilot, loadout=loadout))
    # A spawned flight's losses are counted by unit name instead.
    spawned_flight = _flight(SimpleNamespace(pilot=pilot, loadout=loadout))
    debriefing = _debriefing(
        {},
        sim_losses=[
            SimpleNamespace(flight=flight, pilot=pilot),
            SimpleNamespace(flight=spawned_flight, pilot=pilot),
        ],
        spawned={"Uzi 1-1": SimpleNamespace(flight=spawned_flight)},
    )
    catalog = MunitionCatalog(
        [
            Munition(
                "AGM-65D",
                groups=("3xAGM-65D",),
                dcs_names=("AGM_65D",),
                counts={MAV_X3: 3},
            )
        ]
    )
    result = munitions_debrief(debriefing, catalog)
    assert result.expended == Counter({"AGM-65D": 3})
    assert result.lost_with_aircraft == Counter({"AGM-65D": 3})


def _game(stock: dict[str, int], enabled: bool = True) -> Any:
    settings = Settings(
        limited_precision_munitions=enabled,
        munitions_default_starting_stock=0,
        restrict_weapons_by_date=False,
    )
    blue = SimpleNamespace(
        player=Player.BLUE,
        munitions=MunitionsStock(MunitionsCampaignConfig(starting_stock=stock)),
        ato=SimpleNamespace(packages=[]),
        air_wing=SimpleNamespace(iter_squadrons=lambda: []),
        faction=None,
    )
    return SimpleNamespace(settings=settings, blue=blue, turn=3, date=None)


def test_commit_takes_used_munitions_out_of_stock() -> None:
    game = _game({"AGM-65D": 10, "GBU-12": 1})
    debriefing = _debriefing(
        {"Uzi 1-1": {"AGM-65D": 6, "GBU-12": 2}},
        reports={"Uzi 1-1": {"AGM_65D": 2}},
    )
    with patch("game.munitions.reconcile.munition_catalog", return_value=_catalog()):
        with patch("game.munitions.stock.munition_catalog", return_value=_catalog()):
            result = commit_munitions(game, debriefing)
    assert result is not None and debriefing.munitions is result
    # 4 Mavericks fired; 2 GBU-12 dropped but only 1 was in stock: never below 0.
    assert game.blue.munitions.counts["AGM-65D"] == 6
    assert game.blue.munitions.counts["GBU-12"] == 0


def test_commit_does_nothing_with_the_setting_off() -> None:
    game = _game({"AGM-65D": 10}, enabled=False)
    debriefing = _debriefing({"Uzi 1-1": {"AGM-65D": 6}}, killed=["Uzi 1-1"])
    assert commit_munitions(game, debriefing) is None
    assert debriefing.munitions is None
    assert game.blue.munitions.counts == {}


def test_debrief_lines() -> None:
    result = MunitionsDebrief(
        expended=Counter({"GBU-12": 2, "AGM-65D": 4}),
        returned=Counter({"AGM-65D": 2}),
        lost_with_aircraft=Counter({"GBU-12": 2}),
        unmatched=Counter({"Kh-999": 1}),
        unknown_dcs_names={"KH_999_NEW"},
        not_reported=Counter({"CAS Front: F-4E": 2}),
    )
    summary = SimpleNamespace(
        total_available=42, delivery_text="HQ delivery in 2 turns"
    )
    with patch("game.munitions.stock.munitions_summary", return_value=summary):
        lines = debrief_lines(result, game=None)  # type: ignore
    assert lines == [
        "Expended: AGM-65D ×4, GBU-12 ×2",
        "Lost with aircraft (included above): GBU-12 ×2",
        "Returned to stock: AGM-65D ×2",
        "Couldn't match (counted as expended): Kh-999 ×1. DCS reported: " "KH_999_NEW",
        "Not reported by DCS (returned to stock): CAS Front: F-4E \u00d72",
        "Precision munitions available: 42. HQ delivery in 2 turns.",
    ]


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, {}),
        ([], {}),
        ({"Uzi 1-1": {"__reported": 1}}, {"Uzi 1-1": {}}),
        ({"Uzi 1-1": []}, {"Uzi 1-1": {}}),
        (
            {"Uzi 1-1": {"__reported": 1, "AGM_65D": 2, "junk": "x"}},
            {"Uzi 1-1": {"AGM_65D": 2}},
        ),
    ],
)
def test_parse_ammo_reports(raw: Any, expected: dict[str, dict[str, int]]) -> None:
    assert parse_ammo_reports(raw) == expected


def test_generation_records_loaded_munitions_for_tracked_flights(
    weapons: None,
) -> None:
    configurator = FlightGroupConfigurator.__new__(FlightGroupConfigurator)
    configurator.mission_data = MissionData()
    configurator.flight = SimpleNamespace(coalition="blue")  # type: ignore
    loadout = Loadout("Preset", {1: _w(MAV_X3), 2: _w(MK82)}, date=None)
    unit = SimpleNamespace(name="Uzi 1-1")
    target = "game.missiongenerator.aircraft.flightgroupconfigurator.stock_tracked"
    with patch(target, return_value=True):
        configurator.record_munitions(unit, loadout)  # type: ignore
        configurator.record_munitions(
            SimpleNamespace(name="Uzi 1-2"),  # type: ignore
            Loadout("Iron", {2: _w(MK82)}, date=None),
        )
    assert configurator.mission_data.munitions_loaded == {"Uzi 1-1": {"AGM-65D": 3}}
    with patch(target, return_value=False):
        configurator.record_munitions(SimpleNamespace(name="Red 1"), loadout)  # type: ignore
    assert "Red 1" not in configurator.mission_data.munitions_loaded


def test_not_reported_aircraft_are_described_by_their_flight() -> None:
    flight = SimpleNamespace(
        flight_type=SimpleNamespace(value="DEAD"),
        package=SimpleNamespace(target=SimpleNamespace(name="ROACH")),
        unit_type="F-4E-45MC Phantom II",
    )
    debriefing = _debriefing({"a": {"GBU-12": 1}, "b": {"GBU-12": 1}})
    debriefing.unit_map.flight = lambda name: SimpleNamespace(flight=flight)
    result = munitions_debrief(debriefing, _catalog())
    assert result.not_reported == Counter({"DEAD ROACH: F-4E-45MC Phantom II": 2})
