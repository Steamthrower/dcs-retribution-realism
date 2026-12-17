"""Runs the S_EVENT_HIT handler in resources/plugins/base/dcs_retribution.lua
under Lua 5.1 (as DCS does) against a small fake of the DCS scripting API.

Pins the performance rules: non-aircraft hits are dropped straight away, the
state is only marked for saving on an aircraft's first hit, and an aircraft on
the ground never has more than one health check pending.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "resources"
    / "plugins"
    / "base"
    / "dcs_retribution.lua"
)

FAKE_DCS = r"""
now = 0
scheduled = {}
units = {}
saved_state = nil

function os.getenv(_name) return nil end

timer = {
    getTime = function() return now end,
    scheduleFunction = function(f, arg, t)
        scheduled[#scheduled + 1] = {f = f, arg = arg, t = t}
    end,
}

-- Advance mission time, running everything due (rescheduling when a function
-- returns a time, as DCS does).
function run_until(t)
    now = t
    local ran = true
    while ran do
        ran = false
        for i, s in ipairs(scheduled) do
            if s.t <= now then
                table.remove(scheduled, i)
                local again = s.f(s.arg, s.t)
                if again then
                    scheduled[#scheduled + 1] = {f = s.f, arg = s.arg, t = again}
                end
                ran = true
                break
            end
        end
    end
end

function pending_health_checks()
    local n = 0
    for _, s in ipairs(scheduled) do
        if type(s.arg) == "string" then n = n + 1 end
    end
    return n
end

mist = {
    Logger = {new = function(self) return {info = function() end, error = function() end} end},
    addEventHandler = function(f) handler = f end,
    scheduleFunction = function() end,
    message = {add = function() end},
    getHeading = function() return 0 end,
    DBs = {},
}
json = {encode = function(self, t) saved_state = t; return "{}" end}
world = {event = {
    S_EVENT_HIT = 2, S_EVENT_CRASH = 5, S_EVENT_DEAD = 8, S_EVENT_LAND = 4,
    S_EVENT_MISSION_END = 12, S_EVENT_KILL = 28, S_EVENT_UNIT_LOST = 30,
}}
Object = {Category = {UNIT = 1, WEAPON = 2, STATIC = 3, SCENERY = 5}}
Unit = {
    Category = {AIRPLANE = 0, HELICOPTER = 1, GROUND_UNIT = 2, SHIP = 3, STRUCTURE = 4},
    getByName = function(name) return units[name] end,
}

function make_unit(name, unit_category, in_air, life)
    local u = {name = name, uc = unit_category, in_air = in_air, life = life, exists = true}
    function u:getCategory() return Object.Category.UNIT, self.uc end
    function u:getName() return self.name end
    function u:inAir() return self.in_air end
    function u:getLife() return self.life end
    function u:isExist() return self.exists end
    units[name] = u
    return u
end

function hit(target)
    handler({id = world.event.S_EVENT_HIT, target = target})
end

function count(t)
    local n = 0
    for _ in pairs(t) do n = n + 1 end
    return n
end
"""


@pytest.fixture
def lua(tmp_path: Path) -> Any:
    lupa = pytest.importorskip("lupa.lua51")
    runtime = lupa.LuaRuntime()
    runtime.execute(FAKE_DCS)
    # Point the state file at a temporary folder.
    runtime.execute(f"dcsRetribution = {{installPath = [[{tmp_path}]]}}")
    runtime.execute(SCRIPT.read_text(encoding="utf-8"))
    runtime.execute("dirty_state = false")
    return runtime


def test_ground_vehicle_hit_is_ignored(lua: Any) -> None:
    lua.execute("hit(make_unit('Tank', Unit.Category.GROUND_UNIT, false, 2))")
    assert lua.eval("count(hit_aircraft)") == 0
    assert lua.eval("pending_health_checks()") == 0
    assert lua.eval("dirty_state") is False


def test_non_unit_and_missing_targets_are_ignored(lua: Any) -> None:
    lua.execute("""
        local weapon = {getCategory = function() return Object.Category.WEAPON end}
        hit(weapon)
        hit(nil)
        hit({})
        """)
    assert lua.eval("count(hit_aircraft)") == 0


def test_airborne_aircraft_hit_is_flagged_once(lua: Any) -> None:
    lua.execute("jet = make_unit('Jet', Unit.Category.AIRPLANE, true, 10)")
    lua.execute("hit(jet)")
    assert lua.eval("hit_aircraft['Jet']") is True
    assert lua.eval("dirty_state") is True

    # Later hits don't ask for another save.
    lua.execute("dirty_state = false; hit(jet); hit(jet)")
    assert lua.eval("dirty_state") is False
    # In the air: no health check.
    assert lua.eval("pending_health_checks()") == 0


def test_parked_aircraft_gets_one_health_check_with_latest_value(lua: Any) -> None:
    lua.execute("jet = make_unit('Parked', Unit.Category.AIRPLANE, false, 30)")
    lua.execute("hit(jet); hit(jet)")
    assert lua.eval("pending_health_checks()") == 1

    # Hit again half a second later, then wrecked.
    lua.execute("now = 0.5; hit(jet); jet.life = 0.8")
    assert lua.eval("pending_health_checks()") == 1

    # The check due at 1 s waits for the 0.5 s hit to settle.
    lua.execute("run_until(1.0)")
    assert lua.eval("parked_health['Parked']") is None
    assert lua.eval("pending_health_checks()") == 1

    lua.execute("run_until(1.5)")
    assert lua.eval("parked_health['Parked']") == pytest.approx(0.8)
    assert lua.eval("pending_health_checks()") == 0
    assert lua.eval("hit_aircraft['Parked']") is True


def test_parked_helicopter_is_checked(lua: Any) -> None:
    lua.execute("helo = make_unit('Helo', Unit.Category.HELICOPTER, false, 12)")
    lua.execute("hit(helo); run_until(1.0)")
    assert lua.eval("parked_health['Helo']") == 12


def test_disappeared_wreck_is_recorded_as_destroyed(lua: Any) -> None:
    lua.execute("jet = make_unit('Gone', Unit.Category.AIRPLANE, false, 30)")
    lua.execute("hit(jet); units['Gone'] = nil; run_until(1.0)")
    assert lua.eval("parked_health['Gone']") == 0


def test_errors_inside_the_handler_do_not_escape(lua: Any) -> None:
    lua.execute("""
        broken = make_unit('Broken', Unit.Category.AIRPLANE, false, 5)
        function broken:inAir() error('object does not exist') end
        hit(broken)
        """)
    # Flagged before the failing call; no check scheduled.
    assert lua.eval("hit_aircraft['Broken']") is True
    assert lua.eval("pending_health_checks()") == 0


def test_mission_end_saves_hits_and_pending_health(lua: Any) -> None:
    lua.execute("jet = make_unit('Late', Unit.Category.AIRPLANE, false, 0.5)")
    lua.execute("hit(jet)")
    lua.execute("handler({id = world.event.S_EVENT_MISSION_END})")
    assert lua.eval("saved_state.hit_aircraft['Late']") is True
    assert lua.eval("saved_state.parked_health['Late']") == pytest.approx(0.5)
    assert lua.eval("saved_state.mission_ended") is True


# --- Collisions -----------------------------------------------------------
# DCS reports two aircraft (or an aircraft and a ship or object) colliding as a
# hit, and sometimes a kill, with the other object as the "weapon". Those are
# not weapon hits or kill credits, so "Non-combat aircraft losses don't count"
# forgives an aircraft lost that way.


def test_collision_hit_is_not_a_weapon_hit(lua: Any) -> None:
    lua.execute("""
        e2 = make_unit('E-2', Unit.Category.AIRPLANE, false, 30)
        f14 = make_unit('F-14', Unit.Category.AIRPLANE, false, 30)
        ship = make_unit('Carrier', Unit.Category.SHIP, false, 100)
        handler({id = world.event.S_EVENT_HIT, target = e2, weapon = f14})
        handler({id = world.event.S_EVENT_HIT, target = f14, weapon = ship})
        """)
    assert lua.eval("count(hit_aircraft)") == 0
    assert lua.eval("pending_health_checks()") == 0
    assert lua.eval("dirty_state") is False


def test_collision_with_static_object_is_not_a_weapon_hit(lua: Any) -> None:
    lua.execute("""
        jet = make_unit('Jet', Unit.Category.AIRPLANE, false, 30)
        crane = {getCategory = function() return Object.Category.STATIC end}
        handler({id = world.event.S_EVENT_HIT, target = jet, weapon = crane})
        """)
    assert lua.eval("count(hit_aircraft)") == 0


def test_weapon_hit_still_counts(lua: Any) -> None:
    lua.execute("""
        jet = make_unit('Jet', Unit.Category.AIRPLANE, true, 30)
        shooter = make_unit('Shooter', Unit.Category.AIRPLANE, true, 30)
        function shooter:getTypeName() return 'MiG-21Bis' end
        missile = {getCategory = function() return Object.Category.WEAPON end}
        handler({id = world.event.S_EVENT_HIT, target = jet, initiator = shooter,
                 weapon = missile, weapon_name = 'R-60M'})
        """)
    assert lua.eval("hit_aircraft['Jet']") is True


def test_collision_kill_is_a_death_without_kill_credit(lua: Any) -> None:
    lua.execute("""
        e2 = make_unit('E-2', Unit.Category.AIRPLANE, false, 30)
        f14 = make_unit('F-14', Unit.Category.AIRPLANE, false, 30)
        handler({id = world.event.S_EVENT_KILL, target = e2, weapon = f14})
        """)
    assert lua.eval("count(kill_events)") == 0
    assert lua.eval("collision_kill_events[1]") == "E-2"
    assert lua.eval("dirty_state") is True


def test_collision_kill_given_by_weapon_name_only(lua: Any) -> None:
    lua.execute("""
        e2 = make_unit('E-2', Unit.Category.AIRPLANE, false, 30)
        f14 = make_unit('F-14', Unit.Category.AIRPLANE, false, 30)
        function f14:getTypeName() return 'F-14B' end
        handler({id = world.event.S_EVENT_KILL, target = e2, initiator = f14,
                 weapon_name = 'F-14B'})
        """)
    assert lua.eval("count(kill_events)") == 0
    assert lua.eval("count(collision_kill_events)") == 1


def test_weapon_kill_is_credited(lua: Any) -> None:
    lua.execute("""
        jet = make_unit('Jet', Unit.Category.AIRPLANE, true, 30)
        shooter = make_unit('Shooter', Unit.Category.AIRPLANE, true, 30)
        function shooter:getTypeName() return 'MiG-21Bis' end
        handler({id = world.event.S_EVENT_KILL, target = jet, initiator = shooter,
                 weapon_name = 'GSh-23'})
        """)
    assert lua.eval("kill_events[1]") == "Jet"
    assert lua.eval("count(collision_kill_events)") == 0


def test_broken_weapon_object_still_credits_the_kill(lua: Any) -> None:
    lua.execute("""
        jet = make_unit('Jet', Unit.Category.AIRPLANE, true, 30)
        gone = {getCategory = function() error('object does not exist') end}
        handler({id = world.event.S_EVENT_KILL, target = jet, weapon = gone})
        """)
    assert lua.eval("kill_events[1]") == "Jet"


def test_mission_end_saves_collision_kills(lua: Any) -> None:
    lua.execute("""
        e2 = make_unit('E-2', Unit.Category.AIRPLANE, false, 30)
        f14 = make_unit('F-14', Unit.Category.AIRPLANE, false, 30)
        handler({id = world.event.S_EVENT_KILL, target = e2, weapon = f14})
        handler({id = world.event.S_EVENT_MISSION_END})
        """)
    assert lua.eval("saved_state.collision_kill_events[1]") == "E-2"
