"""After a mission: take what was fired out of the player's munitions stock.

Mission generation records the limited precision munitions every player
aircraft took off with (``UnitMap.munitions_loaded``). The mission script
reports what each of those aircraft still carried when it last landed, and at
mission end (``StateData.ammo_reports``). From that:

- an aircraft that was lost used up everything it carried;
- a reported aircraft brings back what it still carries; the rest (fired or
  jettisoned) is used up;
- a loaded munition whose DCS names aren't known can't be counted, so it is
  treated as used up and listed as "couldn't match";
- an aircraft that is alive but was never reported (DCS crashed or was quit
  before the mission ended) is treated as returning everything, and listed as
  "not reported", rather than punishing the player for a crash;
- a flight killed in fast-forward before the mission started never reached DCS
  but is lost, so its munitions are used up.

Nothing is spent on a turn that's skipped without flying, since no mission
results are processed.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Optional, TYPE_CHECKING

from game.munitions.catalog import MunitionCatalog, munition_catalog
from game.munitions.fitting import loadout_rounds
from game.munitions.stock import munitions_enabled, player_stock

if TYPE_CHECKING:
    from game.debriefing import Debriefing
    from game.game import Game


@dataclass
class MunitionsDebrief:
    """What a mission did to the player's munitions stock."""

    #: Rounds used up (fired, jettisoned or lost with their aircraft).
    expended: Counter[str] = field(default_factory=Counter)
    #: Rounds brought back to stock.
    returned: Counter[str] = field(default_factory=Counter)
    #: The part of ``expended`` lost with aircraft that didn't come back.
    lost_with_aircraft: Counter[str] = field(default_factory=Counter)
    #: Loaded munitions whose DCS names aren't known, counted as used up.
    unmatched: Counter[str] = field(default_factory=Counter)
    #: DCS weapon names reported by aircraft with an unmatched munition, to help
    #: add them to resources/munitions/limited_munitions.yaml.
    unknown_dcs_names: set[str] = field(default_factory=set)
    #: Aircraft that were alive but never reported, as "<task> <target>:
    #: <aircraft type>" -> how many; their munitions were returned.
    not_reported: Counter[str] = field(default_factory=Counter)

    @property
    def total_expended(self) -> int:
        return sum(self.expended.values())

    @property
    def tracked(self) -> bool:
        """True if any aircraft carried limited munitions this mission."""
        return bool(self.expended or self.returned)


def _remaining(
    report: dict[str, int], catalog: MunitionCatalog
) -> tuple[Counter[str], set[str]]:
    """Rounds of each munition in an ammo report, and the names not recognised."""
    remaining: Counter[str] = Counter()
    unknown: set[str] = set()
    for dcs_name, count in report.items():
        munition = catalog.for_dcs_name(dcs_name)
        if munition is None:
            unknown.add(dcs_name)
        else:
            remaining[munition.name] += max(0, count)
    return remaining, unknown


def _describe(unit_map: Any, unit_name: str) -> str:
    """A readable name for an aircraft: "<task> <target>: <aircraft type>"."""
    lookup = getattr(unit_map, "flight", None)
    flying = lookup(unit_name) if lookup is not None else None
    if flying is None:
        return unit_name
    flight = flying.flight
    try:
        return (
            f"{flight.flight_type.value} {flight.package.target.name}: "
            f"{flight.unit_type}"
        )
    except AttributeError:
        return unit_name


def munitions_debrief(
    debriefing: Debriefing, catalog: Optional[MunitionCatalog] = None
) -> MunitionsDebrief:
    catalog = catalog if catalog is not None else munition_catalog()
    result = MunitionsDebrief()
    unit_map = debriefing.unit_map
    loaded_by_unit: dict[str, dict[str, int]] = getattr(
        unit_map, "munitions_loaded", {}
    )
    # Combat losses only, including aircraft wrecked on the ground by damage. A
    # forgiven non-combat loss returns its weapons along with the aircraft.
    killed = debriefing.combat_killed_aircraft
    forgiven = debriefing.forgiven_aircraft
    reports = debriefing.state_data.ammo_reports

    for unit_name, loaded in loaded_by_unit.items():
        if unit_name in forgiven:
            result.returned.update(loaded)
            continue
        if unit_name in killed:
            result.expended.update(loaded)
            result.lost_with_aircraft.update(loaded)
            continue
        report = reports.get(unit_name)
        if report is None:
            result.returned.update(loaded)
            result.not_reported[_describe(unit_map, unit_name)] += 1
            continue
        remaining, unknown = _remaining(report, catalog)
        has_unmatched = False
        for name, rounds in loaded.items():
            munition = catalog.munitions.get(name)
            if munition is None or not munition.dcs_names:
                result.unmatched[name] += rounds
                result.expended[name] += rounds
                has_unmatched = True
                continue
            kept = min(rounds, remaining[name])
            result.returned[name] += kept
            result.expended[name] += rounds - kept
        if has_unmatched:
            result.unknown_dcs_names |= unknown

    # Flights killed in fast-forward before the mission never reached DCS.
    spawned = {id(flying.flight) for flying in unit_map.aircraft.values()}
    for loss in debriefing.air_losses.player:
        flight = loss.flight
        if id(flight) in spawned or loss.pilot is None:
            continue
        if not flight.coalition.player.is_blue:
            continue
        for member in flight.roster.members:
            if member.pilot is loss.pilot:
                carried = loadout_rounds(member.loadout, catalog)
                result.expended.update(carried)
                result.lost_with_aircraft.update(carried)
                break

    # Counter.update keeps zero entries; drop them so the debrief stays short.
    for counter in (
        result.expended,
        result.returned,
        result.lost_with_aircraft,
        result.unmatched,
    ):
        for name in [n for n, c in counter.items() if c <= 0]:
            del counter[name]
    return result


def commit_munitions(game: Game, debriefing: Debriefing) -> Optional[MunitionsDebrief]:
    """Take what the mission used up out of the player's stock.

    The result is also kept on the debriefing for the debrief window.
    """
    if not munitions_enabled(game) or game.blue.munitions is None:
        return None
    catalog = munition_catalog()
    result = munitions_debrief(debriefing, catalog)
    stock = player_stock(game)
    for name, rounds in result.expended.items():
        left = stock.count(name) - rounds
        if left < 0:
            logging.warning(
                f"{rounds} {name} used but only {stock.count(name)} were in stock"
            )
        stock.counts[name] = max(0, left)
    for name in result.unmatched:
        logging.warning(
            f"Couldn't count {name} from the mission: its DCS weapon names aren't "
            "known. Counted as used up."
        )
    if result.not_reported:
        logging.warning(
            "No ammo report for "
            + _counts_text(result.not_reported)
            + "; their munitions were returned to stock."
        )
    debriefing.munitions = result
    return result


def _counts_text(counts: Counter[str]) -> str:
    return ", ".join(
        f"{name} ×{count}"
        for name, count in sorted(counts.items(), key=lambda i: i[0].lower())
    )


def debrief_lines(result: MunitionsDebrief, game: Game) -> list[str]:
    """The debrief window's munitions report, one line each."""
    from game.munitions.stock import munitions_summary

    lines = [
        "Expended: " + (_counts_text(result.expended) if result.expended else "none")
    ]
    if result.lost_with_aircraft:
        lines.append(
            "Lost with aircraft (included above): "
            + _counts_text(result.lost_with_aircraft)
        )
    if result.returned:
        lines.append("Returned to stock: " + _counts_text(result.returned))
    if result.unmatched:
        text = "Couldn't match (counted as expended): " + _counts_text(result.unmatched)
        if result.unknown_dcs_names:
            text += ". DCS reported: " + ", ".join(sorted(result.unknown_dcs_names))
        lines.append(text)
    if result.not_reported:
        lines.append(
            "Not reported by DCS (returned to stock): "
            + _counts_text(result.not_reported)
        )
    summary = munitions_summary(game)
    lines.append(
        f"Precision munitions available: {summary.total_available}. "
        f"{summary.delivery_text}."
    )
    return lines
