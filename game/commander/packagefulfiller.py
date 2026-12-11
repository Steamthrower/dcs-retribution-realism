from __future__ import annotations

import logging
import math
from collections import defaultdict
from datetime import datetime
from typing import Dict, Iterable, Optional, Set, TYPE_CHECKING

from game.ato.airtaaskingorder import AirTaskingOrder
from game.ato.closestairfields import ObjectiveDistanceCache
from game.ato.flighttype import FlightType
from game.ato.package import Package
from game.commander.missionproposals import EscortType, ProposedFlight, ProposedMission
from game.commander.packagebuilder import PackageBuilder
from game.data.doctrine import Doctrine
from game.db import Database
from game.munitions.fitting import SEAD_TASKS, sead_blocked
from game.procurement import AircraftProcurementRequest
from game.profiling import MultiEventTracer
from game.settings import Settings
from game.squadrons import AirWing
from game.theater import ConflictTheater
from game.threatzones import ThreatZones

if TYPE_CHECKING:
    from game.ato import Flight
    from game.coalition import Coalition


#: Fighter and support flights. Every other flight in a package (attack, SEAD,
#: SEAD escort, SEAD sweep...) needs fighter cover and counts when sizing the
#: package's air-to-air escort.
NON_ATTACK_TASKS = frozenset(
    {
        FlightType.ESCORT,
        FlightType.TARCAP,
        FlightType.BARCAP,
        FlightType.SWEEP,
        FlightType.INTERCEPTION,
        FlightType.REFUELING,
        FlightType.AEWC,
    }
)

#: A DCS flight holds at most four aircraft.
MAX_ESCORT_FLIGHT_SIZE = 4

#: The smallest air-to-air escort worth sending.
MIN_ESCORT_AIRCRAFT = 2


def escort_aircraft_needed(attack_aircraft: int) -> int:
    """Air-to-air escort aircraft for a package: 2 per 4 attackers, at least 2."""
    return max(MIN_ESCORT_AIRCRAFT, 2 * math.ceil(attack_aircraft / 4))


def escort_flight_sizes(aircraft: int) -> list[int]:
    """Splits an escort into flights of at most four (6 -> [4, 2])."""
    sizes = []
    while aircraft > 0:
        size = min(MAX_ESCORT_FLIGHT_SIZE, aircraft)
        sizes.append(size)
        aircraft -= size
    return sizes


def attack_aircraft_count(package: Package) -> int:
    """Aircraft in the package that need fighter cover (all but fighters,
    tankers and AEW&C)."""
    return sum(
        f.count for f in package.flights if f.flight_type not in NON_ATTACK_TASKS
    )


class PackageFulfiller:
    """Responsible for package aircraft allocation and flight plan layout."""

    def __init__(
        self,
        coalition: Coalition,
        theater: ConflictTheater,
        flight_db: Database[Flight],
        settings: Settings,
    ) -> None:
        self.coalition = coalition
        self.theater = theater
        self.flight_db = flight_db
        self.player_missions_asap = settings.auto_ato_player_missions_asap
        self.default_start_type = settings.default_start_type

    @property
    def is_player(self) -> bool:
        if self.coalition.player.is_blue:
            return True
        return False

    @property
    def ato(self) -> AirTaskingOrder:
        return self.coalition.ato

    @property
    def air_wing(self) -> AirWing:
        return self.coalition.air_wing

    @property
    def doctrine(self) -> Doctrine:
        return self.coalition.doctrine

    @property
    def threat_zones(self) -> ThreatZones:
        return self.coalition.opponent.threat_zone

    def add_procurement_request(self, request: AircraftProcurementRequest) -> None:
        self.coalition.add_procurement_request(request)

    def without_sead_if_out_of_arms(
        self, mission: ProposedMission
    ) -> Optional[ProposedMission]:
        """Drop SEAD flights when the player has no anti-radiation missiles left.

        SEAD never falls back to bombs. A package that wanted a SEAD escort or
        sweep goes ahead without one, the same as when no squadron can fly SEAD;
        a package with nothing but SEAD isn't planned (None).
        """
        if not self.is_player or not any(f.task in SEAD_TASKS for f in mission.flights):
            return mission
        if not sead_blocked(self.coalition.game):
            return mission
        flights = [f for f in mission.flights if f.task not in SEAD_TASKS]
        if not any(f.escort_type is None for f in flights):
            logging.info(
                f"Blue: no anti-radiation missiles left, not planning SEAD for "
                f"{mission.location.name}"
            )
            return None
        return ProposedMission(mission.location, flights, asap=mission.asap)

    def air_wing_can_plan(self, mission_type: FlightType) -> bool:
        """Returns True if it is possible for the air wing to plan this mission type.

        Not all mission types can be fulfilled by all air wings. Many factions do not
        have AEW&C aircraft, so they will never be able to plan those missions. It's
        also possible for the player to exclude mission types from their squadron
        designs.
        """
        return self.air_wing.can_auto_plan(mission_type)

    def plan_flight(
        self,
        mission: ProposedMission,
        flight: ProposedFlight,
        builder: PackageBuilder,
        missing_types: Set[FlightType],
        purchase_multiplier: int,
        ignore_range: bool = False,
    ) -> None:
        target = mission.location
        pf = builder.package.primary_flight
        if (
            pf
            and pf.flight_type in [FlightType.AEWC, FlightType.REFUELING]
            and flight.task is FlightType.ESCORT
        ):
            target = pf.departure
        if not builder.plan_flight(flight, ignore_range):
            heli = pf.is_helo if pf else False
            missing_types.add(flight.task)
            purchase_order = AircraftProcurementRequest(
                near=target,
                task_capability=flight.task,
                number=flight.num_aircraft * purchase_multiplier,
                heli=heli,
            )
            # Reserves are planned for critical missions, so prioritize those orders
            # over aircraft needed for non-critical missions.
            self.add_procurement_request(purchase_order)

    def scrub_mission_missing_aircraft(
        self,
        mission: ProposedMission,
        builder: PackageBuilder,
        missing_types: Set[FlightType],
        not_attempted: Iterable[ProposedFlight],
        purchase_multiplier: int,
    ) -> None:
        # Try to plan the rest of the mission just so we can count the missing
        # types to buy.
        for flight in not_attempted:
            self.plan_flight(
                mission, flight, builder, missing_types, purchase_multiplier
            )

        missing_types_str = ", ".join(sorted([t.name for t in missing_types]))
        builder.release_planned_aircraft()
        color = "Blue" if self.is_player else "Red"
        logging.debug(
            f"{color}: not enough aircraft in range for {mission.location.name} "
            f"capable of: {missing_types_str}"
        )

    def check_needed_escorts(
        self, builder: PackageBuilder, check_air_threats: bool = False
    ) -> Dict[EscortType, bool]:
        """Which escort types the package's route needs.

        Air-to-air escorts are planned for every attack package regardless of
        threat (see plan_air_to_air_escorts), so the enemy air threat is only
        checked when asked for (helicopter air assaults).
        """
        threats = defaultdict(bool)
        for flight in builder.package.flights:
            if (
                check_air_threats
                and self.threat_zones.waypoints_threatened_by_aircraft(
                    flight.flight_plan.escorted_waypoints()
                )
            ):
                threats[EscortType.AirToAir] = True
            if self.threat_zones.waypoints_threatened_by_radar_sam(
                list(flight.flight_plan.escorted_waypoints())
            ):
                threats[EscortType.Sead] = True
        return threats

    def can_plan_escort(self, escort: ProposedFlight) -> bool:
        type = escort.escort_type
        if type == EscortType.AirToAir:
            return self.air_wing_can_plan(escort.task)
        elif type == EscortType.Sead:
            for task in [
                FlightType.SEAD,
                FlightType.SEAD_ESCORT,
                FlightType.SEAD_SWEEP,
            ]:
                if self.air_wing_can_plan(task):
                    return True
        elif type == EscortType.Refuel:
            return self.air_wing_can_plan(FlightType.REFUELING)
        return False

    def plan_air_to_air_escorts(
        self,
        mission: ProposedMission,
        task: FlightType,
        builder: PackageBuilder,
        purchase_multiplier: int,
    ) -> int:
        """Plans the package's fighter escort (ESCORT, or TARCAP for CAS).

        Always planned, whatever the threat: 2 fighters per 4 attack aircraft
        (at least 2), split into flights of up to four. When fewer fighters are
        free, as many as are free are planned (each flight shrinks down to a
        2-ship), and the package flies with what it got rather than being
        scrubbed. The shortfall is ordered so the AI buys more fighters.

        Returns the number of escort aircraft planned.
        """
        color = "Blue" if self.is_player else "Red"
        if not self.air_wing_can_plan(task):
            # No squadron can ever fly this task, so there's nothing to buy for.
            logging.info(
                f"{color}: no squadron can fly {task.value} for "
                f"{mission.location.name}, planning without escort"
            )
            return 0

        wanted = escort_aircraft_needed(attack_aircraft_count(builder.package))
        planned = 0
        for size in escort_flight_sizes(wanted):
            got = self._plan_largest_escort_flight(task, size, builder)
            if not got:
                break
            planned += got

        shortfall = wanted - planned
        if shortfall > 0:
            pf = builder.package.primary_flight
            logging.info(
                f"{color}: no escort fighters available for {shortfall} of "
                f"{wanted} {task.value} aircraft for {mission.location.name}"
                + (", planning without escort" if not planned else "")
            )
            self.add_procurement_request(
                AircraftProcurementRequest(
                    near=mission.location,
                    task_capability=task,
                    number=shortfall * purchase_multiplier,
                    heli=pf.is_helo if pf else False,
                )
            )
        return planned

    @staticmethod
    def _plan_largest_escort_flight(
        task: FlightType, size: int, builder: PackageBuilder
    ) -> int:
        """Plans one escort flight of up to `size`, shrinking to a 2-ship if
        needed. Returns the flight's size, or 0 if none could be planned."""
        for count in range(size, MIN_ESCORT_AIRCRAFT - 1, -1):
            flight = ProposedFlight(task, count, EscortType.AirToAir)
            if builder.plan_flight(flight, ignore_range=False):
                return count
        return 0

    def plan_mission(
        self,
        mission: ProposedMission,
        purchase_multiplier: int,
        now: datetime,
        tracer: MultiEventTracer,
        ignore_range: bool = False,
    ) -> Optional[Package]:
        """Allocates aircraft for a proposed mission and adds it to the ATO."""
        fitted_mission = self.without_sead_if_out_of_arms(mission)
        if fitted_mission is None:
            return None
        mission = fitted_mission
        builder = PackageBuilder(
            mission.location,
            ObjectiveDistanceCache.get_closest_airfields(mission.location),
            self.air_wing,
            self.coalition.laser_code_registry,
            self.flight_db,
            self.is_player,
            self.default_start_type,
            mission.asap,
        )

        # Attempt to plan all the main elements of the mission first. Escorts
        # will be planned separately so we can prune escorts for packages that
        # are not expected to encounter that type of threat.
        missing_types: Set[FlightType] = set()
        escorts = []
        for proposed_flight in mission.flights:
            if proposed_flight.escort_type is not None:
                # Escorts are planned after the primary elements of the package.
                # If the package does not need escorts they may be pruned.
                escorts.append(proposed_flight)
                continue
            if not self.air_wing_can_plan(proposed_flight.task):
                # This air wing can never plan this mission type because they do not
                # have compatible aircraft or squadrons. Skip fulfillment so that we
                # don't place the purchase request.
                missing_types.add(proposed_flight.task)
                break
            with tracer.trace("Flight planning"):
                self.plan_flight(
                    mission,
                    proposed_flight,
                    builder,
                    missing_types,
                    purchase_multiplier,
                    ignore_range,
                )

        if missing_types:
            self.scrub_mission_missing_aircraft(
                mission, builder, missing_types, escorts, purchase_multiplier
            )
            return None

        if not builder.package.flights:
            # The non-escort part of this mission is unplannable by this faction. Scrub
            # the mission and do not attempt planning escorts because there's no reason
            # to buy them because this mission will never be planned.
            return None

        # Create flight plans for the main flights of the package so we can
        # determine threats. This is done *after* creating all of the flights
        # rather than as each flight is added because the flight plan for
        # flights that will rendezvous with their package will be affected by
        # the other flights in the package. Escorts will not be able to
        # contribute to this.
        for flight in builder.package.flights:
            with tracer.trace("Flight plan population"):
                flight.recreate_flight_plan()

        # Helicopter air assaults keep the old rule: a fighter escort only when the
        # route is threatened by enemy aircraft. Every other package always gets
        # one, sized to the package (all its air-to-air escorts are planned as one)
        # once every other flight is in, so the SEAD flights count too.
        air_assault = any(f.task is FlightType.AIR_ASSAULT for f in mission.flights)
        needed_escorts = self.check_needed_escorts(
            builder, check_air_threats=air_assault
        )
        fighter_escort_task: Optional[FlightType] = None
        for escort in escorts:
            # This list was generated from the not None set, so this should be
            # impossible.
            assert escort.escort_type is not None
            if escort.escort_type is EscortType.AirToAir and not air_assault:
                if fighter_escort_task is None:
                    fighter_escort_task = escort.task
                continue
            if needed_escorts[escort.escort_type] and self.can_plan_escort(escort):
                with tracer.trace("Flight planning"):
                    self.plan_flight(
                        mission, escort, builder, missing_types, purchase_multiplier
                    )

        # Check again for unavailable aircraft. If a SEAD escort (or an air
        # assault's escort) was required and none were found, scrub the mission.
        # Air-to-air escorts never scrub it.
        if missing_types:
            self.scrub_mission_missing_aircraft(
                mission, builder, missing_types, escorts, purchase_multiplier
            )
            return None

        if fighter_escort_task is not None:
            with tracer.trace("Flight planning"):
                self.plan_air_to_air_escorts(
                    mission, fighter_escort_task, builder, purchase_multiplier
                )

        package = builder.build()
        # Add flight plans for escorts.
        for flight in package.flights:
            if not flight.flight_plan.waypoints:
                with tracer.trace("Flight plan population"):
                    flight.recreate_flight_plan()

        if package.has_players and self.player_missions_asap:
            package.auto_asap = True
            package.set_tot_asap(now)

        return package
