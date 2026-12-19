import logging

from dcs.point import MovingPoint
from dcs.task import EngageTargets, OptFormation, Targets, OptROE

from game.ato.flightplans.sweep import SweepFlightPlan
from game.samleash import engage_range_for_flight, sam_leash_enabled
from game.utils import nautical_miles
from .pydcswaypointbuilder import PydcsWaypointBuilder

#: Default sweep commit range before the SAM leash shortens it.
SWEEP_ENGAGE_RANGE_NM = 50


def sweep_roe(leash_on: bool) -> int:
    """Sweep ROE: Only Designated with the SAM leash on (like CAPs, so the
    engage range limits what they chase), otherwise Priority Designated."""
    if leash_on:
        return OptROE.Values.OpenFire
    return OptROE.Values.OpenFireWeaponFree


class SweepIngressBuilder(PydcsWaypointBuilder):
    def add_tasks(self, waypoint: MovingPoint) -> None:
        self.register_special_ingress_points()
        if self.flight.count < 4:
            waypoint.tasks.append(OptFormation.line_abreast_open())
        else:
            waypoint.tasks.append(OptFormation.spread_four_open())

        leash_on = sam_leash_enabled(self.flight.coalition.game.settings)
        waypoint.tasks.append(OptROE(value=sweep_roe(leash_on)))

        if not isinstance(self.flight.flight_plan, SweepFlightPlan):
            flight_plan_type = self.flight.flight_plan.__class__.__name__
            logging.error(
                f"Cannot create sweep for {self.flight} because "
                f"{flight_plan_type} is not a sweep flight plan."
            )
            return

        # 50 NM, shortened when the sweep line runs near enemy SAM cover.
        layout = self.flight.flight_plan.layout
        engage_range = engage_range_for_flight(
            self.flight,
            nautical_miles(SWEEP_ENGAGE_RANGE_NM),
            [layout.sweep_start.position, layout.sweep_end.position],
        )
        waypoint.tasks.append(
            EngageTargets(
                max_distance=int(engage_range.meters),
                targets=[
                    Targets.All.Air.Planes.Fighters,
                    Targets.All.Air.Planes.MultiroleFighters,
                ],
            )
        )
