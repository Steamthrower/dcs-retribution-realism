import logging
import math

from dcs.point import MovingPoint
from dcs.task import (
    AttackGroup,
    EngageGroup,
    Expend,
    OptECMUsing,
    WeaponType as DcsWeaponType,
    OptRestrictAfterburner,
    Task,
)

from game.data.weapons import WeaponType
from game.theater import TheaterGroundObject
from .pydcswaypointbuilder import PydcsWaypointBuilder
from .tossattack import TossAttack, UNGUIDED_EXCEPT_BOMBS, toss_aim_point


class SeadIngressBuilder(PydcsWaypointBuilder):
    lowers_ingress_for_toss = True

    def add_tasks(self, waypoint: MovingPoint) -> None:
        self.register_special_strike_points(self.waypoint.targets)
        self.register_special_ingress_points()

        target = self.package.target
        if not isinstance(target, TheaterGroundObject):
            logging.error(
                "Unexpected target type for SEAD mission: %s",
                target.__class__.__name__,
            )
            return

        # Preemptively use ECM to better avoid getting swatted.
        ecm_option = OptECMUsing(value=OptECMUsing.Values.UseIfDetectedLockByRadar)
        waypoint.tasks.append(ecm_option)

        # Avoid having AI burn all of its fuel while loitering until next weapon release
        burn_restrict = OptRestrictAfterburner(True)
        waypoint.tasks.append(burn_restrict)

        # Toss: the unguided bomb run becomes one Toss Attack on the site's most
        # important radar, after the guided weapons. Rockets keep their normal attack.
        toss = self.should_toss()
        rocket_tasks: list[Task] = []

        for group in target.groups:
            miz_group = self.mission.find_group(group.group_name)
            if miz_group is None:
                logging.error(
                    f"Could not find group for SEAD mission {group.group_name}"
                )
                continue

            # Use decoys first
            attack_task = AttackGroup(
                miz_group.id,
                weapon_type=DcsWeaponType.Decoy,
                group_attack=True,
                expend=Expend.All,
                altitude=round(waypoint.alt * 1.5),  # 50% increase to force a climb
            )
            waypoint.tasks.append(attack_task)

            attack_task = AttackGroup(
                miz_group.id,
                weapon_type=DcsWeaponType.ARM,
                expend=Expend.All,
                altitude=waypoint.alt,
                group_attack=True,
            )
            waypoint.tasks.append(attack_task)

            attack_task = AttackGroup(
                miz_group.id,
                weapon_type=DcsWeaponType.ASM,
                expend=Expend.All,
                altitude=waypoint.alt,
                group_attack=True,
            )
            waypoint.tasks.append(attack_task)

            attack_task = AttackGroup(
                miz_group.id,
                weapon_type=DcsWeaponType.GuidedBombs,
                expend=Expend.All,
                altitude=waypoint.alt,
                group_attack=True,
            )
            waypoint.tasks.append(attack_task)

            dir = target.position.heading_between_point(waypoint.position)

            attack_task = AttackGroup(
                miz_group.id,
                weapon_type=DcsWeaponType.Unguided,
                attack_limit=1,
                expend=Expend.All,
                direction=math.radians(dir),
                altitude=waypoint.alt,
            )
            if toss:
                # Rockets and guns keep their normal attack; bombs are tossed.
                attack_task.params["weaponType"] = UNGUIDED_EXCEPT_BOMBS
                rocket_tasks.append(attack_task)
            else:
                waypoint.tasks.append(attack_task)

        if toss:
            waypoint.tasks.append(TossAttack(toss_aim_point(target)))
            waypoint.tasks.extend(rocket_tasks)

        burn_free = OptRestrictAfterburner(False)
        waypoint.tasks.append(burn_free)
