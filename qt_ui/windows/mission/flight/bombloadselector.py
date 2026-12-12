"""A dropdown that fills a flight's loadout with heavy or medium bombs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QStandardItemModel
from PySide6.QtWidgets import QComboBox, QWidget

from game.ato.bombload import BombLoad, BombLoadResult, bomb_load_for, can_carry
from game.ato.flight import Flight
from game.ato.flightmember import FlightMember
from qt_ui.blocksignals import block_signals


def apply_bomb_load(
    flight: Flight, members: Sequence[FlightMember], load: BombLoad
) -> list[BombLoadResult]:
    """Give ``members`` a custom bomb loadout. Empty if no bombs fit.

    When the flight uses one loadout for everyone, the first member's loadout
    is filled and shared, as the Payload tab does.
    """
    if not members:
        return []
    if flight.use_same_loadout_for_all_members:
        first = flight.roster.members[0]
        result = bomb_load_for(flight, first.loadout, load)
        if result is None:
            return []
        first.loadout = result.loadout
        first.use_custom_loadout = True
        flight.roster.use_same_loadout_for_all_members()
        for member in flight.roster.members:
            member.use_custom_loadout = True
        return [result]
    results = []
    for member in members:
        result = bomb_load_for(flight, member.loadout, load)
        if result is None:
            continue
        member.loadout = result.loadout
        member.use_custom_loadout = True
        results.append(result)
    return results


class BombLoadSelector(QComboBox):
    """Pick Heavy or Medium bombs; the dropdown then goes back to "—"."""

    #: Emitted after a loadout was changed.
    applied = Signal()

    PROMPT = "Fill with bombs…"

    def __init__(
        self,
        flight: Flight,
        members: Callable[[], Sequence[FlightMember]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.flight = flight
        self.members = members
        self.setToolTip(
            "Replace this flight's air-to-ground weapons with as many unguided "
            "bombs as fit. Air-to-air missiles and pods stay, and at least one "
            "fuel tank is kept. The result is a custom loadout you can still "
            "change pylon by pylon."
        )
        self.addItem(self.PROMPT, None)
        model = self.model()
        for load in BombLoad:
            self.addItem(load.label, load)
            item = (
                model.item(self.count() - 1)
                if isinstance(model, QStandardItemModel)
                else None
            )
            if item is None:
                continue
            if can_carry(flight, load):
                item.setToolTip(f"As many as fit of: {load.examples}.")
            else:
                item.setEnabled(False)
                item.setToolTip(
                    f"This aircraft can't carry {load.examples} "
                    "(with the current date and munitions rules)."
                )
        self.currentIndexChanged.connect(self.on_selected)

    def on_selected(self, index: int) -> None:
        load: Optional[BombLoad] = self.itemData(index)
        if load is None:
            return
        results = apply_bomb_load(self.flight, self.members(), load)
        with block_signals(self):
            self.setCurrentIndex(0)
        if results:
            # No message: the new weapons show in the pylon list.
            self.applied.emit()
