-- the state.json file will be updated according to this schedule and on mission end
local WRITESTATE_SCHEDULE_IN_SECONDS = 15

logger = mist.Logger:new("DCSRetribution", "info")
logger:info("Check that json.lua is loaded : json = "..tostring(json))

crash_events = {} -- killed aircraft will be added via S_EVENT_CRASH event
dead_events = {} -- killed units will be added via S_EVENT_DEAD event
unit_lost_events = {} -- killed units will be added via S_EVENT_UNIT_LOST
kill_events = {} -- killed units will be added via S_EVENT_KILL 
collision_kill_events = {} -- units killed in a collision (S_EVENT_KILL with another object as the "weapon"): dead, but no kill credit
base_capture_events = {}
destroyed_objects_positions = {} -- will be added via S_EVENT_DEAD event
ammo_reports = {} -- limited precision munitions: unit name -> {DCS weapon type name -> count}
hit_aircraft = {} -- aircraft hit by any weapon at least once (S_EVENT_HIT): unit name -> true
parked_health = {} -- aircraft hit on the ground: unit name -> health about 1 s after the latest hit
mission_ended = false
dirty_state = false -- Track if state has changed and needs writing

local function ends_with(str, ending)
   return ending == "" or str:sub(-#ending) == ending
end

local function messageAll(message)
    local msg = {}
    msg.text = message
    msg.displayTime = 25
    msg.msgFor = {coa = {'all'}}
    mist.message.add(msg)
end

function write_state()
    local _debriefing_file_location = debriefing_file_location
    if not debriefing_file_location or debriefing_file_location == "" then
        error("Unable to save DCS Retribution state: debriefing file path is unavailable")
    end

    if not json then
        error("Unable to save DCS Retribution state, JSON library is not loaded")
    end

    local fp, open_error = io.open(_debriefing_file_location, 'w')
    if not fp then
        error("Unable to open state file for writing: "..tostring(_debriefing_file_location).." ("..tostring(open_error)..")")
    end
    local game_state = {
        ["crash_events"] = crash_events,
        ["dead_events"] = dead_events,
        ["base_capture_events"] = base_capture_events,
		["unit_lost_events"] = unit_lost_events,
		["kill_events"] = kill_events,
        ["collision_kill_events"] = collision_kill_events,
        ["mission_ended"] = mission_ended,
        ["destroyed_objects_positions"] = destroyed_objects_positions,
        ["ammo_reports"] = ammo_reports,
        ["hit_aircraft"] = hit_aircraft,
        ["parked_health"] = parked_health,
    }
    local ok, write_error = pcall(function()
        fp:write(json:encode(game_state))
    end)
    fp:close()
    if not ok then
        error(write_error)
    end
end

local function canWrite(name)
    local f = io.open(name, "a")
    if f then
        f:close()
        return true
    end
    return false
end

local function testDebriefingFilePath(folderPath, folderName, useCurrentStamping)
    if folderPath then
        local filePath = nil
        if not ends_with(folderPath, "\\") then
            folderPath = folderPath .. "\\"
        end
        if useCurrentStamping then
            filePath = string.format("%sstate-%s.json",folderPath, tostring(os.time()))
        else 
            filePath = string.format("%sstate.json",folderPath)
        end
        local isOk = canWrite(filePath)
        if isOk then 
            logger:info(string.format("The state.json file will be created in %s : (%s)",folderName, filePath))
            return filePath
        end
    end
    return nil
end

local function discoverDebriefingFilePath()   
    -- establish a search pattern into the following modes
    -- 1. Environment variable RETRIBUTION_EXPORT_DIR, to support dedicated server hosting
    -- 2. Embedded DCS Retribution dcsRetribution.installPath (set by the app to its install path), to support locally hosted single player
    -- 3. System temporary folder, as set in the TEMP environment variable
    -- 4. Working directory.
    
    local useCurrentStamping = nil
    if os then  
        useCurrentStamping = os.getenv("RETRIBUTION_EXPORT_STAMPED_STATE")
    end

    local installPath = nil
    if dcsRetribution then
        installPath = dcsRetribution.installPath
    end
    
    if os then
        local result = nil
        -- try using the RETRIBUTION_EXPORT_DIR environment variable
        result = testDebriefingFilePath(os.getenv("RETRIBUTION_EXPORT_DIR"), "RETRIBUTION_EXPORT_DIR", useCurrentStamping)
        if result then
            return result
        end
        -- no joy ? maybe there is a valid path in the mission ?
        result = testDebriefingFilePath(installPath, "the DCS Retribution install folder", useCurrentStamping)
        if result then
            return result
        end
        -- there's always the possibility of using the system temporary folder
        result = testDebriefingFilePath(os.getenv("TEMP"), "TEMP", useCurrentStamping)
        if result then
            return result
        end
    end

    -- nothing worked, let's try the last resort folder : current directory.
    if lfs then
        return testDebriefingFilePath(lfs.writedir().."Missions\\", "the working directory", useCurrentStamping)
    end
    
    return nil
end

debriefing_file_location = discoverDebriefingFilePath()
local error_message_shown = false

write_state_error_handling = function()
    local _debriefing_file_location = debriefing_file_location
    if not debriefing_file_location then 
        _debriefing_file_location = "[nil]"
        logger:error("Unable to find where to write DCS Retribution state")
    end

    -- Only write if state has changed since last write
    if dirty_state then
        if pcall(write_state) then
            dirty_state = false -- Reset dirty flag after successful write
            error_message_shown = false
        else
            if not error_message_shown then
                messageAll("Unable to write DCS Retribution state to ".._debriefing_file_location..
                        "\nYou can abort the mission in DCS Retribution.\n"..
                        "\n\nPlease fix your setup in DCS Retribution, make sure you are pointing to the right installation directory from the File/Preferences menu. Then after fixing the path restart DCS Retribution, and then restart DCS."..
                        "\n\nYou can also try to fix the issue manually by replacing the file <dcs_installation_directory>/Scripts/MissionScripting.lua by the one provided there : <dcs_retribution_folder>/resources/scripts/MissionScripting.lua. And then restart DCS. (This will also have to be done again after each DCS update)"..
                        "\n\nIt's not worth playing, the state of the mission will not be recorded.")
                error_message_shown = true
            end
        end
    end

    -- Reschedule quickly if mission is over and we still have unsaved changes,
    -- otherwise use the normal cadence.
    local next_schedule_in_seconds = WRITESTATE_SCHEDULE_IN_SECONDS
    if mission_ended and dirty_state then
        next_schedule_in_seconds = 1
    end
    mist.scheduleFunction(write_state_error_handling, {}, timer.getTime() + next_schedule_in_seconds)
end

-- Limited precision munitions: what each tracked player aircraft still carries
-- when it lands (the latest landing wins) and at mission end. Retribution works
-- out what was fired from what it loaded. No S_EVENT_SHOT, to keep this cheap.
local munitions_tracked = nil

local function is_munitions_tracked(name)
    if munitions_tracked == nil then
        if not dcsRetribution or type(dcsRetribution.MunitionsTracked) ~= "table" then
            return false
        end
        munitions_tracked = {}
        for _, tracked_name in pairs(dcsRetribution.MunitionsTracked) do
            munitions_tracked[tracked_name] = true
        end
    end
    return munitions_tracked[name] == true
end

local function report_ammo(unit)
    if not unit or not unit.getName then
        return
    end
    local ok, name = pcall(unit.getName, unit)
    if not ok or not name or not is_munitions_tracked(name) then
        return
    end
    local counts = {}
    local ammo_ok, ammo = pcall(unit.getAmmo, unit)
    if ammo_ok and ammo then
        for _, entry in pairs(ammo) do
            local type_name = entry.desc and entry.desc.typeName
            if type_name then
                counts[type_name] = (counts[type_name] or 0) + (entry.count or 0)
            end
        end
    end
    -- An empty report still means "landed with nothing left".
    counts["__reported"] = 1
    ammo_reports[name] = counts
    dirty_state = true
end

local function report_all_ammo()
    if not dcsRetribution or type(dcsRetribution.MunitionsTracked) ~= "table" then
        return
    end
    for _, name in pairs(dcsRetribution.MunitionsTracked) do
        local unit = Unit.getByName(name)
        if unit and unit:isExist() then
            report_ammo(unit)
        end
    end
end

-- Aircraft hits. Two uses:
-- * "Non-combat aircraft losses don't count": was this aircraft ever hit by a
--   weapon (friendly fire too)? Only the first hit is recorded.
-- * Parked aircraft: DCS often never reports wrecked uncontrolled aircraft as
--   dead, so for an aircraft hit on the ground its health is read about 1 s
--   later and Retribution treats health <= 1 as destroyed. Ported from DCS
--   Liberation 11.0.0 (dcs_liberation.lua update_hit_points).
-- S_EVENT_HIT fires for every bullet and fragment that hits anything, so
-- everything that isn't a plane or helicopter returns straight away, and
-- nothing is written or scheduled per hit beyond the first hit on an aircraft
-- and one pending health check per aircraft on the ground.
local HEALTH_CHECK_DELAY_SECONDS = 1 -- getLife() is sometimes stale at the moment of the hit
local OBJECT_CATEGORY_UNIT = Object.Category.UNIT
local OBJECT_CATEGORY_STATIC = Object.Category.STATIC
local UNIT_CATEGORY_AIRPLANE = Unit.Category.AIRPLANE
local UNIT_CATEGORY_HELICOPTER = Unit.Category.HELICOPTER
local health_check_pending = {} -- unit name -> true while a health check is scheduled
local last_ground_hit_time = {} -- unit name -> mission time of its latest hit on the ground

local function record_parked_health(name)
    local health = 0 -- a wreck that has disappeared is destroyed
    local unit = Unit.getByName(name)
    if unit and unit:isExist() then
        health = unit:getLife()
    end
    parked_health[name] = health
    dirty_state = true
end

local function parked_health_check(name, time)
    local settle_time = (last_ground_hit_time[name] or 0) + HEALTH_CHECK_DELAY_SECONDS
    if settle_time > time then
        -- Hit again since this check was scheduled: check once that hit settles.
        return settle_time
    end
    health_check_pending[name] = nil
    pcall(record_parked_health, name)
    return nil
end

local function flush_parked_health_checks()
    for name in pairs(health_check_pending) do
        health_check_pending[name] = nil
        pcall(record_parked_health, name)
    end
end

-- In a collision DCS gives the other aircraft, ship or object as the event's
-- "weapon" (a Unit or StaticObject, not a Weapon), usually with no shooter.
-- That is neither a weapon hit nor a kill: with "Non-combat aircraft losses
-- don't count" on, an aircraft lost in a collision is forgiven. Some events
-- only carry a weapon name; a name equal to the initiator's own type is the
-- same thing.
local function is_collision(event)
    local weapon = event.weapon
    if weapon and weapon.getCategory then
        local category = weapon:getCategory()
        if category == OBJECT_CATEGORY_UNIT or category == OBJECT_CATEGORY_STATIC then
            return true
        end
    end
    local weapon_name = event.weapon_name
    local initiator = event.initiator
    if weapon_name and initiator and initiator.getTypeName then
        return initiator:getTypeName() == weapon_name
    end
    return false
end

local function on_hit(event)
    local target = event.target
    -- Current DCS returns the object category and the unit category together.
    local object_category, unit_category = target:getCategory()
    if object_category ~= OBJECT_CATEGORY_UNIT then
        return
    end
    if unit_category ~= UNIT_CATEGORY_AIRPLANE and unit_category ~= UNIT_CATEGORY_HELICOPTER then
        return
    end
    if is_collision(event) then
        return
    end
    local name = target:getName()
    if not name then
        return
    end
    if not hit_aircraft[name] then
        hit_aircraft[name] = true
        dirty_state = true
    end
    if target:inAir() then
        return
    end
    local now = timer.getTime()
    last_ground_hit_time[name] = now
    if not health_check_pending[name] then
        health_check_pending[name] = true
        timer.scheduleFunction(parked_health_check, name, now + HEALTH_CHECK_DELAY_SECONDS)
    end
end

local EVENT_HIT = world.event.S_EVENT_HIT
local EVENT_CRASH = world.event.S_EVENT_CRASH
local EVENT_UNIT_LOST = world.event.S_EVENT_UNIT_LOST
local EVENT_KILL = world.event.S_EVENT_KILL
local EVENT_DEAD = world.event.S_EVENT_DEAD
local EVENT_LAND = world.event.S_EVENT_LAND
local EVENT_MISSION_END = world.event.S_EVENT_MISSION_END

activeWeapons = {}
local function onEvent(event)
    local id = event.id
    if id == EVENT_HIT then
        local target = event.target
        if target and target.getCategory then
            pcall(on_hit, event)
        end
        return
    end

    if id == EVENT_CRASH and event.initiator then
        crash_events[#crash_events + 1] = event.initiator.getName(event.initiator)
        dirty_state = true
    end
   
    if id == EVENT_UNIT_LOST and event.initiator then
        unit_lost_events[#unit_lost_events + 1] = event.initiator.getName(event.initiator)
        dirty_state = true
    end
	
	if id == EVENT_KILL and event.target then
        local name = event.target.getName(event.target)
        local ok, collided = pcall(is_collision, event)
        if ok and collided then
            collision_kill_events[#collision_kill_events + 1] = name
        else
            kill_events[#kill_events + 1] = name
        end
        dirty_state = true
    end

    if id == EVENT_DEAD and event.initiator and event.initiator.getName then
        dead_events[#dead_events + 1] = event.initiator.getName(event.initiator)
        local position = event.initiator.getPosition(event.initiator)
        local destruction = {}
        destruction.x = position.p.x
        destruction.y = position.p.y
        destruction.z = position.p.z
        destruction.type = event.initiator:getTypeName()
        destruction.orientation = mist.getHeading(event.initiator) * 57.3
        -- Only track actual units/buildings, not debris/crash models
        if destruction.type ~= nil and 
           string.find(destruction.type, "GENERIC_CRASH_MODEL") == nil and
           string.find(destruction.type, "_CRASH") == nil then
            destroyed_objects_positions[#destroyed_objects_positions + 1] = destruction
        end
        dirty_state = true
    end

    if id == EVENT_LAND and event.initiator then
        report_ammo(event.initiator)
    end

    if id == EVENT_MISSION_END then
        pcall(report_all_ammo)
        flush_parked_health_checks()
        mission_ended = true
        dirty_state = true
        if pcall(write_state) then
            dirty_state = false
        end
    end

end

mist.addEventHandler(onEvent)

dirty_state = true
write_state_error_handling()

-- Escort leash
-- Escorts are kept within their engagement range relative to the escorted group.
-- This is driven by the mission-injected dcsRetribution.Escorts table.

local function escort_leash_get_group(id)
    local group_id = tonumber(id)
    if not group_id or group_id <= 0 then
        return nil
    end
    -- DCS has no Group.getByID; resolve the mission group id to a name via mist.
    local data = mist.DBs.groupsById and mist.DBs.groupsById[group_id]
    return data and Group.getByName(data.groupName) or nil
end

local function escort_leash_set_roe(group, roe)
    if not group then
        return
    end
    local controller = group:getController()
    if controller then
        controller:setOption(AI.Option.Air.id.ROE, roe)
    end
end

local function escort_leash_update()
    -- Keep running even if dcsRetribution data isn't available yet (trigger ordering)
    if not dcsRetribution or type(dcsRetribution.Escorts) ~= "table" then
        return timer.getTime() + 10
    end

    for _, pair in pairs(dcsRetribution.Escorts) do
        local escort_group = escort_leash_get_group(pair.escortGroupId)
        -- Leave escorts the SAM leash plugin is currently turning away alone.
        if escort_group and samLeash and samLeash.held and samLeash.held[escort_group:getName()] then
            escort_group = nil
        end
        local escorted_group = escort_leash_get_group(pair.escortedGroupId)

        -- If the escorted group no longer exists (dead/despawned), ensure escort isn't stuck.
        if escort_group and not escorted_group then
            escort_leash_set_roe(escort_group, AI.Option.Air.val.ROE.OPEN_FIRE)
        elseif escort_group and escorted_group then
            local escort_unit = escort_group:getUnit(1)
            local escorted_unit = escorted_group:getUnit(1)
            if escort_unit and escorted_unit then
                local escort_pos = escort_unit:getPoint()
                local escorted_pos = escorted_unit:getPoint()
                local dx = escort_pos.x - escorted_pos.x
                local dz = escort_pos.z - escorted_pos.z
                local distance = math.sqrt(dx * dx + dz * dz)

                local max_dist = tonumber(pair.engagementRangeMeters) or 0
                if max_dist > 0 and distance > max_dist then
                    escort_leash_set_roe(escort_group, AI.Option.Air.val.ROE.RETURN_FIRE)
                else
                    escort_leash_set_roe(escort_group, AI.Option.Air.val.ROE.OPEN_FIRE)
                end
            end
        end
    end

    return timer.getTime() + 10
end

timer.scheduleFunction(escort_leash_update, nil, timer.getTime() + 1)
