from __future__ import annotations

from dataclasses import dataclass

from game.ato.flighttype import FlightType
from game.commander.missionproposals import EscortType
from game.commander.tasks.packageplanningtask import LAYER_TASKS, PackagePlanningTask
from game.commander.theaterstate import MAX_DEAD_PACKAGES_PER_TURN, TheaterState
from game.theater.theatergroundobject import IadsGroundObject


@dataclass
class PlanDead(PackagePlanningTask[IadsGroundObject]):
    def preconditions_met(self, state: TheaterState) -> bool:
        if state.iads_packages_planned >= MAX_DEAD_PACKAGES_PER_TURN:
            return False
        if self.target not in state.enemy_air_defenses:
            return False
        # MERAD/LORAD sites are always candidates (the IADS is rolled back whether
        # or not another mission has run into it yet). Other air defences only
        # once another mission has found them in the way.
        if (
            self.target.task not in LAYER_TASKS
            and self.target not in state.threatening_air_defenses
            and self.target not in state.detecting_air_defenses
        ):
            return False
        # Flags early-warning radars near the target; never blocks on its own.
        self.target_area_preconditions_met(state, ignore_iads=True)
        # Only the outer layer: no other live MERAD/LORAD site or SAM ship may
        # cover the target. It becomes eligible once those are rolled back.
        if not self.target_in_outer_layer(state):
            return False
        return super().preconditions_met(state)

    def apply_effects(self, state: TheaterState) -> None:
        state.eliminate_air_defense(self.target)
        state.iads_packages_planned += 1
        super().apply_effects(state)

    def propose_flights(self) -> None:
        tgt_count = self.target.alive_unit_count
        self.propose_flight(FlightType.DEAD, min(4, (tgt_count // 2) + 1))

        # Only include SEAD against SAMs that still have emitters. No need to
        # suppress an EWR, and SEAD isn't useful against a SAM that no longer has a
        # working track radar.
        #
        # For SAMs without track radars and EWRs, we still want a SEAD escort if
        # needed.
        #
        # Note that there is a quirk here: we should potentially be included a SEAD
        # escort *and* SEAD when the target is a radar SAM but the flight path is
        # also threatened by SAMs. We don't want to include a SEAD escort if the
        # package is *only* threatened by the target though. Could be improved, but
        # needs a decent refactor to the escort planning to do so.
        self.propose_common_escorts()
        if self.target.has_live_radar_sam:
            self.propose_flight(FlightType.SEAD, 2, EscortType.Sead)
        if self.target.control_point.coalition.game.settings.autoplan_tankers_for_dead:
            self.propose_flight(FlightType.REFUELING, 1, EscortType.Refuel)
