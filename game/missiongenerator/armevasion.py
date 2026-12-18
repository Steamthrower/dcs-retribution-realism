"""Turn on DCS's "Evasion of ARM" option for air defence groups.

With the option on, DCS air defence units try to counter anti-radiation missiles:
the radars shut down while a HARM is inbound and come back once it has gone.
Retribution never set the option before, so groups ran with the DCS default.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from dcs.task import Option
from dcs.unitgroup import VehicleGroup

from game.data.units import ANTI_AIR_UNIT_CLASSES, UnitClass
from game.dcs.unittype import UnitType

#: AI.Option.Ground.id.EVASION_OF_ARM (MissionEditor/modules/me_action_db.lua).
EVASION_OF_ARM = 31

#: Ground unit classes that make a group air defence. Ships are left out: the
#: option is a ground-group option.
_SHIP_CLASSES = {
    UnitClass.AIRCRAFT_CARRIER,
    UnitClass.CRUISER,
    UnitClass.DESTROYER,
    UnitClass.FRIGATE,
    UnitClass.HELICOPTER_CARRIER,
    UnitClass.SUBMARINE,
}
AIR_DEFENCE_CLASSES = frozenset(
    c for c in ANTI_AIR_UNIT_CLASSES if c not in _SHIP_CLASSES
)


class OptEvasionOfArm(Option):
    Key = EVASION_OF_ARM


def is_air_defence(unit_types: Iterable[Optional[UnitType[Any]]]) -> bool:
    return any(
        t is not None and getattr(t, "unit_class", None) in AIR_DEFENCE_CLASSES
        for t in unit_types
    )


def enable_arm_evasion(
    group: VehicleGroup, unit_types: Iterable[Optional[UnitType[Any]]]
) -> None:
    """Add "Evasion of ARM: on" to the group if any of its units is air defence."""
    if is_air_defence(unit_types):
        group.points[0].tasks.append(OptEvasionOfArm(True))
