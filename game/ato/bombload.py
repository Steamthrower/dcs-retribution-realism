"""Fill a loadout with as many general-purpose bombs as the aircraft can carry.

The player picks Heavy (Mk-83/Mk-84/M117/FAB-500 class) or Medium (Mk-82/FAB-250
class) bombs. Every pylon holding an air-to-ground weapon, an empty pylon or a
spare fuel tank gets the rack that carries the most of those bombs. Air-to-air
missiles and pods are left alone, and at least one fuel tank always stays.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from typing import Optional, TYPE_CHECKING

from game.ato.loadouts import Loadout
from game.data.weapons import Pylon, Weapon
from game.munitions.fitting import GP_BOMBS, stock_tracked, unguided_kind
from game.munitions.catalog import munition_catalog

if TYPE_CHECKING:
    from game.ato.flight import Flight
    from game.dcs.aircrafttype import AircraftType


class BombLoad(Enum):
    HEAVY = "heavy"
    MEDIUM = "medium"

    @property
    def label(self) -> str:
        return "Heavy bombs" if self is BombLoad.HEAVY else "Medium bombs"

    @property
    def examples(self) -> str:
        if self is BombLoad.HEAVY:
            return "Mk-83, Mk-84, M117, FAB-500 and similar"
        return "Mk-82, FAB-250, SAMP-250 and similar"


@dataclass(frozen=True)
class BombFamily:
    pattern: re.Pattern[str]
    load: BombLoad
    #: Nominal weight of one bomb, used to rank heavy loads.
    kg: float
    #: The bombs a player most likely means (Mk-82/83/84, FAB-250/500/1500).
    #: Others (M117, SAMP, WWII bombs) are only used where these don't fit
    #: better.
    main: bool


def _family(regex: str, load: BombLoad, kg: float, main: bool = False) -> BombFamily:
    return BombFamily(re.compile(regex, re.IGNORECASE), load, kg, main)


# Matched against the DCS weapon name. Order matters only where one name could
# match two families (e.g. "FAB-1500" before "FAB-500").
_FAMILIES = (
    _family(r"MK-?84", BombLoad.HEAVY, 894, True),
    _family(r"MK-?83", BombLoad.HEAVY, 454, True),
    _family(r"M117", BombLoad.HEAVY, 340),
    _family(r"FAB-1500", BombLoad.HEAVY, 1500, True),
    _family(r"(?<![\dA-Z])O?FAB-500", BombLoad.HEAVY, 500, True),
    _family(r"BR-500", BombLoad.HEAVY, 500),
    _family(r"SAMP-400", BombLoad.HEAVY, 400),
    _family(r"AN-M65", BombLoad.HEAVY, 454),
    _family(r"AN-M66", BombLoad.HEAVY, 907),
    _family(r"S[CD] 500", BombLoad.HEAVY, 500),
    _family(r"MK-?82", BombLoad.MEDIUM, 241, True),
    _family(r"(?<![\dA-Z])O?FAB-250", BombLoad.MEDIUM, 250, True),
    _family(r"BR-250", BombLoad.MEDIUM, 250),
    _family(r"SAMP-250", BombLoad.MEDIUM, 250),
    _family(r"AN-M64", BombLoad.MEDIUM, 227),
    _family(r"S[CD] 250", BombLoad.MEDIUM, 250),
    _family(r"(?<![\d.])250-[23]\b", BombLoad.MEDIUM, 250),
)

#: High-drag, retarded, glide and parachute versions: no good for lofting.
_EXCLUDED = re.compile(
    r"\bHD\b|SNAKE ?EYE|BALLUTE|\bAIR\b|MK-?8\dAIR|MK-?82Y|RETARD|CHUTE|PARACHUTE"
    r"|HIGH-DRAG|\bTU\b|-TU\b|GLIDE|UMPK|PRACTICE|INERT|AIM-?9|AIM9",
    re.IGNORECASE,
)

_COUNT_BEFORE = re.compile(r"(?:^|[\s(-])(\d+)\s*[x×*]?\s*$", re.IGNORECASE)
_COUNT_AFTER = re.compile(r"^[^,;(\[]*?(?:\*|\bx)\s*(\d+)", re.IGNORECASE)


def _family_match(name: str) -> Optional[tuple[BombFamily, re.Match[str]]]:
    for family in _FAMILIES:
        match = family.pattern.search(name)
        if match is not None:
            return family, match
    return None


def bombs_in_rack(name: str) -> int:
    """How many bombs a DCS rack carries, read from its name; 1 if not given.

    Handles "6x Mk-82 ... (MER)", "TER-9/A - 2 x Mk-82", "Mk-82 * 6",
    "AUF2 MK-82 x 2", "MAK79 3 Mk-82" and "Ammo Mk-82*20".
    """
    found = _family_match(name)
    if found is None:
        return 1
    _, match = found
    before = _COUNT_BEFORE.search(name[: match.start()])
    if before is not None:
        return max(1, int(before.group(1)))
    after = _COUNT_AFTER.search(name[match.end() :])
    if after is not None:
        return max(1, int(after.group(1)))
    return 1


@dataclass(frozen=True)
class BombRack:
    weapon: Weapon
    load: BombLoad
    count: int
    bomb_kg: float
    main: bool

    @property
    def total_kg(self) -> float:
        return self.count * self.bomb_kg

    @property
    def score(self) -> tuple[float, ...]:
        if self.load is BombLoad.HEAVY:
            return (self.main, self.total_kg, self.count)
        return (self.count, self.main, self.total_kg)


def bomb_rack(weapon: Weapon) -> Optional[BombRack]:
    """The weapon as a rack of low-drag GP bombs, or None if it isn't one."""
    try:
        name = weapon.name
    except KeyError:
        return None
    if unguided_kind(weapon) != GP_BOMBS or not weapon.is_unguided_bomb:
        return None
    if _EXCLUDED.search(name):
        return None
    found = _family_match(name)
    if found is None:
        return None
    family, _ = found
    return BombRack(weapon, family.load, bombs_in_rack(name), family.kg, family.main)


_TANK = re.compile(r"\btank\b|\bPTB\b|tank\s*\d|\d\s*L\s+Tank", re.IGNORECASE)
_NOT_TANK = re.compile(r"smoke|oil|tanker|bomb|refuel|\bCFT\b|anti-tank", re.IGNORECASE)
_EMPTY_TANK = re.compile(r"empty", re.IGNORECASE)


def is_fuel_tank(weapon: Weapon) -> bool:
    try:
        name = weapon.name
    except KeyError:
        return False
    return bool(_TANK.search(name)) and not _NOT_TANK.search(name)


def _is_air_to_ground(weapon: Weapon) -> bool:
    if weapon.weapon_group.category in ("bombs", "rockets", "standoff"):
        return True
    try:
        return unguided_kind(weapon) is not None or weapon.is_unguided_bomb
    except KeyError:
        return False


def _replaceable(weapon: Optional[Weapon]) -> bool:
    return weapon is None or weapon.clsid == "<CLEAN>" or _is_air_to_ground(weapon)


@dataclass(frozen=True)
class BombLoadResult:
    loadout: Loadout
    bombs: int
    summary: str


class BombLoader:
    """Works out a bomb loadout for one aircraft type."""

    def __init__(
        self,
        unit_type: AircraftType,
        usable: Optional[Iterable[Weapon]] = None,
        excluded: Iterable[Weapon] = (),
    ) -> None:
        """``usable``: if given, only these weapons may be fitted (date rules).

        ``excluded``: weapons never fitted (limited munitions).
        """
        self.unit_type = unit_type
        self.pylons: list[Pylon] = list(Pylon.iter_pylons(unit_type))
        self.usable = set(usable) if usable is not None else None
        self.excluded = set(excluded)

    def _allowed(self, pylon: Pylon) -> list[Weapon]:
        weapons = [w for w in pylon.allowed if w not in self.excluded]
        if self.usable is not None:
            weapons = [w for w in weapons if w in self.usable]
        return weapons

    def best_rack(self, pylon: Pylon, load: BombLoad) -> Optional[BombRack]:
        racks = [
            rack
            for rack in (bomb_rack(w) for w in self._allowed(pylon))
            if rack is not None and rack.load is load
        ]
        if not racks:
            return None
        return max(racks, key=lambda r: (r.score, r.weapon.name, r.weapon.clsid))

    def best_tank(self, pylon: Pylon) -> Optional[Weapon]:
        tanks = [w for w in self._allowed(pylon) if is_fuel_tank(w)]
        if not tanks:
            return None
        full = [w for w in tanks if not _EMPTY_TANK.search(w.name)] or tanks

        def weight(w: Weapon) -> float:
            try:
                return float(w.pydcs_data.get("weight") or 0)
            except (TypeError, ValueError):
                return 0

        return max(full, key=lambda w: (weight(w), w.name))

    @cached_property
    def _store_pylons(self) -> dict[int, Pylon]:
        """Pylons that can carry a fuel tank or a GP bomb rack."""
        return {
            p.number: p
            for p in self.pylons
            if any(is_fuel_tank(w) or bomb_rack(w) is not None for w in p.allowed)
        }

    def twin_of(self, pylon: Pylon) -> Optional[Pylon]:
        """The mirror pylon on the other wing, or None for a centre pylon.

        DCS numbers pylons from one wingtip to the other, so among the pylons
        that can carry stores the first mirrors the last, and so on (F-4E: 1 and
        13, 3 and 11, with 7 on the centreline).
        """
        stores = self._store_pylons
        if pylon.number not in stores:
            return None
        mirror = min(stores) + max(stores) - pylon.number
        if mirror == pylon.number:
            return None
        return stores.get(mirror)

    def can_carry(self, load: BombLoad) -> bool:
        return any(self.best_rack(p, load) is not None for p in self.pylons)

    def _tanks_to_keep(
        self, loadout: Loadout, load: BombLoad
    ) -> tuple[dict[int, Weapon], bool]:
        """Pylon -> tank to keep (or add), and whether any was added."""
        by_number = {p.number: p for p in self.pylons}
        current = {
            number: weapon
            for number, weapon in loadout.pylons.items()
            if weapon is not None and is_fuel_tank(weapon) and number in by_number
        }

        def lost_bombs(numbers: Sequence[int]) -> int:
            total = 0
            for number in numbers:
                rack = self.best_rack(by_number[number], load)
                total += rack.count if rack is not None else 0
            return total

        if current:
            centres = [n for n in current if self.twin_of(by_number[n]) is None]
            if centres:
                keep = min(centres, key=lambda n: (lost_bombs([n]), n))
                return {keep: current[keep]}, False
            pairs: list[tuple[int, ...]] = []
            for number in sorted(current):
                twin = self.twin_of(by_number[number])
                if twin is not None and twin.number in current:
                    pair = tuple(sorted((number, twin.number)))
                    if pair not in pairs:
                        pairs.append(pair)
            if pairs:
                keep_pair = min(pairs, key=lambda p: (lost_bombs(p), p))
                return {n: current[n] for n in keep_pair}, False
            keep = min(current, key=lambda n: (lost_bombs([n]), n))
            return {keep: current[keep]}, False

        # No tank at all: add one, on a centre pylon if possible, else a wing pair.
        centre_options: list[tuple[int, int, Weapon]] = []
        pair_options: list[tuple[int, tuple[int, int], Weapon]] = []
        for pylon in self.pylons:
            tank = self.best_tank(pylon)
            if tank is None or not _replaceable(loadout.pylons.get(pylon.number)):
                continue
            twin = self.twin_of(pylon)
            if twin is None:
                centre_options.append((lost_bombs([pylon.number]), pylon.number, tank))
            elif pylon.number < twin.number and _replaceable(
                loadout.pylons.get(twin.number)
            ):
                pair = (pylon.number, twin.number)
                pair_options.append((lost_bombs(pair), pair, tank))
        if centre_options:
            _, number, tank = min(centre_options, key=lambda o: (o[0], o[1]))
            return {number: tank}, True
        if pair_options:
            _, pair, tank = min(pair_options, key=lambda o: (o[0], o[1]))
            return {pair[0]: tank, pair[1]: tank}, True
        return {}, False

    def build(self, loadout: Loadout, load: BombLoad) -> Optional[BombLoadResult]:
        """``loadout`` filled with ``load`` bombs, or None if none fit."""
        keep_tanks, added_tank = self._tanks_to_keep(loadout, load)
        pylons: dict[int, Optional[Weapon]] = dict(loadout.pylons)
        settings = dict(loadout.pylon_settings)
        filled: dict[str, list[tuple[int, int]]] = {}
        bombs = 0
        for pylon in self.pylons:
            number = pylon.number
            if number in keep_tanks:
                if pylons.get(number) != keep_tanks[number]:
                    pylons[number] = keep_tanks[number]
                    settings.pop(number, None)
                continue
            current = pylons.get(number)
            spare_tank = current is not None and is_fuel_tank(current)
            if not (spare_tank or _replaceable(current)):
                # Air-to-air missiles, pods and anything else stay.
                continue
            rack = self.best_rack(pylon, load)
            if rack is None:
                # Includes a spare tank on a pylon that can't take the bomb.
                continue
            if current != rack.weapon:
                pylons[number] = rack.weapon
                settings.pop(number, None)
            bombs += rack.count
            filled.setdefault(rack.weapon.name, []).append((number, rack.count))
        if bombs == 0:
            return None
        result = Loadout(
            load.label,
            pylons,
            loadout.date,
            is_custom=True,
            pylon_settings=settings,
        )
        return BombLoadResult(
            result, bombs, self._summary(filled, keep_tanks, added_tank)
        )

    @staticmethod
    def _summary(
        filled: dict[str, list[tuple[int, int]]],
        tanks: dict[int, Weapon],
        added_tank: bool,
    ) -> str:
        bombs = sum(count for racks in filled.values() for _, count in racks)
        parts = []
        for name, racks in sorted(filled.items()):
            numbers = ", ".join(str(n) for n, _ in sorted(racks))
            parts.append(f"{name} on pylon{'s' if len(racks) > 1 else ''} {numbers}")
        text = f"{bombs} bombs: " + "; ".join(parts) + "."
        if tanks:
            numbers = ", ".join(str(n) for n in sorted(tanks))
            verb = "Added" if added_tank else "Kept"
            plural = "s" if len(tanks) > 1 else ""
            text += f" {verb} fuel tank{plural} on pylon{plural} {numbers}."
        else:
            text += " No fuel tank fits this aircraft's free pylons."
        return text


def loader_for(flight: Flight) -> BombLoader:
    """A BombLoader that honours the date rule and the munitions stock."""
    game = flight.coalition.game
    usable: Optional[set[Weapon]] = None
    if game.settings.restrict_weapons_by_date:
        faction = flight.squadron.coalition.faction
        usable = set()
        for pylon in Pylon.iter_pylons(flight.unit_type):
            usable.update(pylon.available_on(game.date, faction))
    excluded: set[Weapon] = set()
    if stock_tracked(flight.coalition):
        catalog = munition_catalog()
        for pylon in Pylon.iter_pylons(flight.unit_type):
            excluded.update(w for w in pylon.allowed if catalog.is_limited(w))
    return BombLoader(flight.unit_type, usable, excluded)


def bomb_load_for(
    flight: Flight, loadout: Loadout, load: BombLoad
) -> Optional[BombLoadResult]:
    return loader_for(flight).build(loadout, load)


def can_carry(flight: Flight, load: BombLoad) -> bool:
    return loader_for(flight).can_carry(load)
