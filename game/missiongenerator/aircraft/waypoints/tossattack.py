"""The DCS "Toss Attack" waypoint action, which pydcs doesn't have yet.

Read from the DCS 2.9.33 Mission Editor (MissionEditor/modules/me_action_db.lua and
me_action_param_panels.lua): task id "TossAttack", aimed at a point on the ground like
the normal "Bombing" task.
"""

from __future__ import annotations

from typing import Any, Optional

from dcs.mapping import Vector2
from dcs.task import Expend, Task, WeaponType, tasks_map

from game.data.units import ANTI_AIR_UNIT_CLASSES, UnitClass
from game.theater import TheaterGroundObject, TheaterUnit

#: DCS group tasks whose Mission Editor action list includes Toss Attack. Other
#: tasks (Anti-ship Strike, Runway Attack, ...) keep their normal bombing.
TOSS_DCS_TASKS = {"SEAD", "CAS", "Ground Attack", "Pinpoint Strike", "AFAC"}

#: Iron bombs and cluster bombs: unguided bombs, without illumination bombs or rockets.
TOSS_WEAPON_FLAGS = WeaponType.IronBombs.value | WeaponType.ClusterBombs.value

#: What a normal "Unguided" attack still uses once its bombs are tossed instead:
#: rockets and guns.
UNGUIDED_EXCEPT_BOMBS = WeaponType.Unguided.value & ~WeaponType.Bombs.value

#: Built-in values, picked for Cold War fast jets such as the F-4E and Su-24M.
TOSS_ANGLE_DEGREES = 45
#: The loft run-in, from the ingress point to the pull-up: 200 ft above ground
#: (DCS's toss task takes metres AGL; the route before it is 1,000 ft) at 600 kt.
#: 200 ft reached 45° and hit at 505 kt and at 600 kt (also with the 350 ft
#: route), with hits from about 6 nm; 100 and 150 ft gave low, early releases.
#: 700 kt was tried: loaded F-4Es top out around 610-618 kt down low. Tried and dropped: Mach 1
#: (a loaded F-4E can't reach it down low and the bombs fell miles short), 50 ft
#: (shallow ~23° loft, released about 500 ft up and short) and 500 ft (seen and
#: shot down by the SAMs). DCS releases as soon as its sight says the bombs
#: will reach the target, whatever the angle, so a pull-up that starts too close
#: gives a shallow toss.
TOSS_RUN_IN_ALTITUDE_FEET = 200
TOSS_RUN_IN_ALTITUDE_METERS = round(TOSS_RUN_IN_ALTITUDE_FEET * 0.3048)
TOSS_RUN_IN_SPEED_MPS = round(600 * 1852 / 3600)  # 600 kt

#: Air-defence radars to aim at, most important first.
AIM_PRIORITY = [
    UnitClass.SEARCH_TRACK_RADAR,
    UnitClass.TRACK_RADAR,
    UnitClass.SEARCH_RADAR,
]


class TossAttack(Task):
    Id = "TossAttack"

    def __init__(
        self,
        position: Vector2 = Vector2(0, 0),
        expend: Expend = Expend.All,
        group_attack: bool = True,
        desired_angle: int = TOSS_ANGLE_DEGREES,
        altitude: int = TOSS_RUN_IN_ALTITUDE_METERS,
        speed: float = TOSS_RUN_IN_SPEED_MPS,
    ) -> None:
        super().__init__(self.Id)
        self.params = {
            "x": position.x,
            "y": position.y,
            "weaponType": TOSS_WEAPON_FLAGS,
            "expend": expend.value,
            "attackQty": 1,
            "attackQtyLimit": False,
            "groupAttack": group_attack,
            "desiredAngle": desired_angle,
            "timing": 0,
            "altitudeEnabled": True,
            "altitude": altitude,
            "speed": speed,
            "speedEdited": True,
            "directionEnabled": False,
            "direction": 0,
            "attackType": "Toss",
        }


# Let pydcs read the task back if it ever loads a mission Retribution generated.
tasks_map.setdefault(TossAttack.Id, TossAttack)


def _unit_class(unit: TheaterUnit) -> Optional[UnitClass]:
    unit_type: Any = unit.unit_type
    if unit_type is None:
        return None
    return unit_type.unit_class


def toss_aim_point(target: TheaterGroundObject) -> Vector2:
    """Where to toss at an air-defence site: one point for the whole site.

    The first alive search-and-track radar, else track radar, else search radar.
    Failing those, the first alive air-defence unit (launcher, gun, ...), then any
    alive unit, then the site's centre.
    """
    alive = [unit for group in target.groups for unit in group.units if unit.alive]
    for unit_class in AIM_PRIORITY:
        for unit in alive:
            if _unit_class(unit) is unit_class:
                return unit.position
    for unit in alive:
        if _unit_class(unit) in ANTI_AIR_UNIT_CLASSES:
            return unit.position
    if alive:
        return alive[0].position
    return target.position
