"""The Munitions panel: the player's limited precision munitions stock."""

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from game.munitions.stock import MunitionsSummary

COLUMNS = ["Weapon", "In stock", "Reserved", "Available", "Next delivery"]


class MunitionsDialog(QDialog):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Munitions")
        self.setMinimumSize(560, 480)

        layout = QVBoxLayout()
        self.setLayout(layout)

        self.delivery = QLabel()
        layout.addWidget(self.delivery)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, len(COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table)

        note = QLabel(
            "Weapons your squadrons' aircraft can carry. Reserved = loaded on "
            "flights planned this turn. The enemy's weapons are never limited."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

    def refresh(self, summary: MunitionsSummary) -> None:
        if summary.delivery_arrived:
            text = "An HQ delivery arrived this turn."
            if summary.turns_to_delivery == 1:
                text += " The next one comes next turn."
            else:
                text += f" The next one is in {summary.turns_to_delivery} turns."
        elif summary.turns_to_delivery == 1:
            text = "Next HQ delivery: next turn."
        else:
            text = f"Next HQ delivery in {summary.turns_to_delivery} turns."
        self.delivery.setText(text)

        self.table.setRowCount(len(summary.lines))
        for row, line in enumerate(summary.lines):
            values = [
                line.name,
                line.in_stock,
                line.reserved,
                line.available,
                f"+{line.next_delivery}",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.table.setItem(row, column, item)
