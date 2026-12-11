import logging
import operator
from typing import Optional

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QWidget,
)
from PySide6.QtGui import QBrush, QColor, QIcon, QStandardItemModel
from PySide6.QtCore import Qt

from game import Game
from game.ato.flight import Flight
from game.ato.flightmember import FlightMember
from game.ato.loadouts import Loadout
from game.data.weapons import Pylon, Weapon
from game.munitions.fitting import LoadoutStock, loadout_stock
from .QWeaponSettingsDialog import QWeaponSettingsDialog


class QPylonEditor(QWidget):
    def __init__(
        self, game: Game, flight: Flight, flight_member: FlightMember, pylon: Pylon
    ) -> None:
        super().__init__()
        self.flight = flight
        self.flight_member = flight_member
        self.pylon = pylon
        self.game = game
        self.has_added_clean_item = False
        # True while the dropdown is set from a loadout rather than by the player.
        self.syncing = False

        # Create layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        # Create combobox for weapon selection
        self.weapon_combo = QComboBox()
        current = self.flight_member.loadout.pylons.get(self.pylon.number)

        self.weapon_combo.addItem("None", None)
        if self.game.settings.restrict_weapons_by_date:
            weapons = pylon.available_on(
                self.game.date, flight.squadron.coalition.faction
            )
        else:
            weapons = pylon.allowed
        allowed = sorted(weapons, key=operator.attrgetter("name"))
        for i, weapon in enumerate(allowed):
            self.weapon_combo.addItem(weapon.name, weapon)
            if current == weapon:
                self.weapon_combo.setCurrentIndex(i + 1)

        self.weapon_combo.currentIndexChanged.connect(self.on_pylon_change)
        layout.addWidget(self.weapon_combo, 1)

        # Create settings button (initially hidden)
        self.settings_button = QPushButton()
        self.settings_button.setIcon(QIcon.fromTheme("preferences-system"))
        self.settings_button.setText("⚙")  # Gear emoji as fallback
        self.settings_button.setMaximumWidth(30)
        self.settings_button.setToolTip("Configure weapon settings")
        self.settings_button.clicked.connect(self.open_settings_dialog)
        self.settings_button.setVisible(False)
        layout.addWidget(self.settings_button)

        self.update_settings_button_visibility()
        self.refresh_stock()

    #: Text colour for weapons there aren't enough of. They stay selectable, so
    #: picking one can explain why it isn't allowed.
    SHORT_COLOR = QColor("#9aa4b0")

    def refresh_stock(self, stock: Optional[LoadoutStock] = None) -> None:
        """Show how many of each limited weapon are left, and grey out the ones
        there aren't enough of for every aircraft this pylon applies to.

        ``stock`` saves recounting when the whole loadout editor refreshes.
        """
        if stock is None:
            stock = loadout_stock(self.flight, self.flight_member)
        view = stock.for_pylon(self.pylon.number) if stock is not None else None
        model = self.weapon_combo.model()
        for index in range(self.weapon_combo.count()):
            weapon: Optional[Weapon] = self.weapon_combo.itemData(index)
            if weapon is None:
                continue
            text = weapon.name
            in_stock = True
            if view is not None:
                left = view.left_for(weapon)
                if left is not None:
                    text = f"{weapon.name} ({max(0, left)} left)"
                    in_stock = view.can_take(weapon)
            self.weapon_combo.setItemText(index, text)
            if isinstance(model, QStandardItemModel):
                item = model.item(index)
                if item is not None:
                    if in_stock:
                        item.setData(None, Qt.ItemDataRole.ForegroundRole)
                        item.setToolTip("")
                    else:
                        item.setForeground(QBrush(self.SHORT_COLOR))
                        item.setToolTip("Not enough in stock")

    def update_settings_button_visibility(self) -> None:
        """Show/hide settings button based on whether current weapon has settings."""
        weapon = self.weapon_combo.currentData()
        if weapon is not None and weapon.has_settings():
            self.settings_button.setVisible(True)
        else:
            self.settings_button.setVisible(False)

    def open_settings_dialog(self) -> None:
        """Open the weapon settings dialog."""
        weapon = self.weapon_combo.currentData()
        if weapon is None:
            return

        current_settings = self.flight_member.loadout.pylon_settings.get(
            self.pylon.number
        )

        dialog = QWeaponSettingsDialog(weapon, current_settings, self)
        if dialog.exec():
            # Save the settings
            settings_dict = dialog.get_settings_dict()
            self.flight_member.loadout.pylon_settings[self.pylon.number] = settings_dict
            logging.info(
                f"Updated settings for pylon {self.pylon.number}: {settings_dict}"
            )

    def refuse_if_short(self, selected: Optional[Weapon]) -> bool:
        """If the player picked a weapon there isn't enough of, say so and put
        the pylon back as it was. Returns True if the pick was refused."""
        if selected is None or self.syncing:
            return False
        stock = loadout_stock(self.flight, self.flight_member)
        if stock is None:
            return False
        view = stock.for_pylon(self.pylon.number)
        if view.can_take(selected):
            return False
        current = self.flight_member.loadout.pylons.get(self.pylon.number)
        previous = self.index_of(current)
        self.weapon_combo.blockSignals(True)
        self.weapon_combo.setCurrentIndex(max(0, previous))
        self.weapon_combo.blockSignals(False)
        kept = current.name if current is not None else "nothing"
        QMessageBox.warning(
            self,
            "Not enough munitions",
            f"{view.shortage_text(selected)}\n\nPylon {self.pylon.number} keeps "
            f"{kept}. The Munitions panel shows what is left; HQ deliveries add "
            "more.",
            QMessageBox.StandardButton.Ok,
        )
        return True

    def on_pylon_change(self) -> None:
        selected: Optional[Weapon] = self.weapon_combo.currentData()
        if self.refuse_if_short(selected):
            return
        self.flight_member.loadout.pylons[self.pylon.number] = selected

        # Clear settings when weapon changes
        if self.pylon.number in self.flight_member.loadout.pylon_settings:
            del self.flight_member.loadout.pylon_settings[self.pylon.number]

        self.update_settings_button_visibility()

        if selected is None:
            logging.debug(f"Pylon {self.pylon.number} emptied")
        else:
            logging.debug(f"Pylon {self.pylon.number} changed to {selected.name}")

    def weapon_from_loadout(self, loadout: Loadout) -> Optional[Weapon]:
        weapon = loadout.pylons.get(self.pylon.number)
        if weapon is None:
            return None
        # TODO: Fix pydcs to support the <CLEAN> "weapon".
        # These are not exported in the pydcs weapon map, which causes the pydcs pylon
        # exporter to fail to include them in the supported list. Since they aren't
        # known to be compatible (and we can't show them as compatible for *every*
        # pylon, because they aren't), we won't have populated a "Clean" weapon when
        # creating the selection list, so it's not selectable. To work around this, add
        # the item to the list the first time it's encountered for the pylon.
        #
        # A similar hack exists in Pylon to support forcibly equipping this even when
        # it's not known to be compatible.
        if weapon.clsid == "<CLEAN>":
            if not self.has_added_clean_item:
                self.weapon_combo.addItem("Clean", weapon)
                self.has_added_clean_item = True
        return weapon

    def matching_weapon(self, loadout: Loadout) -> Optional[Weapon]:
        if self.game.settings.restrict_weapons_by_date:
            # Always apply target overrides for AI, only for players if setting is enabled
            should_apply_overrides = (
                not self.flight_member.is_player
                or self.game.settings.apply_target_overrides_to_loadouts
            )
            target = self.flight.package.target if should_apply_overrides else None
            loadout = loadout.degrade_for_date(
                self.flight.unit_type,
                self.game.date,
                self.flight.squadron.coalition.faction,
                target,
            )
        return self.weapon_from_loadout(loadout)

    def index_of(self, weapon: Optional[Weapon]) -> int:
        """The dropdown index holding ``weapon`` (0, "None", for no weapon).

        Matched by item rather than text, since limited weapons show a count.
        """
        if weapon is None:
            return 0
        for index in range(self.weapon_combo.count()):
            if self.weapon_combo.itemData(index) == weapon:
                return index
        return -1

    def set_flight_member(self, flight_member: FlightMember) -> None:
        self.flight_member = flight_member
        self.set_from(self.flight_member.loadout)

    def set_from(self, loadout: Loadout) -> None:
        index = self.index_of(self.matching_weapon(loadout))
        if index >= 0:
            self.syncing = True
            try:
                self.weapon_combo.setCurrentIndex(index)
            finally:
                self.syncing = False
        self.update_settings_button_visibility()
