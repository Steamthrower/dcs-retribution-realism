"""Which weapons are limited precision munitions, and how DCS names them.

The data lives in ``resources/munitions/limited_munitions.yaml``. Each entry is one
*munition*: the base weapon a stock is counted in (e.g. "AGM-65D"). A munition
lists the Retribution weapon groups that draw from it (so a 3x AGM-65D rack uses
the AGM-65D stock), the names DCS's ``Unit.getAmmo()`` reports for it, and the
number of rounds on launchers that carry more than one.

Adding a weapon needs no code: add an entry to the YAML file (see the comment at
the top of that file).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Optional

import yaml

from game.data.weapons import Weapon

MUNITIONS_FILE = Path("resources/munitions/limited_munitions.yaml")


def normalize_dcs_name(name: str) -> str:
    """Normalise a DCS weapon type name for matching.

    ``getAmmo()`` reports ``desc.typeName`` in the long form
    ("weapons.missiles.AGM_65D"), while weapon definitions use the short form
    ("AGM_65D"). Both normalise to "agm_65d".
    """
    name = name.strip()
    if name.lower().startswith("weapons."):
        parts = name.split(".", 2)
        if len(parts) == 3:
            name = parts[2]
    return name.lower()


@dataclass(frozen=True, eq=False)
class Munition:
    """A base weapon that the player's stock is counted in."""

    #: Stock key and display name, e.g. "AGM-65D".
    name: str

    #: Retribution weapon group names (resources/weapons) that use this stock.
    groups: tuple[str, ...]

    #: Names DCS reports for this weapon via Unit.getAmmo().
    dcs_names: tuple[str, ...]

    #: True once the DCS names and counts were confirmed in a real DCS run.
    verified: bool = False

    #: Where the DCS names came from: "dcs_run", "dcs_files", "catalogue" or
    #: "guess".
    source: str = "guess"

    #: Rounds per launcher, by CLSID, for launchers that don't carry exactly one.
    #: 0 means the launcher doesn't count (e.g. C-130 cargo crates).
    counts: Mapping[str, int] = field(default_factory=dict)

    def rounds_for_clsid(self, clsid: str) -> int:
        return self.counts.get(clsid, 1)

    def __str__(self) -> str:
        return self.name


class MunitionCatalog:
    def __init__(self, munitions: Iterable[Munition]) -> None:
        self.munitions: dict[str, Munition] = {}
        self._by_group: dict[str, Munition] = {}
        self._by_dcs_name: dict[str, Munition] = {}
        for munition in munitions:
            if munition.name in self.munitions:
                raise ValueError(f"Duplicate limited munition: {munition.name}")
            self.munitions[munition.name] = munition
            for group in munition.groups:
                if group in self._by_group:
                    raise ValueError(
                        f"Weapon group {group} is listed under both "
                        f"{self._by_group[group].name} and {munition.name}"
                    )
                self._by_group[group] = munition
            for dcs_name in munition.dcs_names:
                key = normalize_dcs_name(dcs_name)
                other = self._by_dcs_name.get(key)
                if other is not None and other is not munition:
                    logging.warning(
                        f"DCS weapon name {dcs_name} is listed under both "
                        f"{other.name} and {munition.name}; using {other.name}"
                    )
                    continue
                self._by_dcs_name[key] = munition

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> MunitionCatalog:
        munitions = []
        for name, entry in (data.get("munitions") or {}).items():
            entry = entry or {}
            munitions.append(
                Munition(
                    name=str(name),
                    groups=tuple(str(g) for g in entry.get("groups", [])),
                    dcs_names=tuple(str(n) for n in entry.get("dcs_names") or []),
                    verified=bool(entry.get("verified", False)),
                    source=str(entry.get("source", "guess")),
                    counts={
                        str(k): int(v) for k, v in (entry.get("counts") or {}).items()
                    },
                )
            )
        return cls(munitions)

    @classmethod
    def load(cls, path: Path = MUNITIONS_FILE) -> MunitionCatalog:
        with path.open(encoding="utf8") as data_file:
            return cls.from_data(yaml.safe_load(data_file) or {})

    def __iter__(self) -> Iterator[Munition]:
        return iter(self.munitions.values())

    def __len__(self) -> int:
        return len(self.munitions)

    def munition_for(self, weapon: Weapon) -> Optional[Munition]:
        """The munition a weapon draws from, or None if it is unlimited."""
        return self._by_group.get(weapon.weapon_group.name)

    def is_limited(self, weapon: Weapon) -> bool:
        return self.munition_for(weapon) is not None

    def rounds(self, weapon: Weapon) -> int:
        """Rounds of limited stock one launcher of this weapon uses (0 if none)."""
        munition = self.munition_for(weapon)
        if munition is None:
            return 0
        return munition.rounds_for_clsid(weapon.clsid)

    def for_dcs_name(self, dcs_name: str) -> Optional[Munition]:
        return self._by_dcs_name.get(normalize_dcs_name(dcs_name))

    def find(self, name: str) -> Optional[Munition]:
        """Look up a munition by a name a person typed (e.g. in a campaign file).

        Exact match first, then case-insensitive, then a unique case-insensitive
        prefix, so "AGM-45A" finds "AGM-45A Shrike ARM".
        """
        if name in self.munitions:
            return self.munitions[name]
        wanted = name.strip().lower()
        for munition in self:
            if munition.name.lower() == wanted:
                return munition
        matches = [m for m in self if m.name.lower().startswith(wanted)]
        if len(matches) == 1:
            return matches[0]
        return None


@lru_cache(maxsize=1)
def munition_catalog() -> MunitionCatalog:
    """The catalogue loaded from resources/munitions/limited_munitions.yaml."""
    return MunitionCatalog.load()
