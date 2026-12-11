"""Fit loadouts to the player's stock of limited precision munitions.

Automatic loadouts (AI flights, and the default or preset loadouts picked for the
player's own flights) are checked against what is left in stock. A pylon whose
limited weapon there isn't enough of, for the whole flight, is changed to:

1. the first weapon in its fallback chain (resources/weapons) that the pylon can
   carry and that is unlimited or still in stock, e.g. 3x AGM-65D -> 2x -> 1x ->
   AGM-65B, or GBU-12 -> Mk 82; else
2. the best unguided weapon the pylon can carry for the mission, no heavier than
   what it replaces (cluster bombs, rockets or general-purpose bombs, in an order
   that depends on the flight type); else
3. nothing.

Decoys (TALD) only ever become other decoys or nothing, and guided rockets
(APKWS) try unguided rockets first.

Loadouts built pylon by pylon ("custom") are never changed here: the loadout
editor already stops those from drawing more than is in stock.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from game.ato.flighttype import FlightType
from game.ato.loadouts import Loadout
from game.data.weapons import Pylon, Weapon, WeaponGroup, WeaponType
from game.munitions.catalog import Munition, MunitionCatalog, munition_catalog
from game.munitions.stock import MunitionsStock, player_stock

if TYPE_CHECKING:
    import datetime

    from game.ato.flight import Flight
    from game.ato.flightmember import FlightMember
    from game.coalition import Coalition
    from game.dcs.aircrafttype import AircraftType
    from game.factions.faction import Faction
    from game.game import Game


SEAD_TASKS = frozenset({FlightType.SEAD, FlightType.SEAD_ESCORT, FlightType.SEAD_SWEEP})

#: Missions that prefer general-purpose bombs when a guided weapon runs out.
#: Everything else prefers cluster bombs, then rockets, then GP bombs.
GP_FIRST_TASKS = frozenset(
    {
        FlightType.STRIKE,
        FlightType.OCA_RUNWAY,
        FlightType.DEAD,
        FlightType.ANTISHIP,
    }
)

#: Fewest anti-radiation missiles that still lets the planner send a SEAD flight:
#: one for each aircraft of a two-ship.
MIN_ARMS_FOR_SEAD = 2

CLUSTER = "cluster"
ROCKETS = "rockets"
GP_BOMBS = "gp"

# Unguided weapons are mostly not in a named weapon group, so they are sorted by
# their DCS display name ("Mk-82 - 500lb GP Bomb LD", "LAU-3 - 19 x UnGd Rkts").
_EXCLUDED_WORDS = (
    "PRACTICE",
    "BDU",
    "TRAINING",
    "INERT",
    "DUMMY",
    "TANK",
    "SMOKE",
    "ILLUM",
    "FLARE",
    "CHAFF",
    "DISPENSER",
    "NAPALM",
    "INCENDIARY",
    "DURANDAL",
    "LASER",
    "GUIDED",
    "GBU",
    "KAB",
    "JDAM",
    "GPS",
    "MISSILE",
    "APKWS",
    "TARGET MARK",
)
_CLUSTER_WORDS = (
    "CBU",
    "CLUSTER",
    "BL-755",
    "BL755",
    "BOMBLET",
    "RBK",
    "KMGU",
    "BELOUGA",
    "MK-20",
    "ROCKEYE",
    "SUBMUNITION",
)
_ROCKET_WORDS = ("RKT", "ROCKET", "FFAR", "ZUNI", "HYDRA")
_GP_WORDS = (
    "GP BOMB",
    "HE BOMB",
    "GENERAL PURPOSE",
    "MK-8",
    "MK 8",
    "M117",
    "FAB",
    "SAMP",
)


def unguided_kind(weapon: Weapon) -> Optional[str]:
    """CLUSTER, ROCKETS or GP_BOMBS for an unguided air-to-ground weapon.

    None for anything else (missiles, pods, tanks, practice bombs, ...).
    """
    if weapon.weapon_group.category in ("a2a-missiles", "pods", "standoff"):
        return None
    if weapon.weapon_group.type is not WeaponType.UNKNOWN:
        return None
    try:
        name = weapon.name.upper()
    except KeyError:
        # A mod weapon pydcs doesn't know.
        return None
    if weapon.weapon_group.name != "Unknown":
        name += " / " + weapon.weapon_group.name.upper()
    if any(word in name for word in _EXCLUDED_WORDS):
        return None
    if any(word in name for word in _ROCKET_WORDS):
        return ROCKETS
    if any(word in name for word in _CLUSTER_WORDS):
        return CLUSTER
    if any(word in name for word in _GP_WORDS):
        return GP_BOMBS
    return None


def _weight(weapon: Weapon, default: float) -> float:
    try:
        weight = weapon.pydcs_data.get("weight")
    except KeyError:
        return default
    if weight is None:
        return default
    try:
        return float(weight)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class StockSubstitution:
    """A pylon whose weapon was changed because there wasn't enough in stock."""

    pylon: int
    original: Weapon
    replacement: Optional[Weapon]

    def __str__(self) -> str:
        new = self.replacement.name if self.replacement is not None else "nothing"
        return f"Pylon {self.pylon}: {self.original.name} -> {new}"


@dataclass(frozen=True)
class FitResult:
    loadout: Loadout
    substitutions: tuple[StockSubstitution, ...]

    @property
    def changed(self) -> bool:
        return bool(self.substitutions)


class StockFitter:
    """Works out a loadout for a flight from what is left in stock."""

    def __init__(
        self,
        available: Mapping[str, int],
        catalog: MunitionCatalog,
        date: Optional[datetime.date] = None,
        faction: Optional[Faction] = None,
    ) -> None:
        #: Rounds left of each munition; spent as pylons are fitted.
        self.budget: Counter[str] = Counter(available)
        self.catalog = catalog
        self.date = date
        self.faction = faction

    def _usable(self, weapon: Weapon, pylon: Pylon) -> bool:
        if not pylon.can_equip(weapon):
            return False
        if self.date is not None and self.faction is not None:
            return weapon.available_on(self.date, self.faction)
        return True

    def _affordable(self, weapon: Weapon, aircraft: int) -> bool:
        munition = self.catalog.munition_for(weapon)
        if munition is None:
            return True
        return self.budget[munition.name] >= self.catalog.rounds(weapon) * aircraft

    def _spend(self, weapon: Weapon, aircraft: int) -> None:
        munition = self.catalog.munition_for(weapon)
        if munition is not None:
            self.budget[munition.name] -= self.catalog.rounds(weapon) * aircraft

    def _from_chain(
        self, weapon: Weapon, pylon: Pylon, aircraft: int
    ) -> Optional[Weapon]:
        decoy = weapon.weapon_group.type is WeaponType.DECOY
        limit = _weight(weapon, math.inf)
        for fallback in weapon.fallbacks:
            if fallback == weapon or not self._usable(fallback, pylon):
                continue
            if decoy and fallback.weapon_group.type is not WeaponType.DECOY:
                continue
            if self.catalog.is_limited(fallback):
                if self._affordable(fallback, aircraft):
                    return fallback
                continue
            if fallback.weapon_group.name == "Unknown":
                # The "Unknown" group's chain is every weapon nobody grouped.
                continue
            if _weight(fallback, 0) > limit:
                # e.g. the Maverick chain reaches a Mk 84 before the Mk 82s; a
                # Maverick pylon shouldn't become a 2,000 lb bomb.
                continue
            return fallback
        return None

    def _best_unguided(
        self, weapon: Weapon, pylon: Pylon, flight_type: FlightType
    ) -> Optional[Weapon]:
        if weapon.weapon_group.type is WeaponType.DECOY:
            return None
        if flight_type in GP_FIRST_TASKS:
            order = [GP_BOMBS, CLUSTER, ROCKETS]
        else:
            order = [CLUSTER, ROCKETS, GP_BOMBS]
        replacing_rockets = weapon.weapon_group.category == "rockets"
        if replacing_rockets:
            order.remove(ROCKETS)
            order.insert(0, ROCKETS)
        limit = _weight(weapon, math.inf)
        by_kind: dict[str, list[Weapon]] = {kind: [] for kind in order}
        for candidate in pylon.allowed:
            if self.catalog.is_limited(candidate) or not self._usable(candidate, pylon):
                continue
            kind = unguided_kind(candidate)
            if kind is None:
                continue
            # Rocket pods swap for rocket pods whatever they weigh (a 7-round
            # APKWS pod for a 19-round Hydra pod); anything else must be no
            # heavier than what it replaces.
            if _weight(candidate, 0) > limit and not (
                replacing_rockets and kind == ROCKETS
            ):
                continue
            by_kind[kind].append(candidate)
        for kind in order:
            if by_kind[kind]:
                return max(
                    by_kind[kind], key=lambda w: (_weight(w, 0), w.name, w.clsid)
                )
        return None

    def replacement_for(
        self,
        weapon: Weapon,
        pylon: Pylon,
        flight_type: FlightType,
        aircraft: int,
    ) -> Optional[Weapon]:
        chosen = self._from_chain(weapon, pylon, aircraft)
        if chosen is None:
            chosen = self._best_unguided(weapon, pylon, flight_type)
        return chosen

    def fit(
        self,
        loadout: Loadout,
        unit_type: AircraftType,
        flight_type: FlightType,
        aircraft: int,
    ) -> FitResult:
        """Fit ``loadout`` for ``aircraft`` aircraft that all carry it.

        Every aircraft gets the same weapon on a pylon, so AI wingmen stay
        identical; a partial leftover stays in stock. Returns the original
        loadout object when nothing had to change.
        """
        pylons = dict(loadout.pylons)
        settings = dict(loadout.pylon_settings)
        substitutions = []
        for number, weapon in sorted(loadout.pylons.items()):
            if weapon is None or not self.catalog.is_limited(weapon):
                continue
            if self._affordable(weapon, aircraft):
                self._spend(weapon, aircraft)
                continue
            pylon = Pylon.for_aircraft(unit_type, number)
            replacement = self.replacement_for(weapon, pylon, flight_type, aircraft)
            settings.pop(number, None)
            if replacement is None:
                del pylons[number]
                logging.info(
                    f"Not enough {weapon.name} in stock for {aircraft} {unit_type}; "
                    f"pylon {number} left empty (nothing else fits it)"
                )
            else:
                pylons[number] = replacement
                self._spend(replacement, aircraft)
                logging.info(
                    f"Not enough {weapon.name} in stock for {aircraft} {unit_type}; "
                    f"pylon {number} gets {replacement.name}"
                )
            substitutions.append(StockSubstitution(number, weapon, replacement))
        if not substitutions:
            return FitResult(loadout, ())
        fitted = Loadout(
            loadout.name,
            pylons,
            loadout.date,
            loadout.is_custom,
            pylon_settings=settings,
        )
        return FitResult(fitted, tuple(substitutions))


def stock_tracked(coalition: Coalition) -> bool:
    """True if this coalition's loadouts are limited by a munitions stock."""
    try:
        game = coalition.game
        return (
            coalition.player.is_blue is True
            and game.settings.limited_precision_munitions is True
            and isinstance(game.blue.munitions, MunitionsStock)
        )
    except AttributeError:
        return False


def loadout_rounds(loadout: Loadout, catalog: MunitionCatalog) -> Counter[str]:
    """Rounds of each munition one aircraft with this loadout uses."""
    rounds: Counter[str] = Counter()
    for weapon in loadout.pylons.values():
        if weapon is None:
            continue
        munition = catalog.munition_for(weapon)
        if munition is not None:
            rounds[munition.name] += catalog.rounds(weapon)
    return rounds


def iter_player_flights(game: Game) -> Iterable[Flight]:
    """Every player flight that exists, planned into the ATO or not yet.

    The planner builds a whole turn's packages before adding them to the ATO, so
    stock checks while planning count the flight database, not the ATO.
    """
    for flight in game.db.flights.objects.values():
        if flight.coalition.player.is_blue:
            yield flight


def available_munitions(
    game: Game,
    excluding: Collection[FlightMember] = (),
    catalog: Optional[MunitionCatalog] = None,
) -> Counter[str]:
    """Stock minus what every player flight carries, except ``excluding``.

    Can be negative when something is overdrawn.
    """
    catalog = catalog if catalog is not None else munition_catalog()
    stock = player_stock(game)
    excluded = {id(member) for member in excluding}
    left: Counter[str] = Counter(stock.counts)
    for flight in iter_player_flights(game):
        for member in flight.roster.members:
            if id(member) in excluded:
                continue
            left.subtract(loadout_rounds(member.loadout, catalog))
    return left


def _effective(loadout: Loadout, flight: Flight) -> Loadout:
    """The loadout as it will fly, after the date rule swaps unavailable weapons."""
    game = flight.coalition.game
    if not game.settings.restrict_weapons_by_date:
        return loadout
    degraded = loadout.degrade_for_date(
        flight.unit_type, game.date, flight.squadron.coalition.faction
    )
    if degraded.pylons == loadout.pylons:
        return loadout
    # Keep the original date so the mission generator still applies its own
    # date rule and target settings later; every weapon now passes it.
    return Loadout(
        loadout.name,
        degraded.pylons,
        loadout.date,
        loadout.is_custom,
        pylon_settings=degraded.pylon_settings,
    )


def fit_for_flight(
    flight: Flight,
    loadout: Loadout,
    aircraft: int,
    replacing: Collection[FlightMember] = (),
    unguided_only: bool = False,
) -> FitResult:
    """Fit an automatic loadout for ``aircraft`` aircraft of ``flight``.

    ``replacing`` are the flight members whose current loadout this one replaces,
    so their weapons count as back in stock. With ``unguided_only`` (or the
    flight's own ``unguided_only`` set) every limited precision munition is
    swapped out as if it were out of stock, so the player can keep their stock
    for other flights. Custom loadouts, the enemy's flights
    and games with the setting off are left alone.
    """
    if loadout.is_custom or aircraft <= 0 or not stock_tracked(flight.coalition):
        return FitResult(loadout, ())
    unguided_only = unguided_only or getattr(flight, "unguided_only", False) is True
    game = flight.coalition.game
    catalog = munition_catalog()
    effective = _effective(loadout, flight)
    available: Counter[str] = (
        Counter() if unguided_only else available_munitions(game, replacing, catalog)
    )
    fitter = StockFitter(
        available,
        catalog,
        game.date if game.settings.restrict_weapons_by_date else None,
        flight.squadron.coalition.faction,
    )
    result = fitter.fit(effective, flight.unit_type, flight.flight_type, aircraft)
    if not result.changed:
        # Store the loadout as picked; only change it when stock forces it to.
        return FitResult(loadout, ())
    return result


def fitted_loadout(
    flight: Flight,
    loadout: Loadout,
    aircraft: int,
    replacing: Collection[FlightMember] = (),
) -> Loadout:
    return fit_for_flight(flight, loadout, aircraft, replacing).loadout


def arm_munitions(catalog: MunitionCatalog) -> list[Munition]:
    """The limited munitions that are anti-radiation missiles."""
    arms = []
    for munition in catalog:
        for group_name in munition.groups:
            try:
                group = WeaponGroup.named(group_name)
            except KeyError:
                continue
            if group.type is WeaponType.ARM:
                arms.append(munition)
                break
    return arms


def sead_blocked(game: Game) -> bool:
    """True if the player's planner shouldn't plan SEAD this turn.

    That is when none of the anti-radiation missiles the player's aircraft can
    carry has at least ``MIN_ARMS_FOR_SEAD`` rounds left. SEAD flights never
    fall back to bombs: dropping Mk 82s on a SAM site just gets aircraft killed.
    """
    from game.munitions.stock import carryable_munitions

    if not stock_tracked(game.blue):
        return False
    catalog = munition_catalog()
    carryable = carryable_munitions(game, catalog)
    left = available_munitions(game, catalog=catalog)
    return not any(
        left[munition.name] >= MIN_ARMS_FOR_SEAD
        for munition in arm_munitions(catalog)
        if munition.name in carryable
    )


def has_arm(loadout: Loadout) -> bool:
    return loadout.has_weapon_of_type(WeaponType.ARM)


def fit_summary(fit: FitResult) -> str:
    """One line per changed pylon, for a message to the player."""
    return "\n".join(str(s) for s in fit.substitutions)


@dataclass(frozen=True)
class PylonStockView:
    """What one pylon of the loadout editor can draw from stock.

    ``left`` is what remains of each munition with every current choice made
    (shown as "N left"); ``room`` is what this pylon could use if it gave its
    current weapon back. ``aircraft`` is how many aircraft the pylon applies to.
    """

    left: Mapping[str, int]
    room: Mapping[str, int]
    aircraft: int
    catalog: MunitionCatalog

    def left_for(self, weapon: Weapon) -> Optional[int]:
        """Rounds left of the weapon's munition, or None if it is unlimited."""
        munition = self.catalog.munition_for(weapon)
        if munition is None:
            return None
        return self.left.get(munition.name, 0)

    def need(self, weapon: Weapon) -> int:
        """Rounds this pylon would draw with ``weapon`` on every aircraft."""
        return self.catalog.rounds(weapon) * self.aircraft

    def room_for(self, weapon: Weapon) -> Optional[int]:
        """Rounds this pylon could draw of the weapon's munition (None: unlimited)."""
        munition = self.catalog.munition_for(weapon)
        if munition is None:
            return None
        return self.room.get(munition.name, 0)

    def can_take(self, weapon: Weapon) -> bool:
        room = self.room_for(weapon)
        return room is None or room >= self.need(weapon)

    def shortage_text(self, weapon: Weapon) -> str:
        """Why ``weapon`` can't go on this pylon, for a message to the player."""
        munition = self.catalog.munition_for(weapon)
        name = munition.name if munition is not None else weapon.name
        room = max(0, self.room_for(weapon) or 0)
        per_aircraft = self.catalog.rounds(weapon)
        need = f"{self.need(weapon)}"
        if self.aircraft > 1:
            need += f" ({per_aircraft} on each of {self.aircraft} aircraft)"
        if room == 0:
            return f"{name} is out of stock. This pylon needs {need}."
        return (
            f"There aren't enough {name} in stock. This pylon needs {need}, and "
            f"only {room} can go on it."
        )


@dataclass(frozen=True)
class LoadoutStock:
    """The stock seen by the loadout editor for one flight member's loadout."""

    left: Mapping[str, int]
    loadout: Loadout
    aircraft: int
    catalog: MunitionCatalog

    def for_pylon(self, pylon_number: int) -> PylonStockView:
        room = Counter(self.left)
        current = self.loadout.pylons.get(pylon_number)
        if current is not None:
            munition = self.catalog.munition_for(current)
            if munition is not None:
                room[munition.name] += self.catalog.rounds(current) * self.aircraft
        return PylonStockView(self.left, room, self.aircraft, self.catalog)


def loadout_stock(flight: Flight, member: FlightMember) -> Optional[LoadoutStock]:
    """The stock seen by the loadout editor, or None if stock isn't tracked."""
    if not stock_tracked(flight.coalition):
        return None
    game = flight.coalition.game
    catalog = munition_catalog()
    if flight.use_same_loadout_for_all_members:
        group = list(flight.roster.members) or [member]
    else:
        group = [member]
    aircraft = len(group)
    # Counted from the member's loadout rather than the flight database, so this
    # is right whether or not the flight has been added to its package yet.
    left = available_munitions(game, group, catalog)
    for name, rounds in loadout_rounds(member.loadout, catalog).items():
        left[name] -= rounds * aircraft
    return LoadoutStock(left, member.loadout, aircraft, catalog)
