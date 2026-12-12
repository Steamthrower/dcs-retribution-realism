import logging
import math

from dcs.point import MovingPoint
from dcs.task import AttackGroup, OptECMUsing, WeaponType, Expend, Task

from game.theater import TheaterGroundObject
from .pydcswaypointbuilder import PydcsWaypointBuilder
from .tossattack import TossAttack, UNGUIDED_EXCEPT_BOMBS, toss_aim_point


class DeadIngressBuilder(PydcsWaypointBuilder):
    lowers_ingress_for_toss = True

    def add_tasks(self, waypoint: MovingPoint) -> None:
        self.register_special_strike_points(self.waypoint.targets)
        self.register_special_ingress_points()

        target = self.package.target
        if not isinstance(target, TheaterGroundObject):
            logging.error(
                "Unexpected target type for DEAD mission: %s",
                target.__class__.__name__,
            )
            return

        # Preemptively use ECM to better avoid getting swatted.
        ecm_option = OptECMUsing(value=OptECMUsing.Values.UseIfDetectedLockByRadar)
        waypoint.tasks.append(ecm_option)

        # Toss: the unguided bomb run becomes one Toss Attack on the site's most
        # important radar, after the guided weapons. Rockets keep their normal attack.
        toss = self.should_toss()
        rocket_tasks: list[Task] = []

        for group in target.groups:
            miz_group = self.mission.find_group(group.group_name)
            if miz_group is None:
                logging.error(
                    f"Could not find group for DEAD mission {group.group_name}"
                )
                continue

            task = AttackGroup(
                miz_group.id,
                weapon_type=WeaponType.ARM,
                expend=Expend.All,
                altitude=waypoint.alt,
                group_attack=True,
            )
            waypoint.tasks.append(task)

            task = AttackGroup(
                miz_group.id,
                weapon_type=WeaponType.ASM,
                expend=Expend.All,
                altitude=waypoint.alt,
                group_attack=True,
            )
            waypoint.tasks.append(task)

            task = AttackGroup(
                miz_group.id,
                weapon_type=WeaponType.GuidedBombs,
                altitude=waypoint.alt,
            )
            waypoint.tasks.append(task)

            dir = target.position.heading_between_point(waypoint.position)

            task = AttackGroup(
                miz_group.id,
                weapon_type=WeaponType.Unguided,
                attack_limit=1,
                expend=Expend.All,
                direction=math.radians(dir),
                altitude=waypoint.alt,
            )
            task.params["altitudeEnabled"] = False
            if toss:
                # Rockets and guns keep their normal attack; bombs are tossed.
                task.params["weaponType"] = UNGUIDED_EXCEPT_BOMBS
                rocket_tasks.append(task)
            else:
                waypoint.tasks.append(task)

        if toss:
            waypoint.tasks.append(TossAttack(toss_aim_point(target)))
            waypoint.tasks.extend(rocket_tasks)
