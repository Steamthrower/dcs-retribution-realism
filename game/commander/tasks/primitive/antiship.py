from __future__ import annotations

from dataclasses import dataclass

from game.ato.flighttype import FlightType
from game.commander.missionproposals import EscortType
from game.commander.tasks.packageplanningtask import PackagePlanningTask
from game.commander.theaterstate import MAX_DEAD_PACKAGES_PER_TURN, TheaterState
from game.theater.theatergroundobject import NavalGroundObject
from game.utils import meters


@dataclass
class PlanAntiShip(PackagePlanningTask[NavalGroundObject]):
    #: True when planned by DegradeIads, so it counts towards the per-turn cap.
    from_degrade_iads: bool = False

    def preconditions_met(self, state: TheaterState) -> bool:
        if (
            self.from_degrade_iads
            and state.iads_packages_planned >= MAX_DEAD_PACKAGES_PER_TURN
        ):
            return False
        if self.target not in state.enemy_ships:
            return False
        if (
            self.target not in state.threatening_air_defenses
            and not self.target.is_naval_control_point
        ):
            return False
        # Flags early-warning radars near the target; never blocks on its own.
        self.target_area_preconditions_met(state, ignore_iads=True)
        # Only once no other live MERAD/LORAD site or SAM ship covers the ship.
        if not self.target_in_outer_layer(state):
            return False
        return super().preconditions_met(state)

    def apply_effects(self, state: TheaterState) -> None:
        state.eliminate_ship(self.target)
        if self.from_degrade_iads:
            state.iads_packages_planned += 1
        super().apply_effects(state)

    def propose_flights(self) -> None:
        # The ESCORT sizes are placeholders: PackageFulfiller merges them into one
        # escort sized to the package (2 fighters per 4 attack aircraft).
        size = self.get_flight_size()
        if self.target.max_detection_range() > meters(0):
            size = 4  # attempt to saturate ship's air-defences
            self.propose_flight(FlightType.ANTISHIP, size)
            self.propose_flight(FlightType.ESCORT, 2, EscortType.AirToAir)
        self.propose_flight(FlightType.ANTISHIP, size)
        self.propose_flight(FlightType.ESCORT, 2, EscortType.AirToAir)
        if self.target.max_detection_range() > meters(0):
            self.propose_flight(FlightType.SEAD, 2, EscortType.Sead)
