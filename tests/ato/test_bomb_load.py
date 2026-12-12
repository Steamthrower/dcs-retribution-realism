"""Tests for the Heavy / Medium "Fill with bombs" loadouts."""

from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any, Optional

import pytest
from dcs.planes import AJS37, F_16C_50, F_4E_45MC, Su_25
from dcs.unittype import FlyingType

from game.ato.bombload import (
    BombLoad,
    BombLoader,
    bomb_rack,
    bombs_in_rack,
    is_fuel_tank,
)
from game.ato.loadouts import Loadout
from game.data.weapons import Pylon, Weapon, WeaponGroup


@pytest.fixture(autouse=True, scope="module")
def _weapons() -> None:
    WeaponGroup.load_all()


def aircraft(dcs_type: type[FlyingType]) -> Any:
    return SimpleNamespace(dcs_unit_type=dcs_type)


def weapon(dcs_type: type[FlyingType], pylon: int, name: str) -> Weapon:
    """The weapon on ``pylon`` whose DCS name is exactly ``name``."""
    for candidate in Pylon.for_aircraft(aircraft(dcs_type), pylon).allowed:
        if candidate.name == name:
            return candidate
    raise AssertionError(f"{name} not allowed on pylon {pylon} of {dcs_type.id}")


def loadout(dcs_type: type[FlyingType], pylons: dict[int, str]) -> Loadout:
    return Loadout(
        "Test",
        {n: weapon(dcs_type, n, name) for n, name in pylons.items()},
        date=None,
    )


SIDEWINDER = "AIM-9M Sidewinder IR AAM"
SPARROW = "AIM-7M Sparrow Semi-Active Radar"
WING_TANK = "Sargent Fletcher Fuel Tank 370 gallons"
CENTRE_TANK = "Sargent Fletcher Fuel Tank 600 gallons"

#: A typical F-4E: three tanks, four Sidewinders, four Sparrows.
F4E_CAP = {
    1: WING_TANK,
    2: SIDEWINDER,
    4: SIDEWINDER,
    5: SPARROW,
    6: SPARROW,
    7: CENTRE_TANK,
    8: SPARROW,
    9: SPARROW,
    10: SIDEWINDER,
    12: SIDEWINDER,
    13: WING_TANK,
}


def names(result_loadout: Loadout) -> dict[int, str]:
    return {n: w.name for n, w in result_loadout.pylons.items() if w is not None}


@pytest.mark.parametrize(
    "name,count",
    [
        ("6x Mk-82 - 500lb GP Bomb LD (MER)", 6),
        ("TER-9/A - 2 x Mk-82 - 500lb GP Bomb LD", 2),
        ("Mk-84 - 2000lb GP Bomb LD", 1),
        ("MBD3-U6-68 with 6 x FAB-250 - 250kg", 6),
        ("Mk-82 * 6", 6),
        ("AUF2 MK-82 x 2", 2),
        ("MAK79 3 Mk-82", 3),
        ("Ammo Mk-82*20 [10560lb]", 20),
        ("Pylon 3,4 Mk-82 - 500lb GP Bomb LD", 1),
        ("FAB-500M-62 - 500 kg GP Bomb LD", 1),
    ],
)
def test_bombs_per_rack_read_from_the_dcs_name(name: str, count: int) -> None:
    assert bombs_in_rack(name) == count


def test_heavy_and_medium_classification() -> None:
    mk82 = weapon(F_4E_45MC, 1, "6x Mk-82 - 500lb GP Bomb LD (MER)")
    mk84 = weapon(F_4E_45MC, 1, "Mk-84 - 2000lb GP Bomb LD")
    rack82 = bomb_rack(mk82)
    rack84 = bomb_rack(mk84)
    assert rack82 is not None and rack82.load is BombLoad.MEDIUM
    assert rack82.count == 6
    assert rack84 is not None and rack84.load is BombLoad.HEAVY


@pytest.mark.parametrize(
    "pylon,name",
    [
        (1, "6x Mk-82 Snakeye - 500lb GP Bomb HD (MER)"),
        (1, "6x Mk-82 AIR Ballute - 500lb GP Bomb HD (MER)"),
        (1, "Mk-84 AIR (BSU-50) - 2000 lb GP Chute Retarded Bomb HD"),
        (1, WING_TANK),
        (2, SIDEWINDER),
    ],
)
def test_high_drag_bombs_and_other_stores_are_not_bomb_racks(
    pylon: int, name: str
) -> None:
    assert bomb_rack(weapon(F_4E_45MC, pylon, name)) is None


def test_guided_and_cluster_bombs_are_not_bomb_racks() -> None:
    pylon = Pylon.for_aircraft(aircraft(F_16C_50), 3)
    for candidate in pylon.allowed:
        name = candidate.name
        if "GBU" in name or "CBU" in name or "BDU" in name:
            assert bomb_rack(candidate) is None, name


def test_fuel_tank_detection() -> None:
    assert is_fuel_tank(weapon(F_4E_45MC, 7, CENTRE_TANK))
    assert is_fuel_tank(weapon(F_4E_45MC, 1, WING_TANK + " (empty)"))
    assert not is_fuel_tank(weapon(F_4E_45MC, 2, SIDEWINDER))


def test_f4e_medium_keeps_centre_tank_and_missiles() -> None:
    result = BombLoader(aircraft(F_4E_45MC)).build(
        loadout(F_4E_45MC, F4E_CAP), BombLoad.MEDIUM
    )
    assert result is not None
    got = names(result.loadout)
    assert got[7] == CENTRE_TANK
    assert got[1] == got[13] == "6x Mk-82 - 500lb GP Bomb LD (MER)"
    assert got[3] == got[11] == "3x Mk-82 - 500lb GP Bomb LD (TER)"
    for number in (2, 4, 10, 12):
        assert got[number] == SIDEWINDER
    for number in (5, 6, 8, 9):
        assert got[number] == SPARROW
    assert result.bombs == 18
    assert result.loadout.is_custom
    assert result.loadout.name == "Medium bombs"
    assert "Kept fuel tank on pylon 7" in result.summary


def test_f4e_heavy_uses_only_heavy_bombs() -> None:
    result = BombLoader(aircraft(F_4E_45MC)).build(
        loadout(F_4E_45MC, F4E_CAP), BombLoad.HEAVY
    )
    assert result is not None
    got = names(result.loadout)
    assert got[7] == CENTRE_TANK
    assert got[1] == got[13]
    assert got[3] == got[11] == "3x Mk-83 - 1000lb GP Bomb LD (TER)"
    for number in (1, 3, 11, 13):
        rack = bomb_rack(result.loadout.pylons[number])  # type: ignore[arg-type]
        assert rack is not None and rack.load is BombLoad.HEAVY


def test_original_loadout_is_not_changed() -> None:
    original = loadout(F_4E_45MC, F4E_CAP)
    BombLoader(aircraft(F_4E_45MC)).build(original, BombLoad.MEDIUM)
    assert names(original) == F4E_CAP


def test_no_tank_adds_one_on_the_centre_pylon() -> None:
    result = BombLoader(aircraft(F_4E_45MC)).build(
        loadout(F_4E_45MC, {2: SIDEWINDER}), BombLoad.MEDIUM
    )
    assert result is not None
    got = names(result.loadout)
    assert is_fuel_tank(result.loadout.pylons[7])  # type: ignore[arg-type]
    assert "(empty)" not in got[7]
    assert "Added fuel tank on pylon 7" in result.summary
    assert got[1] == got[13] == "6x Mk-82 - 500lb GP Bomb LD (MER)"


def test_only_wing_tanks_keeps_one_pair() -> None:
    result = BombLoader(aircraft(F_4E_45MC)).build(
        loadout(F_4E_45MC, {1: WING_TANK, 13: WING_TANK}), BombLoad.MEDIUM
    )
    assert result is not None
    got = names(result.loadout)
    assert got[1] == got[13] == WING_TANK
    assert got[7] == "6x Mk-82 - 500lb GP Bomb LD (MER)"


def test_bombs_replace_existing_ground_attack_weapons() -> None:
    mavericks = {
        n: w.name
        for n in (3, 11)
        for w in Pylon.for_aircraft(aircraft(F_4E_45MC), n).allowed
        if w.weapon_group.category == "standoff"
    }
    assert mavericks, "expected an air-to-ground missile on the F-4E inner pylons"
    start = {**F4E_CAP, **mavericks}
    result = BombLoader(aircraft(F_4E_45MC)).build(
        loadout(F_4E_45MC, start), BombLoad.MEDIUM
    )
    assert result is not None
    assert names(result.loadout)[3] == "3x Mk-82 - 500lb GP Bomb LD (TER)"


def test_usable_weapons_limit_the_choice() -> None:
    """With the date rule, only weapons available then may be fitted."""
    everything = {w for p in Pylon.iter_pylons(aircraft(F_4E_45MC)) for w in p.allowed}
    too_new = {w for w in everything if w.name.startswith("6x Mk-82")}
    loader = BombLoader(aircraft(F_4E_45MC), usable=everything - too_new)
    result = loader.build(loadout(F_4E_45MC, F4E_CAP), BombLoad.MEDIUM)
    assert result is not None
    assert not too_new & set(result.loadout.pylons.values())
    rack = bomb_rack(result.loadout.pylons[1])  # type: ignore[arg-type]
    assert rack is not None and rack.load is BombLoad.MEDIUM


def test_excluded_weapons_are_never_fitted() -> None:
    mer = weapon(F_4E_45MC, 1, "6x Mk-82 - 500lb GP Bomb LD (MER)")
    loader = BombLoader(aircraft(F_4E_45MC), excluded=[mer])
    result = loader.build(loadout(F_4E_45MC, F4E_CAP), BombLoad.MEDIUM)
    assert result is not None
    assert mer not in result.loadout.pylons.values()


def test_aircraft_without_suitable_bombs_gets_none() -> None:
    loader = BombLoader(aircraft(AJS37))
    assert not loader.can_carry(BombLoad.HEAVY)
    assert loader.build(Loadout("Empty", {}, None), BombLoad.HEAVY) is None


def test_su25_symmetric_tanks_and_fab500() -> None:
    result = BombLoader(aircraft(Su_25)).build(
        Loadout("Empty", {}, None), BombLoad.HEAVY
    )
    assert result is not None
    tanks = [n for n, w in result.loadout.pylons.items() if is_fuel_tank(w)]  # type: ignore[arg-type]
    assert len(tanks) == 2
    assert sum(tanks) == 11  # a mirrored pair (pylons 1..10)
    assert all(
        "FAB-500" in w.name
        for w in result.loadout.pylons.values()
        if w is not None and not is_fuel_tank(w)
    )


def test_twin_pylons_mirror_by_position() -> None:
    loader = BombLoader(aircraft(F_4E_45MC))
    by_number = {p.number: p for p in loader.pylons}

    def twin(number: int) -> Optional[int]:
        other = loader.twin_of(by_number[number])
        return None if other is None else other.number

    assert twin(1) == 13
    assert twin(3) == 11
    assert twin(7) is None


def test_date_is_kept() -> None:
    start = Loadout("Test", {}, datetime.date(1975, 1, 1))
    result = BombLoader(aircraft(F_4E_45MC)).build(start, BombLoad.MEDIUM)
    assert result is not None
    assert result.loadout.date == datetime.date(1975, 1, 1)


def _flight(same: bool, members: int = 2) -> Any:
    from game.ato.flightmember import FlightMember

    start = loadout(F_4E_45MC, F4E_CAP)
    roster_members = [FlightMember(None, start.clone()) for _ in range(members)]

    def share() -> None:
        for member in roster_members[1:]:
            member.loadout = roster_members[0].loadout

    return SimpleNamespace(
        use_same_loadout_for_all_members=same,
        roster=SimpleNamespace(
            members=roster_members, use_same_loadout_for_all_members=share
        ),
    )


def _fake_bomb_load_for(flight: Any, start: Loadout, load: BombLoad) -> Any:
    return BombLoader(aircraft(F_4E_45MC)).build(start, load)


def test_apply_shares_one_custom_loadout(monkeypatch: pytest.MonkeyPatch) -> None:
    from qt_ui.windows.mission.flight import bombloadselector

    monkeypatch.setattr(bombloadselector, "bomb_load_for", _fake_bomb_load_for)
    flight = _flight(same=True)
    results = bombloadselector.apply_bomb_load(
        flight, flight.roster.members, BombLoad.MEDIUM
    )
    assert len(results) == 1
    first, second = flight.roster.members
    assert first.loadout is second.loadout
    assert first.loadout.name == "Medium bombs"
    assert first.use_custom_loadout and second.use_custom_loadout


def test_apply_to_one_member_only(monkeypatch: pytest.MonkeyPatch) -> None:
    from qt_ui.windows.mission.flight import bombloadselector

    monkeypatch.setattr(bombloadselector, "bomb_load_for", _fake_bomb_load_for)
    flight = _flight(same=False)
    first, second = flight.roster.members
    bombloadselector.apply_bomb_load(flight, [second], BombLoad.HEAVY)
    assert second.loadout.name == "Heavy bombs" and second.use_custom_loadout
    assert first.loadout.name == "Test" and not first.use_custom_loadout
