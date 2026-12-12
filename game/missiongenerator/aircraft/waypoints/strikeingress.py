import copy
from typing import Optional, Union

from dcs import Point
from dcs.planes import B_17G, B_52H, Tu_22M3, B_1B, F_15ESE
from dcs.point import MovingPoint
from dcs.task import Bombing, Expend, OptFormation, WeaponType, CarpetBombing

from game.utils import mach, meters
from .pydcswaypointbuilder import PydcsWaypointBuilder
from .tossattack import TossAttack


class StrikeIngressBuilder(PydcsWaypointBuilder):
    lowers_ingress_for_toss = True

    _special_wpts_injected: bool = False

    def add_tasks(self, waypoint: MovingPoint) -> None:
        bomber = self.group.units[0].unit_type in [B_17G, Tu_22M3]
        bomber_guided = self.group.units[0].unit_type in [B_1B, B_52H]
        if bomber_guided or not bomber:
            waypoint.tasks.append(OptFormation.finger_four_open())
            self.add_strike_tasks(waypoint, WeaponType.ASM)
            waypoint.tasks.append(OptFormation.trail_open())
            self.add_strike_tasks(waypoint, WeaponType.GuidedBombs)

        if self.should_toss():
            self.add_toss_tasks(waypoint)
        else:
            waypoint.tasks.append(OptFormation.ww2_bomber_element_close())
            self.add_bombing_tasks(waypoint)
        waypoint.tasks.append(OptFormation.finger_four_open())
        self.register_special_ingress_points()

    def add_toss_tasks(self, waypoint: MovingPoint) -> None:
        """Toss the unguided bombs at each target building instead of overflying.

        The bombs are shared out between targets the same way as strike bombing.
        """
        targets = self.waypoint.targets
        if not targets:
            return
        single = len(targets) == 1
        expend = Expend.All if single else self.expend_per_target() or Expend.Auto
        for target in targets:
            waypoint.tasks.append(
                TossAttack(target.position, expend=expend, group_attack=single)
            )

    def expend_per_target(self, bomber: bool = False) -> Optional[Expend]:
        """How much of its load each aircraft drops per target, when there are
        several targets. None means let DCS decide (Auto)."""
        ratio = len(self.group.units) / len(self.waypoint.targets)
        if ratio >= 1:
            # #AC >= #TGTs => each AC drops entire payload per TGT
            return Expend.All
        if 1 > ratio >= 0.5:
            # 2 * #AC >= #TGTs => each AC drops half payload per TGT
            return Expend.Half
        if 0.5 > ratio >= 0.25:
            # 4 * #AC >= #TGTs => each AC drops quarter payload per TGT
            return Expend.Quarter
        if 0.25 > ratio >= (1.0 / 6) and bomber:
            # 4 * #AC < #TGTs & bomber => each AC drops 4 bombs per TGT
            return Expend.Four
        if bomber:
            # 6 * #AC < #TGTs & bomber => each AC drops 2 bombs per TGT
            return Expend.Two
        return None

    def add_bombing_tasks(self, waypoint: MovingPoint) -> None:
        targets = self.waypoint.targets
        if not targets:
            return

        center: Point = copy.copy(targets[0].position)
        for target in targets[1:]:
            center += target.position
        center /= len(targets)
        avg_spacing = 0.0
        for t in targets:
            avg_spacing += center.distance_to_point(t.position)
        avg_spacing /= len(targets)
        bombing: Union[CarpetBombing, Bombing]
        if self.group.task == "Ground Attack":
            bombing = CarpetBombing(
                center,
                weapon_type=WeaponType.Bombs,
                expend=Expend.All,
                carpet_length=avg_spacing,
                altitude=waypoint.alt,
            )
        else:
            bombing = Bombing(
                center,
                weapon_type=WeaponType.Bombs,
                expend=Expend.All,
                group_attack=True,
                altitude=waypoint.alt,
            )
        waypoint.tasks.append(bombing)

    def add_strike_tasks(
        self, waypoint: MovingPoint, weapon_type: WeaponType = WeaponType.Auto
    ) -> None:
        bomber = self.group.units[0].unit_type in [B_1B, B_52H]
        for target in self.waypoint.targets:
            bombing = Bombing(target.position, weapon_type=weapon_type)
            # If there is only one target, drop all ordnance in one pass with group attack.
            if len(self.waypoint.targets) == 1:
                bombing.params["expend"] = Expend.All.value
                bombing.params["groupAttack"] = True
            elif (expend := self.expend_per_target(bomber)) is not None:
                bombing.params["expend"] = expend.value
            # else => Auto QTY

            waypoint.tasks.append(bombing)

            waypoint.speed = mach(0.85, meters(waypoint.alt)).meters_per_second

        # Register special waypoints
        if not self._special_wpts_injected:
            self.register_special_strike_points(self.waypoint.targets)
            if self.flight.unit_type.dcs_unit_type == F_15ESE:
                self.register_special_strike_points(self.flight.custom_targets, 2)
            self._special_wpts_injected = True
