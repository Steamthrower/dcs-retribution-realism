from __future__ import annotations

import random
from abc import ABC
from typing import Any, TYPE_CHECKING, TypeVar

from dcs import Point
from shapely.geometry import Point as ShapelyPoint

from game.samleash import (
    distance_outside_rings,
    enemy_leash_rings,
    pull_back_racetrack,
    sam_leash_enabled,
    sweep_stop_rings,
)
from game.utils import Distance, Heading, meters, nautical_miles
from .flightplan import FlightPlan
from .patrolling import PatrollingLayout
from ..closestairfields import ObjectiveDistanceCache
from ..flightplans.ibuilder import IBuilder
from ..flightplans.planningerror import PlanningError

if TYPE_CHECKING:
    from game.theater import MissionTarget

FlightPlanT = TypeVar("FlightPlanT", bound=FlightPlan[Any])
LayoutT = TypeVar("LayoutT", bound=PatrollingLayout)


class CapBuilder(IBuilder[FlightPlanT, LayoutT], ABC):
    def _barcap_distance_to_threat(self, position: ShapelyPoint) -> Distance:
        """Gap from the BARCAP's objective to the nearest enemy threat.

        With the SAM leash on, air defences count by their leash rings (the SA-5
        by its 40% ring, the rest by threat range, all plus the margin) so CAP
        placement matches the rings fighters are turned away at. Enemy airbase
        threat zones count as before.
        """
        if not sam_leash_enabled(self.coalition.game.settings):
            return meters(position.distance(self.threat_zones.all))
        gaps: list[Distance] = []
        if not self.threat_zones.airbases.is_empty:
            gaps.append(meters(position.distance(self.threat_zones.airbases)))
        ring_gap = distance_outside_rings(
            [self.package.target.position], enemy_leash_rings(self.coalition)
        )
        if ring_gap is not None:
            gaps.append(ring_gap)
        if not gaps:
            return meters(position.distance(self.threat_zones.all))
        return min(gaps)

    def cap_racetrack_for_objective(
        self, location: MissionTarget, barcap: bool
    ) -> tuple[Point, Point]:
        closest_cache = ObjectiveDistanceCache.get_closest_airfields(location)
        for airfield in closest_cache.operational_airfields:
            # If the mission is a BARCAP of an enemy airfield, find the *next*
            # closest enemy airfield.
            if airfield == self.package.target:
                continue
            if airfield.captured != self.is_player:
                closest_airfield = airfield
                break
        else:
            for airfield in closest_cache.closest_airfields:
                if airfield.captured != self.is_player:
                    closest_airfield = airfield
                    break
            else:
                raise PlanningError("Could not find any enemy airfields")

        heading = Heading.from_degrees(
            location.position.heading_between_point(closest_airfield.position)
        )

        position = ShapelyPoint(
            self.package.target.position.x, self.package.target.position.y
        )

        if barcap:
            # BARCAPs should remain far enough back from the enemy that their
            # commit range does not enter the enemy's threat zone. Include a 5nm
            # buffer.
            distance_to_no_fly = (
                self._barcap_distance_to_threat(position)
                - self.doctrine.cap_engagement_range
                - nautical_miles(5)
            )
            max_track_length = self.doctrine.cap_max_track_length
        else:
            # Other race tracks (TARCAPs, currently) just try to keep some
            # distance from the nearest enemy airbase, but since they are by
            # definition in enemy territory they can't avoid the threat zone
            # without being useless.
            min_distance_from_enemy = nautical_miles(
                self.coalition.game.settings.tarcap_threat_buffer_min_distance
            )
            distance_to_airfield = meters(
                closest_airfield.position.distance_to_point(
                    self.package.target.position
                )
            )
            distance_to_no_fly = distance_to_airfield - min_distance_from_enemy

            # TARCAPs fly short racetracks because they need to react faster.
            max_track_length = self.doctrine.cap_min_track_length + 0.3 * (
                self.doctrine.cap_max_track_length - self.doctrine.cap_min_track_length
            )

        min_cap_distance = min(
            self.doctrine.cap_min_distance_from_cp, distance_to_no_fly
        )
        max_cap_distance = min(
            self.doctrine.cap_max_distance_from_cp, distance_to_no_fly
        )

        end = location.position.point_from_heading(
            heading.degrees,
            random.randint(int(min_cap_distance.meters), int(max_cap_distance.meters)),
        )

        track_length = random.randint(
            int(self.doctrine.cap_min_track_length.meters),
            int(max_track_length.meters),
        )
        start = end.point_from_heading(heading.opposite.degrees, track_length)
        if not barcap and sam_leash_enabled(self.coalition.game.settings):
            # Out of medium and long-range SAM cover where possible, otherwise the
            # flight's job pulls it into rings the mission script sends it out of.
            start, end = pull_back_racetrack(
                start, end, sweep_stop_rings(self.coalition)
            )
        return start, end
