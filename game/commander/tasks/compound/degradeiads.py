from collections.abc import Iterator
from typing import Union

from game.commander.objectivefinder import distance_from_bases
from game.commander.tasks.packageplanningtask import LAYER_TASKS, is_layer_blocker
from game.commander.tasks.primitive.antiship import PlanAntiShip
from game.commander.tasks.primitive.dead import PlanDead
from game.commander.theaterstate import MAX_DEAD_PACKAGES_PER_TURN, TheaterState
from game.htn import CompoundTask, Method
from game.theater.theatergroundobject import IadsGroundObject, NavalGroundObject

AirDefence = Union[IadsGroundObject, NavalGroundObject]


class DegradeIads(CompoundTask[TheaterState]):
    """Rolls back the enemy IADS from the edge nearest our side.

    Candidates are tried nearest to our bases first, in three tiers:

    1. MERAD/LORAD sites, and air-defence ships other missions found in the way;
    2. other air defences other missions found in the way (SHORAD, AAA);
    3. early-warning radars and other detectors other missions found.

    PlanDead/PlanAntiShip only accept a target in the outer layer (no other live
    MERAD/LORAD site or SAM ship covers it), so as the outer sites die, the next
    layer becomes eligible on later turns. At most MAX_DEAD_PACKAGES_PER_TURN
    are planned per turn.
    """

    def each_valid_method(self, state: TheaterState) -> Iterator[Method[TheaterState]]:
        if state.iads_packages_planned >= MAX_DEAD_PACKAGES_PER_TURN:
            return
        for target in self.candidates(state):
            yield [self.plan_against(target)]

    @staticmethod
    def candidates(state: TheaterState) -> list[AirDefence]:
        layers: list[AirDefence] = [
            tgo for tgo in state.enemy_air_defenses if tgo.task in LAYER_TASKS
        ]
        layers.extend(
            t
            for t in state.threatening_air_defenses
            if isinstance(t, NavalGroundObject) and is_layer_blocker(t)
        )
        others: list[AirDefence] = list(state.threatening_air_defenses)
        detectors: list[AirDefence] = list(state.detecting_air_defenses)

        ordered: list[AirDefence] = []
        for tier in (layers, others, detectors):
            for target in sorted(
                tier, key=lambda t: distance_from_bases(t, state.our_bases)
            ):
                if target not in ordered:
                    ordered.append(target)
        return ordered

    @staticmethod
    def plan_against(target: AirDefence) -> Union[PlanDead, PlanAntiShip]:
        if isinstance(target, IadsGroundObject):
            return PlanDead(target)
        return PlanAntiShip(target, from_degrade_iads=True)
