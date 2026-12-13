"""DCS's "Barrier Combat Air Patrol (Orbit with CAP)" perform task.

pydcs has no class for it. The Mission Editor defines it in
MissionEditor/modules/me_action_db.lua (ActionId.BARCAP) as task id "Barcap"
with the same parameters as the Orbit task: a pattern ("Circle" or
"Race-Track"), altitude in metres and speed in metres per second. It has no
engagement range or target list, so a CAP still needs its own EngageTargets
tasks ahead of it. The editor only offers it to groups whose main task is CAP.
"""

from dcs.task import OrbitAction, Task


class BarrierCapAction(Task):
    Id = "Barcap"

    def __init__(
        self,
        altitude: float = 4000,
        speed: float = 600,
        pattern: OrbitAction.OrbitPattern = OrbitAction.OrbitPattern.RaceTrack,
    ) -> None:
        """altitude in metres, speed in km/h (as pydcs's OrbitAction)."""
        super().__init__(BarrierCapAction.Id)
        self.params = {
            "altitude": altitude,
            "altitudeEdited": True,
            "pattern": pattern.value,
            "speed": speed / 3.6,
            "speedEdited": True,
        }
