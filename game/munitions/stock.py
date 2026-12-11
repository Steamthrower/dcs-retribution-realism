"""The player's stock of limited precision munitions, and HQ deliveries.

Only the player's side has a stock (``game.blue.munitions``); the enemy is never
limited. The stock holds a count per munition (the base weapons listed in
resources/munitions/limited_munitions.yaml) plus the campaign file's own
starting and delivery amounts. Munitions the campaign doesn't list use the
defaults from the settings.

Counts are filled in lazily the first time the feature is used (``sync``), so a
game that never turns the feature on is unaffected, and a weapon added to the
mapping file later joins a running campaign at its starting amount.

Deliveries arrive on every turn that is a multiple of
``Settings.munitions_delivery_interval``.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional, TYPE_CHECKING

from game.munitions.catalog import MunitionCatalog, munition_catalog

if TYPE_CHECKING:
    from game.ato.airtaaskingorder import AirTaskingOrder
    from game.game import Game
    from game.settings import Settings


@dataclass
class MunitionsCampaignConfig:
    """The ``limited_munitions:`` block of a campaign file.

    Keys are munition names as written in the mapping file; values the amount.
    """

    starting_stock: dict[str, int] = field(default_factory=dict)
    delivery: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_campaign_data(
        cls, data: Any, catalog: Optional[MunitionCatalog] = None
    ) -> MunitionsCampaignConfig:
        """Read the block, matching names the way ``MunitionCatalog.find`` does.

        Unknown names and bad amounts are logged and skipped, so a typo never
        stops a campaign from loading.
        """
        if not data:
            return cls()
        if not isinstance(data, Mapping):
            logging.warning("Campaign limited_munitions block is not a mapping")
            return cls()
        catalog = catalog if catalog is not None else munition_catalog()
        return cls(
            _read_amounts(data, "starting_stock", catalog),
            _read_amounts(data, "delivery", catalog),
        )


def _read_amounts(
    data: Mapping[str, Any], section: str, catalog: MunitionCatalog
) -> dict[str, int]:
    raw = data.get(section) or {}
    if not isinstance(raw, Mapping):
        logging.warning(f"Campaign limited_munitions.{section} is not a mapping")
        return {}
    amounts: dict[str, int] = {}
    for name, amount in raw.items():
        munition = catalog.find(str(name))
        if munition is None:
            logging.warning(
                f"Campaign limited_munitions.{section}: unknown weapon {name!r}, "
                "ignored. Use a name from resources/munitions/limited_munitions.yaml."
            )
            continue
        try:
            value = int(amount)
        except (TypeError, ValueError):
            value = -1
        if value < 0:
            logging.warning(
                f"Campaign limited_munitions.{section}.{name}: {amount!r} is not a "
                "whole number of 0 or more, ignored."
            )
            continue
        amounts[munition.name] = value
    return amounts


def delivery_due(turn: int, interval: int) -> bool:
    """True if turn ``turn`` brings an HQ delivery."""
    return turn > 0 and turn % max(1, interval) == 0


def turns_until_delivery(turn: int, interval: int) -> int:
    """Passes of the turn needed before the next delivery (1 = the next one)."""
    interval = max(1, interval)
    return interval - turn % interval


class MunitionsStock:
    def __init__(self, config: Optional[MunitionsCampaignConfig] = None) -> None:
        self.config = config or MunitionsCampaignConfig()
        #: Munition name -> rounds in stock.
        self.counts: dict[str, int] = {}
        #: The turn the last HQ delivery arrived on, and what it brought.
        self.last_delivery_turn: Optional[int] = None
        self.last_delivery: dict[str, int] = {}

    def starting_amount(self, name: str, settings: Settings) -> int:
        return self.config.starting_stock.get(
            name, settings.munitions_default_starting_stock
        )

    def delivery_amount(self, name: str, settings: Settings) -> int:
        return self.config.delivery.get(name, settings.munitions_default_delivery)

    def sync(self, catalog: MunitionCatalog, settings: Settings) -> None:
        """Give every munition not stocked yet its starting amount."""
        for munition in catalog:
            if munition.name not in self.counts:
                self.counts[munition.name] = self.starting_amount(
                    munition.name, settings
                )

    def count(self, name: str) -> int:
        return self.counts.get(name, 0)

    def deliver(
        self, catalog: MunitionCatalog, settings: Settings, turn: int
    ) -> dict[str, int]:
        """Add one HQ delivery (no cap) and return what it brought."""
        self.sync(catalog, settings)
        delivered: dict[str, int] = {}
        for munition in catalog:
            amount = self.delivery_amount(munition.name, settings)
            if amount > 0:
                self.counts[munition.name] += amount
                delivered[munition.name] = amount
        self.last_delivery_turn = turn
        self.last_delivery = delivered
        return delivered


def munitions_enabled(game: Game) -> bool:
    return bool(game.settings.limited_precision_munitions)


def player_stock(game: Game) -> MunitionsStock:
    """The player's stock, with every munition filled in."""
    stock = game.blue.munitions
    assert stock is not None
    stock.sync(munition_catalog(), game.settings)
    return stock


def reserved_munitions(
    ato: AirTaskingOrder, catalog: Optional[MunitionCatalog] = None
) -> Counter[str]:
    """Rounds of each munition loaded on the aircraft of an air tasking order.

    Every aircraft counts separately, and racks count their rounds (a 3-round
    Maverick rack reserves 3). Reservations are worked out rather than stored,
    so deleting a flight returns its weapons.
    """
    catalog = catalog if catalog is not None else munition_catalog()
    reserved: Counter[str] = Counter()
    for package in ato.packages:
        for flight in package.flights:
            for member in flight.roster.members:
                for weapon in member.loadout.pylons.values():
                    if weapon is None:
                        continue
                    munition = catalog.munition_for(weapon)
                    if munition is not None:
                        reserved[munition.name] += catalog.rounds(weapon)
    return reserved


def carryable_munitions(
    game: Game, catalog: Optional[MunitionCatalog] = None
) -> set[str]:
    """Munitions some aircraft type in the player's air wing can load.

    Uses the same date rule as the loadout editor, so the Munitions panel doesn't
    list a hundred weapons nobody can carry.
    """
    from game.data.weapons import Pylon

    catalog = catalog if catalog is not None else munition_catalog()
    faction = game.blue.faction
    restrict = game.settings.restrict_weapons_by_date
    names: set[str] = set()
    aircraft_types = {
        squadron.aircraft for squadron in game.blue.air_wing.iter_squadrons()
    }
    for aircraft in aircraft_types:
        for pylon in Pylon.iter_pylons(aircraft):
            weapons = (
                pylon.available_on(game.date, faction) if restrict else pylon.allowed
            )
            for weapon in weapons:
                munition = catalog.munition_for(weapon)
                if munition is not None:
                    names.add(munition.name)
    return names


@dataclass(frozen=True)
class MunitionLine:
    """One row of the Munitions panel."""

    name: str
    in_stock: int
    reserved: int
    next_delivery: int

    @property
    def available(self) -> int:
        return self.in_stock - self.reserved


@dataclass(frozen=True)
class MunitionsSummary:
    lines: tuple[MunitionLine, ...]
    turns_to_delivery: int
    #: True on the turn an HQ delivery arrived.
    delivery_arrived: bool

    @property
    def total_available(self) -> int:
        return sum(max(0, line.available) for line in self.lines)

    @property
    def total_reserved(self) -> int:
        """Rounds loaded on all the player's planned flights."""
        return sum(line.reserved for line in self.lines)

    @property
    def delivery_text(self) -> str:
        if self.delivery_arrived:
            return "HQ delivery arrived"
        if self.turns_to_delivery == 1:
            return "HQ delivery next turn"
        return f"HQ delivery in {self.turns_to_delivery} turns"


def munitions_summary(game: Game) -> MunitionsSummary:
    """What the top-bar box and the Munitions panel show.

    Lists the weapons the player's aircraft can carry, plus any already loaded
    on a planned flight.
    """
    catalog = munition_catalog()
    stock = player_stock(game)
    reserved = reserved_munitions(game.blue.ato, catalog)
    names = carryable_munitions(game, catalog) | {n for n, c in reserved.items() if c}
    lines = tuple(
        MunitionLine(
            name,
            stock.count(name),
            reserved[name],
            stock.delivery_amount(name, game.settings),
        )
        for name in sorted(names, key=str.lower)
    )
    interval = game.settings.munitions_delivery_interval
    return MunitionsSummary(
        lines,
        turns_until_delivery(game.turn, interval),
        stock.last_delivery_turn == game.turn and game.turn > 0,
    )


def deliver_if_due(game: Game) -> Optional[dict[str, int]]:
    """Run the player's HQ delivery for this turn, if one is due.

    Called once per turn from ``Coalition.end_turn``, after the turn counter
    has moved on. Posts an info-panel message and returns what was delivered.
    """
    if not munitions_enabled(game):
        return None
    interval = game.settings.munitions_delivery_interval
    if not delivery_due(game.turn, interval):
        return None
    stock = game.blue.munitions
    assert stock is not None
    catalog = munition_catalog()
    delivered = stock.deliver(catalog, game.settings, game.turn)
    game.message(
        "HQ resupply",
        delivery_message(delivered, interval, carryable_munitions(game, catalog)),
    )
    return delivered


def delivery_message(
    delivered: Mapping[str, int], interval: int, shown: Optional[set[str]] = None
) -> str:
    """The info-panel text for a delivery.

    Only weapons in ``shown`` (those the player's aircraft can carry) are listed
    by name; the rest are still stocked, and just counted.
    """
    listed = {
        name: amount
        for name, amount in delivered.items()
        if shown is None or name in shown
    }
    others = len(delivered) - len(listed)
    if listed:
        items = ", ".join(
            f"{name} +{amount}"
            for name, amount in sorted(listed.items(), key=lambda i: i[0].lower())
        )
        if others:
            items += f" (and {others} weapon types your aircraft can't carry)"
    elif others:
        items = f"{others} weapon types, none of which your aircraft can carry"
    else:
        items = "nothing this time"
    next_text = "next turn" if interval == 1 else f"in {interval} turns"
    return f"{items}. Next delivery {next_text}."


@dataclass(frozen=True)
class Shortfall:
    """A munition the player's planned flights carry more of than is in stock."""

    name: str
    short: int
    #: "<package task> <target>: <flight>" for each flight that carries it.
    flights: tuple[str, ...]


def overdrawn_munitions(game: Game) -> list[Shortfall]:
    """What the ATO overdraws, checked before take-off.

    Automatic loadouts are fitted to the stock, so this only happens when, say,
    aircraft were added to a flight with a custom loadout.
    """
    if not munitions_enabled(game):
        return []
    catalog = munition_catalog()
    stock = player_stock(game)
    reserved = reserved_munitions(game.blue.ato, catalog)
    short = {
        name: count - stock.count(name)
        for name, count in reserved.items()
        if count > stock.count(name)
    }
    if not short:
        return []
    carriers: dict[str, list[str]] = {name: [] for name in short}
    for package in game.blue.ato.packages:
        for flight in package.flights:
            carried = {
                munition.name
                for member in flight.roster.members
                for weapon in member.loadout.pylons.values()
                if weapon is not None
                and (munition := catalog.munition_for(weapon)) is not None
            }
            for name in carried & short.keys():
                carriers[name].append(
                    f"{package.primary_task} {package.target.name}: {flight}"
                )
    return [
        Shortfall(name, short[name], tuple(carriers[name]))
        for name in sorted(short, key=str.lower)
    ]
