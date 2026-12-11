"""Top-bar box for limited precision munitions: next HQ delivery and stock."""

from typing import Optional

from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from game import Game
from game.munitions.stock import munitions_enabled, munitions_summary
from qt_ui.windows.munitions import MunitionsDialog


class QMunitionsBox(QGroupBox):
    """Hidden unless "Limited precision munitions (player only)" is on."""

    def __init__(self, game: Optional[Game]) -> None:
        super().__init__("Munitions")
        self.setProperty("style", "MunitionsSummary")
        self.game = game

        lines = QVBoxLayout()
        lines.setContentsMargins(5, 5, 5, 5)
        self.delivery = QLabel()
        lines.addWidget(self.delivery)
        self.available = QLabel()
        lines.addWidget(self.available)
        self.reserved = QLabel()
        lines.addWidget(self.reserved)

        self.details = QPushButton()
        self.details.setMinimumHeight(50)
        self.details.setMinimumWidth(170)
        self.details.setLayout(lines)
        self.details.setToolTip("Open the Munitions panel")
        self.details.clicked.connect(self.open_details_window)

        columns = QHBoxLayout()
        columns.addWidget(self.details)
        self.setLayout(columns)

        self.dialog: Optional[MunitionsDialog] = None
        self.refresh()

    def set_game(self, game: Optional[Game]) -> None:
        self.game = game
        self.refresh()

    def refresh(self) -> None:
        if self.game is None or not munitions_enabled(self.game):
            self.setVisible(False)
            if self.dialog is not None:
                self.dialog.close()
            return
        summary = munitions_summary(self.game)
        self.delivery.setText(summary.delivery_text)
        self.available.setText(f"Precision: {summary.total_available} available")
        self.reserved.setText(f"Reserved: {summary.total_reserved}")
        self.setVisible(True)
        if self.dialog is not None and self.dialog.isVisible():
            self.dialog.refresh(summary)

    def open_details_window(self) -> None:
        if self.game is None:
            return
        self.dialog = MunitionsDialog(self.window())
        self.dialog.refresh(munitions_summary(self.game))
        self.dialog.show()
