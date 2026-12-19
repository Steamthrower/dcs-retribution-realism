"""Runs the samleash plugin's Lua script against a small fake DCS world."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import math

import pytest

SCRIPT = Path("resources/plugins/samleash/sam_leash.lua")
NM = 1852

FAKE_DCS = r"""
logs = {}
messages = {}
now = 0
env = {
    info = function(message) logs[#logs + 1] = message end,
    getValueDictByKey = function(key) return key end,
    mission = { coalition = { blue = { country = { { plane = { group = {} } } } } } },
}
scheduled = {}
timer = {
    getTime = function() return now end,
    scheduleFunction = function(fn, arg, time)
        scheduled[#scheduled + 1] = { fn = fn, arg = arg, time = time }
    end,
}
-- Runs every scheduled callback that is due by now (in time order).
function runScheduled()
    while true do
        local best = nil
        for i, s in ipairs(scheduled) do
            if s.time <= now and (best == nil or s.time < scheduled[best].time) then
                best = i
            end
        end
        if best == nil then return end
        local s = table.remove(scheduled, best)
        local nextTime = s.fn(s.arg, s.time)
        if type(nextTime) == "number" then
            scheduled[#scheduled + 1] = { fn = s.fn, arg = s.arg, time = nextTime }
        end
    end
end
land = { getHeight = function() return 0 end }
trigger = { action = { outText = function(text, seconds) messages[#messages + 1] = text end } }
Weapon = { Category = { SHELL = 0, MISSILE = 1 } }
Object = { Category = { UNIT = 1 } }
Unit = { Category = { AIRPLANE = 0, HELICOPTER = 1 } }
AI = { Option = { Air = { id = { ROE = 0 } } } }
world = {
    event = {
        S_EVENT_SHOT = 1, S_EVENT_HIT = 2, S_EVENT_DEAD = 8, S_EVENT_DETAILED_FAILURE = 17,
        S_EVENT_KILL = 28, S_EVENT_UNIT_LOST = 30, S_EVENT_AI_ABORT_MISSION = 38,
    },
    addEventHandler = function() end,
}

groups = {}
units = {}

function makeUnit(def)
    local unit = {
        name = def.name,
        p = def.p or { x = 0, y = 0, z = 0 },
        v = def.v or { x = 0, y = 0, z = 0 },
        player = def.player,
        ammo = def.ammo,
        alive = true,
        airborne = def.airborne ~= false,
        callsign = def.callsign or "Pontiac 4-1",
        coalition = def.coalition or 2,
        detected = {},
    }
    function unit:getName() return self.name end
    function unit:getGroup() return self.group end
    function unit:getPoint() return self.p end
    function unit:getVelocity() return self.v end
    function unit:getPlayerName() return self.player end
    function unit:isExist() return self.alive end
    unit.life = 1
    function unit:getLife() return self.alive and self.life or 0 end
    function unit:getLife0()
        if self.life0 == "error" then error("no life reading") end
        return self.life0 or 1
    end
    function unit:inAir() return self.airborne end
    unit.fuel = 0.5
    function unit:getFuel()
        if self.fuel == "error" then error("no fuel reading") end
        return self.fuel
    end
    function unit:getCallsign() return self.callsign end
    function unit:getAmmo() return self.ammo end
    function unit:getCategory() return Object.Category.UNIT end
    function unit:getCoalition() return self.coalition end
    unit.attributes = def.attributes
    function unit:getDesc()
        return { category = Unit.Category.AIRPLANE, attributes = self.attributes }
    end
    function unit:hasAttribute(name) return self.attributes ~= nil and self.attributes[name] == true end
    function unit:getTypeName() return def.type or "MiG-23MLD" end
    -- Each jet's own controller: records orders given straight to it.
    unit.controller = { options = {}, tasks = {} }
    function unit.controller:setOption(id, value) self.options[id] = value end
    function unit.controller:setTask(task) self.tasks[#self.tasks + 1] = task end
    function unit.controller:resetTask() self.tasks[#self.tasks + 1] = "reset" end
    function unit.controller:hasTask()
        if self.lost then return false end
        return #self.tasks > 0 and self.tasks[#self.tasks] ~= "reset"
    end
    function unit.controller.getDetectedTargets() return unit.detected end
    function unit:getController() return self.controller end
    units[def.name] = unit
    return unit
end

function makeGroup(name, unitList)
    local group = { name = name, units = unitList, alive = true }
    for _, unit in ipairs(unitList) do unit.group = group end
    group.controller = { options = {}, tasks = {} }
    function group.controller:setOption(id, value) self.options[id] = value end
    function group.controller:setTask(task) self.tasks[#self.tasks + 1] = task end
    function group.controller:resetTask() self.tasks[#self.tasks + 1] = "reset" end
    function group.controller:hasTask()
        if self.lost then return false end
        return #self.tasks > 0 and self.tasks[#self.tasks] ~= "reset"
    end
    function group:isExist() return self.alive end
    function group:getSize() return self.alive and #self.units or 0 end
    function group:getUnits() return self.units end
    function group:getController() return self.controller end
    function group:getName() return self.name end
    groups[name] = group
    return group
end

Group = { getByName = function(name) return groups[name] end, Category = { AIRPLANE = 0, GROUND = 2 } }
-- coalition.getGroups(side, category): groups registered in sideGroups.
sideGroups = {}
coalition = {
    getGroups = function(side, category)
        return sideGroups[side .. ":" .. category] or {}
    end,
}
Unit.getByName = function(name) return units[name] end

function lastTask(name)
    local tasks = groups[name].controller.tasks
    return tasks[#tasks]
end

samLeash = { noAutoStart = true }
"""


def _site(
    name: str, x_nm: float, z_nm: float, range_nm: float, radar: str, shot_only: bool
) -> str:
    return f"""{{
        name = "{name}", dcsGroupName = "{name} group", coalition = "red",
        positionX = "{x_nm * NM}", positionY = "{z_nm * NM}", range = "{range_nm * NM}",
        leashRange = "{range_nm * NM}", leash = "true", isShip = "false",
        shotOnly = "{'true' if shot_only else 'false'}",
        radarUnits = {{ "{radar}" }},
    }}"""


def _world(
    sites: list[tuple[Any, ...]],
    station_nm: float = 60,
    patrol_end_eta: float = 5000,
    mode: str = "station",
    strikers: tuple[tuple[str, float, bool], ...] = (),
    flight_type: str = "BARCAP",
    package_strikers: tuple[str, ...] = (),
    striker_targets: tuple[str, ...] | None = None,
    hard_turns: bool = True,
) -> Any:
    """sites: (name, x in NM, threat range in NM, missile ceiling in metres),
    optionally followed by z in NM and shot-only (True for an SA-5-type site).

    The flight's racetrack runs from station_nm to station_nm + 10 (waypoints 3
    and 4); in "escort" mode it escorts "Bomber 1" (group id 77) instead.
    strikers: friendly air-to-ground groups (name, x in NM, airborne).
    flight_type "Escort" makes CAP 1 a depth-limited escort whose package
    strikers are package_strikers.
    striker_targets: names of the sites the strikers attack (default: all).
    hard_turns: False for tests of the normal turn (the fake jets only move when
    told to, so a hard turn would be seen as not happening).
    """
    if striker_targets is None:
        striker_targets = tuple(site[0] for site in sites)
    targets = ", ".join(f'"{n} group"' for n in striker_targets)
    package = ", ".join(f'"{n}"' for n in package_strikers)
    # DCS runs Lua 5.1.
    lupa = pytest.importorskip("lupa.lua51")
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(FAKE_DCS)
    entries = []
    for site in sites:
        name, x_nm, range_nm, ceiling = site[:4]
        z_nm = site[4] if len(site) > 4 else 0.0
        shot_only = site[5] if len(site) > 5 else False
        radar = f"{name} radar"
        ammo = "nil"
        if ceiling is not None:
            ammo = (
                f"{{ {{ count = 4, desc = {{ category = 1, altMax = {ceiling} }} }} }}"
            )
        lua.execute(f"""
            makeGroup("{name} group", {{
                makeUnit({{ name = "{radar}",
                            p = {{ x = {x_nm * NM}, y = 0, z = {z_nm * NM} }} }}),
                makeUnit({{ name = "{name} launcher", ammo = {ammo},
                            p = {{ x = {x_nm * NM}, y = 0, z = {z_nm * NM} }} }}),
            }})
        """)
        entries.append(_site(name, x_nm, z_nm, range_nm, radar, shot_only))
    lua.execute(f"""
        env.mission.coalition.blue.country[1].plane.group = {{
            {{ name = "CAP 1", groupId = 1, route = {{ points = {{
                {{ x = 0, y = 0, type = "TakeOffParking", ETA = 0 }},
                {{ x = {40 * NM}, y = 0, alt = 6000, type = "Turning Point", ETA = 100 }},
                {{ x = {station_nm * NM}, y = 0, alt = 6000, type = "Turning Point", ETA = 200,
                   task = {{ id = "ComboTask", params = {{ tasks = {{ {{ id = "Orbit" }} }} }} }} }},
                {{ x = {(station_nm + 10) * NM}, y = 0, alt = 6000, type = "Turning Point",
                   ETA = {patrol_end_eta} }},
                {{ x = 0, y = 0, type = "Land", ETA = {patrol_end_eta + 600} }},
            }} }} }},
            {{ name = "Bomber 1", groupId = 77, route = {{ points = {{}} }} }},
        }}
        dcsRetribution = {{
            RedAA = {{ {", ".join(entries)} }},
            BlueAA = {{}},
            SamLeashSettings = {{ marginMeters = "{5 * NM}" }},
            SamLeashStrikers = {{ {", ".join(f'{{ groupName = "{n}", coalition = "blue", targetGroups = {{ {targets} }} }}' for n, _, _ in strikers)} }},
            SamLeashFlights = {{
                {{ dcsGroupName = "CAP 1", coalition = "blue", flightType = "{flight_type}",
                   roe = "2", resumeMode = "{mode}", resumeIndex = "3",
                   escortedGroupId = "77", packageStrikers = {{ {package} }} }},
            }},
        }}
        makeGroup("CAP 1", {{ makeUnit({{ name = "CAP 1-1" }}) }})
        makeGroup("Bomber 1", {{ makeUnit({{ name = "Bomber 1-1",
            p = {{ x = {100 * NM}, y = 6000, z = 0 }} }}) }})
    """)
    for name, x_nm, airborne in strikers:
        lua.execute(f"""
            makeGroup("{name}", {{ makeUnit({{ name = "{name}-1",
                airborne = {'true' if airborne else 'false'},
                p = {{ x = {x_nm * NM}, y = 3000, z = 0 }} }}) }})
        """)
    lua.execute(SCRIPT.read_text())
    lua.execute(f"samLeash._test.hardTurn.ENABLED = {str(hard_turns).lower()}")
    lua.execute("samLeash._test.init()")
    return lua


def _place(
    lua: Any,
    x_nm: float,
    alt: float = 6000,
    vx: float = -300,
    z_nm: float = 0,
    vz: float = 0,
    unit: str = "CAP 1-1",
) -> None:
    lua.execute(
        f'units["{unit}"].p = {{ x = {x_nm * NM}, y = {alt}, z = {z_nm * NM} }}; '
        f'units["{unit}"].v = {{ x = {vx}, y = 0, z = {vz} }}'
    )


def _tick(lua: Any, at: float) -> None:
    lua.execute(f"now = {at}; runScheduled(); samLeash._test.tick()")


def _advance(lua: Any, at: float) -> None:
    """Moves the clock on and runs scheduled callbacks, without a check."""
    lua.execute(f"now = {at}; runScheduled()")


def _logs(lua: Any) -> list[str]:
    return list(lua.eval("logs").values())


def _roe(lua: Any) -> Any:
    return lua.eval('groups["CAP 1"].controller.options[0]')


def _reaction(lua: Any) -> Any:
    return lua.eval('groups["CAP 1"].controller.options[1]')


def _task_count(lua: Any) -> int:
    return int(lua.eval('#groups["CAP 1"].controller.tasks'))


# WEZ 13 NM: keep-out line 16 NM (3 NM outside), release at 18 NM, escape point
# at 20 NM (or at least 10 NM from where the flight is). The default velocity
# (-300 m/s, towards the SAM) covers 1.6 NM in the 10 s look-ahead.
SA6 = ("SA-6", 0.0, 13.0, 14000.0)


def test_loads_sites_and_flights() -> None:
    lua = _world([SA6])
    assert any("LOADED|sites=1|flights=1" in line for line in _logs(lua))


def test_outside_ring_does_nothing() -> None:
    lua = _world([SA6])
    _place(lua, 30)
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_inside_hard_line_goes_directly_cold_at_max_speed() -> None:
    lua = _world([SA6])
    _place(lua, 11)  # inside the 11.7 NM hard line
    _tick(lua, 10)
    assert _roe(lua) == 4
    assert _reaction(lua) == 2  # evade fire while egressing
    assert lua.eval('samLeash.held["CAP 1"]') is True
    x, z = _escape_point(lua)
    assert x == pytest.approx(21 * NM)  # 10 NM straight away
    assert z == pytest.approx(0, abs=1)
    assert lua.eval('lastTask("CAP 1").params.route.points[2].speed') >= 600
    assert any("BUGOUT|flight=CAP 1" in line and "SA-6" in line for line in _logs(lua))


def test_heading_into_the_keep_out_line_within_25s_bugs_out() -> None:
    lua = _world([SA6])
    _place(lua, 19.5)  # 3.5 NM outside the line, 4 NM in 25 s
    _tick(lua, 10)
    assert _roe(lua) == 4
    assert any(
        "BUGOUT|flight=CAP 1" in line and "within 25s" in line for line in _logs(lua)
    )
    x, _ = _escape_point(lua)
    assert x > 19.5 * NM  # straight away from the SAM


def test_heading_in_but_further_than_25s_does_nothing() -> None:
    lua = _world([SA6])
    _place(lua, 20.5)  # 4.5 NM outside the line, 4 NM in 25 s
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_flying_past_or_away_does_nothing() -> None:
    lua = _world([SA6])
    _place(lua, 2, z_nm=16.5)  # crossing the ring 0.5 NM outside the line
    _tick(lua, 10)
    _place(lua, 16.5, vx=300)  # just outside the line, flying away
    _tick(lua, 15)
    assert _task_count(lua) == 0


def test_two_nm_outside_the_wez_is_too_close() -> None:
    lua = _world([SA6])
    _place(lua, 15, vx=0)
    _tick(lua, 10)
    assert _roe(lua) == 4
    assert any("reason=inside keep-out line" in line for line in _logs(lua))


def test_predicted_dive_into_the_envelope_counts() -> None:
    sa8 = ("SA-8", 0.0, 5.5, 5000.0)
    lua = _world([sa8])
    _place(lua, 6, alt=8000, vx=0)  # inside the 8.5 NM line, above the envelope
    _tick(lua, 10)
    assert _task_count(lua) == 0
    lua.execute('units["CAP 1-1"].v = { x = 0, y = -300, z = 0 }')  # diving
    _tick(lua, 15)
    assert _roe(lua) == 4


def test_above_ceiling_is_left_alone_below_is_not() -> None:
    sa8 = ("SA-8", 0.0, 5.5, 5000.0)
    lua = _world([sa8])
    _place(lua, 5, alt=8000)  # 26,000 ft over a 16,400 ft ceiling
    _tick(lua, 10)
    assert _task_count(lua) == 0
    _place(lua, 4.5, alt=4000)
    _tick(lua, 20)
    assert _roe(lua) == 4


def test_no_ceiling_data_always_leashes() -> None:
    guns = ("KS-19", 0.0, 6.0, None)
    lua = _world([guns])
    _place(lua, 5, alt=12000)
    _tick(lua, 10)
    assert _roe(lua) == 4


def _segment_nm(
    a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
) -> float:
    """Closest distance (NM) from point c to segment a-b, all in (x, z) NM."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dz * dz
    u = 0.0
    if length > 0:
        u = max(0.0, min(1.0, ((c[0] - a[0]) * dx + (c[1] - a[1]) * dz) / length))
    px, pz = a[0] + u * dx, a[1] + u * dz
    return float(((c[0] - px) ** 2 + (c[1] - pz) ** 2) ** 0.5)


def _bandit(lua: Any, x_nm: float, seen_by: str = "CAP 1-1") -> None:
    lua.execute(f"""
        local bandit = units["Bandit"] or makeUnit({{ name = "Bandit", coalition = 1 }})
        bandit.p = {{ x = {x_nm * NM}, y = 6000, z = 0 }}
        units["{seen_by}"].detected = {{ {{ object = bandit }} }}
    """)


def test_close_bandit_inside_the_ring_defends_but_stays_leashed() -> None:
    lua = _world([SA6])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)  # inside the keep-out line, outside the WEZ, 1 NM away
    _tick(lua, 10)
    assert _task_count(lua) == 1  # still ordered cold
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _jet(lua, "CAP 1-1").held is True
    assert _jet(lua, "CAP 1-1").defending is True
    assert _roe(lua) == 2  # weapons back to fight the close bandit
    assert lua.eval('groups["CAP 1"].controller.options[14]') is False
    assert any("DEFENDING|flight=CAP 1" in line for line in _logs(lua))
    # Bandit gone: a fresh cold route from here, weapons held again.
    lua.execute('units["Bandit"].alive = false')
    _tick(lua, 15)
    assert _task_count(lua) == 2
    assert _roe(lua) == 4
    assert _jet(lua, "CAP 1-1").defending is False
    assert any("DEFENCE OVER|flight=CAP 1" in line for line in _logs(lua))
    assert any("RESUME|flight=CAP 1" in line for line in _logs(lua))


def test_sam_shot_while_defending_is_recorded() -> None:
    lua = _world([SA6])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is True
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert _task_count(lua) == 1  # no new orders mid-fight
    assert lua.eval('#samLeash._test.flights()[1].jets["CAP 1-1"].missiles') == 1
    assert any("while defending" in line for line in _logs(lua))
    # Fight over far outside the ring, but the missile still flies: no release.
    lua.execute('units["Bandit"].alive = false')
    _place(lua, 40, vx=300)
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert any("RESUME|flight=CAP 1" in line for line in _logs(lua))


@pytest.mark.parametrize(
    "bandit_nm,defends",
    [(6, False), (4, False), (3.1, False), (3.0, True), (2, True), (1, True)],
)
def test_self_defence_only_within_3nm(bandit_nm: float, defends: bool) -> None:
    lua = _world([SA6])
    _bandit(lua, 14.5 + bandit_nm)
    _place(lua, 14.5, vx=300)  # inside the keep-out line, outside the WEZ
    _tick(lua, 10)
    assert _task_count(lua) == 1  # ordered cold every time
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _jet(lua, "CAP 1-1").defending is defends
    assert _roe(lua) == (2 if defends else 4)
    assert lua.eval('groups["CAP 1"].controller.options[14]') is (not defends)
    assert lua.eval('groups["CAP 1"].controller.options[3]') == (3 if defends else 0)


def test_bandit_at_4nm_during_an_egress_changes_nothing() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 12, vx=300)
    _bandit(lua, 16)  # 4 NM away
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _roe(lua) == 4
    assert not any("DEFENDING" in line or "RELEASE" in line for line in _logs(lua))


def test_close_bandit_stops_release_and_restarts_cold_time() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 17, vx=300)  # outside the keep-out line, not yet 5 NM out
    _tick(lua, 15)  # pointing cold
    _bandit(lua, 18.5)  # 1.5 NM
    _tick(lua, 20)
    assert _jet(lua, "CAP 1-1").defending is True
    assert _jet(lua, "CAP 1-1").coldAt is None  # defending is not cold time
    _tick(lua, 40)  # would be 25 s cold
    assert lua.eval('samLeash.held["CAP 1"]') is True
    lua.execute('units["Bandit"].alive = false')
    _tick(lua, 45)  # fresh cold route, weapons held
    assert _roe(lua) == 4
    _tick(lua, 50)  # pointing cold again
    _tick(lua, 65)  # 15 s cold
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _tick(lua, 70)  # 20 s cold
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=cold 20s" in line for line in _logs(lua))


def test_defence_over_when_clear_releases() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 24, vx=300)  # beyond the release line
    _bandit(lua, 25)
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is True  # no release while defending
    lua.execute('units["Bandit"].alive = false')
    _tick(lua, 20)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=clear after self-defence" in line for line in _logs(lua))


def test_cold_route_has_no_engage_task_by_default() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    for point in _route_points(lua):
        tasks = list(point.task.params.tasks.values())
        assert all(task.id != "EngageTargets" for task in tasks)
    assert any("coldRouteEngage=false" in line for line in _logs(lua))


def test_cold_route_engage_task_when_switched_on() -> None:
    lua = _world([SA6])
    lua.execute("samLeash._test.setColdRouteEngage(true)")
    _place(lua, 11)
    _tick(lua, 10)
    first = _route_points(lua)[0]
    assert first.task.params.tasks[1].id == "Aerobatics"
    engage = first.task.params.tasks[2]
    assert engage.id == "EngageTargets"
    assert engage.params.maxDist == pytest.approx(3 * NM)


def test_no_release_while_heading_back_into_a_keep_out_line() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 17, vx=300)
    _tick(lua, 15)  # pointing cold
    _place(lua, 17, vx=-300)  # turned back: inside the line within 25 s
    _tick(lua, 35)  # 20 s cold
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _place(lua, 17, vx=300)
    _tick(lua, 40)
    assert lua.eval('samLeash.held["CAP 1"]') is None


def test_tuning_values() -> None:
    lua = _world([SA6])
    config = lua.eval("samLeash._test.config()")
    assert config.predictSeconds == 25
    assert config.flowColdTime == 20
    assert config.releaseBuffer == pytest.approx(5 * NM)
    assert config.leadInDistance == pytest.approx(6 * NM)
    assert config.selfDefenceDistance == pytest.approx(3 * NM)


def test_human_flight_is_never_touched() -> None:
    lua = _world([SA6])
    lua.execute('units["CAP 1-1"].player = "Viper"')
    _place(lua, 10)
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_release_after_twenty_seconds_cold_outside_the_keep_out_line() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    assert _task_count(lua) == 1

    _place(lua, 17, vx=300)  # outside the keep-out line, not yet 5 NM out
    _tick(lua, 15)  # pointing cold from now
    assert any("COLD|flight=CAP 1" in line for line in _logs(lua))
    _tick(lua, 25)  # only 10 s cold
    assert _task_count(lua) == 1
    _tick(lua, 35)  # 20 s cold
    assert _task_count(lua) == 2
    assert _roe(lua) == 2
    assert _reaction(lua) == 2  # DCS default restored
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=cold 20s" in line for line in _logs(lua))
    # Back to the racetrack: current position, then waypoints 3, 4 and 5.
    assert lua.eval('#lastTask("CAP 1").params.route.points') == 4
    assert (
        lua.eval('lastTask("CAP 1").params.route.points[2].task.params.tasks[1].id')
        == "Orbit"
    )

    # No cooldown: straight back inside the hard line means cold again.
    _place(lua, 11)
    _tick(lua, 40)
    assert _task_count(lua) == 3


def test_no_timed_release_inside_the_hard_line() -> None:
    lua = _world([SA6])
    _place(lua, 9)
    _tick(lua, 10)
    _place(lua, 11, vx=300)  # still inside the hard line after 20 s
    _tick(lua, 30)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _place(lua, 18.5, vx=300)  # 5 NM outside the WEZ
    _tick(lua, 31)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=clear of all rings" in line for line in _logs(lua))


def test_egress_is_rerouted_around_a_ring_ahead_it_is_below() -> None:
    other = ("Hawk", 25.0, 13.0, 14000.0)  # straight ahead on the cold heading
    lua = _world([SA6, other])
    _place(lua, 5, vx=300)
    _tick(lua, 10)
    x, z = _escape_point(lua)
    # The leg from the jet to the escape point stays outside the Hawk's line.
    assert _segment_nm((5, 0), (x / NM, z / NM), (25, 0)) >= 16
    assert any("rerouted" in line and "Hawk" in line for line in _logs(lua))


def test_ring_removed_when_radars_die() -> None:
    lua = _world([SA6])
    lua.execute('samLeash._test.onUnitGone("SA-6 radar")')
    assert any("RING REMOVED|site=SA-6" in line for line in _logs(lua))
    _place(lua, 5)
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_ring_removed_when_group_dies() -> None:
    lua = _world([SA6])
    lua.execute('groups["SA-6 group"].alive = false')
    _place(lua, 5)
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert any("reason=group dead" in line for line in _logs(lua))


def test_dead_fighter_group_is_dropped() -> None:
    lua = _world([SA6])
    _place(lua, 30)
    _tick(lua, 10)
    lua.execute('groups["CAP 1"].alive = false')
    _tick(lua, 20)
    assert int(lua.eval("#samLeash._test.flights()")) == 0


def test_escort_rejoins_with_its_escort_task() -> None:
    lua = _world([SA6])
    lua.execute("""
        local f = samLeash._test.flights()[1]
        f.resumeMode = "escort"
        f.resumeIndex = 3
    """)
    route = lua.eval(
        "samLeash._test.resumeTask(samLeash._test.flights()[1], {x = 5, y = 6000, z = 7})"
    )
    points = route.params.route.points
    assert points[1].x == 5 and points[1].y == 7
    assert points[1].task.params.tasks[1].id == "Orbit"  # copied from waypoint 3
    assert len(points) == 3  # then waypoints 4 and 5


# Holding at the edge -------------------------------------------------------


def _bug_out_and_clear(lua: Any) -> None:
    _place(lua, 9)
    _tick(lua, 10)
    assert _roe(lua) == 4
    _place(lua, 24, vx=300)
    _tick(lua, 20)


def _holding(lua: Any) -> bool:
    return bool(lua.eval('samLeash._test.flights()[1].jets["CAP 1-1"].holding'))


def test_station_inside_ring_holds_at_edge() -> None:
    lua = _world([SA6], station_nm=10)
    _bug_out_and_clear(lua)
    assert _holding(lua)
    assert _roe(lua) == 2  # normal ROE while holding
    assert lua.eval('samLeash.held["CAP 1"]') is True
    hold = lua.eval('lastTask("CAP 1").params.route.points[2].task.params.tasks')
    assert hold[1].id == "EngageTargets"
    assert hold[1].params.maxDist == pytest.approx(10 * NM)
    assert hold[2].id == "Orbit"
    assert any("HOLD|flight=CAP 1" in line for line in _logs(lua))


def test_hold_ends_when_ring_is_removed() -> None:
    lua = _world([SA6], station_nm=10)
    _bug_out_and_clear(lua)
    lua.execute('samLeash._test.onUnitGone("SA-6 radar")')
    _tick(lua, 30)
    assert not _holding(lua)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=job clear of rings" in line for line in _logs(lua))
    # Back to the racetrack at waypoint 3.
    assert lua.eval('lastTask("CAP 1").params.route.points[2].x') == pytest.approx(
        10 * NM
    )


def test_hold_ends_when_patrol_time_is_up() -> None:
    lua = _world([SA6], station_nm=10, patrol_end_eta=100)
    _place(lua, 9)
    _tick(lua, 10)
    _place(lua, 24, vx=300)
    _tick(lua, 20)
    assert _holding(lua)
    # Patrol ends at t=100: stop holding and carry on past the racetrack.
    _tick(lua, 150)
    assert not _holding(lua)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert any("reason=job over" in line for line in _logs(lua))
    task = lua.eval('lastTask("CAP 1")')
    assert task.params.route.points[2].type == "Land"


def test_holding_flight_that_chases_in_bugs_out_again() -> None:
    lua = _world([SA6], station_nm=10)
    _bug_out_and_clear(lua)
    assert _holding(lua)
    _place(lua, 9)
    _tick(lua, 60)  # past the cooldown
    assert _roe(lua) == 4
    assert not _holding(lua)


def test_escort_holds_while_bombers_are_in_cover() -> None:
    lua = _world([SA6], mode="escort")
    lua.execute(f'units["Bomber 1-1"].p = {{ x = {5 * NM}, y = 6000, z = 0 }}')
    _bug_out_and_clear(lua)
    assert _holding(lua)
    assert any("escorted group inside ring" in line for line in _logs(lua))
    # Bombers come back out: escort rejoins.
    lua.execute(f'units["Bomber 1-1"].p = {{ x = {30 * NM}, y = 6000, z = 0 }}')
    _tick(lua, 30)
    assert not _holding(lua)
    assert lua.eval('samLeash.held["CAP 1"]') is None


def test_escort_with_dead_bombers_does_not_hold() -> None:
    lua = _world([SA6], mode="escort")
    lua.execute('groups["Bomber 1"].alive = false')
    _bug_out_and_clear(lua)
    assert not _holding(lua)
    assert lua.eval('samLeash.held["CAP 1"]') is None


def test_station_in_outer_wez_still_holds() -> None:
    # Racetrack at 11.5 NM: just inside the WEZ.
    lua = _world([SA6], station_nm=11.5)
    _bug_out_and_clear(lua)
    assert _holding(lua)


# SAM fired -----------------------------------------------------------------


def _add_wingman(lua: Any, x_nm: float) -> None:
    lua.execute(f"""
        local wing = makeUnit({{ name = "CAP 1-2", p = {{ x = {x_nm * NM}, y = 6000, z = 0 }} }})
        wing.group = groups["CAP 1"]
        table.insert(groups["CAP 1"].units, wing)
    """)


def _unit_tasks(lua: Any, unit: str) -> list[Any]:
    return list(lua.eval(f'units["{unit}"].controller.tasks').values())


def _unit_option(lua: Any, unit: str, option: int) -> Any:
    return lua.eval(f'units["{unit}"].controller.options[{option}]')


def _route_alt(lua: Any) -> float:
    return float(lua.eval('lastTask("CAP 1").params.route.points[1].alt'))


FT = 0.3048


def _route_point(lua: Any, index: int) -> Any:
    return lua.eval(f'lastTask("CAP 1").params.route.points[{index}]')


def _fire(lua: Any, shooter: str, target: str | None, category: int = 1) -> None:
    """Fires a weapon; it stays "in flight" until _missile_gone is called."""
    target_expr = f'units["{target}"]' if target else "nil"
    lua.execute(f"""
        local weapon = {{ alive = true }}
        function weapon:getDesc() return {{ category = {category} }} end
        function weapon:getTarget() return {target_expr} end
        function weapon:isExist() return self.alive end
        lastWeapon = weapon
        samLeash._test.onShot({{ id = 1, initiator = units["{shooter}"], weapon = weapon }})
    """)


def _escape_point(lua: Any) -> tuple[float, float]:
    points = lua.eval('lastTask("CAP 1").params.route.points')
    last = points[len(points)]
    return last.x, last.y


def test_sam_shot_ignores_cooldown() -> None:
    lua = _world([SA6])
    _place(lua, 9)
    _tick(lua, 10)
    _place(lua, 24, vx=300)
    _tick(lua, 20)  # released, cooldown until t=50
    assert lua.eval('samLeash.held["CAP 1"]') is None
    _place(lua, 15, vx=0)
    lua.execute("now = 25")
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert lua.eval('samLeash.held["CAP 1"]') is True


def test_sam_shot_bugs_out_a_holding_flight() -> None:
    lua = _world([SA6], station_nm=10)
    _bug_out_and_clear(lua)
    assert _holding(lua)
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert not _holding(lua)
    assert _roe(lua) == 4


def test_shot_without_target_hits_flights_inside_the_wez_only() -> None:
    lua = _world([SA6])
    _place(lua, 15, vx=0)  # outside the 13 NM WEZ
    _fire(lua, "SA-6 launcher", None)
    assert _task_count(lua) == 0
    _place(lua, 12, vx=0)
    _fire(lua, "SA-6 launcher", None)
    assert _roe(lua) == 4


def test_air_to_air_and_gun_shots_are_ignored() -> None:
    lua = _world([SA6])
    _place(lua, 12, vx=0)
    lua.execute("""
        makeGroup("MiG 1", { makeUnit({ name = "MiG 1-1", coalition = 1 }) })
    """)
    _fire(lua, "MiG 1-1", "CAP 1-1")  # air-to-air missile
    _fire(lua, "SA-6 launcher", "CAP 1-1", category=0)  # shell
    assert _task_count(lua) == 0


# Revision 3: never towards a SAM, keep watching, wait for the missile --------


HAWK_FAR = ("Hawk", 50.0, 13.0, 14000.0)


def test_shot_from_outside_the_ring_runs_cold_while_the_missile_flies() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=-300)
    lua.execute("now = 100")
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    x, z = _escape_point(lua)
    assert x == pytest.approx((40 + 10) * NM)  # 10 NM directly cold
    assert z == pytest.approx(0, abs=1)
    assert _roe(lua) == 4
    _tick(lua, 105)  # still turning: no release, even though outside every WEZ
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _place(lua, 40, vx=300)
    _tick(lua, 110)  # pointing cold from now
    _tick(lua, 115)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _tick(lua, 125)  # 15 s cold, but the missile is still flying
    assert lua.eval('samLeash.held["CAP 1"]') is True
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 130)
    assert lua.eval('samLeash.held["CAP 1"]') is None


def test_bug_out_replans_when_heading_into_another_ring() -> None:
    lua = _world([SA6, HAWK_FAR])
    _place(lua, 9)
    _tick(lua, 10)  # bug out from the SA-6 towards 25 NM
    assert lua.eval('samLeash.held["CAP 1"]') is True
    _place(lua, 39, vx=300)  # overshot into the Hawk's 11.7 NM hard line
    _tick(lua, 15)
    assert any(
        "REPLAN|flight=CAP 1" in line and "site=Hawk" in line for line in _logs(lua)
    )
    x, z = _escape_point(lua)
    assert ((x - 50 * NM) ** 2 + z**2) ** 0.5 > 12 * NM  # away from the Hawk


def test_second_sam_shot_replans_an_ongoing_bug_out() -> None:
    lua = _world([SA6, HAWK_FAR])
    _place(lua, 9)
    _tick(lua, 10)
    _place(lua, 24, vx=300)  # out of the SA-6's release line: only the Hawk counts
    _fire(lua, "Hawk launcher", "CAP 1-1")
    lines = [line for line in _logs(lua) if line.find("REPLAN|flight=CAP 1") >= 0]
    assert lines and "site=Hawk" in lines[-1] and "SAM fired at flight" in lines[-1]
    x, z = _escape_point(lua)
    assert ((x - 50 * NM) ** 2 + z**2) ** 0.5 > 30 * NM  # further from the Hawk


def test_route_set_threat_reaction_is_restored() -> None:
    lua = _world([SA6])
    lua.execute("""
        local cap = env.mission.coalition.blue.country[1].plane.group[1]
        cap.route.points[2].task = { id = "ComboTask", params = { tasks = {
            { id = "WrappedAction", params = { action = {
                id = "Option", params = { name = 1, value = 4 } } } },
        } } }
        samLeash._test.init()
    """)
    _place(lua, 11)
    _tick(lua, 10)
    assert _reaction(lua) == 2
    _place(lua, 24, vx=300)
    _tick(lua, 15)
    assert _reaction(lua) == 4


def test_reaching_escape_point_inside_a_release_line_goes_on() -> None:
    lua = _world([SA6])
    _place(lua, 9)
    _tick(lua, 10)
    _place(lua, 14, vx=300)  # at the (forced) escape point, not yet 5 NM out
    lua.execute(
        'local f = samLeash._test.flights()[1].jets["CAP 1-1"]; '
        f"f.escapeX = {14 * NM}; f.escapeZ = 0"
    )
    _tick(lua, 15)  # only 5 s cold
    assert any("reason=still inside release line" in line for line in _logs(lua))
    x, _ = _escape_point(lua)
    assert x == pytest.approx(24 * NM)


def test_moving_ground_site_ring_follows_it() -> None:
    lua = _world([SA6])
    lua.execute(f'units["SA-6 radar"].p = {{ x = {50 * NM}, y = 0, z = 0 }}')
    _place(lua, 45, vx=0)
    _tick(lua, 10)
    assert lua.eval("samLeash._test.sites()[1].x") == pytest.approx(50 * NM)
    assert _roe(lua) == 4


# Revision 5: steady heading, cold clock, every jet, route trimming, SA-5 -----


def _bugged_out(lua: Any) -> bool:
    return lua.eval('samLeash.held["CAP 1"]') is True


def test_two_sams_give_one_combined_cold_heading() -> None:
    other = ("SA-6 B", 0.0, 13.0, 14000.0, 16.0)
    lua = _world([SA6, other])
    _place(lua, 8, z_nm=8)  # 11.3 NM from both: inside both hard lines
    _tick(lua, 10)
    x, z = _escape_point(lua)
    assert z == pytest.approx(8 * NM, abs=1)  # straight out between them
    assert x > 8 * NM
    assert sum("BUGOUT|" in line or "REPLAN|" in line for line in _logs(lua)) == 1


def test_shot_close_to_the_current_heading_keeps_the_orders() -> None:
    behind = ("Hawk", -30.0, 13.0, 14000.0)
    lua = _world([SA6, behind])
    _place(lua, 9)
    _tick(lua, 10)
    _fire(lua, "Hawk launcher", "CAP 1-1")  # away from it is also +x
    assert _task_count(lua) == 1
    assert any("THREAT ADDED|flight=CAP 1" in line for line in _logs(lua))


def test_shot_moving_the_heading_over_30_degrees_replans() -> None:
    beside = ("Hawk", 9.0, 3.0, 14000.0, -10.0)  # small ring: only its shot counts
    lua = _world([SA6, beside])
    _place(lua, 9)
    _tick(lua, 10)
    _fire(lua, "Hawk launcher", "CAP 1-1")
    assert _task_count(lua) == 2
    assert any("REPLAN|flight=CAP 1" in line for line in _logs(lua))


def test_no_release_until_actually_pointing_cold() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 24, vx=-300)  # clear of the ring but still flying hot
    _tick(lua, 15)
    assert _bugged_out(lua)
    _place(lua, 24, vx=300)
    _tick(lua, 20)
    assert not _bugged_out(lua)
    assert any(
        "COLD|flight=CAP 1" in line and "turn took 10s" in line for line in _logs(lua)
    )


def test_sweep_route_back_skips_waypoints_inside_a_wez() -> None:
    sam = ("SA-6", 40.0, 13.0, 14000.0)  # on waypoint 2 (40 NM)
    lua = _world([sam], mode="time")
    _place(lua, 30)
    _tick(lua, 10)
    _place(lua, 16, vx=-300)  # cold is -x here
    _tick(lua, 15)
    assert not _bugged_out(lua)
    points = lua.eval('lastTask("CAP 1").params.route.points')
    assert points[2].x == pytest.approx(60 * NM)  # waypoint 3: waypoint 2 skipped


SA5 = ("SA-5", 0.0, 138.0, 40000.0, 0.0, True)


def test_sa5_is_shot_only() -> None:
    lua = _world([SA5])
    _place(lua, 100)  # deep inside its 138 NM range
    _tick(lua, 10)
    assert _task_count(lua) == 0
    lua.execute("now = 20")
    _fire(lua, "SA-5 launcher", "CAP 1-1")
    assert _roe(lua) == 4
    x, _ = _escape_point(lua)
    assert x == pytest.approx(110 * NM)  # 10 NM directly cold
    _place(lua, 101, vx=300)
    _tick(lua, 25)  # pointing cold
    _tick(lua, 35)
    assert _bugged_out(lua)  # 10 s cold
    _tick(lua, 45)
    assert _bugged_out(lua)  # 20 s cold, missile still flying
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 50)
    assert not _bugged_out(lua)


# Revision 6: covering strikers ---------------------------------------------


def _messages(lua: Any) -> list[str]:
    return list(lua.eval("messages").values())


def test_fighter_covering_closer_strikers_stays_inside_the_wez() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _place(lua, 6)  # deep inside, but the SEAD flight is closer to the SAM
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert any("SUPPORT|flight=CAP 1" in line for line in _logs(lua))


def test_strikers_attacking_something_else_give_no_cover() -> None:
    # Closer to the SAM, but their package's target is another site (or none).
    for targets in ((), ("SA-2",)):
        lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),), striker_targets=targets)
        _place(lua, 6)
        _tick(lua, 10)
        assert _bugged_out(lua)
        assert not any("SUPPORT|" in line for line in _logs(lua))


def test_cover_is_only_for_the_sam_under_attack() -> None:
    # Inside both rings, strikers closer to both but attacking only the SA-6.
    sa2 = ("SA-2", -10.0, 23.0, 25000.0)
    lua = _world(
        [SA6, sa2], strikers=(("SEAD 1", 4.0, True),), striker_targets=("SA-6",)
    )
    _place(lua, 6)
    _tick(lua, 10)
    assert any("SUPPORT|flight=CAP 1" in l and "site=SA-6" in l for l in _logs(lua))
    assert any("BUGOUT|flight=CAP 1" in l and "site=SA-2" in l for l in _logs(lua))


def test_covering_fighter_still_goes_cold_when_fired_on() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _place(lua, 6)
    _tick(lua, 10)
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert _bugged_out(lua)
    assert _roe(lua) == 4


def test_cover_ends_when_the_strikers_die() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _place(lua, 6)
    _tick(lua, 10)
    lua.execute('groups["SEAD 1"].alive = false')
    _tick(lua, 15)
    assert _bugged_out(lua)
    assert any("SUPPORT END|flight=CAP 1" in line for line in _logs(lua))


def test_cover_ends_when_the_strikers_are_no_longer_closer() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _place(lua, 6)
    _tick(lua, 10)
    lua.execute(f'units["SEAD 1-1"].p = {{ x = {20 * NM}, y = 3000, z = 0 }}')
    _tick(lua, 15)
    assert _bugged_out(lua)


def test_striker_on_the_ground_does_not_count() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, False),))
    _place(lua, 6)
    _tick(lua, 10)
    assert _bugged_out(lua)


def test_nothing_is_shown_on_screen() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    assert _bugged_out(lua)
    _place(lua, 14, vx=300)
    _tick(lua, 15)
    _tick(lua, 25)
    assert _messages(lua) == []


# Revision 11: each jet is leashed on its own --------------------------------


def _jet(lua: Any, unit: str) -> Any:
    return lua.eval(f'samLeash._test.flights()[1].jets["{unit}"]')


def test_wingman_breaching_goes_cold_alone() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=0)
    _add_wingman(lua, 11)
    _place(lua, 11, unit="CAP 1-2")
    _tick(lua, 10)
    assert _task_count(lua) == 0  # the lead and the flight are untouched
    assert lua.eval('samLeash.held["CAP 1"]') is None
    tasks = _unit_tasks(lua, "CAP 1-2")
    assert len(tasks) == 1
    points = tasks[0].params.route.points
    assert points[len(points)].x > 11 * NM  # straight away
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    assert _unit_option(lua, "CAP 1-2", 1) == 2
    assert any(
        "BUGOUT|flight=CAP 1" in line and "unit=CAP 1-2" in line for line in _logs(lua)
    )


def test_lead_breaching_goes_cold_and_far_wingman_carries_on() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 40)
    _place(lua, 11)
    _tick(lua, 10)
    assert _roe(lua) == 4  # the lead, through the flight's controller
    assert lua.eval('samLeash.held["CAP 1"]') is True
    tasks = _unit_tasks(lua, "CAP 1-2")
    assert len(tasks) == 1
    points = tasks[0].params.route.points
    assert points[1].x == pytest.approx(40 * NM)  # from where it is ...
    assert points[2].x == pytest.approx(60 * NM)  # ... back to the racetrack
    assert _unit_option(lua, "CAP 1-2", 0) == 2  # weapons free, not held
    assert _jet(lua, "CAP 1-2").detached is True
    assert any(
        "DETACHED|flight=CAP 1" in line and "unit=CAP 1-2" in line
        for line in _logs(lua)
    )


def test_lead_release_rejoins_detached_wingmen() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 40)
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 24, vx=300)
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert _unit_tasks(lua, "CAP 1-2")[-1] == "reset"
    assert _jet(lua, "CAP 1-2").detached is False


def test_wingman_released_while_lead_cold_carries_on() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 12)
    _place(lua, 12, unit="CAP 1-2")
    _place(lua, 11)
    _tick(lua, 10)  # both cold, each on its own orders
    assert _roe(lua) == 4
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    _place(lua, 24, vx=300, unit="CAP 1-2")
    _tick(lua, 15)  # wingman clear, lead still inside
    assert lua.eval('samLeash.held["CAP 1"]') is True
    last = _unit_tasks(lua, "CAP 1-2")[-1]
    assert last.params.route.points[1].x == pytest.approx(24 * NM)
    assert _unit_option(lua, "CAP 1-2", 0) == 2
    assert any("resume=carry on alone" in line for line in _logs(lua))


def test_holding_lead_takes_detached_wingmen_back() -> None:
    lua = _world([SA6], station_nm=10)
    _add_wingman(lua, 40)
    _place(lua, 9)
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-2").detached is True
    _place(lua, 24, vx=300)
    _tick(lua, 20)
    assert _holding(lua)
    assert _unit_tasks(lua, "CAP 1-2")[-1] == "reset"


def test_sam_shot_at_wingman_sends_only_that_wingman() -> None:
    lua = _world([SA6])
    _place(lua, 17, vx=0)  # outside the keep-out line
    _add_wingman(lua, 17)
    _tick(lua, 10)
    _fire(lua, "SA-6 launcher", "CAP 1-2")
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    assert _task_count(lua) == 0
    assert _roe(lua) is None
    assert any(
        "unit=CAP 1-2" in line and "reason=SAM fired at flight" in line
        for line in _logs(lua)
    )


def test_merged_wingman_does_not_keep_the_lead_in() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 30)
    _bandit(lua, 31, seen_by="CAP 1-2")
    _place(lua, 10)
    _tick(lua, 10)
    assert _roe(lua) == 4


def test_close_bandit_lets_a_leashed_wingman_defend() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=0)
    _add_wingman(lua, 14.5)
    _place(lua, 14.5, vx=300, unit="CAP 1-2")
    _bandit(lua, 15, seen_by="CAP 1-2")
    _tick(lua, 10)
    assert len(_unit_tasks(lua, "CAP 1-2")) == 1  # ordered cold
    assert _jet(lua, "CAP 1-2").defending is True
    assert _unit_option(lua, "CAP 1-2", 0) == 2
    assert any(
        "DEFENDING|flight=CAP 1" in line and "unit=CAP 1-2" in line
        for line in _logs(lua)
    )


def test_chased_wingman_defends_then_egresses_again() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=0)
    _add_wingman(lua, 11)
    _place(lua, 11, unit="CAP 1-2")
    _tick(lua, 10)
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    _place(lua, 14.5, vx=300, unit="CAP 1-2")  # out of the WEZ, still inside the line
    _bandit(lua, 15.5, seen_by="CAP 1-2")
    _tick(lua, 15)
    assert _unit_tasks(lua, "CAP 1-2")[-1] != "reset"  # not back with the flight
    assert _jet(lua, "CAP 1-2").held is True
    assert _unit_option(lua, "CAP 1-2", 0) == 2  # weapons back
    lua.execute('units["Bandit"].alive = false')
    _tick(lua, 20)
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    assert any("RESUME|flight=CAP 1" in line for line in _logs(lua))


def test_dead_wingman_gets_no_orders() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 30)
    lua.execute('units["CAP 1-2"].alive = false')
    _place(lua, 11)
    _tick(lua, 10)
    assert _roe(lua) == 4
    assert _unit_tasks(lua, "CAP 1-2") == []


def test_lead_death_hands_every_jet_back() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 40)
    _place(lua, 11)
    _tick(lua, 10)
    lua.execute('units["CAP 1-1"].alive = false')
    _tick(lua, 15)
    assert any("LEAD CHANGED|flight=CAP 1" in line for line in _logs(lua))
    assert _unit_tasks(lua, "CAP 1-2")[-1] == "reset"
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert _roe(lua) == 2


def _route_points(lua: Any) -> list[Any]:
    return list(lua.eval('lastTask("CAP 1").params.route.points').values())


def test_far_shooter_counts_as_much_as_the_closest_ring() -> None:
    sa5_west = ("SA-5 W", 11.0, 138.0, 30000.0, -140.0, True)
    lua = _world([SA6, sa5_west])
    _place(lua, 11, vx=0)
    _tick(lua, 10)  # cold north, away from the SA-6
    _fire(lua, "SA-5 W launcher", "CAP 1-1")
    # Without the weight the 140 NM launch would barely move the heading;
    # with it the jet turns half its tail to the launch (north-east).
    assert any("REPLAN|flight=CAP 1" in line for line in _logs(lua))
    x, z = _escape_point(lua)
    assert z > 0
    assert (x - 11 * NM) == pytest.approx(z, rel=0.05)


def test_egress_dives_to_2000ft_over_the_highest_ground() -> None:
    lua = _world([SA6])
    _place(lua, 11, alt=9000, vx=0)
    _tick(lua, 10)
    for point in _route_points(lua):
        assert point.alt == pytest.approx(2000 * FT)
        assert point.alt_type == "BARO"
    orbit = _route_points(lua)[-1].task.params.tasks[1]
    assert orbit.params.altitude == pytest.approx(2000 * FT)


def test_egress_climbs_to_2000ft_when_lower() -> None:
    lua = _world([SA6])
    _place(lua, 11, alt=100, vx=0)
    _tick(lua, 10)
    assert _route_alt(lua) == pytest.approx(2000 * FT)


def test_egress_clears_high_ground_along_the_leg() -> None:
    lua = _world([SA6])
    lua.execute(f"""
        land.getHeight = function(p)
            if p.x > {15 * NM} and p.x < {17 * NM} then return 1500 end
            return 0
        end
    """)
    _place(lua, 11, alt=9000, vx=0)  # the leg runs north from 11 to 21 NM
    _tick(lua, 10)
    assert _route_alt(lua) == pytest.approx(1500 + 2000 * FT)


def test_reversal_turns_the_short_way() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11, vx=-300, vz=50)  # heading 170: the short way to 000 is left
    _tick(lua, 10)
    points = _route_points(lua)
    assert len(points) == 3
    lead_in = points[1]
    assert lead_in.y > 5.5 * NM  # 6 NM out to the east, past 090
    assert lead_in.x == pytest.approx(11 * NM, abs=0.5 * NM)
    assert points[2].x > 11 * NM  # then on to the escape point


def test_small_turn_needs_no_lead_in() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=300)  # already pointing cold
    _tick(lua, 10)
    assert len(_route_points(lua)) == 2


# Revision 13: break off attacks, turn before descending, carry-on weapons ---


def _flight_option(lua: Any, option: int) -> Any:
    return lua.eval(f'groups["CAP 1"].controller.options[{option}]')


def test_egress_breaks_off_attacks_and_turns_the_radar_off() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    assert _flight_option(lua, 14) is True  # no air-to-air attacks
    assert _flight_option(lua, 3) == 0  # radar off
    _place(lua, 24, vx=300)
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert _flight_option(lua, 14) is False
    assert _flight_option(lua, 3) == 3  # continuous search


def test_wingman_egress_breaks_off_on_its_own_controller() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=0)
    _add_wingman(lua, 11)
    _tick(lua, 10)
    assert _unit_option(lua, "CAP 1-2", 14) is True
    assert _unit_option(lua, "CAP 1-2", 3) == 0
    assert _flight_option(lua, 14) is None  # the lead is not touched


def test_route_set_radar_use_is_restored() -> None:
    lua = _world([SA6])
    lua.execute("""
        local cap = env.mission.coalition.blue.country[1].plane.group[1]
        cap.route.points[2].task = { id = "ComboTask", params = { tasks = {
            { id = "WrappedAction", params = { action = {
                id = "Option", params = { name = 3, value = 1 } } } },
        } } }
        samLeash._test.init()
    """)
    _place(lua, 11)
    _tick(lua, 10)
    assert _flight_option(lua, 3) == 0
    _place(lua, 24, vx=300)
    _tick(lua, 15)
    assert _flight_option(lua, 3) == 1


def test_short_way_turn_dives_only_to_5000ft() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11, alt=5500, vx=-300, vz=50)  # about 18,000 ft
    _tick(lua, 10)
    points = _route_points(lua)
    assert len(points) == 3
    assert points[1].alt == pytest.approx(5000 * FT)  # part-way down in the turn ...
    assert points[2].alt == pytest.approx(2000 * FT)  # ... then on down to 2,000 ft


def test_short_way_turn_below_5000ft_does_not_climb() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11, alt=1200, vx=-300, vz=50)  # about 3,900 ft
    _tick(lua, 10)
    points = _route_points(lua)
    assert points[1].alt == pytest.approx(1200)
    assert points[2].alt == pytest.approx(2000 * FT)


def test_carry_on_wingman_keeps_its_weapons() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 40)
    _place(lua, 11)
    _tick(lua, 10)
    assert _roe(lua) == 4  # the lead holds fire ...
    assert _unit_option(lua, "CAP 1-2", 0) == 2  # ... the wingman does not
    assert _unit_option(lua, "CAP 1-2", 14) is False
    assert _unit_option(lua, "CAP 1-2", 3) == 3


# Revision 14: a released wingman waits for its lead to be clear -------------


def _wingman_released_while_lead_not_leashed(
    lua: Any, lead_nm: float = 12, lead_vx: float = -300
) -> None:
    _place(lua, 40, vx=0)
    _add_wingman(lua, 12)
    _place(lua, 12, unit="CAP 1-2")
    _tick(lua, 10)  # the wingman is sent cold, the lead is far away
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    # Keep the lead off the leash (as if it were covering strikers).
    lua.execute('samLeash._test.flights()[1].jets["CAP 1-1"].cooldownUntil = 1e9')
    _place(lua, lead_nm, vx=lead_vx)
    _place(lua, 24, vx=300, unit="CAP 1-2")
    _tick(lua, 15)  # wingman clear, lead inside (or heading into) the ring


def test_released_wingman_waits_while_its_lead_is_inside_a_ring() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua)
    assert lua.eval('samLeash.held["CAP 1"]') is None  # the lead is not leashed
    last = _unit_tasks(lua, "CAP 1-2")[-1]
    assert last != "reset"  # not rejoining ...
    assert last.params.route.points[1].x == pytest.approx(24 * NM)  # ... orbiting
    assert _unit_option(lua, "CAP 1-2", 0) == 2  # weapons back
    assert _jet(lua, "CAP 1-2").waitingForLead == "SA-6 (SA-6 group)"
    assert any(
        "WAIT|flight=CAP 1" in line and "unit=CAP 1-2" in line for line in _logs(lua)
    )
    assert any("resume=wait for lead" in line for line in _logs(lua))
    orders = len(_unit_tasks(lua, "CAP 1-2"))
    _tick(lua, 20)  # checked again: still inside
    assert len(_unit_tasks(lua, "CAP 1-2")) == orders


def test_released_wingman_waits_while_its_lead_heads_into_a_ring() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua, lead_nm=19.5)  # in within 25 s
    assert _jet(lua, "CAP 1-2").waitingForLead == "SA-6 (SA-6 group)"


def test_waiting_wingman_rejoins_once_its_lead_is_clear() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua)
    _place(lua, 24, vx=300)
    _tick(lua, 20)
    assert _unit_tasks(lua, "CAP 1-2")[-1] == "reset"
    assert _jet(lua, "CAP 1-2").waitingForLead is None
    assert any("REJOIN|flight=CAP 1" in line for line in _logs(lua))


def test_waiting_wingman_carries_on_if_its_lead_is_leashed() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua)
    lua.execute('samLeash._test.flights()[1].jets["CAP 1-1"].cooldownUntil = 0')
    _tick(lua, 20)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _jet(lua, "CAP 1-2").detached is True
    assert _jet(lua, "CAP 1-2").waitingForLead is None
    assert any("DETACHED|flight=CAP 1" in line for line in _logs(lua))


def test_waiting_wingman_breaching_a_line_is_leashed_itself() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua)
    _place(lua, 11, unit="CAP 1-2")
    _tick(lua, 20)
    assert _jet(lua, "CAP 1-2").waitingForLead is None
    assert _jet(lua, "CAP 1-2").held is True
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    assert (
        sum(
            "BUGOUT|flight=CAP 1" in line and "unit=CAP 1-2" in line
            for line in _logs(lua)
        )
        == 2
    )


def test_lead_death_clears_a_waiting_wingman() -> None:
    lua = _world([SA6])
    _wingman_released_while_lead_not_leashed(lua)
    lua.execute('units["CAP 1-1"].alive = false')
    _tick(lua, 20)
    assert any("LEAD CHANGED|flight=CAP 1" in line for line in _logs(lua))
    assert "reset" in _unit_tasks(lua, "CAP 1-2")[-2:]
    assert _jet(lua, "CAP 1-2").waitingForLead is None
    assert lua.eval('samLeash.held["CAP 1"]') is None


# Revision 15: SAM escape before self-defence, watchdog, ceilings, engage task


SA8_AHEAD = ("SA-8", 17.0, 5.5, 5000.0)  # 2.5 NM ahead of a jet at 14.5 NM


def test_defence_refused_when_heading_into_a_wez() -> None:
    lua = _world([SA6])
    _bandit(lua, 13.5)  # 1 NM away
    _place(lua, 14.5)  # outside the WEZ, but inside it within 25 s
    _tick(lua, 10)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _jet(lua, "CAP 1-1").defending is False
    assert _roe(lua) == 4
    assert any("DEFENCE REFUSED|flight=CAP 1" in line for line in _logs(lua))


def test_defence_allowed_above_a_shorad_ceiling_when_level() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)  # over the SA-8's ceiling + margin, level
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is True


def test_defence_refused_when_diving_below_a_shorad_ceiling() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)
    lua.execute('units["CAP 1-1"].v.y = -100')  # 2,500 m lower in 25 s
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is False
    assert any("DEFENCE REFUSED" in line and "SA-8" in line for line in _logs(lua))


def test_defending_jet_diving_into_a_wez_is_overridden() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is True
    lua.execute('units["CAP 1-1"].v.y = -100')
    _tick(lua, 15)
    assert _jet(lua, "CAP 1-1").defending is False
    assert _roe(lua) == 4
    assert _task_count(lua) == 2
    assert any("DEFENCE OVERRIDDEN|flight=CAP 1" in line for line in _logs(lua))
    assert any("RESUME|flight=CAP 1" in line for line in _logs(lua))


def _reissues(lua: Any) -> list[str]:
    return [line for line in _logs(lua) if "|REISSUE|" in line]


def _close_in(lua: Any, start: float, first_tick: int, checks: int) -> float:
    """Tick every 5 s with the jet still pointing at the SAM, 0.2 NM closer each time."""
    x = start
    for i in range(checks):
        x -= 0.2
        _place(lua, x)
        _tick(lua, first_tick + 5 * i)
    return x


def test_watchdog_reissues_when_closing_and_not_turning() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    _close_in(lua, 11, 15, 3)
    assert _reissues(lua) == []  # not enough checks yet
    _close_in(lua, 10.4, 30, 1)
    lines = _reissues(lua)
    assert len(lines) == 1
    line = lines[0]
    for text in (
        "stage 1",
        "heading 180",
        "cold 000",
        "error 180",
        "closing",
        "since BUGOUT",
    ):
        assert text in line
    assert _task_count(lua) == 2


def test_watchdog_acts_on_another_sam_than_the_first() -> None:
    # Sent away from the SA-6, then flies sideways: further from the SA-6 at
    # every check, but ever closer to the SA-2.
    sa2 = ("SA-2", -12.0, 20.0, 25000.0, 15.0)
    lua = _world([SA6, sa2], hard_turns=False)
    _place(lua, 8)
    _tick(lua, 10)
    assert any("BUGOUT|" in l and "site=SA-6" in l for l in _logs(lua))
    for i in range(4):
        _place(lua, 8, vx=0, z_nm=1.0 + i, vz=300)
        _tick(lua, 15 + 5 * i)
    lines = _reissues(lua)
    assert len(lines) == 1
    assert "site=SA-2" in lines[0]
    assert "not following cold order" in lines[0]


def test_watchdog_quiet_when_off_heading_but_closing_on_nothing() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 8)
    _tick(lua, 10)
    for i in range(6):
        _place(lua, 8, vx=0, z_nm=1.0 + i, vz=300)
        _tick(lua, 15 + 5 * i)
    assert _reissues(lua) == []


def test_watchdog_leaves_a_slow_turn_alone() -> None:
    lua = _world([SA6])
    _place(lua, 11)
    _tick(lua, 10)
    x = 11.0
    for i, error in enumerate([160, 140, 120, 100, 80, 60]):
        x -= 0.1
        rad = math.radians(error)
        _place(lua, x, vx=300 * math.cos(rad), vz=300 * math.sin(rad))
        _tick(lua, 15 + 5 * i)
    assert _reissues(lua) == []


def test_watchdog_second_time_clears_the_task_then_cools_down() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    x = _close_in(lua, 11, 15, 4)  # stage 1 at t=30
    x = _close_in(lua, x, 35, 4)  # stage 2 at t=50: task cleared only
    tasks = list(lua.eval('groups["CAP 1"].controller.tasks').values())
    assert tasks[-1] == "reset"
    assert any("TASK CLEARED|flight=CAP 1" in line for line in _logs(lua))
    _advance(lua, 51)  # the new cold route 1 s later
    tasks = list(lua.eval('groups["CAP 1"].controller.tasks').values())
    assert tasks[-2] == "reset"
    assert tasks[-1] != "reset"
    lines = _reissues(lua)
    assert len(lines) == 2
    assert "stage 2 (task cleared)" in lines[1]
    assert "rebuilt after task clear" in lines[1]
    _close_in(lua, x, 55, 8)  # to t=90: inside the 60 s cooldown
    assert len(_reissues(lua)) == 2


def test_watchdog_stage_resets_once_pointing_cold() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    _close_in(lua, 11, 15, 4)
    assert _jet(lua, "CAP 1-1").watchdogStage == 1
    _place(lua, 10, vx=300)
    _tick(lua, 35)
    assert _jet(lua, "CAP 1-1").watchdogStage == 0


def test_egress_over_a_shorad_holds_above_its_ceiling() -> None:
    sa8 = ("SA-8", 25.0, 5.5, 5000.0)  # its line reaches back to 16.5 NM
    lua = _world([SA6, sa8])
    _place(lua, 11, vx=300)  # 6,000 m: above 5,000 m + margin
    _tick(lua, 10)
    for point in _route_points(lua):
        assert point.alt == pytest.approx(5000 + 2000 * FT)
    assert any("held above SA-8" in line for line in _logs(lua))


def test_egress_below_a_shorad_ceiling_goes_around() -> None:
    sa8 = ("SA-8", 25.0, 5.5, 5000.0)
    lua = _world([SA6, sa8])
    _place(lua, 11, alt=3000, vx=300)
    _tick(lua, 10)
    x, z = _escape_point(lua)
    assert _segment_nm((11, 0), (x / NM, z / NM), (25, 0)) >= 8.5
    assert any("rerouted" in line and "SA-8" in line for line in _logs(lua))


def test_egress_around_a_site_with_unknown_ceiling() -> None:
    guns = ("KS-19", 25.0, 6.0, None)
    lua = _world([SA6, guns])
    _place(lua, 11, alt=9000, vx=300)  # height does not help: ceiling unknown
    _tick(lua, 10)
    x, z = _escape_point(lua)
    assert _segment_nm((11, 0), (x / NM, z / NM), (25, 0)) >= 9
    assert any("rerouted" in line and "KS-19" in line for line in _logs(lua))


def test_no_clear_egress_is_logged() -> None:
    walls = [
        ("Wall N", 30.0, 15.0, None),
        ("Wall E", 11.0, 15.0, None, 22.0),
        ("Wall W", 11.0, 15.0, None, -22.0),
    ]
    lua = _world([SA6, *walls])
    _place(lua, 11, vx=300)
    _tick(lua, 10)
    assert any("NO CLEAR EGRESS" in line for line in _logs(lua))


def test_terrain_clearance_still_wins_over_a_lower_ceiling_floor() -> None:
    sa8 = ("SA-8", 25.0, 5.5, 5000.0)
    lua = _world([SA6, sa8])
    lua.execute("land.getHeight = function(p) return 5500 end")
    _place(lua, 11, alt=7000, vx=300)
    _tick(lua, 10)
    assert _route_alt(lua) == pytest.approx(5500 + 2000 * FT)


def test_release_brings_back_the_jobs_own_engage_task() -> None:
    lua = _world([SA6])
    lua.execute("""
        local cap = env.mission.coalition.blue.country[1].plane.group[1]
        cap.route.points[3].task = { id = "ComboTask", params = { tasks = {
            { id = "EngageTargets", params = { maxDist = 92600 } },
        } } }
        samLeash._test.init()
    """)
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 24, vx=300)
    _tick(lua, 15)  # clear: released
    points = lua.eval('lastTask("CAP 1").params.route.points')
    assert points[2].task.params.tasks[1].id == "EngageTargets"


# Revision 16: defence margin, boxed-in egress, sweeps never support, log detail


def test_defence_refused_within_1nm_of_a_wez() -> None:
    lua = _world([SA6])
    _bandit(lua, 15.5)
    _place(lua, 13.5, vx=300)  # 0.5 NM outside the 13 NM WEZ, flying away
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is False
    assert _roe(lua) == 4
    line = next(l for l in _logs(lua) if "DEFENCE REFUSED" in l)
    assert "WEZ (+1.0nm)" in line
    assert "o'clock" in line and "hasTask=" in line


def test_defence_allowed_more_than_1nm_outside_a_wez() -> None:
    lua = _world([SA6])
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)  # 1.5 NM outside, flying away
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is True


def test_boxed_in_egress_flees_all_the_rings() -> None:
    # Every heading within 90 degrees of directly cold (000) crosses a ring
    # with no known ceiling; the east one is the closest.
    walls = [
        ("Wall N", 30.0, 15.0, None),
        ("Wall E", 11.0, 15.0, None, 21.0),
        ("Wall W", 11.0, 15.0, None, -26.0),
    ]
    lua = _world([SA6, *walls])
    _place(lua, 11, vx=300)
    _tick(lua, 10)
    line = next(l for l in _logs(lua) if "|BUGOUT|" in l)
    assert "NO CLEAR EGRESS" in line and "fleeing all" in line
    x, z = _escape_point(lua)
    assert z < 0  # away from the closest blocking ring, not straight north


def _as_sweep(lua: Any) -> None:
    lua.execute("""
        dcsRetribution.SamLeashFlights[1].flightType = "Fighter sweep"
        samLeash._test.init()
    """)


def test_sweep_never_gets_the_striker_exemption() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _as_sweep(lua)
    _place(lua, 6)
    _tick(lua, 10)
    assert _task_count(lua) == 1  # ordered cold
    assert not any("SUPPORT|" in line for line in _logs(lua))
    assert any("BUGOUT|flight=CAP 1 (Fighter sweep)" in line for line in _logs(lua))


def test_cap_still_gets_the_striker_exemption() -> None:
    lua = _world([SA6], strikers=(("SEAD 1", 4.0, True),))
    _place(lua, 6)
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert any("SUPPORT|flight=CAP 1 (BARCAP)" in line for line in _logs(lua))


def test_reissue_logs_time_since_latest_order_and_threats() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)  # BUGOUT at t=10
    _bandit(lua, 12.5)  # 2.5 NM behind... ahead of a jet flying south? behind
    x = _close_in(lua, 11, 15, 4)  # stage 1 at t=30
    first = _reissues(lua)[0]
    assert "20s since BUGOUT, 20s since latest order (BUGOUT)" in first
    assert "o'clock" in first and "SAM missile in flight false" in first
    assert "hasTask=" in first
    _close_in(lua, x, 35, 4)  # stage 2 at t=50
    _advance(lua, 51)
    second = _reissues(lua)[1]
    assert "40s since BUGOUT, 20s since latest order (REISSUE)" in second
    assert "stage 2 (task cleared)" in second


# Revision 17: ordered stage two, missile response, lockout, evasion, release


def _group_tasks(lua: Any) -> list[Any]:
    return list(lua.eval('groups["CAP 1"].controller.tasks').values())


def _to_stage_two(lua: Any) -> float:
    """Leashed jet ignoring its order until the stage-two clear at t=50."""
    _place(lua, 11)
    _tick(lua, 10)
    x = _close_in(lua, 11, 15, 4)  # stage 1 at t=30
    return _close_in(lua, x, 35, 4)  # stage 2 at t=50


def test_stage_two_clears_then_rebuilds_then_verifies() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    assert _group_tasks(lua)[-1] == "reset"  # nothing given in the same instant
    _advance(lua, 50.5)
    assert _group_tasks(lua)[-1] == "reset"  # still waiting
    _advance(lua, 51)
    assert _group_tasks(lua)[-1] != "reset"
    assert _roe(lua) == 4
    assert any(
        "TASK VERIFY|" in l and "immediate hasTask=true" in l for l in _logs(lua)
    )
    _advance(lua, 53)
    assert any("TASK VERIFIED|flight=CAP 1" in l for l in _logs(lua))


def test_stage_two_task_lost_after_rebuild_is_an_error_and_reapplied() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    _advance(lua, 51)
    count = len(_group_tasks(lua))
    lua.execute('groups["CAP 1"].controller.lost = true')
    _advance(lua, 53)
    assert any("ERROR|TASK LOST|flight=CAP 1" in l for l in _logs(lua))
    assert len(_group_tasks(lua)) == count + 1  # the cold route again, once
    _advance(lua, 55)
    assert any("ERROR|TASK STILL MISSING|flight=CAP 1" in l for l in _logs(lua))
    assert len(_group_tasks(lua)) == count + 1  # no endless retries


def test_stage_two_rebuild_skipped_after_a_newer_order() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    lua.execute('samLeash._test.orderCold("CAP 1", "CAP 1-1", "RESUME", "newer order")')
    count = len(_group_tasks(lua))
    _advance(lua, 51)
    assert len(_group_tasks(lua)) == count  # the old route is not applied
    assert any(
        "REBUILD SKIPPED|flight=CAP 1" in l and "newer order" in l for l in _logs(lua)
    )


def test_stage_two_rebuild_skipped_after_release() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    lua.execute('samLeash._test.release("CAP 1", "CAP 1-1", "test")')
    count = len(_group_tasks(lua))
    _advance(lua, 51)
    assert len(_group_tasks(lua)) == count
    assert any("REBUILD SKIPPED" in l and "a newer order" in l for l in _logs(lua))


def test_stage_two_rebuild_skipped_when_the_jet_died() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    lua.execute('units["CAP 1-1"].alive = false')
    count = len(_group_tasks(lua))
    _advance(lua, 51)
    assert len(_group_tasks(lua)) == count
    assert any("REBUILD SKIPPED" in l for l in _logs(lua))


def _air_fire(lua: Any, target: str | None, shooter: str = "Bandit") -> None:
    """An air-to-air missile; lastWeapon.target can be set later."""
    target_expr = f'units["{target}"]' if target else "nil"
    lua.execute(f"""
        local weapon = {{ alive = true, target = {target_expr} }}
        function weapon:getDesc() return {{ category = 1, missileCategory = 1 }} end
        function weapon:getTarget() return self.target end
        function weapon:isExist() return self.alive end
        function weapon:getTypeName() return "R-24R" end
        lastWeapon = weapon
        samLeash._test.onShot({{ id = 1, initiator = units["{shooter}"], weapon = weapon }})
    """)


def _leashed_outside_the_veto(lua: Any) -> None:
    _place(lua, 14.5, vx=300)  # inside the keep-out line, 1.5 NM outside the WEZ
    _tick(lua, 10)
    assert lua.eval('samLeash.held["CAP 1"]') is True


def test_missile_at_leashed_jet_from_7nm_gets_return_fire() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5, seen_by="CAP 1-1")  # 7 NM away: outside 3 NM
    _air_fire(lua, "CAP 1-1")
    assert _roe(lua) == 3  # return fire only
    assert lua.eval('groups["CAP 1"].controller.options[14]') is False
    assert _task_count(lua) == 1  # cold route kept
    assert _jet(lua, "CAP 1-1").defending is False
    line = next(l for l in _logs(lua) if "|MISSILE DEFENCE|" in l)
    assert "MiG-23MLD 7.0nm" in line and "R-24R" in line


def test_missile_at_another_aircraft_changes_nothing() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, "Bomber 1-1")
    assert _roe(lua) == 4
    assert not any("MISSILE DEFENCE" in l for l in _logs(lua))


def test_missile_target_found_on_a_later_look() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, None)
    assert _roe(lua) == 4
    lua.execute('lastWeapon.target = units["CAP 1-1"]')
    _advance(lua, 11)
    assert _roe(lua) == 3


def test_missile_target_never_known_is_ignored() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, None)
    for at in (11, 12, 13):
        _advance(lua, at)
    assert _roe(lua) == 4
    assert any("A2A SHOT" in l and "target unknown after 3s" in l for l in _logs(lua))


def test_missile_defence_over_restores_egress_options() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, "CAP 1-1")
    _tick(lua, 15)
    assert _roe(lua) == 3  # missile still flying
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 20)
    assert _roe(lua) == 4
    assert lua.eval('groups["CAP 1"].controller.options[14]') is True
    assert any("MISSILE DEFENCE OVER|flight=CAP 1" in l for l in _logs(lua))


def test_missile_defence_refused_near_a_wez() -> None:
    lua = _world([SA6])
    _place(lua, 13.5, vx=300)  # within WEZ + 1 NM
    _tick(lua, 10)
    _bandit(lua, 20.5)
    _air_fire(lua, "CAP 1-1")
    assert _roe(lua) == 4
    assert any("MISSILE DEFENCE REFUSED|flight=CAP 1" in l for l in _logs(lua))


def test_missile_defence_overridden_by_a_dive_under_a_ceiling() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, "CAP 1-1")
    assert _roe(lua) == 3
    lua.execute('units["CAP 1-1"].v.y = -100')
    _tick(lua, 15)
    assert _roe(lua) == 4
    assert _task_count(lua) == 2
    assert any("MISSILE DEFENCE OVERRIDDEN|flight=CAP 1" in l for l in _logs(lua))
    assert any("RESUME|flight=CAP 1" in l for l in _logs(lua))


def test_air_missile_still_flying_holds_the_release() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 21.5)
    _air_fire(lua, "CAP 1-1")
    lua.execute('units["Bandit"].alive = false')
    _place(lua, 30, vx=300)  # clear of every ring
    _tick(lua, 15)
    _tick(lua, 20)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 25)
    assert lua.eval('samLeash.held["CAP 1"]') is None


def _override_at_15(lua: Any) -> None:
    """Defending at t=10, overridden at t=15 by a dive under the SA-8."""
    _bandit(lua, 15.5)
    _place(lua, 14.5, vx=300)
    _tick(lua, 10)
    assert _jet(lua, "CAP 1-1").defending is True
    lua.execute('units["CAP 1-1"].v.y = -100')
    _tick(lua, 15)
    assert any("DEFENCE LOCKOUT|flight=CAP 1" in l for l in _logs(lua))


def test_lockout_refuses_ordinary_defence_after_an_override() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _override_at_15(lua)
    lua.execute('units["CAP 1-1"].v.y = 0')  # path safe again
    _tick(lua, 20)
    _tick(lua, 25)  # two safe checks, but only 10 s
    assert _jet(lua, "CAP 1-1").defending is False
    assert any("DEFENCE REFUSED" in l and "lockout" in l for l in _logs(lua))


def test_lockout_needs_two_safe_checks_after_30s() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _override_at_15(lua)
    for at in (20, 25, 30, 35, 40):
        _tick(lua, at)  # still diving: unsafe
    lua.execute('units["CAP 1-1"].v.y = 0')
    _tick(lua, 45)  # 30 s passed, one safe check
    assert _jet(lua, "CAP 1-1").defending is False
    assert not any("LOCKOUT END" in l for l in _logs(lua))
    _tick(lua, 50)  # second safe check
    assert any("DEFENCE LOCKOUT END|flight=CAP 1" in l for l in _logs(lua))
    assert _jet(lua, "CAP 1-1").defending is True


def test_lockout_does_not_block_the_missile_response() -> None:
    lua = _world([SA6, SA8_AHEAD])
    _override_at_15(lua)
    lua.execute('units["CAP 1-1"].v.y = 0')
    _tick(lua, 20)
    _air_fire(lua, "CAP 1-1")
    assert _roe(lua) == 3
    assert _jet(lua, "CAP 1-1").defending is False


HAWK_EAST = ("Hawk", 11.0, 5.0, 14000.0, 11.5)  # keep-out line 8 NM


def test_evasion_towards_another_site_is_reassessed() -> None:
    lua = _world([SA6, HAWK_EAST])
    _place(lua, 11, vx=300)  # cold heading 000, already pointing cold
    _tick(lua, 10)
    _place(lua, 11, vx=0, vz=300)  # dragging east: into the Hawk within 25 s
    _tick(lua, 30)
    line = next(l for l in _logs(lua) if "|EVASION|" in l)
    assert "track 090 vs cold 000" in line and "Hawk" in line
    assert _jet(lua, "CAP 1-1").threats is not None
    assert lua.eval(
        'samLeash._test.flights()[1].jets["CAP 1-1"].threats[samLeash._test.sites()[2]]'
    )
    assert any(
        ("REPLAN|flight=CAP 1" in l or "THREAT ADDED|flight=CAP 1" in l) and "Hawk" in l
        for l in _logs(lua)
    )
    _tick(lua, 35)
    assert len([l for l in _logs(lua) if "|EVASION|" in l]) == 1


def test_no_evasion_check_while_still_turning_onto_a_new_order() -> None:
    lua = _world([SA6, HAWK_EAST])
    _place(lua, 11, vx=300)
    _tick(lua, 10)
    _place(lua, 11, vx=0, vz=300)
    _tick(lua, 15)  # within 15 s of the order
    assert not any("|EVASION|" in l for l in _logs(lua))


def test_escort_release_restores_a_valid_task_and_logs_it() -> None:
    lua = _world([SA6], mode="escort")
    lua.execute("""
        local cap = env.mission.coalition.blue.country[1].plane.group[1]
        cap.route.points[3].task = { id = "ComboTask", params = { tasks = {
            { id = "ControlledTask", params = { task = {
                id = "Escort", params = { groupId = 77 } } } },
        } } }
        samLeash._test.init()
    """)
    _bug_out_and_clear(lua)
    line = next(l for l in _logs(lua) if "|RELEASE|" in l)
    assert "resume=escort" in line and "hasTask=true" in line
    assert "escorting Bomber 1" in line
    first = lua.eval('lastTask("CAP 1").params.route.points[1].task.params.tasks[1]')
    assert first.params.task.id == "Escort"
    _advance(lua, 30)
    after = next(l for l in _logs(lua) if "AFTER RELEASE|" in l)
    assert "hasTask=true" in after and "escorting Bomber 1" in after


def _carry_on_at_15(lua: Any) -> None:
    _add_wingman(lua, 12)
    _place(lua, 12, unit="CAP 1-2")
    _place(lua, 11)
    _tick(lua, 10)
    _place(lua, 24, vx=300, unit="CAP 1-2")
    _tick(lua, 15)  # wingman released, lead still leashed: carries on alone


def test_carry_on_logs_its_route_and_later_checks() -> None:
    lua = _world([SA6])
    _carry_on_at_15(lua)
    line = next(l for l in _logs(lua) if "CARRY ON|" in l and "unit=CAP 1-2" in l)
    assert "route points, next" in line and "hasTask=true" in line
    _advance(lua, 17)
    checks = [l for l in _logs(lua) if "CARRY ON CHECK|" in l]
    assert len(checks) == 1
    assert "2s after: hasTask=true" in checks[0]
    assert "route point" in checks[0] and "lead" in checks[0]
    lua.execute('units["CAP 1-2"].controller.lost = true')
    _advance(lua, 25)
    checks = [l for l in _logs(lua) if "CARRY ON CHECK|" in l]
    assert len(checks) == 2 and "10s after: hasTask=false" in checks[1]


def test_carry_on_check_skipped_once_the_wingman_rejoined() -> None:
    lua = _world([SA6])
    _carry_on_at_15(lua)
    lua.execute('samLeash._test.flights()[1].jets["CAP 1-2"].detached = false')
    _advance(lua, 25)
    assert not any("CARRY ON CHECK|" in l for l in _logs(lua))


def test_carry_on_check_dropped_after_newer_orders() -> None:
    lua = _world([SA6])
    _carry_on_at_15(lua)
    lua.execute("""
        local jet = samLeash._test.flights()[1].jets["CAP 1-2"]
        jet.orderSeq = jet.orderSeq + 1
    """)
    _advance(lua, 25)
    assert not any("CARRY ON CHECK|" in l for l in _logs(lua))


# Revision 18: landed jets, DCS in control, fuel in the log


def test_leashed_lead_that_lands_is_let_go_without_a_route() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)  # task cleared at t=50, rebuild due at 51
    count = len(_group_tasks(lua))
    lua.execute('units["CAP 1-1"].airborne = false')
    _tick(lua, 55)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert len(_group_tasks(lua)) == count  # no rebuild, no resume route
    line = next(l for l in _logs(lua) if "LANDED|flight=CAP 1" in l)
    assert "leash ended" in line and "fuel 50%" in line
    assert any("REBUILD SKIPPED" in l and "on the ground" in l for l in _logs(lua))
    _tick(lua, 60)
    assert len([l for l in _logs(lua) if "LANDED|" in l]) == 1


def test_jet_on_the_ground_inside_a_ring_is_never_leashed() -> None:
    lua = _world([SA6])
    _place(lua, 9)
    lua.execute('units["CAP 1-1"].airborne = false')
    _tick(lua, 10)
    assert lua.eval('samLeash.held["CAP 1"]') is None
    assert not any("BUGOUT" in l for l in _logs(lua))


def test_leashed_wingman_that_lands_leaves_the_lead_alone() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 12)
    _place(lua, 12, unit="CAP 1-2")
    _place(lua, 11)
    _tick(lua, 10)
    lua.execute('units["CAP 1-2"].airborne = false')
    _tick(lua, 15)
    assert any("LANDED|" in l and "unit=CAP 1-2" in l for l in _logs(lua))
    assert lua.eval('samLeash.held["CAP 1"]') is True


def _dcs_in_control(lua: Any) -> None:
    _to_stage_two(lua)
    lua.execute('groups["CAP 1"].controller.lost = true')
    _advance(lua, 51)  # rebuild: rejected
    _advance(lua, 53)  # TASK LOST, re-applied
    _advance(lua, 55)  # TASK STILL MISSING


def test_jet_rejecting_its_route_twice_is_left_to_dcs() -> None:
    lua = _world([SA6], hard_turns=False)
    _dcs_in_control(lua)
    line = next(l for l in _logs(lua) if "DCS IN CONTROL|flight=CAP 1" in l)
    assert "rejected twice" in line and "fuel 50%" in line
    count = len(_group_tasks(lua))
    clears = len([l for l in _logs(lua) if "TASK CLEARED" in l])
    reissues = len(_reissues(lua))
    _close_in(lua, 6, 60, 30)  # still closing, long past the cooldown
    assert len([l for l in _logs(lua) if "TASK CLEARED" in l]) == clears
    assert len(_reissues(lua)) == reissues
    assert len(_group_tasks(lua)) == count


def test_dcs_in_control_threat_is_logged_but_no_route_sent() -> None:
    lua = _world([SA6, HAWK_EAST], hard_turns=False)
    _dcs_in_control(lua)
    count = len(_group_tasks(lua))
    lua.execute('samLeash._test.orderCold("CAP 1", "CAP 1-1", "RESUME", "test")')
    assert len(_group_tasks(lua)) == count
    assert any("route not sent: DCS in control" in l for l in _logs(lua))
    assert _roe(lua) == 4  # egress options still set


def test_dcs_in_control_release_sends_no_route() -> None:
    lua = _world([SA6], hard_turns=False)
    _dcs_in_control(lua)
    count = len(_group_tasks(lua))
    lua.execute('samLeash._test.release("CAP 1", "CAP 1-1", "test")')
    assert len(_group_tasks(lua)) == count
    assert any("resume=left to DCS" in l for l in _logs(lua))
    assert lua.eval('samLeash.held["CAP 1"]') is None


def test_dcs_returning_control_ends_the_hands_off() -> None:
    lua = _world([SA6], hard_turns=False)
    _dcs_in_control(lua)
    lua.execute('groups["CAP 1"].controller.lost = false')
    _tick(lua, 60)
    assert any("DCS RETURNED CONTROL|flight=CAP 1" in l for l in _logs(lua))
    count = len(_group_tasks(lua))
    lua.execute('samLeash._test.orderCold("CAP 1", "CAP 1-1", "RESUME", "test")')
    assert len(_group_tasks(lua)) == count + 1


def test_fuel_unreadable_is_shown_as_unknown() -> None:
    lua = _world([SA6], hard_turns=False)
    lua.execute('units["CAP 1-1"].fuel = "error"')
    _dcs_in_control(lua)
    line = next(l for l in _logs(lua) if "DCS IN CONTROL|" in l)
    assert "fuel ?" in line


# Revision 19: hit, abort, failure and dive logging; watchdog pause


def _event(lua: Any, name: str, role: str, unit: str, extra: str = "") -> None:
    lua.execute(
        f"samLeash._test.onEvent({{ id = world.event.{name}, {role} = units['{unit}'] {extra} }})"
    )


def test_hit_on_a_leashed_jet_is_logged() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _bandit(lua, 15.5)
    lua.execute('units["CAP 1-1"].life = 0.6')
    _event(lua, "S_EVENT_HIT", "target", "CAP 1-1", ", initiator = units['Bandit']")
    line = next(l for l in _logs(lua) if "|HIT|" in l)
    assert "by MiG-23MLD 1.0nm" in line and "health 60%" in line and "leashed" in line


def test_hit_on_another_aircraft_is_not_logged() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _event(lua, "S_EVENT_HIT", "target", "Bomber 1-1")
    assert not any("|HIT|" in l for l in _logs(lua))


def test_abort_event_is_logged_and_shown_on_hand_off() -> None:
    lua = _world([SA6], hard_turns=False)
    _to_stage_two(lua)
    _event(lua, "S_EVENT_AI_ABORT_MISSION", "initiator", "CAP 1-1")
    assert any("AI ABORT|flight=CAP 1" in l for l in _logs(lua))
    lua.execute('groups["CAP 1"].controller.lost = true')
    for at in (51, 53, 55):
        _advance(lua, at)
    line = next(l for l in _logs(lua) if "DCS IN CONTROL|" in l)
    assert "abort event seen: yes" in line and "no hit seen" in line


def test_failure_event_is_logged() -> None:
    lua = _world([SA6])
    _leashed_outside_the_veto(lua)
    _event(lua, "S_EVENT_DETAILED_FAILURE", "initiator", "CAP 1-1")
    assert any("FAILURE|flight=CAP 1" in l for l in _logs(lua))


def test_loaded_lists_the_events_this_build_has() -> None:
    lua = _world([SA6])
    assert any("events=hit,abort,failure" in l for l in _logs(lua))
    lua.execute("world.event.S_EVENT_AI_ABORT_MISSION = nil; samLeash._test.init()")
    assert any("events=hit,failure" in l for l in _logs(lua))
    _event(lua, "S_EVENT_HIT", "target", "CAP 1-1")  # still handled


def test_damage_is_logged_when_health_drops() -> None:
    lua = _world([SA6])
    _place(lua, 30, vx=300)
    lua.execute('units["CAP 1-1"].life = 0.8')
    _tick(lua, 10)
    _tick(lua, 15)
    lines = [l for l in _logs(lua) if "DAMAGED|" in l]
    assert len(lines) == 1 and "health 80% (was 100%)" in lines[0]
    lua.execute('units["CAP 1-1"].life = 0.7')
    _tick(lua, 20)
    assert len([l for l in _logs(lua) if "DAMAGED|" in l]) == 2


def test_low_dive_is_logged_once_per_interval() -> None:
    lua = _world([SA6])
    lua.execute(f'units["CAP 1-1"].p = {{ x = {30 * NM}, y = 900, z = 0 }}')
    lua.execute('units["CAP 1-1"].v = { x = 250, y = -51, z = 0 }')  # 10,000 ft/min
    _tick(lua, 10)
    line = next(l for l in _logs(lua) if "LOW DIVE|" in l)
    assert "2953ft AGL" in line and "ground in 17s" in line
    _tick(lua, 15)
    assert len([l for l in _logs(lua) if "LOW DIVE|" in l]) == 1


def test_high_dive_is_not_logged() -> None:
    lua = _world([SA6])
    lua.execute(f'units["CAP 1-1"].p = {{ x = {30 * NM}, y = 6000, z = 0 }}')
    lua.execute('units["CAP 1-1"].v = { x = 250, y = -51, z = 0 }')
    _tick(lua, 10)
    assert not any("LOW DIVE|" in l for l in _logs(lua))


def test_health_unreadable_is_shown_as_unknown() -> None:
    lua = _world([SA6])
    lua.execute('units["CAP 1-1"].life0 = "error"')
    _leashed_outside_the_veto(lua)
    _event(lua, "S_EVENT_DETAILED_FAILURE", "initiator", "CAP 1-1")
    assert "health ?" in next(l for l in _logs(lua) if "FAILURE|" in l)


def test_watchdog_pauses_while_a_sam_missile_is_inbound() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    x = _close_in(lua, 11, 15, 8)  # would reach stage 1 and 2 without the missile
    assert _reissues(lua) == []
    assert len([l for l in _logs(lua) if "WATCHDOG PAUSED|" in l]) == 1
    lua.execute("lastWeapon.alive = false")
    _close_in(lua, x, 55, 1)
    assert any("WATCHDOG RESUMED|" in l for l in _logs(lua))
    assert _reissues(lua) == []  # samples start afresh


def test_watchdog_pauses_while_an_air_missile_is_inbound() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11)
    _tick(lua, 10)
    _bandit(lua, 17.5)
    _air_fire(lua, "CAP 1-1")
    _close_in(lua, 11, 15, 8)
    assert _reissues(lua) == []
    assert any("air-to-air" in l for l in _logs(lua) if "WATCHDOG PAUSED|" in l)


# Revision 20: drag enemy fighters out of their SAM cover, then commit


def _drag_world(detection: str = "sensors+gci", start_nm: float = 40) -> Any:
    """CAP 1 at 50 NM flying south towards an SA-6 (WEZ 13 NM) at 0.

    Drags start out to start_nm, so the drag-flow tests can use bandits 30+ NM
    away; the real 25 NM start range has its own tests.
    """
    lua = _world([SA6])
    lua.execute(f'samLeash._test.drag.DETECTION = "{detection}"')
    lua.execute(f"samLeash._test.drag.START_RANGE = {start_nm * NM}")
    _place(lua, 50)
    return lua


def _mig(
    lua: Any,
    x_nm: float,
    seen_by: str | None = "CAP 1-1",
    vx: float = 150,
    attributes: str = "{ Fighters = true }",
) -> None:
    """A red fighter at x_nm (inside the SA-6 WEZ + 3 NM below 16 NM).

    By default it flies north at 150 m/s, at the CAP.
    """
    seen = f'units["{seen_by}"].detected = {{ {{ object = mig }} }}' if seen_by else ""
    lua.execute(f"""
        local mig = units["MiG"]
        if not mig then
            mig = makeUnit({{ name = "MiG", coalition = 1, attributes = {attributes} }})
            makeGroup("MiG group", {{ mig }})
            sideGroups["1:0"] = {{ groups["MiG group"] }}
        end
        mig.p = {{ x = {x_nm * NM}, y = 6000, z = 0 }}
        mig.v = {{ x = {vx}, y = 0, z = 0 }}
        {seen}
    """)


def _tactic(lua: Any) -> Any:
    return lua.eval("samLeash._test.flights()[1].tactic.state")


def test_drag_starts_away_from_a_fighter_in_sam_cover() -> None:
    lua = _drag_world()
    _mig(lua, 14)  # 1 NM outside the WEZ: inside WEZ + 3
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"
    line = next(l for l in _logs(lua) if "DRAG START|" in l)
    assert "dragging 000" in line and "MiG-23MLD 36.0nm" in line
    task = lua.eval('lastTask("CAP 1")')
    points = task.params.route.points
    assert points[2].x > points[1].x  # away from the MiG (north)
    assert points[1].alt == pytest.approx(6000)  # keeps its height
    assert _roe(lua) == 4
    assert lua.eval('groups["CAP 1"].controller.options[14]') is True
    assert lua.eval('groups["CAP 1"].controller.options[3]') != 0  # radar on


def test_no_drag_for_a_fighter_loitering_in_cover() -> None:
    """A MiG orbiting over its own SAM, or flying away, is not coming at us."""
    lua = _drag_world()
    _mig(lua, 14, vx=0)
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"
    _mig(lua, 14, vx=-150)
    _tick(lua, 15)
    assert _tactic(lua) == "JOB"
    _mig(lua, 14, vx=40)  # under 100 kt towards us
    _tick(lua, 20)
    assert _tactic(lua) == "JOB"


def test_no_drag_for_a_fighter_clear_of_sam_cover() -> None:
    lua = _drag_world()
    _mig(lua, 20)  # 7 NM outside the WEZ
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"
    assert _task_count(lua) == 0


def test_no_drag_for_a_fighter_beyond_40nm() -> None:
    lua = _drag_world()
    _place(lua, 60)
    _mig(lua, 14)
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"


def test_bomber_is_not_a_bandit() -> None:
    lua = _drag_world()
    _mig(lua, 14, attributes="{ Bombers = true }")
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"


def test_escort_never_drags() -> None:
    lua = _world([SA6], mode="escort")
    lua.execute('samLeash._test.flights()[1].flightType = "Escort"')
    _place(lua, 50)
    _mig(lua, 14)
    _tick(lua, 10)
    assert lua.eval("samLeash._test.flights()[1].tactic") is None


def test_gci_radar_sees_what_the_flight_does_not() -> None:
    lua = _drag_world()
    lua.execute("""
        local ewr = makeUnit({ name = "EWR 1", attributes = { EWR = true } })
        makeGroup("EWR group", { ewr })
        sideGroups["2:2"] = { groups["EWR group"] }
        samLeash._test.init()
    """)
    _mig(lua, 14, seen_by="EWR 1")
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"


def test_perfect_detection_sees_an_undetected_fighter() -> None:
    lua = _drag_world("perfect")
    _mig(lua, 14, seen_by=None)
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"


def test_sensors_alone_miss_an_undetected_fighter() -> None:
    lua = _drag_world()
    _mig(lua, 14, seen_by=None)
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"


def _dragging(lua: Any) -> None:
    _mig(lua, 14)
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"
    _place(lua, 40, vx=300)  # dragging north... but keep the MiG within 25 NM


def test_commit_once_the_fighter_is_3nm_clear() -> None:
    lua = _drag_world()
    _dragging(lua)
    _mig(lua, 15.5)  # 2.5 NM outside: not yet
    _tick(lua, 15)
    assert _tactic(lua) == "DRAG"
    _mig(lua, 16.5)  # 3.5 NM outside, 23.5 NM away
    _tick(lua, 20)
    assert _tactic(lua) == "COMMIT"
    assert _roe(lua) == 2
    assert lua.eval('groups["CAP 1"].controller.options[14]') is False
    first = lua.eval('lastTask("CAP 1")').params.route.points[1].task.params.tasks[1]
    assert first.id == "EngageTargetsInZone"
    assert any("COMMIT|flight=CAP 1" in l for l in _logs(lua))


def test_commit_holds_inside_the_band_and_breaks_close_to_the_sam() -> None:
    lua = _drag_world()
    _dragging(lua)
    _mig(lua, 16.5)
    _tick(lua, 15)
    assert _tactic(lua) == "COMMIT"
    _mig(lua, 15)  # 2 NM outside: inside the no-change band
    _tick(lua, 20)
    assert _tactic(lua) == "COMMIT"
    _mig(lua, 13.5)  # 0.5 NM outside: break off
    _tick(lua, 25)
    assert _tactic(lua) == "DRAG"
    assert any("COMMIT BROKEN" in l for l in _logs(lua))
    _mig(lua, 17)  # out again, but inside the cooldown
    _tick(lua, 30)
    assert _tactic(lua) == "DRAG"
    _tick(lua, 60)  # cooldown over
    assert _tactic(lua) == "COMMIT"


def test_drag_not_followed_goes_back_to_the_job_weapons_free() -> None:
    lua = _drag_world()
    _dragging(lua)
    for at in range(15, 135, 5):
        _tick(lua, at)  # MiG stays at 14 NM, inside cover
    assert _tactic(lua) == "JOB"
    assert any("DRAG NOT FOLLOWED|flight=CAP 1" in l for l in _logs(lua))
    assert _roe(lua) == 2  # the flight's own ROE again, not Weapon Hold
    assert lua.eval('groups["CAP 1"].controller.options[14]') is False


def test_contact_lost_during_drag_goes_back_to_the_job() -> None:
    lua = _drag_world()
    _dragging(lua)
    lua.execute('units["CAP 1-1"].detected = {}')
    _tick(lua, 20)
    assert _tactic(lua) == "DRAG"
    _tick(lua, 45)
    assert _tactic(lua) == "JOB"
    assert any("DRAG CONTACT LOST" in l for l in _logs(lua))


def test_release_from_the_sam_leash_goes_back_to_the_drag() -> None:
    lua = _drag_world()
    _dragging(lua)
    _place(lua, 11)  # into the SA-6 keep-out line: the leash takes over
    _tick(lua, 15)
    assert lua.eval('samLeash.held["CAP 1"]') is True
    assert _tactic(lua) == "DRAG"
    lua.execute('samLeash._test.release("CAP 1", "CAP 1-1", "test")')
    line = next(l for l in _logs(lua) if "|RELEASE|" in l)
    assert "resume=drag continues" in line


def test_drag_ends_once_far_bandits_are_clear_of_cover_for_5s() -> None:
    lua = _drag_world()
    _mig(lua, 14)
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"
    _mig(lua, 20)  # 7 NM clear of the WEZ, but 30 NM away: too far to commit
    _tick(lua, 15)
    assert _tactic(lua) == "DRAG"  # clear, but not yet for 5 s
    _tick(lua, 20)
    assert _tactic(lua) == "JOB"
    assert any("DRAG OVER|flight=CAP 1" in l for l in _logs(lua))


def test_drag_continues_if_a_bandit_slips_back_into_cover() -> None:
    lua = _drag_world()
    _place(lua, 44)  # bandits 26-29 NM away: inside give-up, beyond commit range
    _mig(lua, 15)
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"
    _mig(lua, 18)  # 5 NM clear
    _tick(lua, 15)
    _mig(lua, 15)  # back inside cover before 5 s
    _tick(lua, 20)
    _mig(lua, 18)
    _tick(lua, 25)  # clear again: the 5 s start over
    assert _tactic(lua) == "DRAG"
    _tick(lua, 30)
    assert _tactic(lua) == "JOB"


def test_drag_starts_only_within_25nm() -> None:
    """A bandit 30-40 NM away would start a drag that gives up at once."""
    lua = _drag_world(start_nm=25)
    _mig(lua, 14)  # 36 NM away, coming at us
    _tick(lua, 10)
    assert _tactic(lua) == "JOB"
    _place(lua, 38)  # 24 NM away
    _tick(lua, 15)
    assert _tactic(lua) == "DRAG"


def test_no_new_drag_for_30s_after_one_fails() -> None:
    lua = _drag_world(start_nm=25)
    _place(lua, 38)
    _mig(lua, 14)
    _tick(lua, 10)
    assert _tactic(lua) == "DRAG"
    _mig(lua, 7)  # 31 NM away: beyond the give-up range
    _tick(lua, 15)
    assert _tactic(lua) == "JOB"
    assert any("DRAG NOT FOLLOWED" in l for l in _logs(lua))
    _mig(lua, 14)  # coming at us again, 24 NM away
    _tick(lua, 20)
    _tick(lua, 40)
    assert _tactic(lua) == "JOB"  # inside the 30 s cooldown
    _tick(lua, 50)
    assert _tactic(lua) == "DRAG"
    assert sum("DRAG START" in l for l in _logs(lua)) == 2


# Escort depth limit ----------------------------------------------------------
# SA-6 at x = 0, WEZ 13 NM, ceiling 14,000 m. Strikers fly at 3,000 m on the
# x axis; the escort is CAP 1 at 6,000 m.


def _escort_world(
    strikers: tuple[tuple[str, float, bool], ...] = (("Strike 1", 14.0, True),),
    sites: list[tuple[Any, ...]] | None = None,
) -> Any:
    return _world(
        sites or [SA6],
        mode="escort",
        strikers=strikers,
        flight_type="Escort",
        package_strikers=tuple(name for name, _, _ in strikers),
    )


def _limited(lua: Any) -> bool:
    return any("ESCORT LIMIT|" in line for line in _logs(lua))


def _striker_moving(lua: Any, name: str, vx: float) -> None:
    lua.execute(f'units["{name}"].v = {{ x = {vx}, y = 0, z = 0 }}')


def test_escort_is_loaded_but_not_leashed() -> None:
    lua = _escort_world()
    assert any("|escorts=1|" in line for line in _logs(lua))
    _place(lua, 15, vx=0)  # inside the keep-out line, outside the WEZ
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert not any("BUGOUT" in line for line in _logs(lua))


def test_escort_follows_its_strikers_deep_into_the_wez() -> None:
    lua = _escort_world((("SEAD 1", 7.0, True),))  # striker 6 NM in
    _place(lua, 6.7, vx=0)  # 6.3 NM in: within 0.5 NM of the striker's depth
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert not _limited(lua)


def test_escort_and_strikers_running_in_together_are_left_alone() -> None:
    lua = _escort_world((("SEAD 1", 7.0, True),))
    _striker_moving(lua, "SEAD 1-1", -300)
    _place(lua, 6.7)  # same speed in: both 1.6 NM deeper in 10 s
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_escort_overshooting_a_stand_off_striker_is_turned_cold_once() -> None:
    lua = _escort_world()  # striker 1 NM outside the WEZ: depth 0
    _place(lua, 12.6, vx=0)  # 0.4 NM in: within the 0.5 NM tolerance
    _tick(lua, 5)
    assert _task_count(lua) == 0
    _place(lua, 12.4, vx=0)  # 0.6 NM in
    _tick(lua, 10)
    assert _task_count(lua) == 1
    assert _roe(lua) == 4
    assert _reaction(lua) == 2
    assert _route_alt(lua) == 6000  # current height, no dive
    line = next(line for line in _logs(lua) if "ESCORT LIMIT|" in line)
    assert "escorting Bomber 1" in line
    assert "deepest striker Strike 1-1 0.0nm in" in line
    assert "escort 0.6nm in" in line and "allowed 0.5nm" in line
    assert "trigger reactive" in line and "missile evasion not active" in line
    _place(lua, 12, vx=0)
    _tick(lua, 15)
    _tick(lua, 20)
    assert _task_count(lua) == 1  # latched: no repeat orders


def test_escort_on_course_to_overshoot_is_turned_before_it_does() -> None:
    lua = _escort_world()
    _place(lua, 14.2)  # 300 m/s in: 0.4 NM in after 10 s
    _tick(lua, 5)
    assert _task_count(lua) == 0
    _place(lua, 14)  # 0.6 NM in after 10 s, still outside the WEZ now
    _tick(lua, 10)
    assert _task_count(lua) == 1
    line = next(line for line in _logs(lua) if "ESCORT LIMIT|" in line)
    assert "trigger predicted" in line and "in 10s escort 0.6nm in" in line


def test_deepest_of_several_strikers_sets_the_allowance() -> None:
    lua = _escort_world((("Strike 1", 14.0, True), ("Strike 2", 9.0, True)))
    _place(lua, 8.7, vx=0)  # 4.3 NM in, Strike 2 is 4 NM in: allowed 4.5 NM
    _tick(lua, 10)
    assert _task_count(lua) == 0
    _place(lua, 8.3, vx=0)  # 4.7 NM in
    _tick(lua, 15)
    assert _task_count(lua) == 1
    assert any("deepest striker Strike 2-1 4.0nm in" in line for line in _logs(lua))


def test_dead_striker_no_longer_lets_the_escort_in() -> None:
    lua = _escort_world((("SEAD 1", 7.0, True),))
    _place(lua, 6.7, vx=0)
    _tick(lua, 10)
    assert _task_count(lua) == 0
    lua.execute('units["SEAD 1-1"].alive = false')
    _tick(lua, 15)
    assert _task_count(lua) == 1
    logs = _logs(lua)
    assert any("ESCORT NO STRIKERS|flight=CAP 1" in line for line in logs)
    assert any("ESCORT LIMIT|" in line and "none alive" in line for line in logs)


def test_escort_without_strikers_is_held_to_the_keep_out_line() -> None:
    lua = _escort_world(strikers=())
    _place(lua, 16.5, vx=0)
    _tick(lua, 10)
    assert _task_count(lua) == 0
    _place(lua, 15.5, vx=0)  # inside the keep-out line (WEZ + 3 NM)
    _tick(lua, 15)
    assert _task_count(lua) == 1


def test_escort_above_the_ceiling_is_not_limited() -> None:
    lua = _escort_world()
    _place(lua, 5, alt=16000)
    _tick(lua, 10)
    assert _task_count(lua) == 0


def test_escort_release_waits_for_margin_and_time_then_restores_escort() -> None:
    lua = _escort_world()
    _place(lua, 12.4, vx=0)
    _tick(lua, 10)
    assert _task_count(lua) == 1
    _place(lua, 13.5, vx=0)  # 0.5 NM outside: not yet 3 NM back inside the allowance
    _tick(lua, 15)
    _tick(lua, 30)
    assert _task_count(lua) == 1
    lua = _escort_world()
    _place(lua, 12.4, vx=0)
    _tick(lua, 10)
    _place(lua, 16, vx=0)  # 3 NM outside = allowance - 3 NM, but only 10 s cold
    _tick(lua, 20)
    assert _task_count(lua) == 1
    _tick(lua, 25)
    assert _task_count(lua) == 2
    task = lua.eval('lastTask("CAP 1")')
    assert task.params.route.points[1].task.params.tasks[1].id == "Orbit"
    assert _roe(lua) == 2
    assert any(
        "ESCORT RELEASE|flight=CAP 1" in line and "escort task restored" in line
        for line in _logs(lua)
    )


def test_two_overlapping_sams_give_one_order_and_both_must_clear() -> None:
    second = ("SA-6B", 0.0, 13.0, 14000.0, 20.0)
    lua = _escort_world((("Strike 1", 40.0, True),), sites=[SA6, second])
    _place(lua, 3, z_nm=10, vx=0)  # 10.4 NM from each: 2.6 NM in both
    _tick(lua, 10)
    assert _task_count(lua) == 1
    assert any("from 2 SAMs" in line for line in _logs(lua))
    _place(lua, 0, z_nm=33, vx=0)  # clear of the first, on the second's edge
    _tick(lua, 30)
    assert _task_count(lua) == 1
    _place(lua, 0, z_nm=40, vx=0)
    _tick(lua, 35)
    assert _task_count(lua) == 2


def test_sam_fired_at_another_aircraft_leaves_the_escort_alone() -> None:
    lua = _escort_world()
    _place(lua, 13.5, vx=0)
    _tick(lua, 10)
    _fire(lua, "SA-6 launcher", "Strike 1-1")
    _fire(lua, "SA-6 launcher", None)  # no target reported
    _tick(lua, 15)
    assert _task_count(lua) == 0
    assert not any("BUGOUT" in line or "ESCORT" in line for line in _logs(lua))


def test_escort_beyond_its_limit_while_evading_gets_one_order_then_resumes() -> None:
    lua = _escort_world()
    _place(lua, 13.5, vx=0)
    _tick(lua, 10)
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert any("ESCORT MISSILE|flight=CAP 1" in line for line in _logs(lua))
    _place(lua, 11, vx=0)  # 2 NM in while evading
    _tick(lua, 15)
    assert _task_count(lua) == 1  # one turn-away order; DCS still evades
    limit = next(line for line in _logs(lua) if "ESCORT LIMIT|" in line)
    assert "missile evasion active" in limit and "single order" in limit
    _place(lua, 10, vx=0)  # evasion carries it deeper
    _tick(lua, 20)
    _tick(lua, 25)
    assert _task_count(lua) == 1  # monitored, no new command
    assert sum("ESCORT MONITOR|" in line for line in _logs(lua)) == 2
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 30)
    assert _task_count(lua) == 2  # missile gone, still too deep: turned again
    assert any(
        "ESCORT EVASION OVER|" in line and "turn-away resumed" in line
        for line in _logs(lua)
    )


def test_no_release_while_a_missile_flies_then_reassessed() -> None:
    lua = _escort_world()
    _place(lua, 12.4, vx=0)
    _tick(lua, 10)
    assert _task_count(lua) == 1
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    _place(lua, 17, vx=0)  # clear, but evading
    _tick(lua, 30)
    assert _task_count(lua) == 1
    lua.execute("lastWeapon.alive = false")
    _tick(lua, 35)
    assert any(
        "ESCORT EVASION OVER|" in line and "within its depth limit" in line
        for line in _logs(lua)
    )
    assert _task_count(lua) == 2  # released straight after
    assert any("ESCORT RELEASE|" in line for line in _logs(lua))


def test_escort_wingman_is_turned_on_its_own_controller() -> None:
    lua = _escort_world()
    _place(lua, 14, vx=0)
    _add_wingman(lua, 10)  # 3 NM in
    _tick(lua, 10)
    assert _task_count(lua) == 0
    assert len(_unit_tasks(lua, "CAP 1-2")) == 1
    assert _unit_option(lua, "CAP 1-2", 0) == 4
    lua.execute('units["CAP 1-2"].p.x = ' + str(18 * NM))
    _tick(lua, 30)
    assert _unit_tasks(lua, "CAP 1-2")[-1] == "reset"
    assert _unit_option(lua, "CAP 1-2", 0) == 2


def test_escort_wingman_is_still_checked_while_its_lead_turns_away() -> None:
    lua = _escort_world()
    _place(lua, 12.4, vx=0)
    _add_wingman(lua, 12.8)
    _tick(lua, 10)
    assert _task_count(lua) == 1  # the lead
    assert len(_unit_tasks(lua, "CAP 1-2")) == 0
    lua.execute('units["CAP 1-2"].p.x = ' + str(10 * NM))
    _tick(lua, 15)
    assert len(_unit_tasks(lua, "CAP 1-2")) == 1


# Hard turns onto the cold heading -------------------------------------------


def _hard_turn(lua: Any, unit: str | None = None) -> dict[str, float] | None:
    """The hard turn at the start of the latest route (the group's, or a unit's
    own): its settings by name, or None if that route has none."""
    task = _unit_tasks(lua, unit)[-1] if unit else lua.eval('lastTask("CAP 1")')
    first = task.params.route.points[1].task.params.tasks[1]
    if first is None or first.id != "Aerobatics":
        return None
    manoeuvre = first.params.maneuversSequency[1]
    assert manoeuvre.name == "TURN"
    return {name: p.value for name, p in manoeuvre.params.items()}


def _fly_turn(
    lua: Any,
    start: float,
    heading: float,
    rate: float,
    seconds: float,
    sink: float = 0,
    unit: str = "CAP 1-1",
) -> None:
    """Turns the jet on the spot (rate in degrees a second, right is positive)
    from start, in half-second steps, without any 5-second checks."""
    for i in range(1, int(seconds * 2) + 1):
        h = math.radians(heading + rate * i / 2)
        lua.execute(
            f'units["{unit}"].v = {{ x = {300 * math.cos(h)}, y = {-sink}, z = {300 * math.sin(h)} }}; '
            f'units["{unit}"].p.y = units["{unit}"].p.y - {sink / 2}'
        )
        _advance(lua, start + i / 2)


def _hard_logs(lua: Any, event: str) -> list[str]:
    return [l for l in _logs(lua) if f"|HARD TURN {event}|" in l]


def test_hard_turn_starts_the_cold_route() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)  # heading 170, cold is 000: left is shorter
    _tick(lua, 10)
    turn = _hard_turn(lua)
    assert turn is not None
    assert turn["SIDE"] == 0
    assert turn["SECTOR"] == 171
    assert turn["Ny_req"] == 5
    assert turn["ROLL"] == pytest.approx(78.5, abs=0.1)
    assert turn["UseSmoke"] == 0
    assert turn["StartImmediatly"] == 1
    assert turn["RepeatQty"] == 1
    points = _route_points(lua)
    assert len(points) == 2  # no turn point: straight on to the escape point
    assert points[0].alt == pytest.approx(6000)  # level while turning
    assert points[1].alt == pytest.approx(2000 * FT)
    assert points[1].x > 11 * NM
    assert any("|BUGOUT|" in l and "hard turn left 171 deg" in l for l in _logs(lua))


def test_hard_turn_goes_right_when_that_is_shorter() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-150, vz=-260)  # heading 240
    _tick(lua, 10)
    turn = _hard_turn(lua)
    assert turn is not None
    assert (turn["SIDE"], turn["SECTOR"]) == (1, 120)


def test_hard_turn_done_sends_no_further_orders() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, -10, 17)
    done = _hard_logs(lua, "DONE")
    assert len(done) == 1
    assert "15.5s" in done[0] and "peak 5." in done[0]
    assert _task_count(lua) == 1  # the route goes on by itself
    assert _reissues(lua) == []
    assert _jet(lua, "CAP 1-1").hardTurn is None


def test_watchdog_waits_for_a_hard_turn_then_works_again() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    for at in (10, 15, 20):  # closing on the SAM on paper, but turning
        _fly_turn(lua, at, 170.5 - 5 * (at - 10), -5, 5)
        lua.execute("samLeash._test.tick()")
    assert _reissues(lua) == []
    assert _jet(lua, "CAP 1-1").hardTurn is not None
    _fly_turn(lua, 25, 95.5, -10, 10)
    assert len(_hard_logs(lua, "DONE")) == 1
    _close_in(lua, 11, 40, 4)  # turns back in afterwards: told again
    assert any("not following cold order" in l for l in _reissues(lua))


def test_small_turn_is_a_normal_turn() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=200, vz=220)  # heading 048
    _tick(lua, 10)
    assert _hard_turn(lua) is None
    assert not any("normal turn" in l for l in _logs(lua))


@pytest.mark.parametrize(
    "alt,vx,why",
    [(6000, -150, "too slow"), (800, -300, "too low")],
)
def test_too_slow_or_too_low_is_a_normal_turn(alt: float, vx: float, why: str) -> None:
    lua = _world([SA6])
    _place(lua, 11, alt=alt, vx=vx)
    _tick(lua, 10)
    assert _hard_turn(lua) is None
    assert any("|BUGOUT|" in l and why in l for l in _logs(lua))


def test_high_ground_ahead_is_a_normal_turn() -> None:
    lua = _world([SA6])
    lua.execute("land.getHeight = function() return 5500 end")
    _place(lua, 11)
    _tick(lua, 10)
    assert _hard_turn(lua) is None


def test_shot_at_jet_gets_a_normal_turn() -> None:
    lua = _world([SA6])
    _place(lua, 19.8, vx=-200)
    lua.execute("now = 10")
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    assert _task_count(lua) == 1
    assert _hard_turn(lua) is None
    assert any("missile in flight" in l for l in _logs(lua))


def test_missile_during_a_hard_turn_stops_it() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, -10, 3)
    _fire(lua, "SA-6 launcher", "CAP 1-1")
    _fly_turn(lua, 13, 140.5, 0, 1)
    assert len(_hard_logs(lua, "STOPPED")) == 1
    assert _hard_turn(lua) is None  # the normal route, for DCS to evade from
    assert _task_count(lua) == 2
    assert _jet(lua, "CAP 1-1").hardTurnAfter is None  # nothing wrong with the turn


def test_hard_turn_that_does_not_happen_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, 0, 7.5)
    assert _hard_logs(lua, "FAILED") == []  # still rolling in, for all we know
    _fly_turn(lua, 17.5, 170.5, 0, 1)
    failed = _hard_logs(lua, "FAILED")
    assert len(failed) == 1 and "not turning" in failed[0]
    assert _task_count(lua) == 2
    assert _hard_turn(lua) is None
    assert len(_route_points(lua)) == 3  # the normal route, turn point included
    _fly_turn(lua, 18.5, 170.5, 0, 10)
    assert _task_count(lua) == 2  # and nobody is watching the old turn


def test_hard_turn_the_wrong_way_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, 10, 9)
    assert "not turning" in _hard_logs(lua, "FAILED")[0]


def test_hard_turn_that_stops_half_way_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, -10, 7)
    _fly_turn(lua, 17, 100.5, 0, 6)
    assert "not turning" in _hard_logs(lua, "FAILED")[0]


def test_hard_turn_losing_height_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, -10, 6, sink=150)
    assert "losing too much height" in _hard_logs(lua, "FAILED")[0]


def test_hard_turn_taking_too_long_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, -4, 36)
    assert "taking too long" in _hard_logs(lua, "FAILED")[0]


def test_dropped_hard_turn_falls_back() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    lua.execute('groups["CAP 1"].controller.lost = true')
    _fly_turn(lua, 10, 170.5, -10, 1)
    assert "order dropped" in _hard_logs(lua, "FAILED")[0]


def test_no_hard_turn_for_a_minute_after_one_failed() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, 0, 8.5)
    lua.execute('now = 60; samLeash._test.orderCold("CAP 1", "CAP 1-1", "T", "test")')
    assert _hard_turn(lua) is None
    lua.execute('now = 80; samLeash._test.orderCold("CAP 1", "CAP 1-1", "T", "test")')
    assert _hard_turn(lua) is not None


def test_new_sam_during_a_hard_turn_works_out_the_rest_again() -> None:
    east = ("Hawk", 11.0, 13.0, 15000.0, 18.0)
    lua = _world([SA6, east])
    _place(lua, 11, vx=-300, vz=-50)  # heading 190
    _tick(lua, 10)
    first = _hard_turn(lua)
    assert first is not None
    _fly_turn(lua, 10, 190.5, 10, 2)
    _place(lua, 11, vx=-260, vz=-150, z_nm=7)  # 11 NM from the Hawk, inside its line
    _tick(lua, 12)
    second = _hard_turn(lua)
    assert second is not None
    assert _task_count(lua) == 2
    assert second["SIDE"] == 1 and second["SECTOR"] < first["SECTOR"]
    _fly_turn(lua, 12, 210, 10, 14)
    assert len(_hard_logs(lua, "DONE")) == 1  # only the new turn is watched


def test_wingman_hard_turn_is_its_own() -> None:
    lua = _world([SA6])
    _place(lua, 40, vx=0)
    _add_wingman(lua, 11)
    _place(lua, 11, vx=-300, vz=50, unit="CAP 1-2")
    _tick(lua, 10)
    assert _task_count(lua) == 0  # the lead is untouched
    turn = _hard_turn(lua, "CAP 1-2")
    assert turn is not None and turn["SIDE"] == 0
    _fly_turn(lua, 10, 170.5, 0, 9, unit="CAP 1-2")
    assert "unit=CAP 1-2" in _hard_logs(lua, "FAILED")[0]
    assert _task_count(lua) == 0
    assert _hard_turn(lua, "CAP 1-2") is None


def test_release_ends_the_watch_on_a_hard_turn() -> None:
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    lua.execute('samLeash._test.release("CAP 1", "CAP 1-1", "test")')
    count = _task_count(lua)
    _fly_turn(lua, 10, 170.5, 0, 10)
    assert _task_count(lua) == count
    assert not any("|HARD TURN" in l for l in _logs(lua))


def test_lead_killed_during_a_hard_turn_ends_the_watch() -> None:
    lua = _world([SA6])
    _add_wingman(lua, 40)
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    count = _task_count(lua)
    lua.execute(
        'units["CAP 1-1"].alive = false; table.remove(groups["CAP 1"].units, 1)'
    )
    _fly_turn(lua, 10, 170.5, 0, 10)
    assert _task_count(lua) == count
    assert not any("|HARD TURN" in l or "ERROR" in l for l in _logs(lua))


def test_hard_turn_switched_off_is_the_normal_turn() -> None:
    lua = _world([SA6], hard_turns=False)
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    assert _hard_turn(lua) is None
    assert len(_route_points(lua)) == 3
    assert not any("turn (" in l or "HARD TURN" in l for l in _logs(lua))


def test_drag_uses_a_hard_turn_and_falls_back() -> None:
    lua = _drag_world()
    _mig(lua, 14)
    _tick(lua, 10)
    turn = _hard_turn(lua)
    assert turn is not None and turn["SECTOR"] == 180
    assert _route_points(lua)[0].alt == pytest.approx(6000)
    assert any("|DRAG START|" in l and "hard turn" in l for l in _logs(lua))
    _fly_turn(lua, 10, 180, 0, 9)
    assert "not turning" in _hard_logs(lua, "FAILED")[0]
    assert _tactic(lua) == "DRAG"
    assert _hard_turn(lua) is None
    assert _task_count(lua) == 2


def test_leash_taking_over_a_drag_ends_the_drags_hard_turn() -> None:
    lua = _drag_world()
    _mig(lua, 14)
    _tick(lua, 10)
    _place(lua, 11, vx=-300, vz=50)
    lua.execute("samLeash._test.tick()")  # the leash orders its own hard turn
    assert _task_count(lua) == 2
    _fly_turn(lua, 10, 170.5, -10, 17)
    assert len(_hard_logs(lua, "DONE")) == 1
    assert _task_count(lua) == 2


def _dive(lua: Any, speed: float, angle: float, alt: float) -> None:
    """CAP 1-1 at 11 NM heading 170 at the SA-6, diving (or climbing, angle > 0)."""
    a, h = math.radians(angle), math.radians(170)
    flat = speed * math.cos(a)
    _place(lua, 11, alt=alt)
    lua.execute(
        f'units["CAP 1-1"].v = {{ x = {flat * math.cos(h)}, '
        f"y = {speed * math.sin(a)}, z = {flat * math.sin(h)} }}"
    )


@pytest.mark.parametrize("angle,word", [(-13, "dive"), (-40, "dive"), (11, "climb")])
def test_hard_turn_from_a_dive_or_climb(angle: float, word: str) -> None:
    lua = _world([SA6])
    _dive(lua, 260, angle, 6500)
    _tick(lua, 10)
    turn = _hard_turn(lua)
    assert turn is not None and turn["SECTOR"] == 170
    # Ordered where the jet can be level, not back where it came from.
    if angle < 0:
        assert 6500 - 1000 < turn["InitAltitude"] < 6500 - 100
    else:
        assert 6500 + 50 < turn["InitAltitude"] < 6500 + 200
    assert _route_points(lua)[0].alt == pytest.approx(turn["InitAltitude"])
    assert any(f"from a {abs(angle)} deg {word}" in l for l in _logs(lua))


def test_dive_that_levels_off_too_low_is_a_normal_turn() -> None:
    lua = _world([SA6])
    _dive(lua, 260, 0, 1500)
    _tick(lua, 10)
    assert _hard_turn(lua) is not None  # level at 4,900 ft: high enough
    lua = _world([SA6])
    _dive(lua, 260, -40, 1500)
    _tick(lua, 10)
    assert _hard_turn(lua) is None
    assert any("too low" in l for l in _logs(lua))


def test_steep_dive_is_given_time_to_level_off_and_turn() -> None:
    """An F-14 at 730 kt in a 58 degree dive (flown 2026-12-19) lost 5,700 ft
    and needed 8 s to level off; it was called off after 2 s."""
    lua = _world([SA6])
    _dive(lua, 376, -58, 5500)
    _tick(lua, 10)
    assert _hard_turn(lua) is not None
    _fly_turn(lua, 10, 170, 0, 8, sink=215)  # 5,600 ft, no turn yet
    _fly_turn(lua, 18, 170, 0, 2)  # rolling in
    _fly_turn(lua, 20, 170, -8, 20)
    assert _hard_logs(lua, "FAILED") == []
    assert len(_hard_logs(lua, "DONE")) == 1
    assert _task_count(lua) == 1


def test_dive_that_never_levels_off_falls_back() -> None:
    lua = _world([SA6])
    _dive(lua, 260, -20, 6500)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170, 0, 12, sink=100)
    assert "losing too much height" in _hard_logs(lua, "FAILED")[0]


def test_jet_already_turning_the_other_way_is_given_time() -> None:
    """Two jets flown 2026-12-19 were still rolling out of the opposite turn
    when they were called off after 5 s."""
    lua = _world([SA6])
    _place(lua, 11, vx=-300, vz=50)
    _tick(lua, 10)
    _fly_turn(lua, 10, 170.5, 5, 2.5)
    _fly_turn(lua, 12.5, 183, -5, 3)
    _fly_turn(lua, 15.5, 168, -9, 18)
    assert _hard_logs(lua, "FAILED") == []
    assert len(_hard_logs(lua, "DONE")) == 1


def test_drag_from_a_dive_turns_at_the_level_off_height() -> None:
    lua = _drag_world()
    lua.execute('units["CAP 1-1"].v = { x = -250, y = -70, z = 0 }')
    _mig(lua, 14)
    _tick(lua, 10)
    turn = _hard_turn(lua)
    assert turn is not None and turn["InitAltitude"] < 5900
    assert _route_points(lua)[0].alt == pytest.approx(turn["InitAltitude"])
