"""Stage 3: loadouts fitted to the player's munitions stock, SEAD and take-off."""

from __future__ import annotations

import datetime
from collections.abc import Iterable
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import patch

import pytest

from game.ato.flighttype import FlightType
from game.ato.loadouts import Loadout
from game.commander.missionproposals import (
    EscortType,
    ProposedFlight,
    ProposedMission,
)
from game.commander.packagefulfiller import PackageFulfiller
from game.data.weapons import Pylon, Weapon, WeaponGroup
from game.munitions.catalog import munition_catalog
from game.munitions.fitting import (
    CLUSTER,
    GP_BOMBS,
    ROCKETS,
    StockFitter,
    available_munitions,
    fit_for_flight,
    loadout_stock,
    sead_blocked,
    unguided_kind,
)
from game.munitions.stock import (
    MunitionsCampaignConfig,
    MunitionsStock,
    overdrawn_munitions,
)
from game.settings.settings import Settings
from game.theater.player import Player

MAV = "{444BA8AE-82A7-4345-842E-76154EFCCA47}"  # AGM-65D, 218 kg
MAV_X2 = "{E6A6262A-CA08-4B3D-B030-E1A993B98452}"  # 2x AGM-65D, 647 kg
MAV_X3 = "{DAC53A2F-79CA-42FF-A77A-F5649B601308}"  # 3x AGM-65D, 865 kg
GBU12 = "DIS_GBU_12"  # 275 kg
MK82 = "{BCE4E030-38E9-423E-98ED-24BE3DA87C32}"  # 228 kg
MK84 = "{BRU-32 MK-84}"  # 951 kg
CBU87 = "{CBU-87}"  # 430 kg
LAU3 = "{LAU3_FFAR_MK61}"  # 184 kg rocket pod
PRACTICE = "{BRU41A_6*BDU33}"
APKWS = "{LAU-131 - 7 AGR-20A}"  # 7 rounds, 134 kg
TALD = "{ADM_141A}"
SHRIKE = "{AGM_45A}"


@pytest.fixture(autouse=True, scope="module")
def _weapons() -> None:
    WeaponGroup.load_all()


def w(clsid: str) -> Weapon:
    weapon = Weapon.with_clsid(clsid)
    assert weapon is not None, clsid
    return weapon


def pylon(number: int, *clsids: str) -> Pylon:
    return Pylon(number, {w(c) for c in clsids})


def fitter(**available: int) -> StockFitter:
    names = {
        "AGM65D": "AGM-65D",
        "GBU12": "GBU-12",
        "TALD": "ADM-141A TALD",
        "APKWS": "APKWS M151 (HE)",
        "SHRIKE": "AGM-45A Shrike ARM",
    }
    return StockFitter({names[k]: v for k, v in available.items()}, munition_catalog())


def fit(
    stock: StockFitter,
    pylons: dict[int, str],
    pylon_options: dict[int, Pylon],
    flight_type: FlightType = FlightType.CAS,
    aircraft: int = 2,
) -> Loadout:
    loadout = Loadout("Preset", {n: w(c) for n, c in pylons.items()}, date=None)
    with patch.object(Pylon, "for_aircraft", side_effect=lambda _, n: pylon_options[n]):
        return stock.fit(loadout, "F-4E", flight_type, aircraft).loadout  # type: ignore


@pytest.mark.parametrize(
    "clsid,kind",
    [
        (MK82, GP_BOMBS),
        (MK84, GP_BOMBS),
        (CBU87, CLUSTER),
        (LAU3, ROCKETS),
        (PRACTICE, None),
        (MAV, None),
        (GBU12, None),
        (APKWS, None),
    ],
)
def test_unguided_kind(clsid: str, kind: Optional[str]) -> None:
    assert unguided_kind(w(clsid)) == kind


def test_enough_stock_keeps_the_loadout_object() -> None:
    loadout = Loadout("Preset", {1: w(MAV_X3)}, date=None)
    stock = fitter(AGM65D=6)
    with patch.object(Pylon, "for_aircraft") as for_aircraft:
        result = stock.fit(loadout, "F-4E", FlightType.CAS, 2)  # type: ignore
    assert result.loadout is loadout
    assert not result.changed
    for_aircraft.assert_not_called()
    assert stock.budget["AGM-65D"] == 0


def test_fallback_chain_steps_down_the_rack() -> None:
    # 2 aircraft x 3 Mavericks needs 6; 4 left fits 2 x 2.
    options = {3: pylon(3, MAV_X3, MAV_X2, MAV, MK82)}
    loadout = fit(fitter(AGM65D=4), {3: MAV_X3}, options)
    assert loadout.pylons[3] == w(MAV_X2)


def test_chain_skips_unguided_bombs_heavier_than_the_weapon() -> None:
    # The Maverick chain reaches a Mk 84 before the Mk 82s.
    options = {3: pylon(3, MAV_X3, MK84, MK82)}
    loadout = fit(fitter(AGM65D=0), {3: MAV_X3}, options)
    assert loadout.pylons[3] == w(MK82)


def test_lgb_falls_back_to_its_chain() -> None:
    options = {1: pylon(1, GBU12, MK82)}
    loadout = fit(fitter(GBU12=1), {1: GBU12}, options)
    assert loadout.pylons[1] == w(MK82)


@pytest.mark.parametrize(
    "flight_type,expected",
    [
        (FlightType.CAS, CBU87),
        (FlightType.BAI, CBU87),
        (FlightType.STRIKE, MK82),
        (FlightType.DEAD, MK82),
    ],
)
def test_best_unguided_by_mission(flight_type: FlightType, expected: str) -> None:
    # The last resort when nothing in the chain fits: 2x AGM-65D is 647 kg, so
    # the 951 kg Mk 84 is too heavy, and practice bombs never count.
    options = pylon(1, MAV_X2, MK82, CBU87, LAU3, MK84, PRACTICE)
    picked = fitter()._best_unguided(w(MAV_X2), options, flight_type)
    assert picked == w(expected)


def test_best_unguided_falls_through_to_other_kinds() -> None:
    # Strike prefers GP bombs, but a pylon with only rockets still gets them.
    picked = fitter()._best_unguided(
        w(MAV_X2), pylon(1, MAV_X2, LAU3, MK84), FlightType.STRIKE
    )
    assert picked == w(LAU3)


def test_nothing_fits_leaves_the_pylon_empty() -> None:
    options = {1: pylon(1, MAV, MK84, PRACTICE)}
    loadout = fit(fitter(AGM65D=0), {1: MAV}, options)
    assert 1 not in loadout.pylons


def test_decoys_never_become_bombs() -> None:
    options = {1: pylon(1, TALD, MK82, LAU3)}
    loadout = fit(fitter(TALD=0), {1: TALD}, options)
    assert 1 not in loadout.pylons


def test_apkws_prefers_unguided_rockets() -> None:
    options = {1: pylon(1, APKWS, LAU3, MK82)}
    loadout = fit(fitter(APKWS=0), {1: APKWS}, options, FlightType.STRIKE)
    assert loadout.pylons[1] == w(LAU3)


def test_whole_flight_gets_one_choice_and_leftovers_stay() -> None:
    # 2 aircraft, 3 GBU-12 left: pylon 1 takes 2, pylon 2 can't have the last.
    options = {1: pylon(1, GBU12, MK82), 2: pylon(2, GBU12, MK82)}
    stock = fitter(GBU12=3)
    loadout = fit(stock, {1: GBU12, 2: GBU12}, options)
    assert loadout.pylons == {1: w(GBU12), 2: w(MK82)}
    assert stock.budget["GBU-12"] == 1


# --- With a (fake) game -----------------------------------------------------


def member(*clsids: str, custom: bool = False) -> Any:
    pylons: dict[int, Optional[Weapon]] = {n + 1: w(c) for n, c in enumerate(clsids)}
    return SimpleNamespace(
        loadout=Loadout("Preset", pylons, date=None, is_custom=custom)
    )


def make_game(stock: Optional[dict[str, int]] = None) -> Any:
    settings = Settings(
        limited_precision_munitions=True,
        restrict_weapons_by_date=False,
        munitions_default_starting_stock=0,
    )
    blue = SimpleNamespace(
        player=Player.BLUE,
        munitions=MunitionsStock(MunitionsCampaignConfig(starting_stock=stock or {})),
        ato=SimpleNamespace(packages=[]),
    )
    red = SimpleNamespace(player=Player.RED, munitions=None)
    game = SimpleNamespace(
        settings=settings,
        blue=blue,
        red=red,
        db=SimpleNamespace(flights=SimpleNamespace(objects={})),
        date=datetime.date(1986, 6, 21),
    )
    blue.game = game
    red.game = game
    return game


def add_flight(
    game: Any,
    members: Iterable[Any],
    coalition: Optional[Any] = None,
    flight_type: FlightType = FlightType.CAS,
) -> Any:
    coalition = coalition if coalition is not None else game.blue
    flight = SimpleNamespace(
        coalition=coalition,
        roster=SimpleNamespace(members=list(members)),
        unit_type="F-4E",
        flight_type=flight_type,
        squadron=SimpleNamespace(coalition=SimpleNamespace(faction=None)),
        use_same_loadout_for_all_members=True,
    )
    game.db.flights.objects[id(flight)] = flight
    return flight


def test_available_counts_every_player_flight_except_replaced_members() -> None:
    game = make_game({"AGM-65D": 10})
    planned = member(MAV_X3)
    add_flight(game, [planned, member(MAV)])
    add_flight(game, [member(MAV_X3)], coalition=game.red)  # the enemy's
    assert available_munitions(game)["AGM-65D"] == 10 - 3 - 1
    assert available_munitions(game, [planned])["AGM-65D"] == 10 - 1


def test_fit_for_flight_only_touches_tracked_automatic_loadouts() -> None:
    game = make_game({"GBU-12": 1})
    flight = add_flight(game, [])
    options = {1: pylon(1, GBU12, MK82)}
    preset = Loadout("Preset", {1: w(GBU12)}, date=None)
    with patch.object(Pylon, "for_aircraft", side_effect=lambda _, n: options[n]):
        fitted = fit_for_flight(flight, preset, 2)
        assert fitted.changed and fitted.loadout.pylons[1] == w(MK82)
        assert fitted.loadout.name == "Preset" and preset.pylons[1] == w(GBU12)

        custom = preset.derive_custom("Custom")
        assert fit_for_flight(flight, custom, 2).loadout is custom

        enemy = add_flight(game, [], coalition=game.red)
        assert fit_for_flight(enemy, preset, 2).loadout is preset

        game.settings.limited_precision_munitions = False
        assert fit_for_flight(flight, preset, 2).loadout is preset


def test_loadout_stock_counts_left_and_room_per_pylon() -> None:
    game = make_game({"AGM-65D": 10})
    shared = member(MAV_X2)
    flight = add_flight(game, [shared, SimpleNamespace(loadout=shared.loadout)])
    add_flight(game, [member(MAV)])  # another flight holds 1
    stock = loadout_stock(flight, shared)
    assert stock is not None and stock.aircraft == 2
    view = stock.for_pylon(1)
    assert view.left_for(w(MAV)) == 10 - 1 - 4
    assert view.left_for(w(MK82)) is None
    # Giving back this pylon's 2 x 2 leaves room for 9: 3 x 2 = 6 fits.
    assert view.can_take(w(MAV_X3))
    assert view.can_take(w(MK82))
    # Another pylon only has what's left (5): 3 x 2 doesn't fit.
    other = stock.for_pylon(2)
    assert not other.can_take(w(MAV_X3))
    assert other.can_take(w(MAV_X2))


def test_sead_blocked_when_no_carryable_arm_has_two_left() -> None:
    game = make_game({"AGM-45A Shrike ARM": 3, "AGM-88C HARM": 50})
    carry = {"AGM-45A Shrike ARM"}  # no HARM carrier in the air wing
    with patch("game.munitions.stock.carryable_munitions", return_value=carry):
        assert not sead_blocked(game)
        add_flight(game, [member(SHRIKE)], flight_type=FlightType.SEAD)
        assert not sead_blocked(game)  # 2 left
        add_flight(game, [member(SHRIKE)], flight_type=FlightType.SEAD)
        assert sead_blocked(game)  # 1 left
        game.settings.limited_precision_munitions = False
        assert not sead_blocked(game)


def _fulfiller(is_blue: bool = True) -> PackageFulfiller:
    fulfiller = PackageFulfiller.__new__(PackageFulfiller)
    player = Player.BLUE if is_blue else Player.RED
    fulfiller.coalition = SimpleNamespace(player=player, game=None)  # type: ignore
    return fulfiller


def _mission(*flights: ProposedFlight) -> ProposedMission:
    return ProposedMission(SimpleNamespace(name="SAM"), list(flights))  # type: ignore


def test_planner_drops_sead_escorts_when_out_of_arms() -> None:
    strike = ProposedFlight(FlightType.STRIKE, 2)
    escort = ProposedFlight(FlightType.SEAD_ESCORT, 2, EscortType.Sead)
    sweep = ProposedFlight(FlightType.SEAD_SWEEP, 2)
    tarcap = ProposedFlight(FlightType.TARCAP, 2, EscortType.AirToAir)
    mission = _mission(strike, escort, sweep, tarcap)
    target = "game.commander.packagefulfiller.sead_blocked"
    with patch(target, return_value=True):
        trimmed = _fulfiller().without_sead_if_out_of_arms(mission)
        assert trimmed is not None
        assert trimmed.flights == [strike, tarcap]
        # A package with nothing but SEAD isn't planned at all.
        only_sead = _mission(ProposedFlight(FlightType.SEAD, 2), escort)
        assert _fulfiller().without_sead_if_out_of_arms(only_sead) is None
        # The enemy is never limited.
        assert _fulfiller(is_blue=False).without_sead_if_out_of_arms(mission) is (
            mission
        )
    with patch(target, return_value=False):
        assert _fulfiller().without_sead_if_out_of_arms(mission) is mission


def test_overdrawn_munitions_lists_short_weapons_and_flights() -> None:
    game = make_game({"AGM-65D": 4, "GBU-12": 10})
    flight = add_flight(game, [member(MAV_X3), member(MAV_X3), member(GBU12)])
    package = SimpleNamespace(
        flights=[flight], primary_task="CAS", target=SimpleNamespace(name="Front")
    )
    game.blue.ato.packages.append(package)
    [shortfall] = overdrawn_munitions(game)
    assert shortfall.name == "AGM-65D" and shortfall.short == 2
    assert len(shortfall.flights) == 1 and "CAS Front" in shortfall.flights[0]
    game.settings.limited_precision_munitions = False
    assert overdrawn_munitions(game) == []


def test_shortage_text_explains_the_refusal() -> None:
    game = make_game({"AGM-65D": 3})
    shared = member(MAV)
    flight = add_flight(game, [shared, SimpleNamespace(loadout=shared.loadout)])
    stock = loadout_stock(flight, shared)
    assert stock is not None
    view = stock.for_pylon(2)  # empty pylon; 1 left after pylon 1's 2
    assert view.need(w(MAV_X2)) == 4 and view.room_for(w(MAV_X2)) == 1
    assert view.room_for(w(MK82)) is None
    assert view.shortage_text(w(MAV_X2)) == (
        "There aren't enough AGM-65D in stock. This pylon needs 4 (2 on each of "
        "2 aircraft), and only 1 can go on it."
    )
    game.blue.munitions.counts["AGM-65D"] = 2
    out = loadout_stock(flight, shared)
    assert out is not None
    assert out.for_pylon(2).shortage_text(w(MAV)) == (
        "AGM-65D is out of stock. This pylon needs 2 (1 on each of 2 aircraft)."
    )


def test_unguided_only_swaps_every_precision_munition() -> None:
    game = make_game({"AGM-65D": 100, "GBU-12": 100})
    flight = add_flight(game, [])
    options = {1: pylon(1, GBU12, MK82), 2: pylon(2, MAV_X3, MK82), 3: pylon(3, LAU3)}
    preset = Loadout("Preset", {1: w(GBU12), 2: w(MAV_X3), 3: w(LAU3)}, date=None)
    with patch.object(Pylon, "for_aircraft", side_effect=lambda _, n: options[n]):
        assert fit_for_flight(flight, preset, 2).loadout is preset
        fitted = fit_for_flight(flight, preset, 2, unguided_only=True).loadout
    assert fitted.pylons == {1: w(MK82), 2: w(MK82), 3: w(LAU3)}
    assert game.blue.munitions.counts["AGM-65D"] == 100


def test_flight_unguided_only_flag_is_honoured() -> None:
    game = make_game({"GBU-12": 100})
    flight = add_flight(game, [])
    options = {1: pylon(1, GBU12, MK82)}
    preset = Loadout("Preset", {1: w(GBU12)}, date=None)
    with patch.object(Pylon, "for_aircraft", side_effect=lambda _, n: options[n]):
        flight.unguided_only = True
        assert fit_for_flight(flight, preset, 2).loadout.pylons[1] == w(MK82)
        flight.unguided_only = False
        assert fit_for_flight(flight, preset, 2).loadout is preset
