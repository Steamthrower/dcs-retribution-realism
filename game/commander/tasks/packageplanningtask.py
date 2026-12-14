from __future__ import annotations

import itertools
import operator
import random
from abc import abstractmethod
from dataclasses import dataclass, field
from enum import IntEnum, auto, unique
from typing import Generic, Iterator, Optional, TYPE_CHECKING, TypeVar, Union

from game.ato.flighttype import FlightType
from game.ato.package import Package
from game.commander.missionproposals import EscortType, ProposedFlight, ProposedMission
from game.commander.objectivefinder import distance_from_bases
from game.commander.packagefulfiller import PackageFulfiller
from game.commander.tasks.theatercommandertask import TheaterCommanderTask
from game.commander.theaterstate import TheaterState
from game.data.groups import GroupTask
from game.samleash import MIN_LEASH_SITE_RANGE, blocking_threat_range
from game.settings import AutoAtoBehavior
from game.theater import MissionTarget, ControlPoint
from game.theater.theatergroundobject import IadsGroundObject, NavalGroundObject
from game.utils import Distance, meters

if TYPE_CHECKING:
    from game.coalition import Coalition

MissionTargetT = TypeVar("MissionTargetT", bound=MissionTarget)


@unique
class RangeType(IntEnum):
    Detection = auto()
    Threat = auto()


#: Air-defence tasks that form the layers rolled back by DEAD. SHORAD, AAA and
#: early-warning radars never make a target ineligible.
LAYER_TASKS = (GroupTask.LORAD, GroupTask.MERAD)


def is_layer_blocker(site: Union[IadsGroundObject, NavalGroundObject]) -> bool:
    """True if the site can put other targets out of reach ("covers" them).

    Live MERAD and LORAD sites, and ships with surface-to-air weapons reaching
    further than the smallest sites the SAM leash counts.
    """
    if isinstance(site, NavalGroundObject):
        return site.max_threat_range() > MIN_LEASH_SITE_RANGE
    return site.task in LAYER_TASKS


# TODO: Refactor so that we don't need to call up to the mission planner.
# Bypass type checker due to https://github.com/python/mypy/issues/5374
@dataclass
class PackagePlanningTask(TheaterCommanderTask, Generic[MissionTargetT]):
    target: MissionTargetT
    flights: list[ProposedFlight] = field(init=False)
    package: Optional[Package] = field(init=False, default=None)

    def __post_init__(self) -> None:
        self.flights = []

    def preconditions_met(self, state: TheaterState) -> bool:
        if (
            state.context.coalition.player.is_blue
            and state.context.settings.auto_ato_behavior is AutoAtoBehavior.Disabled
        ):
            return False
        return self.fulfill_mission(state)

    def apply_effects(self, state: TheaterState) -> None:
        seen: set[ControlPoint] = set()
        if not self.package:
            return
        for f in self.package.flights:
            if f.departure.is_fleet and not f.is_helo and f.departure not in seen:
                state.recovery_targets[f.departure] += f.count
                seen.add(f.departure)

    def execute(self, coalition: Coalition) -> None:
        if self.package is None:
            raise RuntimeError("Attempted to execute failed package planning task")
        coalition.ato.add_package(self.package)

    @abstractmethod
    def propose_flights(self) -> None: ...

    def propose_flight(
        self,
        task: FlightType,
        num_aircraft: int,
        escort_type: Optional[EscortType] = None,
    ) -> None:
        self.flights.append(ProposedFlight(task, num_aircraft, escort_type))

    @property
    def asap(self) -> bool:
        """True if the package should be scheduled to arrive as soon as possible.

        Auto-planned packages fly ASAP so they arrive early in the mission rather
        than being spread across it. Tasks with their own scheduling (BARCAP,
        AEW&C, tankers) override this to return False.
        """
        return True

    @property
    def purchase_multiplier(self) -> int:
        """The multiplier for aircraft quantity when missions could not be fulfilled.

        For missions that do not schedule in rounds like BARCAPs do, this should be one
        to ensure that the we only purchase enough aircraft to plan the mission once.

        For missions that repeat within the same turn, however, we may need to buy for
        the same mission more than once. If three rounds of BARCAP still need to be
        fulfilled, this would return 3, and we'd triplicate the purchase order.

        There is a small misbehavior here that's not symptomatic for our current mission
        planning: multi-round, multi-flight packages will only purchase multiple sets of
        aircraft for whatever is unavailable for the *first* failed package. For
        example, if we extend this to CAS and have no CAS aircraft but enough TARCAP
        aircraft for one round, we'll order CAS for every round but will not order any
        TARCAP aircraft, since we can't know that TARCAP aircraft are needed until we
        attempt to plan the second mission *without returning the first round aircraft*.
        """
        return 1

    def fulfill_mission(self, state: TheaterState) -> bool:
        color = "blue" if state.context.coalition.player.is_blue else "red"
        self.propose_flights()
        fulfiller = PackageFulfiller(
            state.context.coalition,
            state.context.theater,
            state.context.game_db.flights,
            state.context.settings,
        )
        with state.context.tracer.trace(f"{color} {self.flights[0].task} planning"):
            asap = self.asap
            if (
                not state.context.coalition.ato.has_awacs_package
                and FlightType.AEWC in [f.task for f in self.flights]
            ):
                # The first AEW&C of the turn supports the early CAPs.
                asap = True
            self.package = fulfiller.plan_mission(
                ProposedMission(self.target, self.flights, asap=asap),
                self.purchase_multiplier,
                state.context.now,
                state.context.tracer,
            )
        return self.package is not None

    def propose_common_escorts(self) -> None:
        self.propose_flight(FlightType.SEAD_ESCORT, 2, EscortType.Sead)
        # The ESCORT size is a placeholder: PackageFulfiller sizes it to the
        # package (2 fighters per 4 attack aircraft).
        self.propose_flight(FlightType.ESCORT, 2, EscortType.AirToAir)
        self.propose_flight(FlightType.SEAD_SWEEP, 2, EscortType.Sead)

    def iter_iads_ranges(
        self, state: TheaterState, range_type: RangeType
    ) -> Iterator[Union[IadsGroundObject, NavalGroundObject]]:
        target_ranges: list[
            tuple[Union[IadsGroundObject, NavalGroundObject], Distance]
        ] = []
        all_iads: Iterator[Union[IadsGroundObject, NavalGroundObject]] = (
            itertools.chain(state.enemy_air_defenses, state.enemy_ships)
        )
        for target in all_iads:
            distance = meters(target.distance_to(self.target))
            if range_type is RangeType.Detection:
                target_range = target.max_detection_range()
            elif range_type is RangeType.Threat:
                target_range = target.max_threat_range()
            else:
                raise ValueError(f"Unknown RangeType: {range_type}")
            if not target_range:
                continue

            # IADS out of range of our target area will have a positive
            # distance_to_threat and should be pruned. The rest have a decreasing
            # distance_to_threat as overlap increases. The most negative distance has
            # the greatest coverage of the target and should be treated as the highest
            # priority threat.
            distance_to_threat = distance - target_range
            if distance_to_threat > meters(0):
                continue
            target_ranges.append((target, distance_to_threat))

        # TODO: Prioritize IADS by vulnerability?
        target_ranges = sorted(target_ranges, key=operator.itemgetter(1))
        for target, _range in target_ranges:
            yield target

    @staticmethod
    def corrective_factor_for_type(
        target: IadsGroundObject | NavalGroundObject,
    ) -> float:
        return (
            1.0
            if target.task in [GroupTask.LORAD, GroupTask.MERAD]
            else 0.5 if target.task == GroupTask.AAA else 0.9
        )

    def iter_detecting_iads(
        self, state: TheaterState
    ) -> Iterator[Union[IadsGroundObject, NavalGroundObject]]:
        return self.iter_iads_ranges(state, RangeType.Detection)

    def iter_iads_threats(
        self, state: TheaterState
    ) -> Iterator[Union[IadsGroundObject, NavalGroundObject]]:
        return self.iter_iads_ranges(state, RangeType.Threat)

    def target_area_preconditions_met(
        self, state: TheaterState, ignore_iads: bool = False
    ) -> bool:
        """Checks if the target area has been cleared of threats."""
        threatened = False

        # Non-blocking, but analyzed so we can pick detectors worth eliminating.
        for detector in self.iter_detecting_iads(state):
            if detector not in state.detecting_air_defenses:
                state.detecting_air_defenses.append(detector)

        if not ignore_iads:
            for iads_threat in self.iter_iads_threats(state):
                weighted = self._get_weighted_threat_range(iads_threat, state)
                if weighted < meters(0):
                    threatened = True
                if iads_threat not in state.threatening_air_defenses:
                    state.threatening_air_defenses.append(iads_threat)
        return not threatened

    def covering_air_defences(
        self, state: TheaterState
    ) -> list[Union[IadsGroundObject, NavalGroundObject]]:
        """Other live MERAD/LORAD sites and SAM ships that keep the target covered.

        A site covers the target if the target is inside its weighted range (the
        same as the strike checks: aggressiveness margin and corrective factor,
        with only the inner ring of long-range SAMs). The target never covers
        itself.

        Mutual support: when the target's own range also reaches the covering
        site, they protect each other, and only the one nearer to our side counts
        as the outer layer, so a pair or cluster of neighbouring SAMs can still be
        rolled back from the near end. A site whose ring reaches the target but
        not the other way round (a bigger SAM behind it) always protects it.

        Each covering site is flagged as threatening so that DegradeIads knows
        what to roll back next.
        """
        target_distance = (
            distance_from_bases(self.target, state.our_bases)
            if state.our_bases
            else None
        )
        target_reach: Optional[Distance] = None
        if isinstance(
            self.target, (IadsGroundObject, NavalGroundObject)
        ) and is_layer_blocker(self.target):
            target_reach = self._weighted_reach(self.target, state)

        covering: list[Union[IadsGroundObject, NavalGroundObject]] = []
        all_iads: Iterator[Union[IadsGroundObject, NavalGroundObject]] = (
            itertools.chain(state.enemy_air_defenses, state.enemy_ships)
        )
        for site in all_iads:
            if site is self.target or not is_layer_blocker(site):
                continue
            if self._get_weighted_threat_range(site, state) >= meters(0):
                continue
            mutual = (
                target_reach is not None
                and meters(site.distance_to(self.target)) < target_reach
            )
            if (
                mutual
                and target_distance is not None
                and distance_from_bases(site, state.our_bases) >= target_distance
            ):
                # Mutual support, and the target is the nearer of the two.
                continue
            covering.append(site)
            if site not in state.threatening_air_defenses:
                state.threatening_air_defenses.append(site)
        return covering

    def target_in_outer_layer(self, state: TheaterState) -> bool:
        """True if no other live MERAD/LORAD site or SAM ship covers the target."""
        return not self.covering_air_defences(state)

    def _get_weighted_threat_range(
        self,
        iads_threat: Union[IadsGroundObject | NavalGroundObject],
        state: TheaterState,
    ) -> Distance:
        distance = meters(iads_threat.distance_to(self.target))
        return distance - self._weighted_reach(iads_threat, state)

    def _weighted_reach(
        self,
        iads_threat: Union[IadsGroundObject | NavalGroundObject],
        state: TheaterState,
    ) -> Distance:
        """The threat range the planner avoids: threat range (only the inner ring
        of long-range SAMs) x aggressiveness margin x corrective factor."""
        settings = state.context.coalition.game.settings
        margin = 100 - (
            settings.ownfor_autoplanner_aggressiveness
            if state.context.coalition.player.is_blue
            else settings.opfor_autoplanner_aggressiveness
        )
        threat_range = blocking_threat_range(iads_threat.max_threat_range()) * (
            margin / 100
        )
        return threat_range * self.corrective_factor_for_type(iads_threat)

    def get_flight_size(self) -> int:
        settings = self.target.coalition.game.settings
        weights = [
            settings.fpa_2ship_weight,
            settings.fpa_3ship_weight,
            settings.fpa_4ship_weight,
        ]
        return random.choices([2, 3, 4], weights, k=1)[0]
