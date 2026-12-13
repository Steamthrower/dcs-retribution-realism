#!/usr/bin/env python
"""Build a side-by-side DCS test mission: Orbit CAP vs Barrier CAP.

Three identical lanes over the eastern Black Sea (Caucasus), about 68 NM apart
so they can't see each other. Each lane has a blue 2-ship F-4E on a race-track
CAP at 25,000 ft, built the way Retribution builds a BARCAP/TARCAP racetrack,
and a red 2-ship MiG-23MLD that activates at 3 minutes, 60 NM out, and flies
straight through the racetrack:

  A - OLD:   EngageTargets (35 NM) + Orbit race-track        (Retribution today)
  B - NEW:   EngageTargets (35 NM) + Barrier CAP race-track  (the proposed change)
  C - ALONE: Barrier CAP race-track, no EngageTargets        (does it fight alone?)

Each CAP's orbit stops at 20 minutes (stop-after-time plus Retribution's
stop-flag trigger hotfix) and the flight then heads for its "home" waypoint.

Run from the repo root:

    venv/Scripts/python.exe scripts/gen_barrier_cap_test_mission.py

It writes D:/Saved Games/DCS.openbeta/Missions/barrier_cap_test/barrier_cap_test.miz
(pass --out to change it). Lanes are labelled on the F10 map. dcs.log gets
"BARCAPTEST|" lines: every missile shot (lane, shooter, target, range in NM),
every kill, each blue flight's distance from its racetrack centre every 30 s,
and the moment each lane's stop flag is set.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from dcs import Mission  # noqa: E402
from dcs.action import ActivateGroup, DoScript, SetFlag  # noqa: E402
from dcs.condition import TimeAfter  # noqa: E402
from dcs.mapping import Point  # noqa: E402
from dcs.planes import F_4E_45MC, MiG_23MLD  # noqa: E402
from dcs.task import (  # noqa: E402
    CAP,
    ControlledTask,
    EngageTargets,
    OptReactOnThreat,
    OptRTBOnBingoFuel,
    OptRTBOnOutOfAmmo,
    OrbitAction,
    Targets,
    Task,
)
from dcs.translation import String  # noqa: E402
from dcs.triggers import Event, TriggerOnce, TriggerStart  # noqa: E402
from dcs.unitgroup import FlyingGroup  # noqa: E402

from game.missiongenerator.aircraft.waypoints.barriercap import (  # noqa: E402
    BarrierCapAction,
)
from game.munitions.namecheck import configure_payload_dirs  # noqa: E402

DEFAULT_OUT = Path(
    "D:/Saved Games/DCS.openbeta/Missions/barrier_cap_test/barrier_cap_test.miz"
)
SAVED_GAMES = Path("D:/Saved Games/DCS.openbeta")

NM = 1852.0
FEET = 0.3048

# Lane A's racetrack centre, ~20 NM off the coast between Tuapse and Sochi.
LANE_A_CENTRE = (-130000.0, 360000.0)
#: Lanes are stacked along the coast, south-east of each other.
LANE_OFFSET_HEADING = 151.0
LANE_SPACING = 68 * NM
#: Red comes from the open sea, square to the racetrack.
THREAT_HEADING = 241.0
RED_START_DISTANCE = 60 * NM
RED_RUN_PAST = 60 * NM
RACETRACK_LENGTH = 15 * NM  # Retribution's cap_min_track_length
HOME_DISTANCE = 40 * NM

CAP_ALTITUDE = int(25000 * FEET)
CAP_SPEED_KPH = 850
RED_ALTITUDE = int(23000 * FEET)
RED_SPEED_KPH = 900

ENGAGE_RANGE = 35 * NM  # Cold War doctrine cap_engagement_range
RED_ENGAGE_RANGE = 30 * NM
PATROL_SECONDS = 20 * 60
RED_ACTIVATE_SECONDS = 3 * 60

LANES = [
    ("A", "OLD", "A - OLD Orbit", 9101),
    ("B", "NEW", "B - NEW Barcap", 9102),
    ("C", "ALONE", "C - Barcap only", 9103),
]


def _offset(x: float, y: float, heading: float, distance: float) -> tuple[float, float]:
    rad = math.radians(heading)
    return x + math.cos(rad) * distance, y + math.sin(rad) * distance


def _point(mission: Mission, xy: tuple[float, float]) -> Point:
    return Point(xy[0], xy[1], mission.terrain)


def _clear_and_set_cap_options(group: FlyingGroup) -> None:  # type: ignore[type-arg]
    # As Retribution's AircraftBehavior.configure_cap / configure_behavior.
    tasks = group.points[0].tasks
    tasks.clear()
    tasks.append(OptReactOnThreat(OptReactOnThreat.Values.EvadeFire))
    tasks.append(OptRTBOnOutOfAmmo(OptRTBOnOutOfAmmo.Values.AAM))
    tasks.append(OptRTBOnBingoFuel(True))


def _stop_trigger(mission: Mission, flag: int, comment: str) -> None:
    # Retribution's create_stop_orbit_trigger hotfix.
    trigger = TriggerOnce(Event.NoEvent, comment)
    trigger.add_condition(TimeAfter(PATROL_SECONDS))
    trigger.add_action(SetFlag(flag))
    mission.triggerrules.triggers.append(trigger)


def _orbit_task(variant: str) -> Task:
    if variant == "OLD":
        return OrbitAction(
            altitude=CAP_ALTITUDE,
            pattern=OrbitAction.OrbitPattern.RaceTrack,
            speed=CAP_SPEED_KPH,
        )
    return BarrierCapAction(
        altitude=CAP_ALTITUDE,
        pattern=OrbitAction.OrbitPattern.RaceTrack,
        speed=CAP_SPEED_KPH,
    )


def _build_lane(
    mission: Mission,
    index: int,
    letter: str,
    variant: str,
    label: str,
    flag: int,
) -> dict[str, Any]:
    usa = mission.country("USA")
    russia = mission.country("Russia")

    centre = _offset(*LANE_A_CENTRE, LANE_OFFSET_HEADING, index * LANE_SPACING)
    home_heading = (THREAT_HEADING + 180) % 360
    track_start = _offset(*centre, LANE_OFFSET_HEADING + 180, RACETRACK_LENGTH / 2)
    track_end = _offset(*centre, LANE_OFFSET_HEADING, RACETRACK_LENGTH / 2)
    spawn = _offset(*track_start, home_heading, 5 * NM)
    home = _offset(*centre, home_heading, HOME_DISTANCE)

    # --- Blue CAP ---------------------------------------------------------
    blue = mission.flight_group_inflight(
        usa,
        f"{label} CAP",
        F_4E_45MC,
        _point(mission, spawn),
        CAP_ALTITUDE,
        speed=CAP_SPEED_KPH,
        maintask=CAP,
        group_size=2,
    )
    blue.load_loadout("Retribution BARCAP")
    _clear_and_set_cap_options(blue)

    start_wp = blue.add_waypoint(
        _point(mission, track_start), CAP_ALTITUDE, CAP_SPEED_KPH, "RACETRACK START"
    )
    if variant != "ALONE":
        # Engage first, then orbit: same order as RaceTrackBuilder.
        start_wp.tasks.append(
            EngageTargets(
                max_distance=int(ENGAGE_RANGE),
                targets=[
                    Targets.All.Air,
                    Targets.All.Missile.AntishipMissiles,
                    Targets.All.Missile.CruiseMissiles,
                ],
            )
        )
    racetrack = ControlledTask(_orbit_task(variant))
    racetrack.stop_after_time(PATROL_SECONDS)
    racetrack.stop_if_user_flag(flag, True)
    start_wp.tasks.append(racetrack)
    _stop_trigger(mission, flag, f"StopOrbit lane {letter}")

    blue.add_waypoint(
        _point(mission, track_end), CAP_ALTITUDE, CAP_SPEED_KPH, "RACETRACK END"
    )
    blue.add_waypoint(_point(mission, home), CAP_ALTITUDE, CAP_SPEED_KPH, "HOME")

    # --- Red wave ---------------------------------------------------------
    red_start = _offset(*centre, THREAT_HEADING, RED_START_DISTANCE)
    red_end = _offset(*centre, home_heading, RED_RUN_PAST)
    red = mission.flight_group_inflight(
        russia,
        f"{label} MiG-23 wave",
        MiG_23MLD,
        _point(mission, red_start),
        RED_ALTITUDE,
        speed=RED_SPEED_KPH,
        maintask=CAP,
        group_size=2,
    )
    red.load_loadout("CAP")
    red.late_activation = True
    red_tasks = red.points[0].tasks
    red_tasks.clear()
    red_tasks.append(OptReactOnThreat(OptReactOnThreat.Values.EvadeFire))
    red_tasks.append(
        EngageTargets(max_distance=int(RED_ENGAGE_RANGE), targets=[Targets.All.Air])
    )
    red.add_waypoint(_point(mission, centre), RED_ALTITUDE, RED_SPEED_KPH, "THROUGH")
    red.add_waypoint(_point(mission, red_end), RED_ALTITUDE, RED_SPEED_KPH, "PAST")

    activate = TriggerOnce(Event.NoEvent, f"Activate red wave lane {letter}")
    activate.add_condition(TimeAfter(RED_ACTIVATE_SECONDS))
    activate.add_action(ActivateGroup(red.id))
    mission.triggerrules.triggers.append(activate)

    return {
        "letter": letter,
        "label": label,
        "blue": blue.name,
        "red": red.name,
        "x": centre[0],
        "z": centre[1],
        "flag": flag,
    }


def _lua_lanes(lanes: list[dict[str, Any]]) -> str:
    rows = []
    for lane in lanes:
        rows.append(
            "    {{ letter = {letter!r}, label = {label!r}, blue = {blue!r}, "
            "red = {red!r}, x = {x:.0f}, z = {z:.0f}, flag = {flag} }},".format(
                **lane
            ).replace("'", '"')
        )
    return "local LANES = {\n" + "\n".join(rows) + "\n}\n"


DIAGNOSTIC_LUA = """
local NM = 1852
local PATROL_SECONDS = %(patrol)d

local function log(fmt, ...)
    env.info("BARCAPTEST|" .. string.format(fmt, ...))
end

local function laneOf(groupName)
    for _, lane in ipairs(LANES) do
        if groupName == lane.blue or groupName == lane.red then
            return lane
        end
    end
    return nil
end

local function unitGroupName(unit)
    if unit == nil or not unit.getGroup then return nil end
    local ok, group = pcall(unit.getGroup, unit)
    if ok and group then return group:getName() end
    return nil
end

local function distance(a, b)
    local dx, dz = a.x - b.x, a.z - b.z
    return math.sqrt(dx * dx + dz * dz)
end

-- F10 labels.
for i, lane in ipairs(LANES) do
    local p = { x = lane.x, y = 0, z = lane.z }
    trigger.action.textToAll(-1, 500 + i, p, {1, 1, 0, 1}, {0, 0, 0, 0.4}, 18,
        true, lane.label)
    trigger.action.markToAll(600 + i, lane.label .. " racetrack centre", p, true)
end
log("START lanes=%%d", #LANES)

local handler = {}
function handler:onEvent(event)
    if event.id == world.event.S_EVENT_SHOT then
        local shooter = event.initiator
        local groupName = unitGroupName(shooter)
        local lane = groupName and laneOf(groupName)
        if not lane then return end
        local target = event.weapon and event.weapon:getTarget()
        local range = "?"
        local targetName = "none"
        if target and target:isExist() then
            targetName = target:getName()
            range = string.format("%%.1f",
                distance(shooter:getPoint(), target:getPoint()) / NM)
        end
        local fromCentre = distance(shooter:getPoint(), { x = lane.x, z = lane.z }) / NM
        log("SHOT|lane=%%s|t=%%.0f|shooter=%%s|weapon=%%s|target=%%s|range_nm=%%s|from_centre_nm=%%.1f",
            lane.letter, timer.getTime(), shooter:getName(),
            event.weapon:getTypeName(), targetName, range, fromCentre)
    elseif event.id == world.event.S_EVENT_KILL then
        local groupName = unitGroupName(event.initiator)
        local lane = groupName and laneOf(groupName)
        if not lane then return end
        local victim = event.target and event.target:getName() or "?"
        log("KILL|lane=%%s|t=%%.0f|killer=%%s|victim=%%s", lane.letter,
            timer.getTime(), event.initiator:getName(), victim)
    end
end
world.addEventHandler(handler)

local function report()
    for _, lane in ipairs(LANES) do
        local blue = Group.getByName(lane.blue)
        local red = Group.getByName(lane.red)
        local centre = { x = lane.x, z = lane.z }
        if blue and blue:isExist() then
            for _, unit in ipairs(blue:getUnits()) do
                local p = unit:getPoint()
                local nearestRed = "none"
                if red and red:isExist() then
                    local best
                    for _, r in ipairs(red:getUnits()) do
                        local d = distance(p, r:getPoint())
                        if best == nil or d < best then best = d end
                    end
                    if best then nearestRed = string.format("%%.1f", best / NM) end
                end
                log("POS|lane=%%s|t=%%.0f|unit=%%s|from_centre_nm=%%.1f|alt_ft=%%.0f|nearest_red_nm=%%s|fuel=%%.0f",
                    lane.letter, timer.getTime(), unit:getName(),
                    distance(p, centre) / NM, p.y / 0.3048, nearestRed,
                    (unit:getFuel() or 0) * 100)
            end
        else
            log("POS|lane=%%s|t=%%.0f|blue=gone", lane.letter, timer.getTime())
        end
    end
    return timer.getTime() + 30
end
timer.scheduleFunction(report, nil, timer.getTime() + 1)

timer.scheduleFunction(function()
    for _, lane in ipairs(LANES) do
        log("STOPFLAG|lane=%%s|t=%%.0f|flag=%%d|value=%%s", lane.letter,
            timer.getTime(), lane.flag, tostring(trigger.misc.getUserFlag(lane.flag)))
    end
end, nil, timer.getTime() + PATROL_SECONDS + 2)
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    configure_payload_dirs(
        Path("F:/DCS World Open Beta"),
        SAVED_GAMES,
        REPO_ROOT / "resources" / "customized_payloads",
    )

    mission = Mission()  # Caucasus
    lanes = [
        _build_lane(mission, i, letter, variant, label, flag)
        for i, (letter, variant, label, flag) in enumerate(LANES)
    ]

    script = _lua_lanes(lanes) + DIAGNOSTIC_LUA % {"patrol": PATROL_SECONDS}
    diagnostic = TriggerStart(comment="Barrier CAP test diagnostics")
    diagnostic.add_action(DoScript(String(script)))
    mission.triggerrules.triggers.append(diagnostic)

    mission.set_description_text(
        "Barrier CAP comparison. Three identical lanes, each a blue F-4E 2-ship "
        "CAP at 25,000 ft facing a red MiG-23MLD 2-ship that activates at 3 min, "
        "60 NM out. A: EngageTargets 35 NM + Orbit (Retribution today). "
        "B: EngageTargets 35 NM + Barrier CAP. C: Barrier CAP only. Orbits stop "
        "at 20 min. Watch on the F10 map; grep dcs.log for BARCAPTEST|."
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    mission.save(str(args.out))
    print(f"wrote {args.out}")
    for lane in lanes:
        print(
            f"  lane {lane['letter']}: {lane['label']} centre x={lane['x']:.0f} z={lane['z']:.0f}"
        )


if __name__ == "__main__":
    main()
