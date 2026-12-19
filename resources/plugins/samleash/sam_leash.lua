-------------------------------------------------------------------------------
-- SAM leash: keep AI fighters out of enemy SAM coverage.
--
-- Each live enemy air-defence site has a WEZ (its threat range) and a keep-out
-- line STANDOFF outside it. AI fighter flights (CAP, sweep; escorts are not
-- leashed, see the escort depth limit below) stay
-- outside the keep-out line, except while friendly air-to-ground aircraft
-- whose package is attacking that very SAM site are closer to it than they are
-- (covering the strikers; strikers with another target do not count). They are sent cold
-- (away from the SAM at max speed, ROE Weapon Hold, threat reaction "evade
-- fire"; only the jet concerned, see below) when:
--   * at a check (every CHECK_INTERVAL seconds) a jet is
--     inside a keep-out line, or will be within PREDICT_SECONDS on its current
--     path, low enough to be inside the site's altitude envelope, and no
--     strikers attacking that SAM closer to it (when the last closer one is
--     gone, a flight inside is sent out); or
--   * at once, when a tracked SAM fires a missile at the jet. Very
--     long-range SAMs (the SA-5) are "shot only": they have no ring and only
--     count when they fire.
-- Self-defence: only an enemy aircraft within SELF_DEFENCE_DISTANCE of a
-- leashed jet counts, and only while the jet is DEFENCE_MARGIN outside every
-- WEZ now and along its PREDICT_SECONDS path (the SAM veto). The jet stays
-- leashed, but its weapons, air-to-air and radar are given back so it can
-- fight the close bandit; the egress is paused, the cold time starts again,
-- and it is never released while defending. When the bandit is no longer that
-- close it gets a fresh cold route (or is released if already clear). If the
-- fight heads into a WEZ the defence is overridden (new cold route), and
-- ordinary self-defence stays locked out for DEFENCE_LOCKOUT seconds and
-- until LOCKOUT_SAFE_CHECKS checks in a row have a safe path.
-- Confirmed air-to-air missile: when an enemy aircraft fires an air-to-air
-- missile whose target (weapon:getTarget, looked for up to A2A_TARGET_RETRIES
-- seconds) is a leashed jet, that jet may return fire (ROE Return Fire: only
-- at units that fired at it) at any range, subject to the same SAM veto and
-- not blocked by the lockout. Its cold route is kept; when the missiles are
-- gone it is back to Weapon Hold. Launches at other aircraft change nothing.
-- Evasion: a jet more than COLD_ANGLE off its cold heading (dodging a missile
-- or a bandit) has its real path checked against every site; a keep-out line
-- it will enter is added to its threats (new orders only if that moves the
-- cold heading more than REPLAN_ANGLE), at most every EVASION_REPLAN_INTERVAL.
-- Order watchdog: a jet that keeps closing on any SAM threatening it (not only
-- the one it was first sent away from) without turning gets its orders again; the second time its task is cleared first, the new route
-- follows REBUILD_DELAY later (DCS can apply a clear after an order given in
-- the same instant), and hasTask is checked straight away and VERIFY_DELAY
-- later. Every order has a number, so a delayed rebuild for a replaced order
-- does nothing. DCS decides itself how the jet manoeuvres: its threat
-- reaction outranks any route.
-- Hard turn (hardTurn): left to itself DCS turns a jet cold gently (about a
-- minute for 180 degrees). When the cold heading is hardTurn.MIN_ANGLE or more
-- off the track, the route starts with DCS's Aerobatics "TURN" instead: the
-- exact angle, the shorter way, hardTurn.G (tested in DCS: about 20 s, level,
-- but it costs speed). It is part of the route, so DCS flies on to the escape
-- point by itself. From a dive or climb the jet levels off first, so the turn is
-- ordered at the height where it can do that (hardTurn.levelOff) and it is given
-- longer to get going. The normal turn is used when the jet is too slow, too
-- low (after levelling off), or a missile is in flight at it. The turn is watched every hardTurn.TICK; if it
-- is not happening (HARD TURN FAILED) the normal route is sent and no hard turn
-- is tried for hardTurn.RETRY; if a missile is fired at the jet (HARD TURN
-- STOPPED) the normal route is sent and DCS evades. Drags use it too; escorts
-- do not.
-- Hands off: a jet on the ground is never leashed, and a leashed jet that
-- lands is let go without a route (LANDED). A jet that rejects its rebuilt
-- cold route twice (hasTask=false, e.g. DCS sending it home at bingo fuel) is
-- left to DCS: no more watchdog orders or routes, though its threats are still
-- tracked and logged, until hasTask is true again (DCS RETURNED CONTROL).
-- Log lines carry the jet's fuel (internal fuel, over 100% with drop tanks).
-- Drag tactic (BARCAP, TARCAP, fighter sweeps; both sides): a flight that
-- sees an enemy fighter within drag.DETECT_RANGE that is inside its own SAM
-- cover (WEZ + drag.COMMIT_MARGIN, ceiling-aware) and flying at us (at least
-- drag.COMING_SPEED towards us; one loitering over its own SAMs does not count)
-- and within drag.START_RANGE does not chase it: it turns away at its current
-- height, weapons held, radar on, steered clear of the rings (DRAG START), to draw the enemy out. Once a
-- fighter is drag.COMMIT_MARGIN outside every WEZ of its SAMs and within
-- drag.COMMIT_RANGE, the flight turns in and engages it (COMMIT, engage zone,
-- weapons free); it breaks off only if that fighter gets back within
-- drag.BREAK_MARGIN of a WEZ or the SAM leash takes over, then cannot re-commit
-- for drag.COMMIT_COOLDOWN. A drag whose bandits are all clear of cover for
-- drag.CLEAR_TIME but beyond commit range ends (DRAG OVER, back to the job).
-- If the enemy does not follow (or contact is lost), the flight goes straight
-- back to its job, weapons free (DRAG NOT FOLLOWED / DRAG CONTACT LOST): it
-- never waits with weapons held, so bombers coming through are still engaged.
-- No new drag starts for drag.REDRAG_COOLDOWN after one fails.
-- The SAM leash has priority throughout; on release during a drag the lead
-- goes back to the drag, otherwise to its job. The picture is the
-- flight's own sensors plus its side's AWACS, EWR and SAM radars;
-- drag.DETECTION = "perfect" uses every live enemy fighter instead.
-- The order watchdog pauses while a missile (SAM or air-to-air) is in flight
-- at the jet (WATCHDOG PAUSED / RESUMED): it is evading, not ignoring orders.
-- Diagnostics: hits (HIT), health falling (DAMAGED), DCS aborting the mission
-- (AI ABORT), system failures (FAILURE) and steep descents near the ground
-- (LOW DIVE) are logged, with health shown on most lines. They change no
-- orders. Kept in the diag table: Lua 5.1 allows 200 top-level locals.
-- Diagnostics: a wingman carrying on alone logs the route it was given
-- (CARRY ON) and, CARRY_ON_CHECKS seconds later, whether it still has its
-- own task and where the route and its lead lie (CARRY ON CHECK).
--
-- Each jet is leashed on its own: only the jet that breaches a line (or is
-- fired on) is sent cold; the rest carry on. A wingman gets orders on its own
-- unit controller and rejoins the flight when released. The lead is steered
-- through the group controller; while it is held, every wingman not leashed
-- itself carries on with the job on its own orders, and rejoins the lead when
-- the lead is released or holds.
-- The cold heading is away from all the SAMs threatening the jet (exactly
-- the reciprocal bearing when there is one). A new threat only changes the
-- orders if it moves that heading more than REPLAN_ANGLE, so a turn in
-- progress is not undone.
-- Release starts only once the jet is actually pointing cold (DCS turns
-- slowly at height). It then goes back to its job with its original ROE and
-- threat reaction once every aircraft is RELEASE_BUFFER outside every WEZ, or
-- it has been pointing cold for FLOW_COLD_TIME and every aircraft is outside
-- every keep-out line (a flight that was fired on always waits the
-- FLOW_COLD_TIME). Waypoints inside a keep-out line are skipped on the way
-- back. If the job itself is inside one (a CAP racetrack over a SAM, or the
-- bombers an escort protects flying into one), the flight instead holds there
-- with its original ROE and a short engage range, and goes back to the job
-- once the job is clear (or the job is over).
--
-- Escort depth limit (escortDepth): escorts fly DCS's own Escort task, into
-- SAM cover with their package, and get none of the leash above. For each SAM
-- whose altitude envelope an escort jet is in, its allowance is the deepest
-- live, airborne striker of its own package (in that envelope) into the WEZ,
-- plus escortDepth.TOLERANCE; with no live striker it is the keep-out line.
-- It also looks escortDepth.PREDICT_SECONDS ahead along the jet's path (and
-- the strikers' paths, so a package running in together is left alone).
-- Too deep now or on course to be: one cold order away from every SAM over
-- its limit (ESCORT LIMIT, trigger reactive or predicted; current height,
-- short-way turn, weapons held, evade fire, no air-to-air), re-planned only
-- if a new SAM moves the heading over REPLAN_ANGLE. Back to the escort task
-- (lead) or the lead (wingman), original options restored, once
-- escortDepth.RELEASE_MARGIN inside every allowance, not predicted over, and
-- escortDepth.MIN_COLD seconds on (ESCORT RELEASE). Every jet is checked on
-- its own, wingmen included, every check.
-- A SAM missile fired at the jet: depth is still monitored every check. DCS
-- evades it (its threat reaction outranks any route); a jet beyond its limit
-- gets the one cold order even then, but nothing is re-planned, re-issued or
-- released while it flies (ESCORT MONITOR). When the missile is gone the depth
-- is reassessed at once (ESCORT EVASION OVER): still too deep, the cold order
-- is given again from where the jet now is.
--
-- Data comes from the dcsRetribution table written by Retribution:
--   dcsRetribution.BlueAA / RedAA      air-defence sites
--   dcsRetribution.SamLeashFlights     AI fighter flights to watch
--
-- DCS tasking note: pushTask/popTask are unreliable for routes (a pushed route
-- can wipe the original, popTask can remove the wrong task), so this script uses
-- setTask both ways and rebuilds the "back to work" route from the group's
-- original route in the mission file.
--
-- Log lines start with SAMLEASH| and go to dcs.log; nothing is shown on screen.
-------------------------------------------------------------------------------

local NM = 1852
local FEET = 0.3048

-- Tunable values.
local CHECK_INTERVAL = 5               -- seconds between checks
local STANDOFF = 3 * NM                -- keep-out line: this far outside the WEZ
local PREDICT_SECONDS = 25             -- also turn away if heading inside a keep-out line this soon
local RELEASE_BUFFER = 5 * NM          -- this far outside every WEZ: release
local FLOW_COLD_TIME = 20              -- or cold this long and outside every keep-out line
local COOLDOWN = 0                     -- seconds before a flight can bug out again
local SELF_DEFENCE_ENABLED = true      -- true: an enemy within SELF_DEFENCE_DISTANCE = defend
local SELF_DEFENCE_DISTANCE = 3 * NM   -- enemy aircraft this close (or closer): may defend itself
-- Cold route carries an en-route EngageTargets task (maxDist SELF_DEFENCE_DISTANCE).
-- DCS measures maxDist from the ROUTE, not the jet, so it can pull a jet
-- towards distant contacts; off while that is being tested.
local COLD_ROUTE_ENGAGE_TASK = false
-- Self-defence is vetoed this far outside a WEZ already (now and along the
-- predicted path), so a turning fight is stopped before it reaches the edge.
local DEFENCE_MARGIN = 1 * NM
-- Flight types that never get the "strikers closer to the SAM" exemption:
-- a sweep has no package of its own to cover.
local NO_SUPPORT_TYPES = { ["Fighter sweep"] = true }
local WATCHDOG_GRACE = 15              -- seconds after an order before the watchdog may act
local WATCHDOG_CHECKS = 3              -- consecutive closing checks that count as ignoring
local WATCHDOG_PROGRESS = 15           -- degrees the heading error must shrink over those checks
local WATCHDOG_COOLDOWN = 60           -- seconds between task-clearing re-issues
local REBUILD_DELAY = 1               -- seconds between a stage-two task clear and the new route
local VERIFY_DELAY = 2                -- seconds after a rebuild before hasTask is checked again
local DEFENCE_LOCKOUT = 30             -- seconds without ordinary self-defence after an override
local LOCKOUT_SAFE_CHECKS = 2          -- and this many consecutive checks with a safe path
local EVASION_REPLAN_INTERVAL = 10     -- seconds between evasion reassessments that add sites
local A2A_TARGET_RETRIES = 3           -- seconds an air-to-air missile's target is looked for
local AFTER_RELEASE_CHECK = 10         -- seconds after a release its state is logged
local CARRY_ON_CHECKS = { 2, 10 }      -- seconds after carrying on alone a wingman is logged
-- Logging-only diagnostics (hits, damage, dives, DCS events), kept in one
-- table: Lua 5.1 allows at most 200 top-level locals.
local diag = {}

-- Drag tactic (CAP, TARCAP, sweeps): do not chase enemy fighters into their
-- SAM cover; turn away to draw them out, commit once they are clear of it.
local drag = {
    TYPES = { BARCAP = true, TARCAP = true, ["Fighter sweep"] = true },
    DETECTION = "sensors+gci",       -- or "perfect": every live enemy fighter
    DETECT_RANGE = 40 * NM,          -- bandits further away are ignored
    AHEAD_ANGLE = 60,                -- a bandit within this of our track is "ahead"
    COMING_SPEED = 100 * NM / 3600,  -- m/s: a bandit flying at us at least this fast is "coming"
    START_RANGE = 25 * NM,           -- start a drag only on bandits this close (inside GIVE_UP_RANGE)
    REDRAG_COOLDOWN = 30,            -- seconds after a failed drag before another may start
    COMMIT_MARGIN = 3 * NM,          -- commit once a bandit is this far outside its SAM WEZ
    BREAK_MARGIN = 1 * NM,           -- break off once it is back within this
    COMMIT_RANGE = 25 * NM,          -- commit only on bandits this close
    COMMIT_ZONE = 10 * NM,           -- radius of the engage zone around the bandit
    COMMIT_RECENTRE = 5 * NM,        -- re-centre the engage zone when the bandit moves this far
    COMMIT_COOLDOWN = 30,            -- seconds after a break-off before committing again
    CONTACT_LOST = 30,               -- seconds without a bandit in the picture
    CLEAR_TIME = 5,                  -- seconds every bandit is clear of cover before a drag ends
    GIVE_UP_RANGE = 30 * NM,         -- a drag whose bandits are further away has failed
    MAX_TIME = 120,                  -- seconds a drag lasts at most
    LEG = 40 * NM,                   -- length of the drag leg
    SPEED = 600 * NM / 3600,         -- m/s (600 kt)
    LOG_INTERVAL = 15,               -- seconds between DRAG progress lines
    ROE_OPEN_FIRE = 2,
}
-- Escort depth limit: escorts are not leashed (they follow their package into
-- SAM cover), but never get more than TOLERANCE deeper into a SAM's WEZ than
-- the deepest live striker of their own package.
local escortDepth = {
    TOLERANCE = 0.5 * NM,            -- may be this much deeper than the deepest striker
    PREDICT_SECONDS = 10,            -- also act if on course to be too deep this soon
    RELEASE_MARGIN = 3 * NM,         -- handed back once this far back inside the allowance
    MIN_COLD = 15,                   -- and turned away at least this many seconds
    SPEED = 450 * NM / 3600,         -- m/s (450 kt) on the cold leg
    NO_STRIKERS_LOG_RANGE = 5 * NM,  -- "no strikers" is logged once within this of a keep-out line
}
-- Hard turn onto the cold heading (see the header).
local hardTurn = {
    ENABLED = true,
    G = 5,                           -- asked for; the F-4E and MiG-23 reach about 4
    MIN_ANGLE = 60,                  -- degrees to turn: less than this, the normal turn
    MIN_SPEED = 280 * NM / 3600,     -- m/s indicated (280 kt): slower jets cannot pull
    MIN_HEIGHT = 3000 * FEET,        -- above the highest ground on the way, once level
    TICK = 0.5,                      -- seconds between looks at a turning jet
    DONE_ANGLE = 20,                 -- this close to the cold heading: turn done
    ROLL_IN = 3,                     -- seconds to roll into the turn (seen in DCS: 2 to 3)
    LEVEL_OFF_G = 4,                 -- pull (above 1G) out of a dive or climb, fits DCS flights ...
    LEVEL_OFF_DELAY = 2,             -- ... seconds before that pull bites
    PROGRESS_TIME = 5,               -- once rolled in and level, in any this many seconds ...
    PROGRESS_ANGLE = 15,             -- ... it must turn at least this many degrees
    MAX_HEIGHT_LOSS = 2000 * FEET,   -- below where it should level off
    TIMEOUT = 35,                    -- seconds once level (fast jets need almost 30 for 180 degrees)
    RETRY = 60,                      -- seconds without hard turns after one failed
}
diag.DAMAGE_THRESHOLD = 0.99          -- health fraction below which a jet counts as damaged
diag.DIVE_SINK = 6000 * FEET / 60     -- m/s: sink rate that counts as a dive (6,000 ft/min)
diag.DIVE_AGL = 5000 * FEET           -- below this height above the ground
diag.DIVE_IMPACT_SECONDS = 20         -- and reaching the ground within this time
diag.DIVE_LOG_INTERVAL = 15           -- seconds between LOW DIVE lines for one jet
local EGRESS_STEP = 15                 -- degrees between headings tried around a blocking ring
local EGRESS_MAX_DEVIATION = 90        -- furthest a rerouted egress may turn from directly cold
local ALTITUDE_MARGIN = 2000 * FEET    -- above ceiling + this = out of the envelope
local ALTITUDE_RELEASE_EXTRA = 1000 * FEET -- extra height needed to release by altitude
local BUGOUT_SPEED = 450 * NM / 3600   -- m/s (450 kt)
local FLOW_COLD_SPEED = 600            -- m/s (about Mach 2): DCS caps it at the aircraft's max
local ESCAPE_EXTRA = 2 * NM            -- escape point is this far past the release line
local MIN_RUN = 10 * NM                -- the cold leg is at least this long
local COLD_ANGLE = 30                  -- heading within this many degrees = pointing cold
local REPLAN_ANGLE = 30                -- new threat moves the cold heading more: new orders
local THREAT_MEMORY = 60               -- seconds a SAM that fired keeps pushing the heading
local TURN_ALTITUDE = 5000 * FEET     -- short-way turn point: dive to this (above sea level), not lower
local EGRESS_CLEARANCE = 2000 * FEET   -- egress flown this high above the highest ground on the leg
local TERRAIN_SAMPLE = 1 * NM          -- ground sampled this often along the egress leg
local LEAD_IN_ANGLE = 90               -- cold heading further off the track than this: lead-in point
local LEAD_IN_DISTANCE = 6 * NM        -- lead-in point this far out, on the short-turn side
local START_DELAY = 5                  -- seconds after mission start before the first check
local HOLD_ENGAGE_RANGE = 10 * NM      -- engage range while holding at the edge

local ROE_WEAPON_HOLD = 4
local ROE_RETURN_FIRE = 3              -- fire only at units that fired at it
local MISSILE_AAM = 1                  -- Weapon.MissileCategory.AAM
local REACTION_ON_THREAT = 1           -- AI.Option.Air.id.REACTION_ON_THREAT
local REACTION_EVADE_FIRE = 2          -- defend missiles normally while egressing
local REACTION_DEFAULT = 2             -- DCS default: evade fire
local RADAR_USING = 3                  -- AI.Option.Air.id.RADAR_USING
local RADAR_NEVER = 0                  -- radar off while egressing (drops Sparrow locks)
local RADAR_DEFAULT = 3                -- continuous search, when the route does not set it
local PROHIBIT_AA = 14                 -- AI.Option.Air.id.PROHIBIT_AA: no air-to-air attacks
local COALITION_IDS = { red = 1, blue = 2 }

-- Shared with other scripts (the escort leash skips groups held here).
samLeash = samLeash or {}
samLeash.held = samLeash.held or {}

local sites = {}          -- list of live leash sites
local radarIndex = {}     -- radar unit name -> site
local siteByGroup = {}    -- DCS group name -> site
local flights = {}        -- list of watched flights
local strikers = {}       -- friendly air-to-ground groups: { name, coalition }
local tickErrorLogged = false

-- Defined further down; used by functions defined before them.
local findJet, clearAndRebuild, checkMissileDefence, checkEvasion

local function log(message)
    env.info("SAMLEASH|t=" .. string.format("%d", timer.getTime()) .. "|" .. message)
end

local function nm(metres)
    return string.format("%.1fnm", metres / NM)
end

local function ft(metres)
    return string.format("%dft", math.floor(metres / FEET + 0.5))
end

local function deepCopy(value)
    if type(value) ~= "table" then
        return value
    end
    local copy = {}
    for k, v in pairs(value) do
        copy[k] = deepCopy(v)
    end
    return copy
end

local function horizontalDistance(ax, az, bx, bz)
    local dx = ax - bx
    local dz = az - bz
    return math.sqrt(dx * dx + dz * dz)
end

-------------------------------------------------------------------------------
-- Sites
-------------------------------------------------------------------------------

local function liveGroup(name)
    local group = Group.getByName(name)
    if group and group:isExist() and group:getSize() > 0 then
        return group
    end
    return nil
end

local function leadOf(group)
    if not group then
        return nil
    end
    for _, unit in ipairs(group:getUnits() or {}) do
        if unit:isExist() then
            return unit
        end
    end
    return nil
end

local function readCeiling(group)
    -- Highest target altitude of any missile the site carries; nil = unlimited.
    local ceiling = nil
    for _, unit in ipairs(group:getUnits() or {}) do
        local ok, ammo = pcall(function() return unit:getAmmo() end)
        if ok and type(ammo) == "table" then
            for _, item in ipairs(ammo) do
                local desc = item.desc
                if desc and desc.category == Weapon.Category.MISSILE and desc.altMax then
                    if ceiling == nil or desc.altMax > ceiling then
                        ceiling = desc.altMax
                    end
                end
            end
        end
    end
    return ceiling
end

local function unitAlive(name)
    local unit = Unit.getByName(name)
    return unit ~= nil and unit:isExist() and unit:getLife() > 0
end

local function removeSite(site, reason)
    for i, s in ipairs(sites) do
        if s == site then
            table.remove(sites, i)
            break
        end
    end
    for name, s in pairs(radarIndex) do
        if s == site then
            radarIndex[name] = nil
        end
    end
    siteByGroup[site.groupName] = nil
    log("RING REMOVED|site=" .. site.name .. "|reason=" .. reason)
end

local function addSites(entries)
    if type(entries) ~= "table" then
        return
    end
    for _, entry in ipairs(entries) do
        local coalitionId = COALITION_IDS[entry.coalition]
        local leashRange = tonumber(entry.leashRange)
        if entry.leash == "true" and coalitionId and leashRange and entry.dcsGroupName then
            local group = liveGroup(entry.dcsGroupName)
            if group then
                local x = tonumber(entry.positionX)
                local z = tonumber(entry.positionY)
                local site = {
                    name = entry.name .. " (" .. entry.dcsGroupName .. ")",
                    groupName = entry.dcsGroupName,
                    coalition = coalitionId,
                    x = x,
                    z = z,
                    wez = leashRange,
                    hardRadius = leashRange + STANDOFF, -- the keep-out line
                    isShip = entry.isShip == "true",
                    shotOnly = entry.shotOnly == "true",
                    ground = land.getHeight({ x = x, y = z }),
                    ceiling = readCeiling(group),
                    radars = {},
                    radarCount = 0,
                }
                for _, radarName in ipairs(entry.radarUnits or {}) do
                    if unitAlive(radarName) then
                        site.radars[radarName] = true
                        site.radarCount = site.radarCount + 1
                    end
                end
                local hadRadars = entry.radarUnits ~= nil and #entry.radarUnits > 0
                if hadRadars and site.radarCount == 0 then
                    -- Every radar is already gone: no ring.
                else
                    sites[#sites + 1] = site
                    siteByGroup[site.groupName] = site
                    for radarName, _ in pairs(site.radars) do
                        radarIndex[radarName] = site
                    end
                end
            end
        end
    end
end

local function refreshSites()
    for i = #sites, 1, -1 do
        local site = sites[i]
        local group = liveGroup(site.groupName)
        if not group then
            removeSite(site, "group dead")
        else
            -- Ships and armour move: the ring follows the group.
            local unit = leadOf(group)
            if unit then
                local p = unit:getPoint()
                site.x = p.x
                site.z = p.z
            end
        end
    end
end

local function onUnitGone(name)
    local site = radarIndex[name]
    if not site or not site.radars[name] then
        return
    end
    site.radars[name] = nil
    radarIndex[name] = nil
    site.radarCount = site.radarCount - 1
    if site.radarCount <= 0 then
        removeSite(site, "radars dead")
    end
end

-------------------------------------------------------------------------------
-- Original routes
-------------------------------------------------------------------------------

local function dictValue(value)
    if type(value) == "string" and env.getValueDictByKey then
        local ok, resolved = pcall(env.getValueDictByKey, value)
        if ok and resolved and resolved ~= "" then
            return resolved
        end
    end
    return value
end

local function findOriginalRoute(groupName)
    if not env.mission or not env.mission.coalition then
        return nil
    end
    for _, coalition in pairs(env.mission.coalition) do
        if type(coalition) == "table" and type(coalition.country) == "table" then
            for _, country in pairs(coalition.country) do
                local planes = country.plane
                if type(planes) == "table" and type(planes.group) == "table" then
                    for _, group in pairs(planes.group) do
                        if group.name == groupName or dictValue(group.name) == groupName then
                            if group.route and group.route.points then
                                return deepCopy(group.route.points)
                            end
                        end
                    end
                end
            end
        end
    end
    return nil
end

local function findGroupNameById(groupId)
    if not groupId or not env.mission or not env.mission.coalition then
        return nil
    end
    for _, coalition in pairs(env.mission.coalition) do
        if type(coalition) == "table" and type(coalition.country) == "table" then
            for _, country in pairs(coalition.country) do
                for _, category in ipairs({ "plane", "helicopter" }) do
                    local groups = country[category]
                    if type(groups) == "table" and type(groups.group) == "table" then
                        for _, group in pairs(groups.group) do
                            if group.groupId == groupId then
                                return dictValue(group.name)
                            end
                        end
                    end
                end
            end
        end
    end
    return nil
end

-------------------------------------------------------------------------------
-- Flights
-------------------------------------------------------------------------------

-- The flight's own threat reaction, as set on its route (DCS default if not).
-- The value the route's own option tasks give option id (the last one set),
-- or default.
local function originalOption(route, id, default)
    local value = default
    for _, point in ipairs(route or {}) do
        local tasks = point.task and point.task.params and point.task.params.tasks
        for _, task in ipairs(tasks or {}) do
            local action = task.id == "WrappedAction" and task.params and task.params.action
            if action and action.id == "Option" and action.params
                and action.params.name == id then
                value = tonumber(action.params.value) or value
            end
        end
    end
    return value
end

local function addFlights(entries)
    if type(entries) ~= "table" then
        return
    end
    for _, entry in ipairs(entries) do
        local coalitionId = COALITION_IDS[entry.coalition]
        if coalitionId and entry.dcsGroupName then
            flights[#flights + 1] = {
                name = entry.dcsGroupName,
                coalition = coalitionId,
                flightType = entry.flightType or "?",
                roe = tonumber(entry.roe) or 0,
                resumeMode = entry.resumeMode or "time",
                resumeIndex = tonumber(entry.resumeIndex) or 0,
                route = findOriginalRoute(entry.dcsGroupName),
                escortedGroupId = tonumber(entry.escortedGroupId),
                escortedGroupName = nil,
                packageStrikers = type(entry.packageStrikers) == "table" and entry.packageStrikers or {},
                depthOnly = entry.flightType == "Escort",
                seen = false,
                leadName = nil,
                jets = {},          -- unit name -> per-jet leash state
            }
            local flight = flights[#flights]
            flight.reaction = originalOption(flight.route, REACTION_ON_THREAT, REACTION_DEFAULT)
            flight.radar = originalOption(flight.route, RADAR_USING, RADAR_DEFAULT)
            flight.escortedGroupName = findGroupNameById(flight.escortedGroupId)
        end
    end
end

local function hasHuman(group)
    for _, unit in ipairs(group:getUnits() or {}) do
        if unit:getPlayerName() ~= nil then
            return true
        end
    end
    return false
end

-- Enemy sites with a ring (shot-only sites such as the SA-5 only count when
-- they fire, through onShot).
local function enemySites(flight)
    local list = {}
    for _, site in ipairs(sites) do
        if site.coalition ~= flight.coalition and not site.shotOnly then
            list[#list + 1] = site
        end
    end
    return list
end

local function lowEnough(site, altitude)
    if site.ceiling == nil then
        return true
    end
    return (altitude - site.ground) < site.ceiling + ALTITUDE_MARGIN
end

-- The site whose keep-out line the flight is deepest inside, or nil.
local function worstThreat(siteList, p)
    local worst, worstDepth, worstDistance = nil, nil, nil
    for _, site in ipairs(siteList) do
        local d = horizontalDistance(p.x, p.z, site.x, site.z)
        if d < site.hardRadius and lowEnough(site, p.y) then
            local depth = site.hardRadius - d
            if worstDepth == nil or depth > worstDepth then
                worst, worstDepth, worstDistance = site, depth, d
            end
        end
    end
    return worst, worstDistance
end

local function clearOfAll(siteList, p)
    for _, site in ipairs(siteList) do
        local d = horizontalDistance(p.x, p.z, site.x, site.z)
        local farEnough = d >= site.wez + RELEASE_BUFFER
        local highEnough = site.ceiling ~= nil
            and (p.y - site.ground) >= site.ceiling + ALTITUDE_MARGIN + ALTITUDE_RELEASE_EXTRA
        if not farEnough and not highEnough then
            return false
        end
    end
    return true
end

local function liveUnits(group)
    local list = {}
    for _, unit in ipairs(group:getUnits() or {}) do
        if unit:isExist() then
            list[#list + 1] = unit
        end
    end
    return list
end

-- The site whose keep-out line any aircraft of the group is deepest inside, or nil.
local function groupWorstThreat(siteList, units)
    local worst, worstDepth = nil, nil
    for _, unit in ipairs(units) do
        local p = unit:getPoint()
        local site, d = worstThreat(siteList, p)
        if site then
            local depth = site.hardRadius - d
            if worstDepth == nil or depth > worstDepth then
                worst, worstDepth = site, depth
            end
        end
    end
    return worst
end

-- Every site whose keep-out line any aircraft of the group is inside.
local function groupThreats(siteList, units)
    local found = {}
    for _, unit in ipairs(units) do
        local p = unit:getPoint()
        for _, site in ipairs(siteList) do
            local d = horizontalDistance(p.x, p.z, site.x, site.z)
            if d < site.hardRadius and lowEnough(site, p.y) then
                found[site] = true
            end
        end
    end
    return found
end

-- Closest horizontal distance from (cx, cz) to the segment (ax, az)-(bx, bz).
local function segmentDistance(ax, az, bx, bz, cx, cz)
    local dx, dz = bx - ax, bz - az
    local lengthSq = dx * dx + dz * dz
    local t = 0
    if lengthSq > 0 then
        t = math.max(0, math.min(1, ((cx - ax) * dx + (cz - az) * dz) / lengthSq))
    end
    return horizontalDistance(ax + t * dx, az + t * dz, cx, cz)
end

-- Keep-out lines any aircraft of the group is inside now, or will cross within
-- PREDICT_SECONDS flying straight on. Returns the site cut deepest, whether
-- that is only ahead (not yet inside), and the set of all such sites.
local function predictedThreats(siteList, units)
    local worst, worstDepth, worstAhead = nil, nil, false
    local found = {}
    for _, unit in ipairs(units) do
        local p = unit:getPoint()
        local v = unit:getVelocity()
        local qx, qz = p.x + v.x * PREDICT_SECONDS, p.z + v.z * PREDICT_SECONDS
        local lowest = math.min(p.y, p.y + v.y * PREDICT_SECONDS)
        for _, site in ipairs(siteList) do
            local now = horizontalDistance(p.x, p.z, site.x, site.z)
            local insideNow = now < site.hardRadius and lowEnough(site, p.y)
            local d = segmentDistance(p.x, p.z, qx, qz, site.x, site.z)
            if insideNow or (d < site.hardRadius and lowEnough(site, lowest)) then
                found[site] = true
                local depth = site.hardRadius - math.min(d, now)
                if worstDepth == nil or depth > worstDepth then
                    worst, worstDepth, worstAhead = site, depth, not insideNow
                end
            end
        end
    end
    return worst, worstAhead, found
end

local function groupClearOfAll(siteList, units)
    for _, unit in ipairs(units) do
        if not clearOfAll(siteList, unit:getPoint()) then
            return false
        end
    end
    return true
end

-- Heading (radians, in the map's x/z plane) away from the combined threat:
-- unit vectors from each threatening site, weighted by 1/distance. A site
-- that has fired at the jet (info.fired) counts as much as the closest threat
-- however far away it is, so a long-range launch is not beamed. With one site
-- this is exactly the reciprocal of the bearing to it.
local function awayHeading(threats, p, velocity)
    local entries = {}
    local strongest = 0
    for site, info in pairs(threats) do
        local dx, dz = p.x - site.x, p.z - site.z
        local d = math.sqrt(dx * dx + dz * dz)
        if d >= 1 then
            local w = 1 / math.max(d, NM)
            entries[#entries + 1] = {
                ux = dx / d, uz = dz / d, w = w, fired = type(info) == "table" and info.fired,
            }
            strongest = math.max(strongest, w)
        end
    end
    local sx, sz = 0, 0
    for _, e in ipairs(entries) do
        local w = e.fired and strongest or e.w
        sx = sx + e.ux * w
        sz = sz + e.uz * w
    end
    if math.abs(sx) + math.abs(sz) < 1e-12 then
        -- On top of the site: go back the way we came.
        sx, sz = -velocity.x, -velocity.z
        if math.abs(sx) + math.abs(sz) < 1e-9 then
            sx, sz = 1, 0
        end
    end
    return math.atan2(sz, sx)
end

-- Smallest difference between two headings, in degrees.
local function angleDiff(a, b)
    local d = math.deg(a - b) % 360
    if d > 180 then
        d = 360 - d
    end
    return d
end

-- Escape point on the cold heading: past the release line of every ring
-- threat, and at least MIN_RUN from where the flight is now.
local function escapePoint(threats, p, heading)
    local ux, uz = math.cos(heading), math.sin(heading)
    local run = MIN_RUN
    for site, _ in pairs(threats) do
        if not site.shotOnly then
            local ox, oz = p.x - site.x, p.z - site.z
            local radius = site.wez + RELEASE_BUFFER + ESCAPE_EXTRA
            local b = ox * ux + oz * uz
            local c = ox * ox + oz * oz - radius * radius
            local disc = b * b - c
            if disc > 0 then
                run = math.max(run, -b + math.sqrt(disc))
            end
        end
    end
    return p.x + ux * run, p.z + uz * run
end

local function routePoint(x, z, altitude, speed, tasks)
    return {
        x = x,
        y = z,
        alt = altitude,
        alt_type = "BARO",
        type = "Turning Point",
        action = "Turning Point",
        speed = speed,
        speed_locked = true,
        ETA = 0,
        ETA_locked = false,
        task = { id = "ComboTask", params = { tasks = tasks or {} } },
    }
end

local function missionTask(points)
    return { id = "Mission", params = { airborne = true, route = { points = points } } }
end

-- Highest ground on the straight line from (ax, az) to (bx, bz), sampled every
-- TERRAIN_SAMPLE.
local function highestGround(ax, az, bx, bz)
    local steps = math.max(1, math.ceil(horizontalDistance(ax, az, bx, bz) / TERRAIN_SAMPLE))
    local highest = nil
    for i = 0, steps do
        local f = i / steps
        local h = land.getHeight({ x = ax + (bx - ax) * f, y = az + (bz - az) * f })
        if highest == nil or h > highest then
            highest = h
        end
    end
    return highest
end

-- A lead-in point when the cold heading is more than LEAD_IN_ANGLE off the
-- jet's track: LEAD_IN_DISTANCE out on the bearing halfway round the shorter
-- way, so the AI turns the short way. nil when no lead-in is needed.
local function leadInPoint(p, v, x, z)
    if math.abs(v.x) + math.abs(v.z) < 1 then
        return nil
    end
    local track = math.atan2(v.z, v.x)
    local cold = math.atan2(z - p.z, x - p.x)
    local diff = (cold - track + math.pi) % (2 * math.pi) - math.pi -- signed, short way
    if math.abs(math.deg(diff)) <= LEAD_IN_ANGLE then
        return nil
    end
    local bearing = track + diff / 2
    return p.x + math.cos(bearing) * LEAD_IN_DISTANCE, p.z + math.sin(bearing) * LEAD_IN_DISTANCE
end

-- Run cold from p (velocity v) to (x, z), turning the short way, at a fixed
-- altitude EGRESS_CLEARANCE above the highest ground on the way: jets above it
-- dive down to it, jets below it climb up to it. With a hard turn (turn, from
-- hardTurn.plan) the route starts with it, where the jet can level off, and
-- needs no lead-in point.
local coldRouteEngage = COLD_ROUTE_ENGAGE_TASK

local function bugOutTask(p, v, x, z, floor, turn)
    floor = floor or 0
    local lx, lz = nil, nil
    if not turn then
        lx, lz = leadInPoint(p, v, x, z)
    end
    local altitude
    local turnAltitude
    if lx then
        -- Dive only part-way in the turn (to TURN_ALTITUDE, never climbing to
        -- it, never below the safe height to the turn point), then descend
        -- to the egress height on the long leg: asking for the low egress
        -- height at the turn point made the AI split-S into the sea.
        altitude = highestGround(lx, lz, x, z) + EGRESS_CLEARANCE
        turnAltitude = math.max(
            math.min(p.y, TURN_ALTITUDE),
            highestGround(p.x, p.z, lx, lz) + EGRESS_CLEARANCE,
            altitude
        )
    else
        altitude = highestGround(p.x, p.z, x, z) + EGRESS_CLEARANCE
    end
    -- Stay above the ceiling of any SAM ring the egress crosses (planEgress).
    altitude = math.max(altitude, floor)
    if turnAltitude then
        turnAltitude = math.max(turnAltitude, floor)
    end
    local hold = {
        {
            number = 1,
            auto = false,
            enabled = true,
            id = "Orbit",
            params = { pattern = "Circle", altitude = altitude, speed = BUGOUT_SPEED },
        },
    }
    -- En-route self-defence: engage air targets this close only. It does
    -- nothing while the egress options (Weapon Hold, no air-to-air) are set;
    -- startDefending lifts them while a bandit is within the distance.
    local defend = coldRouteEngage and {
        {
            number = 1,
            auto = false,
            enabled = true,
            id = "EngageTargets",
            params = {
                targetTypes = { "Air" },
                priority = 0,
                maxDistEnabled = true,
                maxDist = SELF_DEFENCE_DISTANCE,
            },
        },
    } or nil
    if turn then
        turnAltitude = turn.levelAltitude
        defend = { hardTurn.task(turn), defend and defend[1] }
        if defend[2] then
            defend[2].number = 2
        end
    end
    local points = { routePoint(p.x, p.z, turnAltitude or altitude, FLOW_COLD_SPEED, defend) }
    if lx then
        points[#points + 1] = routePoint(lx, lz, turnAltitude, FLOW_COLD_SPEED)
    end
    points[#points + 1] = routePoint(x, z, altitude, FLOW_COLD_SPEED, hold)
    return missionTask(points)
end

-- Rings the egress (p, through the turn point, to (x, z)) would cross that the
-- jet is not simply fleeing. Returns the height floor needed to overfly the
-- ones it is above (ceiling + ALTITUDE_MARGIN), and the ones that block the
-- heading (below their ceiling, or ceiling unknown).
local function egressConflicts(threats, p, v, x, z, siteList)
    local lx, lz = leadInPoint(p, v, x, z)
    local floor, over, blocking = 0, {}, {}
    for _, site in ipairs(siteList) do
        if not site.shotOnly then
            local insideNow = horizontalDistance(p.x, p.z, site.x, site.z) < site.hardRadius
            -- Rings it is inside (and low enough for) are the ones it is
            -- leaving; any other ring on the way, including one it is only
            -- predicted into, must be overflown or avoided.
            local fleeing = insideNow and lowEnough(site, p.y)
            if not fleeing then
                local d
                if lx then
                    d = math.min(segmentDistance(p.x, p.z, lx, lz, site.x, site.z),
                        segmentDistance(lx, lz, x, z, site.x, site.z))
                    if hardTurn.ENABLED then
                        -- A hard turn skips the turn point: clear that way too.
                        d = math.min(d, segmentDistance(p.x, p.z, x, z, site.x, site.z))
                    end
                else
                    d = segmentDistance(p.x, p.z, x, z, site.x, site.z)
                end
                if d < site.hardRadius then
                    if site.ceiling ~= nil and not lowEnough(site, p.y) then
                        floor = math.max(floor, site.ground + site.ceiling + ALTITUDE_MARGIN)
                        over[#over + 1] = site
                    else
                        blocking[#blocking + 1] = site
                    end
                end
            end
        end
    end
    return floor, over, blocking
end

local function siteNames(list)
    local names = {}
    for _, site in ipairs(list) do
        names[#names + 1] = site.name
    end
    return table.concat(names, ", ")
end

-- Cold heading, escape point and height floor: directly away from the threats
-- when that leg is clear; otherwise the nearest heading (EGRESS_STEP steps, up
-- to EGRESS_MAX_DEVIATION either side) that only crosses rings the jet can
-- stay above. Returns heading, x, z, floor and a note for the log ("" if none).
local function planEgress(threats, p, v, heading, siteList)
    local x, z = escapePoint(threats, p, heading)
    local floor, over, blocking = egressConflicts(threats, p, v, x, z, siteList)
    if #blocking == 0 then
        local note = #over > 0 and (", held above " .. siteNames(over) .. " ceiling") or ""
        return heading, x, z, floor, note
    end
    -- Every ring that blocks any heading tried, for the boxed-in fallback.
    local boxedBy, seen = {}, {}
    local function remember(list)
        for _, site in ipairs(list) do
            if not seen[site] then
                seen[site] = true
                boxedBy[#boxedBy + 1] = site
            end
        end
    end
    remember(blocking)
    for step = EGRESS_STEP, EGRESS_MAX_DEVIATION, EGRESS_STEP do
        for _, sign in ipairs({ 1, -1 }) do
            local h = heading + math.rad(sign * step)
            local hx, hz = escapePoint(threats, p, h)
            local hFloor, hOver, hBlocking = egressConflicts(threats, p, v, hx, hz, siteList)
            remember(hBlocking)
            if #hBlocking == 0 then
                local note = string.format(", rerouted %+d deg around %s", sign * step, siteNames(blocking))
                if #hOver > 0 then
                    note = note .. ", held above " .. siteNames(hOver) .. " ceiling"
                end
                return h, hx, hz, hFloor, note
            end
        end
    end
    -- Boxed in: flee the blocking rings as well, all of them combined.
    local all = {}
    for site, info in pairs(threats) do
        all[site] = info
    end
    for _, site in ipairs(boxedBy) do
        all[site] = all[site] or { at = 0 }
    end
    local h = awayHeading(all, p, v)
    local hx, hz = escapePoint(all, p, h)
    local hFloor, hOver = egressConflicts(all, p, v, hx, hz, siteList)
    local note = ", NO CLEAR EGRESS (" .. siteNames(boxedBy) .. " in the way), fleeing all: heading "
        .. string.format("%03d", math.floor(math.deg(h) % 360 + 0.5))
    if #hOver > 0 then
        note = note .. ", held above " .. siteNames(hOver) .. " ceiling"
    end
    return h, hx, hz, hFloor, note
end

local function isTakeoff(point)
    return type(point.type) == "string" and string.find(point.type, "TakeOff") ~= nil
end

local function firstPointAheadByTime(route)
    local now = timer.getTime()
    for i, point in ipairs(route) do
        if not isTakeoff(point) and (tonumber(point.ETA) or 0) > now then
            return i
        end
    end
    return #route
end

-- True once the flight's job is finished, so holding for it makes no sense.
local function jobOver(flight)
    local route = flight.route
    if flight.resumeMode == "station" and route then
        local after = route[flight.resumeIndex + 1]
        local eta = after and tonumber(after.ETA) or 0
        return eta > 0 and timer.getTime() >= eta
    end
    if flight.resumeMode == "escort" then
        return flight.escortedGroupName == nil or liveGroup(flight.escortedGroupName) == nil
    end
    return true
end

-- The site whose keep-out line covers point (x, z) at altitude, or nil.
local function siteCovering(siteList, x, z, altitude)
    for _, site in ipairs(siteList) do
        if horizontalDistance(x, z, site.x, site.z) < site.hardRadius and lowEnough(site, altitude) then
            return site
        end
    end
    return nil
end

local function isRoutePoint(point)
    return point ~= nil and not isTakeoff(point) and point.type ~= "Land"
end

-- The route that sends a flight back to its job from position p. Waypoints
-- inside an active WEZ are skipped when the flight is not going to a
-- station or escort (those hold at the edge instead).
local function resumeTask(flight, p, siteList)
    local route = flight.route
    if not route or #route == 0 then
        return nil
    end
    local mode = flight.resumeMode
    local index = flight.resumeIndex
    if mode == "station" and jobOver(flight) then
        -- Patrol time is up: skip both racetrack points and carry on home.
        mode = "after"
        index = math.min(index + 2, #route)
    end
    if mode == "time" or index < 1 or index > #route then
        mode = "after"
        index = firstPointAheadByTime(route)
    end
    if mode == "after" then
        while index < #route and isRoutePoint(route[index])
            and siteCovering(siteList or {}, route[index].x, route[index].y,
                tonumber(route[index].alt) or 0) do
            index = index + 1
        end
    end

    local first = route[index]
    local speed = tonumber(first.speed) or BUGOUT_SPEED
    local points = {}
    local nextIndex = index
    if mode == "escort" then
        -- Rejoin straight away: the escort task rides on the first point.
        local tasks = {}
        if first.task and first.task.params and first.task.params.tasks then
            tasks = deepCopy(first.task.params.tasks)
        end
        points[1] = routePoint(p.x, p.z, p.y, speed, tasks)
        nextIndex = index + 1
    else
        points[1] = routePoint(p.x, p.z, p.y, speed)
    end
    for i = nextIndex, #route do
        if not isTakeoff(route[i]) then
            points[#points + 1] = deepCopy(route[i])
        end
    end
    if #points < 2 then
        points[#points + 1] = deepCopy(route[#route])
    end
    return missionTask(points)
end

local function holdTask(p)
    local tasks = {
        {
            number = 1,
            auto = false,
            enabled = true,
            id = "EngageTargets",
            params = {
                targetTypes = { "Air" },
                priority = 0,
                maxDistEnabled = true,
                maxDist = HOLD_ENGAGE_RANGE,
            },
        },
        {
            number = 2,
            auto = false,
            enabled = true,
            id = "Orbit",
            params = { pattern = "Circle", altitude = p.y, speed = BUGOUT_SPEED },
        },
    }
    return missionTask({
        routePoint(p.x, p.z, p.y, BUGOUT_SPEED),
        routePoint(p.x, p.z, p.y, BUGOUT_SPEED, tasks),
    })
end

-- The site that covers the flight's job (its racetrack, or its bombers), or nil.
local function jobBlockedBy(flight, siteList)
    if jobOver(flight) then
        return nil
    end
    if flight.resumeMode == "station" then
        local route = flight.route
        for i = flight.resumeIndex, flight.resumeIndex + 1 do
            local point = route[i]
            if isRoutePoint(point) then
                local site = siteCovering(siteList, point.x, point.y, tonumber(point.alt) or 0)
                if site then
                    return site
                end
            end
        end
        return nil
    end
    if flight.resumeMode == "escort" then
        local escorted = leadOf(liveGroup(flight.escortedGroupName))
        if escorted then
            local q = escorted:getPoint()
            return siteCovering(siteList, q.x, q.z, q.y)
        end
    end
    return nil
end

-- Distance from one jet to the closest enemy aircraft its controller has
-- detected, or nil.
local function nearestEnemyAircraft(unit, coalitionId)
    local controller = unit:getController()
    if not controller then
        return nil
    end
    local ok, targets = pcall(function() return controller:getDetectedTargets() end)
    if not ok or type(targets) ~= "table" then
        return nil
    end
    local p = unit:getPoint()
    local nearest, nearestObject = nil, nil
    for _, target in ipairs(targets) do
        local object = target.object
        local okUnit, isEnemyAircraft = pcall(function()
            if object == nil or not object:isExist() then
                return false
            end
            if object:getCategory() ~= Object.Category.UNIT then
                return false
            end
            local side = object:getCoalition()
            if side == coalitionId or side == 0 then
                return false
            end
            local category = object:getDesc().category
            return category == Unit.Category.AIRPLANE or category == Unit.Category.HELICOPTER
        end)
        if okUnit and isEnemyAircraft then
            local q = object:getPoint()
            local dx, dy, dz = q.x - p.x, q.y - p.y, q.z - p.z
            local distance = math.sqrt(dx * dx + dy * dy + dz * dz)
            if nearest == nil or distance < nearest then
                nearest = distance
                nearestObject = object
            end
        end
    end
    return nearest, nearestObject
end

-- Distance to the closest enemy aircraft seen by the given jets, if it
-- is within SELF_DEFENCE_DISTANCE (inclusive), else nil.
local function mergedDistance(flight, units)
    if not SELF_DEFENCE_ENABLED then
        return nil
    end
    local nearest = nil
    for _, unit in ipairs(units) do
        local d = nearestEnemyAircraft(unit, flight.coalition)
        if d and (nearest == nil or d < nearest) then
            nearest = d
        end
    end
    if nearest and nearest <= SELF_DEFENCE_DISTANCE then
        return nearest
    end
    return nil
end

local function siteDescription(site, p)
    local ceiling = site.ceiling and ft(site.ceiling) or "none"
    local distance = horizontalDistance(p.x, p.z, site.x, site.z)
    local ring = site.shotOnly and "shot only"
        or ("WEZ " .. nm(site.wez) .. ", keep-out line " .. nm(site.hardRadius))
    return nm(distance) .. " from site (" .. ring .. "), alt " .. ft(p.y - site.ground)
        .. " above site, ceiling " .. ceiling
end

local function headingDegrees(heading)
    -- Map x is north, z is east.
    return string.format("%03d", math.floor(math.deg(heading) % 360 + 0.5))
end

local function siteShortName(site)
    return string.match(site.name, "^([^(]*)") or site.name
end

-------------------------------------------------------------------------------
-- Per-jet state: each aircraft of a flight is leashed on its own
-------------------------------------------------------------------------------

local function newJet(name)
    return {
        name = name,
        held = false,      -- bugging out or holding on leash orders
        holding = false,   -- holding at the edge of a ring
        detached = false,  -- wingman carrying on alone while the lead is held
        cooldownUntil = 0,
        defending = false, -- leashed, but fighting back a bandit within SELF_DEFENCE_DISTANCE
        threats = {},
        supporting = {},
        coldHeading = 0,
        coldAt = nil,
        orderedAt = 0,
        shotAt = nil,
        missiles = {},     -- SAM missiles fired at this jet (weapon objects)
        a2aMissiles = {},  -- air-to-air missiles fired at this jet
        orderSeq = 0,      -- increases with every order; stale callbacks compare it
    }
end

local function jetOf(flight, unit)
    local name = unit:getName()
    local jet = flight.jets[name]
    if not jet then
        jet = newJet(name)
        flight.jets[name] = jet
    end
    return jet
end

-- Everything the checks need for one jet. The lead is steered through the
-- group's controller; a wingman through its own unit controller.
local function jetContext(flight, group, lead, unit, siteList)
    local isLead = unit:getName() == lead:getName()
    local controller
    if isLead then
        controller = group:getController()
    else
        controller = unit:getController()
    end
    return {
        flight = flight,
        group = group,
        lead = lead,
        unit = unit,
        jet = jetOf(flight, unit),
        isLead = isLead,
        controller = controller,
        units = { unit },
        siteList = siteList,
        pushSites = siteList,
    }
end

local function describe(c)
    return c.flight.name .. " (" .. c.flight.flightType .. ")|unit=" .. c.unit:getName()
end

-- True while a missile fired at the jet still exists (drops dead ones).
local function missileInFlight(jet)
    local alive = {}
    for _, weapon in ipairs(jet.missiles) do
        local ok, exists = pcall(function() return weapon:isExist() end)
        if ok and exists then
            alive[#alive + 1] = weapon
        end
    end
    jet.missiles = alive
    return #alive > 0
end

-- Threats still pushing the jet's cold heading: ring sites it has not yet
-- cleared (inside the WEZ + RELEASE_BUFFER) or is still heading into within
-- PREDICT_SECONDS (the look-ahead can see a ring from beyond the release
-- line), and sites that fired at it in the last THREAT_MEMORY seconds or whose
-- missile is still flying (marked fired: they weigh heavily in the heading).
local function activeThreats(jet, now, units)
    local list = {}
    local missileUp = missileInFlight(jet)
    for site, info in pairs(jet.threats) do
        local recentShot = info.shot and (now - info.at <= THREAT_MEMORY or missileUp)
        local stillIn = not site.shotOnly
            and (not groupClearOfAll({ site }, units) or predictedThreats({ site }, units) ~= nil)
        if recentShot or stillIn then
            list[site] = { at = info.at, shot = info.shot, fired = recentShot }
        else
            jet.threats[site] = nil
        end
    end
    return list
end

local function noteThreat(jet, site, now, shot)
    local info = jet.threats[site]
    if info == nil then
        jet.threats[site] = { at = now, shot = shot }
        return false
    end
    if shot then
        info.at = now
        info.shot = true
    end
    return true
end

-- Back to the flight's own ROE and threat reaction.
local function restoreOptions(flight, controller)
    controller:setOption(AI.Option.Air.id.ROE, flight.roe)
    controller:setOption(REACTION_ON_THREAT, flight.reaction)
    controller:setOption(PROHIBIT_AA, false)
    controller:setOption(RADAR_USING, flight.radar)
end

-- Egress options: Weapon Hold, threat reaction evade fire, no air-to-air
-- attacks, radar off (so a Sparrow shot cannot hold the nose on its target).
local function setEgressOptions(controller)
    controller:setOption(AI.Option.Air.id.ROE, ROE_WEAPON_HOLD)
    controller:setOption(REACTION_ON_THREAT, REACTION_EVADE_FIRE)
    controller:setOption(PROHIBIT_AA, true)
    controller:setOption(RADAR_USING, RADAR_NEVER)
end

-- Return fire only (DCS: fire only at units that fired at it), air-to-air
-- and radar back, still evading. The cold route is not touched.
local function setReturnFireOptions(flight, controller)
    controller:setOption(AI.Option.Air.id.ROE, ROE_RETURN_FIRE)
    controller:setOption(REACTION_ON_THREAT, REACTION_EVADE_FIRE)
    controller:setOption(PROHIBIT_AA, false)
    controller:setOption(RADAR_USING, flight.radar)
end

-- "true", "false", or "unknown" if the controller cannot say.
local function hasTaskText(controller)
    local ok, value = pcall(function() return controller:hasTask() end)
    if not ok or value == nil then
        return "unknown"
    end
    return tostring(value)
end

-- True only when DCS says the unit is on the ground.
local function onGround(unit)
    local ok, airborne = pcall(function() return unit:inAir() end)
    return ok and airborne == false
end

-- The jet's leash state, for the logs.
function diag.leashState(jet)
    if jet.dcsInControl then
        return "DCS in control"
    elseif jet.defending then
        return "leashed, defending"
    elseif jet.missileDefence then
        return "leashed, returning fire"
    elseif jet.holding then
        return "holding at ring edge"
    elseif jet.held then
        return "leashed"
    elseif jet.waitingForLead then
        return "waiting for lead"
    elseif jet.detached then
        return "carrying on alone"
    end
    return "not leashed"
end

-- Health as a fraction of the starting life, or nil if unreadable.
function diag.healthFraction(unit)
    local ok, fraction = pcall(function()
        local life0 = unit:getLife0()
        if not life0 or life0 <= 0 then
            return nil
        end
        return unit:getLife() / life0
    end)
    if ok and type(fraction) == "number" then
        return fraction
    end
    return nil
end

-- "health NN%" or "health ?".
function diag.healthText(unit)
    local fraction = diag.healthFraction(unit)
    if not fraction then
        return "health ?"
    end
    return string.format("health %d%%", math.floor(fraction * 100 + 0.5))
end

-- "fuel NN%" (internal fuel; over 100% with drop tanks), or "fuel ?".
local function fuelText(unit)
    local ok, fuel = pcall(function() return unit:getFuel() end)
    if not ok or type(fuel) ~= "number" then
        return "fuel ?"
    end
    return string.format("fuel %d%%", math.floor(fuel * 100 + 0.5))
end

-- Weapons in the list still flying (dead ones dropped).
local function pruneWeapons(list)
    local alive = {}
    for _, weapon in ipairs(list or {}) do
        local ok, exists = pcall(function() return weapon:isExist() end)
        if ok and exists then
            alive[#alive + 1] = weapon
        end
    end
    return alive
end

local function isBuggingOut(jet)
    return jet.held and not jet.holding
end

-- True while the lead is bugging out (not while it holds at the edge).
local function leadHeld(flight, lead)
    local jet = flight.jets[lead:getName()]
    return jet ~= nil and jet.held and not jet.holding
end

-- Where a point lies from p: "distance at bearing".
local function bearingText(p, x, z)
    return nm(horizontalDistance(p.x, p.z, x, z)) .. " at "
        .. headingDegrees(math.atan2(z - p.z, x - p.x))
end

-- Diagnostics only: whether a carrying-on wingman keeps its own route, and
-- whether it is flying towards that route or back towards its lead.
local function carryOnCheck(flightName, unitName, jet, seq, target, after)
    local c, why = findJet(flightName, unitName, jet)
    if c and jet.orderSeq ~= seq then
        return -- given other orders since: its own logs say so
    end
    if not c then
        log("CARRY ON CHECK|flight=" .. flightName .. "|unit=" .. unitName
            .. "|reason=skipped, " .. why)
        return
    end
    if not jet.detached then
        return -- rejoined, leashed or waiting: its own logs say so
    end
    local p = c.unit:getPoint()
    local v = c.unit:getVelocity()
    local text = after .. "s after: hasTask=" .. hasTaskText(c.controller)
        .. ", heading " .. headingDegrees(math.atan2(v.z, v.x))
    if target then
        text = text .. ", route point " .. bearingText(p, target.x, target.y)
    end
    if c.lead:getName() ~= c.unit:getName() then
        local q = c.lead:getPoint()
        text = text .. ", lead " .. bearingText(p, q.x, q.z)
    end
    log("CARRY ON CHECK|flight=" .. describe(c) .. "|reason=" .. text)
end

-- A wingman that is not itself leashed carries on with the flight's job on its
-- own orders, so it does not follow a held lead cold.
local function carryOn(c)
    c.jet.orderSeq = (c.jet.orderSeq or 0) + 1
    local p = c.unit:getPoint()
    local task = resumeTask(c.flight, p, c.siteList)
    local target = nil
    if task then
        c.controller:setTask(task)
        local points = task.params.route.points
        target = points[2]
        log("CARRY ON|flight=" .. describe(c) .. "|reason=" .. #points .. " route points, next "
            .. (target.name or target.type or "?") .. " " .. bearingText(p, target.x, target.y)
            .. ", hasTask=" .. hasTaskText(c.controller))
    else
        c.controller:resetTask()
        log("CARRY ON|flight=" .. describe(c) .. "|reason=no route to resume, task cleared")
    end
    local flightName, unitName, jet, seq = c.flight.name, c.unit:getName(), c.jet, c.jet.orderSeq
    for _, after in ipairs(CARRY_ON_CHECKS) do
        timer.scheduleFunction(function()
            local ok, err = pcall(carryOnCheck, flightName, unitName, jet, seq, target, after)
            if not ok then
                log("ERROR|carry on check: " .. tostring(err))
            end
            return nil
        end, nil, timer.getTime() + after)
    end
    -- The lead's egress options (Weapon Hold, no air-to-air, radar off) are
    -- on the flight's controller; give this wingman its own normal ones.
    restoreOptions(c.flight, c.controller)
    c.jet.detached = true
    c.jet.waitingForLead = nil
end

-- The lead has been leashed: every wingman not leashed itself carries on.
local function detachWingmen(c)
    for _, unit in ipairs(liveUnits(c.group)) do
        if unit:getName() ~= c.lead:getName() then
            local w = jetContext(c.flight, c.group, c.lead, unit, c.siteList)
            if w.controller and not w.jet.held and not w.jet.detached then
                carryOn(w)
                log("DETACHED|flight=" .. describe(w) .. "|reason=lead leashed, carrying on")
            end
        end
    end
end

-- The lead is back with the job (or holding): carrying-on wingmen rejoin it.
local function rejoinWingmen(c)
    for _, unit in ipairs(liveUnits(c.group)) do
        if unit:getName() ~= c.lead:getName() then
            local w = jetContext(c.flight, c.group, c.lead, unit, c.siteList)
            if w.controller and w.jet.detached and not w.jet.held then
                w.controller:resetTask()
                w.jet.detached = false
            end
        end
    end
end

-------------------------------------------------------------------------------
-- Hard turn
-------------------------------------------------------------------------------

-- Indicated airspeed (m/s) from true airspeed and height, standard atmosphere.
function hardTurn.indicated(v, altitude)
    local density = math.max(0.05, 1 - 2.25577e-5 * altitude) ^ 4.2559
    return math.sqrt((v.x * v.x + v.y * v.y + v.z * v.z) * density)
end

function hardTurn.missileUp(jet)
    jet.a2aMissiles = pruneWeapons(jet.a2aMissiles)
    if missileInFlight(jet) or #jet.a2aMissiles > 0 then
        return true
    end
    for _, info in pairs(jet.threats) do
        if info.shot and info.at == timer.getTime() then
            return true -- fired this instant: the missile is not listed yet
        end
    end
    return false
end

-- Where a jet at height y (velocity v) can be level, how many seconds the
-- pull takes, and its dive (negative) or climb angle in degrees. Compared with
-- DCS flights: 13 deg dive 515ft (flown 690), 8 deg dive 390ft (340), 60 deg
-- dive at 730kt 7,600ft (5,700), 11 deg climb 400ft (420).
function hardTurn.levelOff(y, v)
    local speed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)
    local angle = math.asin(math.max(-1, math.min(1, v.y / math.max(speed, 1))))
    local pull = hardTurn.LEVEL_OFF_G * 9.81
    local change = speed * speed / pull * (1 - math.cos(angle)) + math.abs(v.y) * hardTurn.LEVEL_OFF_DELAY
    return y + (v.y < 0 and -change or change), speed * math.abs(angle) / pull, math.deg(angle)
end

-- A hard turn from p (velocity v) towards (x, z), the shorter way, or nil and
-- why the normal turn is used ("" when the jet hardly has to turn).
function hardTurn.plan(jet, p, v, x, z)
    if not hardTurn.ENABLED or math.abs(v.x) + math.abs(v.z) < 1 then
        return nil, ""
    end
    local track, cold = math.atan2(v.z, v.x), math.atan2(z - p.z, x - p.x)
    local diff = math.deg((cold - track + math.pi) % (2 * math.pi) - math.pi)
    if math.abs(diff) < hardTurn.MIN_ANGLE then
        return nil, ""
    end
    local now = timer.getTime()
    local speed = hardTurn.indicated(v, p.y)
    local level, pullTime, angle = hardTurn.levelOff(p.y, v)
    local lowest, ahead = math.min(p.y, level), 10 + pullTime
    if now < (jet.hardTurnAfter or 0) then
        return nil, ", normal turn (the last hard turn failed)"
    elseif hardTurn.missileUp(jet) then
        return nil, ", normal turn (missile in flight)"
    elseif speed < hardTurn.MIN_SPEED then
        return nil, string.format(", normal turn (too slow: %dkt indicated)", speed * 3600 / NM)
    elseif lowest - highestGround(p.x, p.z, x, z) < hardTurn.MIN_HEIGHT
        or lowest - highestGround(p.x, p.z, p.x + v.x * ahead, p.z + v.z * ahead) < hardTurn.MIN_HEIGHT then
        return nil, ", normal turn (too low)"
    end
    local right = diff > 0
    local turn = {
        sector = math.floor(math.abs(diff) + 0.5),
        right = right,
        cold = cold,
        startedAt = now,
        startAltitude = p.y,
        levelAltitude = level,
        lowest = lowest,
        settle = hardTurn.ROLL_IN + pullTime, -- before it can be expected to turn
        speed = math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z),
        track = track,
        turned = 0,
        history = {},
        peakG = 0,
        v = v,
        at = now,
    }
    local note = string.format(", hard turn %s %d deg", right and "right" or "left", turn.sector)
    if math.abs(angle) >= 3 then
        note = note .. string.format(" from a %d deg %s, level at %s", math.floor(math.abs(angle) + 0.5),
            angle < 0 and "dive" or "climb", ft(level))
    end
    return turn, note
end

-- The DCS task, as the Mission Editor writes it (me_action_db.lua), including
-- its misspelt names. Speed in km/h; SIDE 0 is left, 1 is right.
function hardTurn.task(turn)
    return {
        number = 1,
        auto = false,
        enabled = true,
        id = "Aerobatics",
        params = {
            maneuversSequency = {
                {
                    name = "TURN",
                    params = {
                        RepeatQty = { order = 1, value = 1, min_v = 1, max_v = 10 },
                        InitAltitude = { order = 2, value = turn.levelAltitude },
                        InitSpeed = { order = 3, value = turn.speed * 3.6 },
                        UseSmoke = { order = 4, value = 0 },
                        StartImmediatly = { order = 5, value = 1 },
                        Ny_req = { order = 6, value = hardTurn.G },
                        ROLL = { order = 7, value = math.deg(math.acos(1 / hardTurn.G)) },
                        SECTOR = { order = 8, value = turn.sector },
                        SIDE = { order = 9, value = turn.right and 1 or 0 },
                    },
                },
            },
        },
    }
end

-- One look at a turning jet. Returns "done", "failed" or "stopped" (by a
-- missile) and why, or nil while the turn is going well.
function hardTurn.look(turn, jet, unit, controller)
    local now = timer.getTime()
    local p, v = unit:getPoint(), unit:getVelocity()
    local dt = now - turn.at
    if dt > 0 then
        local ax, ay, az = (v.x - turn.v.x) / dt, (v.y - turn.v.y) / dt + 9.81, (v.z - turn.v.z) / dt
        turn.peakG = math.max(turn.peakG, math.sqrt(ax * ax + ay * ay + az * az) / 9.81)
    end
    local track = math.atan2(v.z, v.x)
    local step = math.deg((track - turn.track + math.pi) % (2 * math.pi) - math.pi)
    turn.turned = turn.turned + (turn.right and step or -step)
    turn.track, turn.v, turn.at = track, v, now
    turn.history[#turn.history + 1] = { at = now, turned = turn.turned }
    local error = angleDiff(track, turn.cold)
    turn.summary = string.format("%.1fs, turned %d deg, %d deg to go, peak %.1fG, height %+dft, %dkt",
        now - turn.startedAt, math.floor(turn.turned + 0.5), math.floor(error + 0.5), turn.peakG,
        (p.y - turn.startAltitude) / FEET,
        math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) * 3600 / NM)
    if error <= hardTurn.DONE_ANGLE then
        return "done"
    end
    if hardTurn.missileUp(jet) then
        return "stopped", "missile in flight at the jet"
    end
    if hasTaskText(controller) == "false" then
        return "failed", "order dropped (hasTask=false)"
    end
    if turn.lowest - p.y > hardTurn.MAX_HEIGHT_LOSS then
        return "failed", "losing too much height"
    end
    if now - turn.startedAt >= hardTurn.TIMEOUT + turn.settle - hardTurn.ROLL_IN then
        return "failed", "taking too long"
    end
    -- Turned enough over the last PROGRESS_TIME seconds? Not asked until it has
    -- had that long after levelling off and rolling in.
    local before = nil
    if now - turn.startedAt >= turn.settle + hardTurn.PROGRESS_TIME then
        before = 0
        for _, entry in ipairs(turn.history) do
            if now - entry.at >= hardTurn.PROGRESS_TIME then
                before = entry.turned
            end
        end
    end
    if before and turn.turned - before < hardTurn.PROGRESS_ANGLE then
        return "failed", "not turning"
    end
    return nil
end

-- Looks at the turn every TICK until it is over. current() gives the jet's
-- flight, jet record, unit and controller, or nil once the turn has been
-- replaced by other orders; fallback(why) sends the normal route.
function hardTurn.watch(turn, current, finished, fallback)
    timer.scheduleFunction(function()
        local ok, again = pcall(function()
            local flight, jet, unit, controller = current()
            if not flight then
                return false
            end
            local result, why = hardTurn.look(turn, jet, unit, controller)
            if not result then
                return true
            end
            finished()
            log("HARD TURN " .. string.upper(result) .. "|flight=" .. flight.name
                .. " (" .. flight.flightType .. ")|unit=" .. unit:getName() .. "|reason="
                .. (why and (why .. ", normal turn instead; ") or "") .. turn.summary)
            if result == "failed" then
                jet.hardTurnAfter = timer.getTime() + hardTurn.RETRY
            end
            if result ~= "done" then
                fallback(why)
            end
            return false
        end)
        if not ok then
            log("ERROR|hard turn: " .. tostring(again))
            return nil
        end
        return again and timer.getTime() + hardTurn.TICK or nil
    end, nil, timer.getTime() + hardTurn.TICK)
end

-- What the jet is up against, for the logs: the nearest enemy aircraft it
-- sees (distance, height, clock position from its own track), whether a SAM
-- missile is flying at it, and whether its controller still has a task.
local function threatContext(c)
    local unit = c.unit
    local p = unit:getPoint()
    local v = unit:getVelocity()
    local bandit = "no enemy aircraft seen"
    local distance, object = nearestEnemyAircraft(unit, c.flight.coalition)
    if distance and object then
        local q = object:getPoint()
        local okType, typeName = pcall(function() return object:getTypeName() end)
        local clock = "?"
        if math.abs(v.x) + math.abs(v.z) >= 1 then
            local relative = math.deg(math.atan2(q.z - p.z, q.x - p.x) - math.atan2(v.z, v.x)) % 360
            clock = tostring((math.floor(relative / 30 + 0.5) + 11) % 12 + 1)
        end
        bandit = (okType and typeName or "enemy") .. " " .. nm(distance) .. " at " .. clock
            .. " o'clock, " .. ft(q.y)
    end
    return "; " .. bandit .. ", SAM missile in flight " .. tostring(missileInFlight(c.jet))
        .. ", hasTask=" .. hasTaskText(c.controller) .. ", " .. fuelText(unit)
        .. ", " .. diag.healthText(unit)
end

-- Give one jet orders to fly cold on its current combined heading, with a hard
-- turn onto it when possible.
local orderCold

-- Watches a leashed jet's hard turn; the normal cold route replaces it if it fails.
function hardTurn.watchCold(c, turn, seq)
    local flightName, unitName, jet = c.flight.name, c.unit:getName(), c.jet
    local now = nil
    hardTurn.watch(turn, function()
        now = findJet(flightName, unitName, jet)
        if not now or jet.orderSeq ~= seq or jet.hardTurn ~= turn then
            return nil
        end
        if not isBuggingOut(jet) or jet.defending or jet.dcsInControl or onGround(now.unit) then
            jet.hardTurn = nil
            return nil
        end
        return now.flight, jet, now.unit, now.controller
    end, function()
        jet.hardTurn = nil
    end, function(why)
        orderCold(now, "REISSUE", jet.mainSite, "hard turn over (" .. why .. ")")
    end)
end

orderCold = function(c, event, site, why)
    local flight, jet, unit = c.flight, c.jet, c.unit
    local now = timer.getTime()
    local p = unit:getPoint()
    local threats = activeThreats(jet, now, c.units)
    local v = unit:getVelocity()
    local heading, x, z, floor, egressNote =
        planEgress(threats, p, v, awayHeading(threats, p, v), c.siteList)
    jet.waitingForLead = nil
    jet.defending = false
    jet.hardTurn = nil
    -- Every order has a number: a delayed rebuild for an older one is dropped.
    jet.orderSeq = (jet.orderSeq or 0) + 1
    -- Break off any attack under way (see setEgressOptions).
    setEgressOptions(c.controller)
    if jet.missileDefence then
        -- Still answering a confirmed missile shot: keep return fire.
        setReturnFireOptions(flight, c.controller)
    end
    if jet.dcsInControl then
        -- DCS has taken the jet over (sent home): track and log, send nothing.
        egressNote = egressNote .. " (route not sent: DCS in control)"
    else
        local turn, turnNote = hardTurn.plan(jet, p, v, x, z)
        egressNote = egressNote .. turnNote
        c.controller:setTask(bugOutTask(p, v, x, z, floor, turn))
        if turn then
            jet.hardTurn = turn
            hardTurn.watchCold(c, turn, jet.orderSeq)
        end
    end
    jet.held = true
    jet.holding = false
    jet.detached = false
    jet.heldSite = site.name
    jet.mainSite = site
    jet.coldHeading = heading
    jet.orderedAt = now
    jet.lastEvent = event
    jet.coldAt = nil
    jet.escapeX = x
    jet.escapeZ = z
    jet.samples = {}
    if event == "BUGOUT" then
        jet.firstOrderedAt = now
        jet.watchdogStage = 0
        jet.watchdogQuietUntil = 0
    end
    if c.isLead then
        samLeash.held[flight.name] = true
        detachWingmen(c)
    end
    log(event .. "|flight=" .. describe(c)
        .. "|site=" .. site.name
        .. "|reason=" .. why .. ", " .. siteDescription(site, p)
        .. ", cold heading " .. headingDegrees(heading)
        .. " for " .. nm(horizontalDistance(p.x, p.z, x, z)) .. egressNote)
end

-- A SAM threatens the jet (it is inside the keep-out line, or the SAM fired).
-- Starts a bug-out, or adds the SAM to one under way: new orders only if the
-- cold heading moves more than REPLAN_ANGLE, so the turn is not undone.
local function threaten(c, site, why, shot)
    local jet = c.jet
    local now = timer.getTime()
    if not isBuggingOut(jet) then
        jet.threats = {}
        jet.shotAt = nil
        jet.coldAt = nil
        noteThreat(jet, site, now, shot)
        orderCold(c, "BUGOUT", site, why)
        return
    end
    local p = c.unit:getPoint()
    local known = activeThreats(jet, now, c.units)[site] ~= nil
    noteThreat(jet, site, now, shot)
    if known then
        return
    end
    local heading = awayHeading(activeThreats(jet, now, c.units), p, c.unit:getVelocity())
    if angleDiff(heading, jet.coldHeading) > REPLAN_ANGLE then
        orderCold(c, "REPLAN", site, why)
    else
        log("THREAT ADDED|flight=" .. describe(c) .. "|site=" .. site.name
            .. "|reason=" .. why .. ", " .. siteDescription(site, p)
            .. ", keeping cold heading " .. headingDegrees(jet.coldHeading))
    end
end

-- Clear of the rings but the job is inside one: wait at the edge.
local function startHold(c, blocker)
    c.controller:setTask(holdTask(c.unit:getPoint()))
    restoreOptions(c.flight, c.controller)
    c.jet.holding = true
    c.jet.detached = false
    c.jet.cooldownUntil = timer.getTime() + COOLDOWN
    if c.isLead then
        rejoinWingmen(c)
    end
    local job = c.flight.resumeMode == "escort" and "escorted group" or "station"
    log("HOLD|flight=" .. describe(c) .. "|site=" .. blocker.name
        .. "|reason=" .. job .. " inside ring, holding at edge")
end

-- Off the leash: the lead takes the flight back to its job; a wingman rejoins
-- the flight (or carries on alone while the lead is still held).
-- What an escort is escorting, for the logs.
local function escortState(flight, p)
    if flight.resumeMode ~= "escort" then
        return ""
    end
    local name = flight.escortedGroupName or "?"
    local escorted = leadOf(liveGroup(flight.escortedGroupName))
    if not escorted then
        return ", escorting " .. name .. " (not alive)"
    end
    local q = escorted:getPoint()
    return ", escorting " .. name .. " " .. nm(horizontalDistance(p.x, p.z, q.x, q.z))
        .. " away at " .. ft(q.y)
end

-- Logs a released jet's state a little later (diagnostics only).
local function afterReleaseCheck(flightName, unitName, jet)
    local c, why = findJet(flightName, unitName, jet)
    if not c then
        log("AFTER RELEASE|flight=" .. flightName .. "|unit=" .. unitName .. "|reason=skipped, " .. why)
        return
    end
    if c.jet.held then
        return -- leashed again: its own logs say what it is doing
    end
    local p = c.unit:getPoint()
    local v = c.unit:getVelocity()
    local track = math.atan2(v.z, v.x)
    log("AFTER RELEASE|flight=" .. describe(c) .. "|reason=hasTask=" .. hasTaskText(c.controller)
        .. ", alt " .. ft(p.y) .. ", vertical speed " .. string.format("%d", v.y / FEET * 60)
        .. "ft/min, heading " .. headingDegrees(track) .. ", " .. fuelText(c.unit)
        .. ", " .. diag.healthText(c.unit) .. escortState(c.flight, p))
end

local function release(c, reason)
    local flight, jet = c.flight, c.jet
    jet.orderSeq = (jet.orderSeq or 0) + 1
    jet.defenceLockUntil = nil
    jet.missileDefence = nil
    jet.a2aMissiles = {}
    restoreOptions(flight, c.controller)
    local resume = flight.resumeMode
    if jet.dcsInControl then
        -- Leave DCS's own orders (going home) alone.
        resume = "left to DCS"
        if c.isLead then
            samLeash.held[flight.name] = nil
        end
    elseif c.isLead and drag.active(flight) then
        resume = drag.reapply(c)
        samLeash.held[flight.name] = nil
    elseif c.isLead then
        local task = resumeTask(flight, c.unit:getPoint(), c.pushSites)
        if task then
            c.controller:setTask(task)
        else
            c.controller:resetTask()
        end
        samLeash.held[flight.name] = nil
    elseif leadHeld(flight, c.lead) then
        carryOn(c)
        resume = "carry on alone"
    else
        local leadSite = predictedThreats(c.pushSites or c.siteList, { c.lead })
        if leadSite then
            -- Rejoining would fly it straight back into the ring with the lead.
            c.controller:setTask(holdTask(c.unit:getPoint()))
            jet.detached = false
            jet.waitingForLead = leadSite.name
            resume = "wait for lead"
            log("WAIT|flight=" .. describe(c) .. "|site=" .. leadSite.name
                .. "|reason=lead inside " .. siteShortName(leadSite) .. " keep-out line")
        else
            c.controller:resetTask()
            jet.detached = false
            resume = "rejoin flight"
        end
    end
    jet.held = false
    jet.holding = false
    jet.defending = false
    jet.cooldownUntil = timer.getTime() + COOLDOWN
    if c.isLead then
        rejoinWingmen(c)
    end
    local p = c.unit:getPoint()
    log("RELEASE|flight=" .. describe(c)
        .. "|site=" .. (jet.heldSite or "?")
        .. "|reason=" .. reason .. "|resume=" .. resume
        .. "|hasTask=" .. hasTaskText(c.controller) .. ", alt " .. ft(p.y)
        .. ", " .. fuelText(c.unit) .. ", " .. diag.healthText(c.unit) .. escortState(flight, p))
    local flightName, unitName = flight.name, c.unit:getName()
    timer.scheduleFunction(function()
        local ok, err = pcall(afterReleaseCheck, flightName, unitName, jet)
        if not ok then
            log("ERROR|after release: " .. tostring(err))
        end
        return nil
    end, nil, timer.getTime() + AFTER_RELEASE_CHECK)
    jet.heldSite = nil
    jet.threats = {}
    jet.missiles = {}
end

local INSIDE_REASON = "inside keep-out line"

local AHEAD_REASON = "heading into keep-out line within " .. PREDICT_SECONDS .. "s"

-- A bandit within SELF_DEFENCE_DISTANCE of a leashed jet: give it its weapons,
-- air-to-air and radar back so it can fight (the cold route's engage task is
-- limited to that distance). The jet stays leashed, with its threats and
-- missiles; the egress is paused and its cold time starts again.
-- Self-defence is only allowed while the jet is outside every WEZ and its
-- straight path over PREDICT_SECONDS (lowest point, so a dive below a ceiling
-- counts) does not enter one. Returns true, or false and the site.
local function defenceSafe(c)
    for _, unit in ipairs(c.units) do
        local p = unit:getPoint()
        local v = unit:getVelocity()
        local qx, qz = p.x + v.x * PREDICT_SECONDS, p.z + v.z * PREDICT_SECONDS
        local lowest = math.min(p.y, p.y + v.y * PREDICT_SECONDS)
        for _, site in ipairs(c.siteList) do
            if not site.shotOnly then
                local now = horizontalDistance(p.x, p.z, site.x, site.z)
                if now < site.wez + DEFENCE_MARGIN and lowEnough(site, p.y) then
                    return false, site
                end
                if segmentDistance(p.x, p.z, qx, qz, site.x, site.z) < site.wez + DEFENCE_MARGIN
                    and lowEnough(site, lowest) then
                    return false, site
                end
            end
        end
    end
    return true, nil
end

local function startDefending(c, enemy)
    local jet = c.jet
    restoreOptions(c.flight, c.controller)
    jet.defending = true
    jet.coldAt = nil
    log("DEFENDING|flight=" .. describe(c) .. "|site=" .. (jet.heldSite or "?")
        .. "|reason=enemy aircraft " .. nm(enemy) .. ", egress paused")
end

-- Defend against a bandit within SELF_DEFENCE_DISTANCE only if that cannot
-- take the jet into a WEZ; otherwise it stays on its egress, weapons held.
-- Returns true if it is now defending.
local function lockedOut(jet)
    return jet.defenceLockUntil ~= nil
end

-- After DEFENCE OVERRIDDEN: no ordinary self-defence for DEFENCE_LOCKOUT
-- seconds and until LOCKOUT_SAFE_CHECKS consecutive checks with a safe path.
local function startLockout(c, now)
    c.jet.defenceLockUntil = now + DEFENCE_LOCKOUT
    c.jet.safeChecks = 0
    c.jet.lockoutLogged = nil
    log("DEFENCE LOCKOUT|flight=" .. describe(c) .. "|reason=" .. DEFENCE_LOCKOUT
        .. "s and " .. LOCKOUT_SAFE_CHECKS .. " safe checks before self-defence again")
end

-- Every check while leashed: count safe checks, end the lockout when both
-- conditions are met.
local function updateLockout(c, now)
    local jet = c.jet
    if not lockedOut(jet) then
        return
    end
    local safe, site = defenceSafe(c)
    if safe then
        jet.safeChecks = (jet.safeChecks or 0) + 1
    else
        jet.safeChecks = 0
    end
    local left = math.max(0, math.ceil(jet.defenceLockUntil - now))
    if left == 0 and jet.safeChecks >= LOCKOUT_SAFE_CHECKS then
        jet.defenceLockUntil = nil
        log("DEFENCE LOCKOUT END|flight=" .. describe(c) .. "|reason=" .. DEFENCE_LOCKOUT
            .. "s passed and " .. jet.safeChecks .. " safe checks in a row")
        return
    end
    local state = (left > 0 and "time" or "done") .. jet.safeChecks
    if jet.lockoutLogged ~= state then
        jet.lockoutLogged = state
        log("DEFENCE LOCKOUT|flight=" .. describe(c) .. "|reason=" .. left .. "s left, safe checks "
            .. math.min(jet.safeChecks, LOCKOUT_SAFE_CHECKS) .. "/" .. LOCKOUT_SAFE_CHECKS
            .. (safe and "" or (", path into " .. siteShortName(site) .. " WEZ (+"
                .. nm(DEFENCE_MARGIN) .. ")")))
    end
end

local function tryDefending(c, enemy)
    if lockedOut(c.jet) then
        if c.jet.defenceRefused ~= "lockout" then
            c.jet.defenceRefused = "lockout"
            log("DEFENCE REFUSED|flight=" .. describe(c) .. "|site=" .. (c.jet.heldSite or "?")
                .. "|reason=lockout after override, enemy aircraft " .. nm(enemy)
                .. threatContext(c))
        end
        return false
    end
    local safe, site = defenceSafe(c)
    if safe then
        c.jet.defenceRefused = nil
        startDefending(c, enemy)
        return true
    end
    if c.jet.defenceRefused ~= site.name then
        c.jet.defenceRefused = site.name
        log("DEFENCE REFUSED|flight=" .. describe(c) .. "|site=" .. site.name
            .. "|reason=enemy aircraft " .. nm(enemy) .. ", " .. siteShortName(site)
            .. " WEZ (+" .. nm(DEFENCE_MARGIN) .. ") now or within " .. PREDICT_SECONDS
            .. "s, egress continues" .. threatContext(c))
    end
    return false
end

-- Bug the jet out if it is inside a keep-out line, or will be within
-- PREDICT_SECONDS. Returns true if it did.
local function checkThreat(c)
    local jet = c.jet
    if timer.getTime() < jet.cooldownUntil then
        return false
    end
    local threat, ahead, found = predictedThreats(c.pushSites, c.units)
    if not threat then
        return false
    end
    local why = ahead and AHEAD_REASON or INSIDE_REASON

    -- One set of orders, away from every keep-out line the jet is in or
    -- heading into.
    local now = timer.getTime()
    jet.threats = {}
    jet.shotAt = nil
    jet.coldAt = nil
    for site, _ in pairs(found) do
        noteThreat(jet, site, now, false)
    end
    orderCold(c, "BUGOUT", threat, why)
    local enemy = mergedDistance(c.flight, c.units)
    if enemy then
        tryDefending(c, enemy)
    end
    return true
end

-- The first site the jet is not yet clear of, or nil.
local function firstNotClear(siteList, units)
    for _, site in ipairs(siteList) do
        if not groupClearOfAll({ site }, units) then
            return site
        end
    end
    return nil
end

-- Cold long enough or far enough: hold if the job is inside a ring, else go back.
local function endBugOut(c, reason)
    local blocker = jobBlockedBy(c.flight, c.pushSites)
    if blocker then
        startHold(c, blocker)
    else
        release(c, reason)
    end
end

-- No bandit within SELF_DEFENCE_DISTANCE any more: if clear of every ring,
-- not heading into one and no missile flying at it, the leash ends; otherwise
-- a fresh cold route from here (a new turn and a full cold time).
local function endDefending(c)
    local jet = c.jet
    jet.defending = false
    log("DEFENCE OVER|flight=" .. describe(c) .. "|site=" .. (jet.heldSite or "?")
        .. "|reason=no enemy aircraft within " .. nm(SELF_DEFENCE_DISTANCE))
    if not missileInFlight(jet) and predictedThreats(c.siteList, c.units) == nil
        and groupClearOfAll(c.siteList, c.units) then
        endBugOut(c, "clear after self-defence")
        return
    end
    local site = firstNotClear(c.siteList, c.units) or jet.mainSite
    if site then
        orderCold(c, "RESUME", site, "self-defence over")
    end
end

local function pointingCold(jet, unit)
    local v = unit:getVelocity()
    if math.abs(v.x) + math.abs(v.z) < 1 then
        return false
    end
    return angleDiff(math.atan2(v.z, v.x), jet.coldHeading) <= COLD_ANGLE
end

-- Stage two, strictly in order: clear the task now, give the new cold route
-- REBUILD_DELAY later (DCS can apply a clear after an order given in the same
-- instant, leaving the jet with no task), then check hasTask at once and
-- again VERIFY_DELAY later. A callback whose order has been replaced (newer
-- order, release, lead change, jet gone) does nothing.
local verifyTask

local function rebuildAfterClear(flightName, unitName, jet, seq, site, why)
    local c, skip = findJet(flightName, unitName, jet)
    if c and jet.orderSeq ~= seq then
        c, skip = nil, "a newer order replaced it"
    elseif c and not isBuggingOut(jet) then
        c, skip = nil, "no longer bugging out (released or holding)"
    elseif c and onGround(c.unit) then
        c, skip = nil, "on the ground"
    end
    if not c then
        log("REBUILD SKIPPED|flight=" .. flightName .. "|unit=" .. unitName .. "|reason=" .. skip)
        return
    end
    orderCold(c, "REISSUE", site, why .. ", rebuilt after task clear")
    local state = hasTaskText(c.controller)
    log("TASK VERIFY|flight=" .. describe(c) .. "|reason=immediate hasTask=" .. state)
    local newSeq = jet.orderSeq
    timer.scheduleFunction(function()
        local ok, err = pcall(verifyTask, flightName, unitName, jet, newSeq, site, false)
        if not ok then
            log("ERROR|verify: " .. tostring(err))
        end
        return nil
    end, nil, timer.getTime() + VERIFY_DELAY)
end

verifyTask = function(flightName, unitName, jet, seq, site, retried)
    local c, skip = findJet(flightName, unitName, jet)
    if c and jet.orderSeq ~= seq then
        c, skip = nil, "a newer order replaced it"
    end
    if not c then
        log("TASK VERIFY SKIPPED|flight=" .. flightName .. "|unit=" .. unitName .. "|reason=" .. skip)
        return
    end
    local state = hasTaskText(c.controller)
    if state ~= "false" then
        log("TASK VERIFIED|flight=" .. describe(c) .. "|reason=hasTask=" .. state
            .. (retried and " after re-applying" or ""))
        return
    end
    if retried then
        log("ERROR|TASK STILL MISSING|flight=" .. describe(c)
            .. "|reason=hasTask=false after re-applying the cold route")
        jet.dcsInControl = true
        local v = c.unit:getVelocity()
        log("DCS IN CONTROL|flight=" .. describe(c) .. "|reason=cold route rejected twice "
            .. "(hasTask=false), no more orders until it accepts one; " .. fuelText(c.unit)
            .. ", " .. diag.healthText(c.unit) .. ", abort event seen: " .. (jet.abortedAt and "yes" or "no")
            .. ", " .. (jet.lastHitAt and ("last hit " .. math.floor(timer.getTime() - jet.lastHitAt)
                .. "s ago") or "no hit seen")
            .. ", heading " .. headingDegrees(math.atan2(v.z, v.x)) .. ", alt " .. ft(c.unit:getPoint().y))
        return
    end
    log("ERROR|TASK LOST|flight=" .. describe(c) .. "|reason=hasTask=false " .. VERIFY_DELAY
        .. "s after the rebuild, re-applying the cold route")
    orderCold(c, "REISSUE", site, "task lost after rebuild")
    local newSeq = jet.orderSeq
    timer.scheduleFunction(function()
        local ok, err = pcall(verifyTask, flightName, unitName, jet, newSeq, site, true)
        if not ok then
            log("ERROR|verify: " .. tostring(err))
        end
        return nil
    end, nil, timer.getTime() + VERIFY_DELAY)
end

clearAndRebuild = function(c, site, why)
    local jet = c.jet
    c.controller:resetTask()
    jet.orderSeq = (jet.orderSeq or 0) + 1
    local seq = jet.orderSeq
    log("TASK CLEARED|flight=" .. describe(c) .. "|site=" .. site.name
        .. "|reason=stage 2, new cold route in " .. REBUILD_DELAY .. "s; " .. why)
    local flightName, unitName = c.flight.name, c.unit:getName()
    timer.scheduleFunction(function()
        local ok, err = pcall(rebuildAfterClear, flightName, unitName, jet, seq, site, why)
        if not ok then
            log("ERROR|rebuild: " .. tostring(err))
        end
        return nil
    end, nil, timer.getTime() + REBUILD_DELAY)
end

-- Confirmed air-to-air missile at a leashed jet (see onAirShot): return fire
-- at the shooter only, if the SAM veto allows. Every check: veto again, and
-- end once the missiles are gone or the shooter is dead.
local function missileDefenceOver(c, why)
    local jet = c.jet
    jet.missileDefence = nil
    if not jet.defending then
        setEgressOptions(c.controller)
    end
    log("MISSILE DEFENCE OVER|flight=" .. describe(c) .. "|reason=" .. why
        .. ", weapons held again, cold route continues")
end

checkMissileDefence = function(c)
    local jet = c.jet
    local md = jet.missileDefence
    if not md then
        return false
    end
    jet.a2aMissiles = pruneWeapons(jet.a2aMissiles)
    local okAlive, alive = pcall(function() return md.shooter:isExist() end)
    if #jet.a2aMissiles == 0 then
        missileDefenceOver(c, "no missile in flight")
        return false
    end
    if not (okAlive and alive) then
        missileDefenceOver(c, "shooter gone")
        return false
    end
    local safe, site = defenceSafe(c)
    if not safe then
        jet.missileDefence = nil
        log("MISSILE DEFENCE OVERRIDDEN|flight=" .. describe(c) .. "|site=" .. site.name
            .. "|reason=heading into " .. siteShortName(site) .. " WEZ (+" .. nm(DEFENCE_MARGIN) .. ")"
            .. threatContext(c))
        noteThreat(jet, site, timer.getTime(), false)
        orderCold(c, "RESUME", site, "missile defence would enter " .. siteShortName(site) .. " WEZ")
        return true
    end
    return false
end

-- A significant deviation from the cold heading (missile evasion, a drag
-- away from a bandit): reassess the jet's real path against every site and
-- add any keep-out line it will enter within PREDICT_SECONDS. threaten()
-- only re-plans if that moves the cold heading more than REPLAN_ANGLE.
checkEvasion = function(c, now)
    local jet, unit = c.jet, c.unit
    if jet.hardTurn then
        return false -- its path still sweeps round; watched by hardTurn.watch
    end
    if now - jet.orderedAt < WATCHDOG_GRACE then
        return false -- the turn onto the last order may still be under way
    end
    if now - (jet.lastEvasionAt or -math.huge) < EVASION_REPLAN_INTERVAL then
        return false
    end
    local v = unit:getVelocity()
    if math.abs(v.x) + math.abs(v.z) < 1 then
        return false
    end
    local track = math.atan2(v.z, v.x)
    if angleDiff(track, jet.coldHeading) <= COLD_ANGLE then
        return false
    end
    local _, _, found = predictedThreats(c.siteList, c.units)
    local new = {}
    for _, site in ipairs(c.siteList) do
        if found[site] and jet.threats[site] == nil then
            new[#new + 1] = site
        end
    end
    if #new == 0 then
        return false
    end
    jet.lastEvasionAt = now
    log("EVASION|flight=" .. describe(c) .. "|site=" .. new[1].name .. "|reason=track "
        .. headingDegrees(track) .. " vs cold " .. headingDegrees(jet.coldHeading)
        .. ", path into " .. siteNames(new) .. " within " .. PREDICT_SECONDS .. "s"
        .. threatContext(c))
    local seq = jet.orderSeq
    for _, site in ipairs(new) do
        threaten(c, site, "evasion path into keep-out line within " .. PREDICT_SECONDS .. "s")
    end
    return jet.orderSeq ~= seq
end

-- Cold-order compliance: a jet that keeps closing on a SAM threatening it (the
-- one it was sent away from, any other noted since, or any whose keep-out line
-- it is in or heading into) over WATCHDOG_CHECKS checks without turning meaningfully (heading error still
-- above COLD_ANGLE and shrinking less than WATCHDOG_PROGRESS) is given its
-- orders again; the second time its task is cleared first. A slow but real
-- turn keeps shrinking the error and is left alone.
local function checkWatchdog(c, now)
    local jet, unit = c.jet, c.unit
    local site = jet.mainSite
    if not site or jet.dcsInControl then
        return
    end
    if jet.hardTurn then
        jet.samples = {} -- watched by hardTurn.watch
        return
    end
    -- A missile in flight at the jet: it is evading, so no orders now, and
    -- the closing measurement starts afresh afterwards.
    jet.a2aMissiles = pruneWeapons(jet.a2aMissiles)
    local samUp, airUp = missileInFlight(jet), #jet.a2aMissiles > 0
    if samUp or airUp then
        jet.samples = {}
        if not jet.watchdogPaused then
            jet.watchdogPaused = true
            log("WATCHDOG PAUSED|flight=" .. describe(c) .. "|reason=missile in flight at the jet ("
                .. (samUp and airUp and "SAM and air-to-air" or (samUp and "SAM" or "air-to-air")) .. ")")
        end
        return
    end
    if jet.watchdogPaused then
        jet.watchdogPaused = nil
        log("WATCHDOG RESUMED|flight=" .. describe(c) .. "|reason=no missile in flight at the jet")
    end
    local p = unit:getPoint()
    local v = unit:getVelocity()
    if math.abs(v.x) + math.abs(v.z) < 1 then
        return
    end
    local track = math.atan2(v.z, v.x)
    local sample = { d = {}, err = angleDiff(track, jet.coldHeading) }
    for _, s in ipairs(c.siteList) do
        sample.d[s] = horizontalDistance(p.x, p.z, s.x, s.z)
    end
    sample.d[site] = horizontalDistance(p.x, p.z, site.x, site.z)
    jet.samples = jet.samples or {}
    jet.samples[#jet.samples + 1] = sample
    while #jet.samples > WATCHDOG_CHECKS + 1 do
        table.remove(jet.samples, 1)
    end
    if #jet.samples < WATCHDOG_CHECKS + 1 or now - jet.orderedAt < WATCHDOG_GRACE then
        return
    end
    if now < (jet.watchdogQuietUntil or 0) then
        return
    end
    local first = jet.samples[1]
    if sample.err <= COLD_ANGLE or first.err - sample.err >= WATCHDOG_PROGRESS then
        return -- nearly cold, or turning towards it
    end
    -- Every SAM that matters now; of those it closed on at every check, the one
    -- whose keep-out line it is deepest in (or nearest to).
    local _, _, watched = predictedThreats(c.siteList, c.units)
    for s, _ in pairs(activeThreats(jet, now, c.units)) do
        watched[s] = true
    end
    watched[site] = true
    local worst, worstGap = nil, nil
    for s, _ in pairs(watched) do
        local closing = true
        for i = 2, #jet.samples do
            local d, before = jet.samples[i].d[s], jet.samples[i - 1].d[s]
            if not d or not before or d >= before then
                closing = false
                break
            end
        end
        if closing and (worstGap == nil or sample.d[s] - s.hardRadius < worstGap) then
            worst, worstGap = s, sample.d[s] - s.hardRadius
        end
    end
    if not worst then
        return -- not closing on any of them
    end
    site = worst
    noteThreat(jet, site, now, false)
    local stage = math.min((jet.watchdogStage or 0) + 1, 2)
    jet.watchdogStage = stage
    local under = lowEnough(site, p.y) and "under" or "above"
    local ceiling = site.ceiling and ft(site.ceiling) or "none"
    local why = string.format(
        "not following cold order: heading %s, cold %s, error %d deg (was %d), "
            .. "%s from site, closing %s in %ds, alt %s above site (ceiling %s, %s), "
            .. "%ds since BUGOUT, %ds since latest order (%s), stage %d%s",
        headingDegrees(track), headingDegrees(jet.coldHeading), math.floor(sample.err + 0.5),
        math.floor(first.err + 0.5), nm(sample.d[site]), nm(first.d[site] - sample.d[site]),
        WATCHDOG_CHECKS * CHECK_INTERVAL, ft(p.y - site.ground), ceiling, under,
        math.floor(now - (jet.firstOrderedAt or jet.orderedAt)), math.floor(now - jet.orderedAt),
        jet.lastEvent or "?", stage, stage == 2 and " (task cleared)" or "")
    -- Before the task is cleared, so hasTask shows what the jet was running.
    why = why .. threatContext(c)
    if stage == 2 then
        jet.watchdogQuietUntil = now + WATCHDOG_COOLDOWN
        clearAndRebuild(c, site, why)
        return
    end
    orderCold(c, "REISSUE", site, why)
end

-- Flowing cold: keep watching, then go back to work or hold. c.siteList is
-- every ring (the jet must get clear of them all); c.pushSites leaves out rings
-- where it is covering strikers (used for holding and the route back).
local function checkBugOut(c)
    local jet, unit = c.jet, c.unit
    local now = timer.getTime()
    updateLockout(c, now)
    if checkMissileDefence(c) then
        return
    end
    -- A bandit within SELF_DEFENCE_DISTANCE: defend, still leashed.
    local enemy = mergedDistance(c.flight, c.units)
    if enemy and jet.defending then
        local safe, site = defenceSafe(c)
        if not safe then
            -- The fight is taking it into a WEZ: the SAM escape comes first.
            jet.defending = false
            jet.defenceRefused = site.name
            log("DEFENCE OVERRIDDEN|flight=" .. describe(c) .. "|site=" .. site.name
                .. "|reason=enemy aircraft " .. nm(enemy) .. ", but heading into "
                .. siteShortName(site) .. " WEZ (+" .. nm(DEFENCE_MARGIN) .. ")"
                .. threatContext(c))
            noteThreat(jet, site, now, false)
            orderCold(c, "RESUME", site, "defence would enter " .. siteShortName(site) .. " WEZ")
            startLockout(c, now)
            return
        end
    elseif enemy then
        tryDefending(c, enemy)
    else
        jet.defenceRefused = nil
    end
    if jet.defending then
        if enemy then
            -- Rings it is inside are remembered for the egress, no new orders.
            for site, _ in pairs(groupThreats(c.siteList, c.units)) do
                noteThreat(jet, site, now, false)
            end
        else
            endDefending(c)
        end
        return
    end
    -- Keep-out lines the jet is in now keep (or start) pushing the heading.
    for site, _ in pairs(groupThreats(c.siteList, c.units)) do
        threaten(c, site, INSIDE_REASON)
    end
    if not isBuggingOut(jet) then
        return
    end
    if checkEvasion(c, now) then
        return
    end
    if jet.coldAt == nil then
        if not pointingCold(jet, unit) then
            -- Still turning: no release until the jet is actually cold. Make
            -- sure it really is turning (or at least not closing).
            checkWatchdog(c, now)
            return
        end
        jet.coldAt = now
        jet.watchdogStage = 0
        local took = string.format("%d", now - jet.orderedAt)
        log("COLD|flight=" .. describe(c) .. "|site=" .. (jet.heldSite or "?")
            .. "|reason=heading " .. headingDegrees(jet.coldHeading) .. ", turn took " .. took .. "s")
    end

    local coldFor = now - jet.coldAt
    -- A missile fired at the jet (SAM or air-to-air) still flying: keep
    -- running, no release.
    jet.a2aMissiles = pruneWeapons(jet.a2aMissiles)
    local missileUp = missileInFlight(jet) or #jet.a2aMissiles > 0
    local shotWait = jet.shotAt ~= nil and coldFor < FLOW_COLD_TIME
    -- Not heading back into any keep-out line within PREDICT_SECONDS.
    local headingIn = predictedThreats(c.siteList, c.units) ~= nil
    if not missileUp and not shotWait and not headingIn and groupClearOfAll(c.siteList, c.units) then
        endBugOut(c, "clear of all rings")
        return
    end
    if not missileUp and not headingIn and coldFor >= FLOW_COLD_TIME
        and groupWorstThreat(c.siteList, c.units) == nil then
        endBugOut(c, "cold " .. FLOW_COLD_TIME .. "s")
        return
    end
    -- Reached the escape point but still not clear (or still chased by a
    -- missile): go on from here.
    local p = unit:getPoint()
    if jet.escapeX and horizontalDistance(p.x, p.z, jet.escapeX, jet.escapeZ) < ESCAPE_EXTRA then
        local blocking = firstNotClear(c.siteList, c.units)
        if blocking then
            noteThreat(jet, blocking, now, false)
            orderCold(c, "REPLAN", blocking, "still inside release line")
        elseif missileUp and jet.mainSite then
            orderCold(c, "REPLAN", jet.mainSite, "missile still in flight")
        end
    end
end

-------------------------------------------------------------------------------
-- Covering strikers
-------------------------------------------------------------------------------

-- True when a friendly air-to-ground aircraft (alive, airborne) attacking this
-- very site (its package's target) is closer to it than the jet.
local function strikersCloser(flight, site, unit)
    local q = unit:getPoint()
    local own = horizontalDistance(q.x, q.z, site.x, site.z)
    for _, striker in ipairs(strikers) do
        if striker.coalition == flight.coalition and striker.targets[site.groupName] then
            local group = liveGroup(striker.name)
            for _, s in ipairs(group and group:getUnits() or {}) do
                local okAir, airborne = pcall(function() return s:isExist() and s:inAir() end)
                if okAir and airborne then
                    local r = s:getPoint()
                    if horizontalDistance(r.x, r.z, site.x, site.z) < own then
                        return true
                    end
                end
            end
        end
    end
    return false
end

local function insideWez(site, unit)
    local q = unit:getPoint()
    return horizontalDistance(q.x, q.z, site.x, site.z) < site.wez
end

-- The rings the jet must still be pushed out of: all of them except those
-- where it is covering strikers closer to the SAM. Logs when cover starts and
-- ends for a ring the jet is inside.
local function sitesToPushOutOf(c)
    local jet, unit = c.jet, c.unit
    local list = {}
    for _, site in ipairs(c.siteList) do
        local covering = not NO_SUPPORT_TYPES[c.flight.flightType]
            and strikersCloser(c.flight, site, unit)
        local inside = insideWez(site, unit)
        if covering and inside and not jet.supporting[site] then
            jet.supporting[site] = true
            log("SUPPORT|flight=" .. describe(c) .. "|site=" .. site.name
                .. "|reason=strikers attacking this SAM are closer to it, free to fight inside the WEZ")
        elseif jet.supporting[site] and not covering then
            jet.supporting[site] = nil
            if inside then
                log("SUPPORT END|flight=" .. describe(c) .. "|site=" .. site.name
                    .. "|reason=no strikers attacking this SAM closer to it any more")
            end
        elseif jet.supporting[site] and not inside then
            jet.supporting[site] = nil
        end
        if not covering then
            list[#list + 1] = site
        end
    end
    return list
end

-- A released wingman orbiting until its lead is out of the ring: rejoin once
-- the lead is clear (and not heading back in), carry on alone if the lead
-- gets leashed meanwhile.
local function checkWait(c)
    local jet = c.jet
    if leadHeld(c.flight, c.lead) then
        carryOn(c)
        log("DETACHED|flight=" .. describe(c) .. "|reason=lead leashed while waiting, carrying on")
        return
    end
    if predictedThreats(c.pushSites or c.siteList, { c.lead }) == nil then
        c.controller:resetTask()
        jet.waitingForLead = nil
        log("REJOIN|flight=" .. describe(c) .. "|reason=lead clear of all rings")
    end
end

-- A leashed jet on the ground: the leash ends, and it gets no route (one
-- made for an airborne jet could send it flying again).
local function landed(c)
    local flight, jet = c.flight, c.jet
    jet.orderSeq = (jet.orderSeq or 0) + 1
    jet.held = false
    jet.holding = false
    jet.defending = false
    jet.missileDefence = nil
    jet.defenceLockUntil = nil
    jet.waitingForLead = nil
    jet.a2aMissiles = {}
    restoreOptions(flight, c.controller)
    if c.isLead then
        samLeash.held[flight.name] = nil
    end
    log("LANDED|flight=" .. describe(c) .. "|site=" .. (jet.heldSite or "?")
        .. "|reason=on the ground, leash ended, alt " .. ft(c.unit:getPoint().y) .. ", "
        .. fuelText(c.unit) .. ", " .. diag.healthText(c.unit))
end

-- Logging only: damage seen by polling health (no hit event needed).
function diag.checkDamage(c)
    local jet = c.jet
    local fraction = diag.healthFraction(c.unit)
    if not fraction or fraction >= diag.DAMAGE_THRESHOLD then
        return
    end
    local last = jet.loggedHealth or 1
    if last - fraction < 0.01 then
        return
    end
    jet.loggedHealth = fraction
    log("DAMAGED|flight=" .. describe(c) .. "|reason=" .. diag.healthText(c.unit)
        .. string.format(" (was %d%%), ", math.floor(last * 100 + 0.5)) .. diag.leashState(jet)
        .. threatContext(c))
end

-- Logging only: a steep descent close to the ground.
function diag.checkDive(c, now)
    local jet = c.jet
    if now - (jet.lastDiveLog or -math.huge) < diag.DIVE_LOG_INTERVAL then
        return
    end
    local p = c.unit:getPoint()
    local v = c.unit:getVelocity()
    if v.y > -diag.DIVE_SINK then
        return
    end
    local agl = p.y - land.getHeight({ x = p.x, y = p.z })
    if agl > diag.DIVE_AGL or agl / -v.y > diag.DIVE_IMPACT_SECONDS then
        return
    end
    jet.lastDiveLog = now
    jet.a2aMissiles = pruneWeapons(jet.a2aMissiles)
    log("LOW DIVE|flight=" .. describe(c) .. "|reason=" .. ft(agl) .. " AGL, sinking "
        .. string.format("%d", -v.y / FEET * 60) .. "ft/min, ground in "
        .. string.format("%d", agl / -v.y) .. "s; heading " .. headingDegrees(math.atan2(v.z, v.x))
        .. ", speed " .. string.format("%d", math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z) * 1.94384)
        .. "kt, " .. diag.leashState(jet) .. ", A2A missile in flight " .. tostring(#jet.a2aMissiles > 0)
        .. threatContext(c))
end

local function checkJet(c)
    if not c.controller then
        return
    end
    local jet = c.jet
    if onGround(c.unit) then
        if jet.held or jet.holding or jet.waitingForLead then
            landed(c)
        end
        return
    end
    diag.checkDamage(c)
    diag.checkDive(c, timer.getTime())
    if jet.dcsInControl and hasTaskText(c.controller) == "true" then
        jet.dcsInControl = nil
        log("DCS RETURNED CONTROL|flight=" .. describe(c) .. "|reason=hasTask=true again, "
            .. fuelText(c.unit))
    end
    c.pushSites = sitesToPushOutOf(c)
    if isBuggingOut(jet) then
        checkBugOut(c)
        return
    end
    if checkThreat(c) then
        return
    end
    if jet.waitingForLead then
        checkWait(c)
        return
    end
    if jet.holding and not jobBlockedBy(c.flight, c.pushSites) then
        release(c, jobOver(c.flight) and "job over" or "job clear of rings")
    end
end

-- The lead died or changed: hand every jet back to the flight and its job, and
-- start the per-jet state again.
local function handBack(flight, group, lead, siteList)
    local anyHeld = false
    for _, jet in pairs(flight.jets) do
        -- A waiting wingman has its own orbit orders too.
        if jet.held or jet.detached or jet.waitingForLead then
            anyHeld = true
        end
    end
    if anyHeld then
        -- Clear every jet's own orders, the new lead's included (it may have
        -- been a leashed or carrying-on wingman), then give the flight its job.
        for _, unit in ipairs(liveUnits(group)) do
            local controller = unit:getController()
            if controller then
                controller:resetTask()
                restoreOptions(flight, controller)
            end
        end
        local controller = group:getController()
        local task = resumeTask(flight, lead:getPoint(), siteList)
        if task then
            controller:setTask(task)
        else
            controller:resetTask()
        end
        restoreOptions(flight, controller)
        log("LEAD CHANGED|flight=" .. flight.name .. " (" .. flight.flightType .. ")"
            .. "|unit=" .. lead:getName() .. "|reason=every jet handed back to the flight")
    end
    samLeash.held[flight.name] = nil
    flight.jets = {}
    flight.tactic = nil
end

-------------------------------------------------------------------------------
-- Drag tactic
-------------------------------------------------------------------------------

function drag.active(flight)
    return flight.tactic ~= nil and flight.tactic.state ~= "JOB"
end

-- True for an enemy fighter (aeroplane with a fighter attribute; when DCS
-- gives no attributes, any aeroplane).
function drag.isFighter(object, coalitionId)
    local ok, result = pcall(function()
        if object == nil or not object:isExist() or object:getCategory() ~= Object.Category.UNIT then
            return false
        end
        local side = object:getCoalition()
        if side == coalitionId or side == 0 then
            return false
        end
        local desc = object:getDesc()
        if desc.category ~= Unit.Category.AIRPLANE then
            return false
        end
        local attributes = desc.attributes
        if type(attributes) ~= "table" then
            return true
        end
        return (attributes["Fighters"] or attributes["Multirole fighters"]
            or attributes["Interceptors"]) and true or false
    end)
    return ok and result == true
end

-- Friendly radars for GCI, by coalition: AWACS aircraft, EWRs, SAM radars.
drag.gci = {}

function drag.findGci()
    drag.gci = {}
    local function add(side, name)
        drag.gci[side] = drag.gci[side] or {}
        drag.gci[side][#drag.gci[side] + 1] = name
    end
    for _, site in ipairs(sites) do
        for radarName, _ in pairs(site.radars) do
            add(site.coalition, radarName)
        end
    end
    if type(coalition) ~= "table" or type(coalition.getGroups) ~= "function" then
        return
    end
    for _, side in ipairs({ 1, 2 }) do
        for _, category in ipairs({ Group.Category.AIRPLANE, Group.Category.GROUND }) do
            local ok, list = pcall(coalition.getGroups, side, category)
            for _, group in ipairs(ok and list or {}) do
                for _, unit in ipairs(group:getUnits() or {}) do
                    local okAttr, isRadar = pcall(function()
                        return unit:hasAttribute("AWACS") or unit:hasAttribute("EWR")
                    end)
                    if okAttr and isRadar then
                        add(side, unit:getName())
                    end
                end
            end
        end
    end
end

function drag.detectedBy(unit, coalitionId, found)
    local controller = unit:getController()
    if not controller then
        return
    end
    local ok, targets = pcall(function() return controller:getDetectedTargets() end)
    for _, target in ipairs(ok and type(targets) == "table" and targets or {}) do
        local object = target.object
        if drag.isFighter(object, coalitionId) then
            found[object:getName()] = object
        end
    end
end

-- How far a bandit is outside the WEZ of its own side's SAMs that can reach
-- its altitude (negative: inside), and the covering site; nil if none.
function drag.cover(object)
    local q = object:getPoint()
    local side = object:getCoalition()
    local margin, cover = nil, nil
    for _, site in ipairs(sites) do
        if site.coalition == side and not site.shotOnly and lowEnough(site, q.y) then
            local m = horizontalDistance(q.x, q.z, site.x, site.z) - site.wez
            if margin == nil or m < margin then
                margin, cover = m, site
            end
        end
    end
    return margin, cover
end

-- The enemy fighters the flight knows about, nearest first, with distance,
-- whether closing or ahead, and SAM cover.
function drag.picture(flight, group, lead)
    local found = {}
    if drag.DETECTION == "perfect" then
        for _, side in ipairs({ 1, 2 }) do
            if side ~= flight.coalition and type(coalition) == "table"
                and type(coalition.getGroups) == "function" then
                local ok, list = pcall(coalition.getGroups, side, Group.Category.AIRPLANE)
                for _, g in ipairs(ok and list or {}) do
                    for _, unit in ipairs(g:getUnits() or {}) do
                        if drag.isFighter(unit, flight.coalition) then
                            found[unit:getName()] = unit
                        end
                    end
                end
            end
        end
    else
        for _, unit in ipairs(liveUnits(group)) do
            drag.detectedBy(unit, flight.coalition, found)
        end
        for _, name in ipairs(drag.gci[flight.coalition] or {}) do
            local unit = Unit.getByName(name)
            local okAlive, alive = pcall(function() return unit ~= nil and unit:isExist() end)
            if okAlive and alive then
                drag.detectedBy(unit, flight.coalition, found)
            end
        end
    end
    local p = lead:getPoint()
    local v = lead:getVelocity()
    local track = math.atan2(v.z, v.x)
    local moving = math.abs(v.x) + math.abs(v.z) >= 1
    local list = {}
    for name, object in pairs(found) do
        local q = object:getPoint()
        local d = horizontalDistance(p.x, p.z, q.x, q.z)
        if d <= drag.DETECT_RANGE then
            local w = object:getVelocity()
            local dx, dz = q.x - p.x, q.z - p.z
            local closing = ((w.x - v.x) * dx + (w.z - v.z) * dz) < 0
            local ahead = moving and angleDiff(math.atan2(dz, dx), track) <= drag.AHEAD_ANGLE
            -- The bandit's own speed towards us (our own motion left out).
            local coming = d > 0 and -(w.x * dx + w.z * dz) / d >= drag.COMING_SPEED
            local margin, site = drag.cover(object)
            list[#list + 1] = {
                object = object, name = name, typeName = drag.typeName(object), x = q.x, z = q.z,
                distance = d, closing = closing, ahead = ahead, coming = coming,
                margin = margin, site = site,
            }
        end
    end
    table.sort(list, function(a, b) return a.distance < b.distance end)
    return list
end

function drag.typeName(object)
    local ok, name = pcall(function() return object:getTypeName() end)
    return ok and name or "?"
end

-- True if the bandit is inside its SAM WEZ + margin.
function drag.covered(b, margin)
    return b.margin ~= nil and b.margin < margin
end

function drag.banditText(b)
    local cover = b.site and (siteShortName(b.site) .. string.format(" WEZ %+.1fnm", b.margin / NM))
        or "no SAM cover"
    return b.typeName .. " " .. nm(b.distance) .. " (" .. cover .. ")"
end

function drag.log(event, flight, lead, reason)
    log(event .. "|flight=" .. flight.name .. " (" .. flight.flightType .. ")|unit="
        .. lead:getName() .. "|reason=" .. reason)
end

-- Turn away from the bandits at the current altitude (2,000 ft AGL floor and
-- above any SAM ceiling the leg must clear), steered clear of every SAM ring.
function drag.orderDrag(flight, controller, lead, bandits)
    local p = lead:getPoint()
    local v = lead:getVelocity()
    local pseudo = {}
    for _, b in ipairs(bandits) do
        pseudo[{ x = b.x, z = b.z }] = true
    end
    local heading = awayHeading(pseudo, p, v)
    local planned, _, _, floor = planEgress({}, p, v, heading, enemySites(flight))
    local x = p.x + math.cos(planned) * drag.LEG
    local z = p.z + math.sin(planned) * drag.LEG
    local altitude = math.max(p.y, highestGround(p.x, p.z, x, z) + EGRESS_CLEARANCE, floor or 0)
    local jet = jetOf(flight, lead)
    local turn, turnNote = hardTurn.plan(jet, p, v, x, z)
    controller:setTask(missionTask({
        routePoint(p.x, p.z, turn and turn.levelAltitude or altitude, drag.SPEED, turn and { hardTurn.task(turn) }),
        routePoint(x, z, altitude, drag.SPEED),
    }))
    flight.tactic.hardTurn = turn
    if turn then
        drag.watchTurn(flight, lead, jet, turn)
    end
    controller:setOption(AI.Option.Air.id.ROE, ROE_WEAPON_HOLD)
    controller:setOption(REACTION_ON_THREAT, REACTION_EVADE_FIRE)
    controller:setOption(PROHIBIT_AA, true)
    controller:setOption(RADAR_USING, flight.radar)
    return planned, altitude, turnNote
end

-- Watches the lead's hard turn onto a drag; a failed one is ordered again as a
-- normal turn. Over once the drag or the lead changes, or the leash takes over.
function drag.watchTurn(flight, lead, jet, turn)
    local group = nil
    hardTurn.watch(turn, function()
        local tactic = flight.tactic
        group = liveGroup(flight.name)
        if not group or not tactic or tactic.hardTurn ~= turn or tactic.state ~= "DRAG"
            or jet.held or jet.defending or jet.dcsInControl then
            return nil
        end
        local leader = leadOf(group)
        if not leader or leader:getName() ~= lead:getName() or onGround(leader) then
            return nil
        end
        return flight, jet, leader, group:getController()
    end, function()
        flight.tactic.hardTurn = nil
    end, function()
        local bandits = drag.picture(flight, group, lead)
        if #bandits > 0 then
            drag.orderDrag(flight, group:getController(), lead, bandits)
            return
        end
        -- Nobody in the picture to turn away from: keep the heading it had.
        local p = lead:getPoint()
        local x, z = p.x + math.cos(turn.cold) * drag.LEG, p.z + math.sin(turn.cold) * drag.LEG
        local altitude = math.max(p.y, highestGround(p.x, p.z, x, z) + EGRESS_CLEARANCE)
        group:getController():setTask(missionTask({
            routePoint(p.x, p.z, altitude, drag.SPEED),
            routePoint(x, z, altitude, drag.SPEED),
        }))
    end)
end

function drag.orderCommit(flight, controller, lead, b)
    local p = lead:getPoint()
    local engage = {
        number = 1,
        auto = false,
        enabled = true,
        id = "EngageTargetsInZone",
        params = { point = { x = b.x, y = b.z }, zoneRadius = drag.COMMIT_ZONE,
            targetTypes = { "Air" }, priority = 0 },
    }
    controller:setTask(missionTask({
        routePoint(p.x, p.z, p.y, drag.SPEED, { engage }),
        routePoint(b.x, b.z, p.y, drag.SPEED),
    }))
    controller:setOption(AI.Option.Air.id.ROE, drag.ROE_OPEN_FIRE)
    controller:setOption(REACTION_ON_THREAT, flight.reaction)
    controller:setOption(PROHIBIT_AA, false)
    controller:setOption(RADAR_USING, flight.radar)
    flight.tactic.zoneX, flight.tactic.zoneZ = b.x, b.z
end

function drag.setState(flight, state, now)
    flight.tactic.clearSince = nil
    flight.tactic.state = state
    flight.tactic.since = now
    flight.tactic.lastLog = now
end

function drag.startDrag(flight, controller, lead, bandits, now, why)
    local heading, altitude, turnNote = drag.orderDrag(flight, controller, lead, bandits)
    drag.setState(flight, "DRAG", now)
    flight.tactic.lastSeen = now
    drag.log("DRAG START", flight, lead, why .. " " .. drag.banditText(bandits[1])
        .. ", dragging " .. headingDegrees(heading) .. " at " .. ft(altitude) .. turnNote)
end

function drag.startCommit(flight, controller, lead, b, now)
    drag.orderCommit(flight, controller, lead, b)
    drag.setState(flight, "COMMIT", now)
    flight.tactic.lastSeen = now
    drag.log("COMMIT", flight, lead, drag.banditText(b) .. ", clear of SAM cover by "
        .. nm(drag.COMMIT_MARGIN) .. " or more, weapons free")
end

function drag.backToJob(flight, controller, lead, now, event, why)
    local task = resumeTask(flight, lead:getPoint(), enemySites(flight))
    if task then
        controller:setTask(task)
    end
    restoreOptions(flight, controller)
    drag.setState(flight, "JOB", now)
    drag.log(event, flight, lead, why .. ", back to the job")
end

-- First bandit that can be committed on (clear of cover, in range).
function drag.clearBandit(bandits, now, tactic)
    if now < (tactic.commitBlockedUntil or 0) then
        return nil
    end
    for _, b in ipairs(bandits) do
        if b.distance <= drag.COMMIT_RANGE and not drag.covered(b, drag.COMMIT_MARGIN) then
            return b
        end
    end
    return nil
end

-- Re-apply the tactic's orders after the SAM leash lets the lead go.
function drag.reapply(c)
    local flight = c.flight
    local now = timer.getTime()
    local bandits = drag.picture(flight, c.group, c.lead)
    if flight.tactic.state == "DRAG" and #bandits > 0 then
        drag.orderDrag(flight, c.controller, c.lead, bandits)
        return "drag continues"
    end
    drag.backToJob(flight, c.controller, c.lead, now, "DRAG OVER", "no enemy fighter seen after the SAM leash")
    return "back to the job"
end

-- One check of the flight's tactic, on the lead's group controller.
function drag.check(flight, group, lead)
    if not drag.TYPES[flight.flightType] then
        return
    end
    flight.tactic = flight.tactic or { state = "JOB", since = 0 }
    local tactic = flight.tactic
    local now = timer.getTime()
    local jet = flight.jets[lead:getName()]
    if jet and (jet.held or jet.defending or jet.dcsInControl) then
        if tactic.state == "COMMIT" then
            -- The SAM leash took over the fight: no re-commit for a while.
            -- The leash's release resumes the job.
            tactic.state = "JOB"
            tactic.since = now
            tactic.commitBlockedUntil = now + drag.COMMIT_COOLDOWN
            drag.log("COMMIT BROKEN", flight, lead, "SAM leash took over, back to the job after it")
        end
        return
    end
    local okAir, airborne = pcall(function() return lead:inAir() end)
    if okAir and airborne == false then
        return
    end
    local controller = group:getController()
    local bandits = drag.picture(flight, group, lead)
    if #bandits > 0 then
        tactic.lastSeen = now
    end
    local state = tactic.state

    if state == "JOB" then
        local nearest = bandits[1]
        if nearest and drag.covered(nearest, drag.COMMIT_MARGIN) and nearest.coming
            and nearest.distance <= drag.START_RANGE and now >= (tactic.dragBlockedUntil or 0) then
            drag.startDrag(flight, controller, lead, bandits, now, "enemy fighter in SAM cover:")
        end
        return
    end

    if state == "DRAG" then
        local b = drag.clearBandit(bandits, now, tactic)
        local anyCovered = false
        for _, other in ipairs(bandits) do
            if drag.covered(other, drag.COMMIT_MARGIN) then
                anyCovered = true
            end
        end
        if #bandits > 0 and not anyCovered then
            tactic.clearSince = tactic.clearSince or now
        else
            tactic.clearSince = nil
        end
        if b then
            drag.startCommit(flight, controller, lead, b, now)
        elseif tactic.clearSince and now - tactic.clearSince >= drag.CLEAR_TIME then
            -- Every bandit is out of its SAM cover but too far to commit on:
            -- nothing left to drag from, so back to the job (DCS engages).
            tactic.clearSince = nil
            drag.backToJob(flight, controller, lead, now, "DRAG OVER", "every enemy fighter clear of "
                .. "SAM cover by " .. nm(drag.COMMIT_MARGIN) .. " for " .. drag.CLEAR_TIME .. "s: "
                .. drag.banditText(bandits[1]))
        elseif #bandits == 0 and now - (tactic.lastSeen or now) >= drag.CONTACT_LOST then
            tactic.dragBlockedUntil = now + drag.REDRAG_COOLDOWN
            drag.backToJob(flight, controller, lead, now, "DRAG CONTACT LOST", "no enemy fighter seen for "
                .. drag.CONTACT_LOST .. "s")
        elseif (#bandits > 0 and bandits[1].distance > drag.GIVE_UP_RANGE)
            or now - tactic.since >= drag.MAX_TIME then
            tactic.dragBlockedUntil = now + drag.REDRAG_COOLDOWN
            drag.backToJob(flight, controller, lead, now, "DRAG NOT FOLLOWED",
                bandits[1] and drag.banditText(bandits[1]) or "no enemy fighter in the picture")
        elseif now - tactic.lastLog >= drag.LOG_INTERVAL and bandits[1] then
            tactic.lastLog = now
            drag.log("DRAG", flight, lead, drag.banditText(bandits[1]) .. ", "
                .. math.floor(now - tactic.since) .. "s into the drag")
        end
        return
    end

    if state == "COMMIT" then
        local target = nil
        for _, b in ipairs(bandits) do
            if horizontalDistance(b.x, b.z, tactic.zoneX, tactic.zoneZ)
                <= drag.COMMIT_ZONE + drag.COMMIT_RECENTRE then
                target = b
                break
            end
        end
        if target and drag.covered(target, drag.BREAK_MARGIN) then
            tactic.commitBlockedUntil = now + drag.COMMIT_COOLDOWN
            drag.startDrag(flight, controller, lead, bandits, now, "COMMIT BROKEN, back in SAM cover:")
        elseif target then
            if horizontalDistance(target.x, target.z, tactic.zoneX, tactic.zoneZ) > drag.COMMIT_RECENTRE then
                drag.orderCommit(flight, controller, lead, target)
            end
        elseif #bandits == 0 or now - (tactic.lastSeen or now) >= drag.CONTACT_LOST then
            drag.backToJob(flight, controller, lead, now, "COMMIT OVER", "no enemy fighter left in the zone")
        end
        return
    end
end

-------------------------------------------------------------------------------
-- Escort depth limit
-------------------------------------------------------------------------------

-- How far the point is inside the site's WEZ (0 outside it).
function escortDepth.penetration(site, q)
    return math.max(0, site.wez - horizontalDistance(q.x, q.z, site.x, site.z))
end

-- Deepest point inside the site's WEZ on the straight path flown over the
-- next PREDICT_SECONDS (0 if it stays outside).
function escortDepth.predicted(site, q, v)
    local t = escortDepth.PREDICT_SECONDS
    local d = segmentDistance(q.x, q.z, q.x + v.x * t, q.z + v.z * t, site.x, site.z)
    return math.max(0, site.wez - d)
end

-- In the site's altitude envelope now or at the end of the look-ahead.
function escortDepth.inEnvelope(site, q, v)
    return lowEnough(site, q.y) or lowEnough(site, q.y + v.y * escortDepth.PREDICT_SECONDS)
end

-- The deepest live, airborne striker of the escort's package in the site's
-- envelope: its penetration now and name, and the deepest any striker will be
-- within the look-ahead. nil when the package has no live striker in the air.
function escortDepth.deepestStriker(flight, site)
    local best, bestName, bestPredicted, any = nil, nil, 0, false
    for _, groupName in ipairs(flight.packageStrikers) do
        local group = liveGroup(groupName)
        for _, s in ipairs(group and group:getUnits() or {}) do
            local okAir, airborne = pcall(function() return s:isExist() and s:inAir() end)
            if okAir and airborne then
                any = true
                local r, w = s:getPoint(), s:getVelocity()
                local inside = escortDepth.inEnvelope(site, r, w)
                local depth = inside and escortDepth.penetration(site, r) or 0
                if best == nil or depth > best then
                    best, bestName = depth, s:getName()
                end
                if inside then
                    bestPredicted = math.max(bestPredicted, escortDepth.predicted(site, r, w))
                end
            end
        end
    end
    if not any then
        return nil
    end
    return best, bestName, bestPredicted
end

-- Per site whose altitude envelope the jet is in (now or within the
-- look-ahead): the escort's depth now and predicted, the allowance now and
-- predicted (the strikers move on too), and the striker that sets it.
function escortDepth.measure(flight, unit, siteList)
    local q, v = unit:getPoint(), unit:getVelocity()
    local list = {}
    for _, site in ipairs(siteList) do
        if escortDepth.inEnvelope(site, q, v) then
            local own = site.wez - horizontalDistance(q.x, q.z, site.x, site.z)
            local strikerDepth, strikerName, strikerPredicted = escortDepth.deepestStriker(flight, site)
            local allowance, predAllowance
            if strikerDepth then
                allowance = strikerDepth + escortDepth.TOLERANCE
                predAllowance = math.max(strikerDepth, strikerPredicted) + escortDepth.TOLERANCE
            else
                -- No striker left: the normal leash limit, the keep-out line.
                allowance = -STANDOFF
                predAllowance = -STANDOFF
            end
            local predOwn = math.max(own, site.wez - segmentDistance(q.x, q.z,
                q.x + v.x * escortDepth.PREDICT_SECONDS, q.z + v.z * escortDepth.PREDICT_SECONDS,
                site.x, site.z))
            local m = {
                site = site, own = own, allowance = allowance,
                predOwn = predOwn, predAllowance = predAllowance,
                strikerDepth = strikerDepth, strikerName = strikerName,
            }
            m.reactive = own > allowance
            m.predictive = not m.reactive and predOwn > predAllowance
            m.excess = math.max(own - allowance, predOwn - predAllowance)
            list[#list + 1] = m
        end
    end
    return list
end

function escortDepth.jet(flight, name)
    flight.escortJets = flight.escortJets or {}
    local jet = flight.escortJets[name]
    if not jet then
        jet = {
            name = name, limited = false, since = 0, heading = nil, threats = {}, missiles = {},
            evading = false,
        }
        flight.escortJets[name] = jet
    end
    return jet
end

function escortDepth.text(flight, unit, m, evading)
    local striker = m.strikerDepth
        and (m.strikerName .. " " .. nm(m.strikerDepth) .. " in")
        or "none alive"
    local trigger = m.reactive and "reactive" or (m.predictive and "predicted" or "none")
    return "flight=" .. flight.name .. " (Escort)|unit=" .. unit:getName()
        .. "|site=" .. m.site.name
        .. "|reason=escorting " .. tostring(flight.escortedGroupName or "?")
        .. ", deepest striker " .. striker
        .. ", escort " .. nm(math.max(0, m.own)) .. " in (" .. nm(m.own) .. " from the WEZ edge)"
        .. ", allowed " .. nm(m.allowance)
        .. ", in " .. escortDepth.PREDICT_SECONDS .. "s escort " .. nm(math.max(0, m.predOwn))
        .. " in, allowed " .. nm(m.predAllowance)
        .. ", trigger " .. trigger
        .. ", missile evasion " .. (evading and "active" or "not active")
end

-- Turn the jet cold from every site in its threats: current height (or the
-- height needed to clear the ground and overfly rings on the way), turning
-- the short way, weapons held, evade fire, no air-to-air, radar as it was.
-- DCS's own threat reaction still outranks the route while it evades.
function escortDepth.order(flight, controller, unit, jet, siteList)
    local p, v = unit:getPoint(), unit:getVelocity()
    local heading = awayHeading(jet.threats, p, v)
    local planned, x, z, floor = planEgress(jet.threats, p, v, heading, siteList)
    local altitude = math.max(p.y, highestGround(p.x, p.z, x, z) + EGRESS_CLEARANCE, floor or 0)
    local hold = {
        {
            number = 1, auto = false, enabled = true, id = "Orbit",
            params = { pattern = "Circle", altitude = altitude, speed = escortDepth.SPEED },
        },
    }
    local points = { routePoint(p.x, p.z, altitude, escortDepth.SPEED) }
    local lx, lz = leadInPoint(p, v, x, z)
    if lx then
        points[#points + 1] = routePoint(lx, lz, altitude, escortDepth.SPEED)
    end
    points[#points + 1] = routePoint(x, z, altitude, escortDepth.SPEED, hold)
    controller:setTask(missionTask(points))
    controller:setOption(AI.Option.Air.id.ROE, ROE_WEAPON_HOLD)
    controller:setOption(REACTION_ON_THREAT, REACTION_EVADE_FIRE)
    controller:setOption(PROHIBIT_AA, true)
    controller:setOption(RADAR_USING, flight.radar)
    jet.heading = planned
    return planned
end

-- Give the jet back to its escort task: the lead gets the escort task rebuilt
-- from the mission route, a wingman rejoins its lead; original options back.
function escortDepth.handBack(flight, group, lead, unit, siteList)
    local controller
    local what
    if unit:getName() == lead:getName() then
        controller = group:getController()
        local task = resumeTask(flight, unit:getPoint(), siteList)
        if task then
            controller:setTask(task)
            what = "escort task restored"
        else
            controller:resetTask()
            what = "task cleared (no route)"
        end
    else
        controller = unit:getController()
        controller:resetTask()
        what = "rejoining the lead"
    end
    restoreOptions(flight, controller)
    return what
end

function escortDepth.checkJet(flight, group, lead, unit, siteList, now)
    local jet = escortDepth.jet(flight, unit:getName())
    local isLead = unit:getName() == lead:getName()
    -- Monitoring: every check, missile or not.
    local list = escortDepth.measure(flight, unit, siteList)
    for _, m in ipairs(list) do
        -- Logged once, when it starts to matter (near a keep-out line).
        if m.strikerDepth == nil and not flight.noStrikersLogged
            and m.own > -(STANDOFF + escortDepth.NO_STRIKERS_LOG_RANGE) then
            flight.noStrikersLogged = true
            log("ESCORT NO STRIKERS|flight=" .. flight.name .. " (Escort)|unit=" .. unit:getName()
                .. "|site=" .. m.site.name .. "|reason=no live striker of the package in the air ("
                .. #flight.packageStrikers .. " striker groups), held to the keep-out line")
        end
    end
    local over, worst = {}, nil
    for _, m in ipairs(list) do
        if m.reactive or m.predictive then
            over[#over + 1] = m
            if worst == nil or m.excess > worst.excess then
                worst = m
            end
        end
    end
    local evading = missileInFlight(jet)
    local controller = isLead and group:getController() or unit:getController()
    if not controller then
        return
    end

    -- Missile evasion just ended: reassess at once.
    if jet.evading and not evading then
        jet.evading = false
        if worst == nil then
            log("ESCORT EVASION OVER|flight=" .. flight.name .. " (Escort)|unit=" .. unit:getName()
                .. "|reason=SAM missile gone, within its depth limit for every SAM"
                .. (jet.limited and ", still turned away until clear" or ", escort task kept"))
        elseif jet.limited then
            for _, m in ipairs(over) do
                jet.threats[m.site] = jet.threats[m.site] or { at = now }
            end
            local planned = escortDepth.order(flight, controller, unit, jet, siteList)
            jet.since = now
            log("ESCORT EVASION OVER|" .. escortDepth.text(flight, unit, worst, false)
                .. ", SAM missile gone, still beyond its limit: turn-away resumed, cold heading "
                .. headingDegrees(planned))
            return
        else
            log("ESCORT EVASION OVER|" .. escortDepth.text(flight, unit, worst, false)
                .. ", SAM missile gone, beyond its limit: turning away")
        end
    end
    jet.evading = evading

    if not jet.limited then
        if worst == nil then
            return
        end
        -- One order, also during a missile: DCS's evasion outranks the route,
        -- and the route takes the jet out once the evasion is over.
        jet.threats = {}
        for _, m in ipairs(over) do
            jet.threats[m.site] = { at = now }
        end
        local planned = escortDepth.order(flight, controller, unit, jet, siteList)
        jet.limited, jet.since = true, now
        log("ESCORT LIMIT|" .. escortDepth.text(flight, unit, worst, evading)
            .. ", turned cold heading " .. headingDegrees(planned)
            .. (#over > 1 and (" from " .. #over .. " SAMs") or "") .. ", weapons held"
            .. (evading and ", single order: DCS evasion keeps priority, no more commands until the missile is gone" or ""))
        return
    end

    if evading then
        -- Turned away and evading: keep watching, give no new commands.
        if worst then
            log("ESCORT MONITOR|" .. escortDepth.text(flight, unit, worst, true)
                .. ", still beyond its limit; no new command while DCS evades the missile")
        end
        return
    end

    -- Limited: re-plan only if a new site moves the cold heading a lot.
    local added = false
    for _, m in ipairs(over) do
        if not jet.threats[m.site] then
            jet.threats[m.site] = { at = now }
            added = true
        end
    end
    if added then
        local p, v = unit:getPoint(), unit:getVelocity()
        local heading = awayHeading(jet.threats, p, v)
        if jet.heading == nil or angleDiff(heading, jet.heading) > REPLAN_ANGLE then
            local planned = escortDepth.order(flight, controller, unit, jet, siteList)
            log("ESCORT LIMIT REPLAN|" .. escortDepth.text(flight, unit, worst, false)
                .. ", new cold heading " .. headingDegrees(planned))
        end
        return
    end
    if now - jet.since < escortDepth.MIN_COLD then
        return
    end
    for _, m in ipairs(list) do
        if m.own > m.allowance - escortDepth.RELEASE_MARGIN or m.predictive then
            return
        end
    end
    local what = escortDepth.handBack(flight, group, lead, unit, siteList)
    jet.limited, jet.threats, jet.heading = false, {}, nil
    log("ESCORT RELEASE|flight=" .. flight.name .. " (Escort)|unit=" .. unit:getName()
        .. "|reason=" .. nm(escortDepth.RELEASE_MARGIN) .. " back inside the allowance for every SAM after "
        .. math.floor(now - jet.since) .. "s, " .. what)
end

function escortDepth.check(flight, group, lead, siteList)
    local now = timer.getTime()
    flight.escortJets = flight.escortJets or {}
    if flight.leadName and flight.leadName ~= lead:getName() then
        -- New lead: every limited jet goes back to the escort task.
        for _, unit in ipairs(liveUnits(group)) do
            local jet = flight.escortJets[unit:getName()]
            if jet and jet.limited then
                escortDepth.handBack(flight, group, lead, unit, siteList)
                log("ESCORT RELEASE|flight=" .. flight.name .. " (Escort)|unit=" .. unit:getName()
                    .. "|reason=lead changed, back to the escort task")
            end
        end
        flight.escortJets = {}
    end
    flight.leadName = lead:getName()
    local live = {}
    for _, unit in ipairs(liveUnits(group)) do
        live[unit:getName()] = true
        local okAir, airborne = pcall(function() return unit:inAir() end)
        if okAir and airborne then
            escortDepth.checkJet(flight, group, lead, unit, siteList, now)
        end
    end
    for name, _ in pairs(flight.escortJets) do
        if not live[name] then
            flight.escortJets[name] = nil
        end
    end
end

-- A SAM fired at an escort jet: DCS evades it; the depth limit waits until
-- the missile is gone.
function escortDepth.onMissile(flight, unitName, site, weapon)
    if flight.coalition == site.coalition then
        return
    end
    local jet = escortDepth.jet(flight, unitName)
    if weapon then
        jet.missiles[#jet.missiles + 1] = weapon
    end
    local state = jet.limited and "already turned away" or "not turned away"
    log("ESCORT MISSILE|flight=" .. flight.name .. " (Escort)|unit=" .. unitName .. "|site=" .. site.name
        .. "|reason=SAM fired at this escort (" .. state .. "), DCS evades it; depth still monitored, "
        .. "a jet beyond its limit gets one turn-away order, nothing repeated until the missile is gone")
end

local function checkFlight(flight)
    local group = liveGroup(flight.name)
    if not group then
        return not flight.seen -- keep waiting if it has not spawned yet
    end
    flight.seen = true
    if hasHuman(group) then
        return true
    end
    local lead = leadOf(group)
    if not lead then
        return true
    end

    local siteList = enemySites(flight)
    if flight.depthOnly then
        escortDepth.check(flight, group, lead, siteList)
        return true
    end
    if flight.leadName and flight.leadName ~= lead:getName() then
        handBack(flight, group, lead, siteList)
    end
    flight.leadName = lead:getName()

    -- The lead first: if it is leashed, the wingmen are detached before their
    -- own checks.
    local live = {}
    for _, unit in ipairs(liveUnits(group)) do
        live[unit:getName()] = true
        checkJet(jetContext(flight, group, lead, unit, siteList))
    end
    for name, _ in pairs(flight.jets) do
        if not live[name] then
            flight.jets[name] = nil
        end
    end
    local ok, err = pcall(drag.check, flight, group, lead)
    if not ok then
        log("ERROR|drag: " .. tostring(err))
    end
    return true
end

-------------------------------------------------------------------------------
-- SAM fired: the targeted jet flows cold at once
-------------------------------------------------------------------------------

local function flightForGroup(groupName)
    for _, flight in ipairs(flights) do
        if flight.name == groupName then
            return flight
        end
    end
    return nil
end

-- The jet's context now, for a scheduled callback, or nil and why not: the
-- flight, group or unit is gone, or the jet's record was replaced (lead
-- change).
findJet = function(flightName, unitName, jet)
    local flight = flightForGroup(flightName)
    local group = flight and liveGroup(flight.name)
    if not group then
        return nil, "flight gone"
    end
    local lead = leadOf(group)
    for _, unit in ipairs(liveUnits(group)) do
        if unit:getName() == unitName then
            if flight.jets[unitName] ~= jet then
                return nil, "jet record replaced (lead changed)"
            end
            return jetContext(flight, group, lead, unit, enemySites(flight)), nil
        end
    end
    return nil, "jet dead"
end

-- Flow cold from the shooter at once (also from a hold, and adding to a
-- bug-out already under way). A jet that was fired on always stays cold for
-- at least FLOW_COLD_TIME after it is pointing cold.
local function shotBugOut(flight, unitName, site, weapon)
    if flight.coalition == site.coalition then
        return
    end
    local group = liveGroup(flight.name)
    if not group or hasHuman(group) then
        return
    end
    local lead = leadOf(group)
    if not lead then
        return
    end
    for _, unit in ipairs(liveUnits(group)) do
        if unit:getName() == unitName then
            local c = jetContext(flight, group, lead, unit, enemySites(flight))
            if not c.controller then
                return
            end
            if c.jet.defending then
                -- Fighting a close bandit: no new orders, but the launch and
                -- its missile hold the egress once the fight is over.
                noteThreat(c.jet, site, timer.getTime(), true)
                log("THREAT ADDED|flight=" .. describe(c) .. "|site=" .. site.name
                    .. "|reason=SAM fired at flight while defending")
            else
                threaten(c, site, "SAM fired at flight", true)
            end
            c.jet.shotAt = timer.getTime()
            if weapon then
                c.jet.missiles[#c.jet.missiles + 1] = weapon
            end
            local enemy = mergedDistance(flight, c.units)
            if enemy and not c.jet.defending and isBuggingOut(c.jet) then
                tryDefending(c, enemy)
            end
            return
        end
    end
end

local function groupNameOf(object)
    local ok, name = pcall(function() return object:getGroup():getName() end)
    if ok then
        return name
    end
    return nil
end

local function typeOf(object)
    local ok, name = pcall(function() return object:getTypeName() end)
    return ok and name or "?"
end

-- A confirmed air-to-air missile at a leashed (bugging out) jet.
local function missileAtJet(c, shooter, weapon)
    local jet = c.jet
    local now = timer.getTime()
    jet.a2aMissiles = jet.a2aMissiles or {}
    jet.a2aMissiles[#jet.a2aMissiles + 1] = weapon
    local p = c.unit:getPoint()
    local okPoint, q = pcall(function() return shooter:getPoint() end)
    local range = okPoint and q and nm(horizontalDistance(p.x, p.z, q.x, q.z)) or "?nm"
    local shot = typeOf(shooter) .. " " .. range .. ", weapon " .. typeOf(weapon)
    if jet.defending or jet.missileDefence then
        log("A2A SHOT|flight=" .. describe(c) .. "|reason=" .. shot
            .. (jet.defending and ", already defending" or ", already returning fire"))
        return
    end
    local safe, site = defenceSafe(c)
    if not safe then
        log("MISSILE DEFENCE REFUSED|flight=" .. describe(c) .. "|site=" .. site.name
            .. "|reason=" .. shot .. ", but " .. siteShortName(site) .. " WEZ (+"
            .. nm(DEFENCE_MARGIN) .. ") now or within " .. PREDICT_SECONDS .. "s, weapons held"
            .. threatContext(c))
        return
    end
    jet.missileDefence = { shooter = shooter, since = now }
    jet.coldAt = nil
    setReturnFireOptions(c.flight, c.controller)
    log("MISSILE DEFENCE|flight=" .. describe(c) .. "|site=" .. (jet.heldSite or "?")
        .. "|reason=shooter " .. shot .. ", return fire only, cold route kept" .. threatContext(c))
end

-- An enemy aircraft fired an air-to-air missile: act only if its target is
-- a leashed jet. DCS may not report the target at launch, so it is looked
-- for again each second for A2A_TARGET_RETRIES seconds.
local function onAirShot(shooter, weapon, attempt)
    local okTarget, target = pcall(function() return weapon:getTarget() end)
    if not (okTarget and target) then
        local okExists, exists = pcall(function() return weapon:isExist() end)
        if attempt < A2A_TARGET_RETRIES and okExists and exists then
            timer.scheduleFunction(function()
                local ok, err = pcall(onAirShot, shooter, weapon, attempt + 1)
                if not ok then
                    log("ERROR|air shot: " .. tostring(err))
                end
                return nil
            end, nil, timer.getTime() + 1)
        else
            log("A2A SHOT|shooter=" .. typeOf(shooter) .. "|reason=target unknown after "
                .. attempt .. "s, ignored")
        end
        return
    end
    local targetGroup = groupNameOf(target)
    local flight = targetGroup and flightForGroup(targetGroup)
    if not flight or flight.depthOnly then
        return -- not one of the leashed flights
    end
    local okSide, side = pcall(function() return shooter:getCoalition() end)
    if not okSide or side == flight.coalition then
        return
    end
    local okName, unitName = pcall(function() return target:getName() end)
    local group = liveGroup(flight.name)
    if not okName or not group or hasHuman(group) then
        return
    end
    local lead = leadOf(group)
    for _, unit in ipairs(liveUnits(group)) do
        if unit:getName() == unitName then
            local c = jetContext(flight, group, lead, unit, enemySites(flight))
            if c.controller and isBuggingOut(c.jet) then
                missileAtJet(c, shooter, weapon)
            end
            return
        end
    end
end

local function isAircraft(object)
    local ok, category = pcall(function() return object:getDesc().category end)
    return ok and (category == Unit.Category.AIRPLANE or category == Unit.Category.HELICOPTER)
end

local function onShot(event)
    local shooter = event.initiator
    local weapon = event.weapon
    if not shooter or not weapon then
        return
    end
    local desc = weapon:getDesc()
    if not desc or desc.category ~= Weapon.Category.MISSILE then
        return
    end
    local shooterGroup = groupNameOf(shooter)
    local site = shooterGroup and siteByGroup[shooterGroup]
    if not site then
        if desc.missileCategory == MISSILE_AAM and isAircraft(shooter) then
            onAirShot(shooter, weapon, 0)
        end
        return -- not a tracked SAM site
    end
    local okTarget, target = pcall(function() return weapon:getTarget() end)
    if okTarget and target then
        local targetGroup = groupNameOf(target)
        local flight = targetGroup and flightForGroup(targetGroup)
        local okName, unitName = pcall(function() return target:getName() end)
        if flight and okName then
            if flight.depthOnly then
                escortDepth.onMissile(flight, unitName, site, weapon)
            else
                shotBugOut(flight, unitName, site, weapon)
            end
        end
        return
    end
    -- No target reported: every enemy jet inside this site's envelope goes.
    for _, flight in ipairs(flights) do
        local group = liveGroup(flight.name)
        if group and flight.coalition ~= site.coalition and not flight.depthOnly then
            for _, unit in ipairs(liveUnits(group)) do
                local p = unit:getPoint()
                if horizontalDistance(p.x, p.z, site.x, site.z) < site.wez and lowEnough(site, p.y) then
                    shotBugOut(flight, unit:getName(), site, weapon)
                end
            end
        end
    end
end

local function tick()
    refreshSites()
    for i = #flights, 1, -1 do
        local ok, keep = pcall(checkFlight, flights[i])
        if not ok then
            if not tickErrorLogged then
                tickErrorLogged = true
                log("ERROR|" .. tostring(keep))
            end
        elseif not keep then
            samLeash.held[flights[i].name] = nil
            table.remove(flights, i)
        end
    end
end

local function init()
    sites = {}
    radarIndex = {}
    siteByGroup = {}
    flights = {}
    local data = dcsRetribution
    if type(data) ~= "table" then
        log("NO DATA|dcsRetribution table missing, script idle")
        return false
    end
    addSites(data.BlueAA)
    addSites(data.RedAA)
    addFlights(data.SamLeashFlights)
    strikers = {}
    for _, entry in ipairs(type(data.SamLeashStrikers) == "table" and data.SamLeashStrikers or {}) do
        local coalitionId = COALITION_IDS[entry.coalition]
        if coalitionId and entry.groupName then
            local targets = {} -- DCS group names of the site its package attacks
            for _, name in ipairs(type(entry.targetGroups) == "table" and entry.targetGroups or {}) do
                targets[name] = true
            end
            strikers[#strikers + 1] = { name = entry.groupName, coalition = coalitionId, targets = targets }
        end
    end
    drag.findGci()
    -- The logging-only events this DCS build offers.
    local events = {}
    for _, entry in ipairs({ { "S_EVENT_HIT", "hit" }, { "S_EVENT_AI_ABORT_MISSION", "abort" },
        { "S_EVENT_DETAILED_FAILURE", "failure" } }) do
        if world.event[entry[1]] ~= nil then
            events[#events + 1] = entry[2]
        end
    end
    local escorts = 0
    for _, flight in ipairs(flights) do
        if flight.depthOnly then
            escorts = escorts + 1
        end
    end
    log("LOADED|sites=" .. #sites .. "|flights=" .. #flights .. "|escorts=" .. escorts
        .. "|strikers=" .. #strikers
        .. "|coldRouteEngage=" .. tostring(coldRouteEngage)
        .. "|events=" .. (#events > 0 and table.concat(events, ",") or "none"))
    return true
end

-- The context of one of our AI jets, or nil.
function diag.contextOf(unit)
    local okName, unitName = pcall(function() return unit:getName() end)
    local groupName = okName and groupNameOf(unit)
    local flight = groupName and flightForGroup(groupName)
    local group = flight and liveGroup(flight.name)
    if not group or hasHuman(group) then
        return nil
    end
    local lead = leadOf(group)
    for _, member in ipairs(liveUnits(group)) do
        if member:getName() == unitName then
            local c = jetContext(flight, group, lead, member, enemySites(flight))
            return c.controller and c or nil
        end
    end
    return nil
end

function diag.onHit(event)
    local c = event.target and diag.contextOf(event.target)
    if not c then
        return
    end
    local jet = c.jet
    jet.lastHitAt = timer.getTime()
    jet.health = diag.healthFraction(c.unit)
    local by = "unknown shooter"
    if event.initiator then
        local p = c.unit:getPoint()
        local okPoint, q = pcall(function() return event.initiator:getPoint() end)
        by = typeOf(event.initiator) .. (okPoint and q
            and (" " .. nm(horizontalDistance(p.x, p.z, q.x, q.z))) or "")
    end
    local weapon = event.weapon and typeOf(event.weapon) or "?"
    log("HIT|flight=" .. describe(c) .. "|reason=by " .. by .. ", weapon " .. weapon .. ", "
        .. diag.healthText(c.unit) .. ", " .. diag.leashState(jet) .. threatContext(c))
end

function diag.onAbort(event)
    local c = event.initiator and diag.contextOf(event.initiator)
    if not c then
        return
    end
    c.jet.abortedAt = timer.getTime()
    log("AI ABORT|flight=" .. describe(c) .. "|reason=DCS aborted the mission; "
        .. diag.healthText(c.unit) .. ", " .. fuelText(c.unit) .. ", hasTask="
        .. hasTaskText(c.controller) .. ", " .. diag.leashState(c.jet))
end

function diag.onFailure(event)
    local c = event.initiator and diag.contextOf(event.initiator)
    if not c then
        return
    end
    log("FAILURE|flight=" .. describe(c) .. "|reason=system failure; " .. diag.healthText(c.unit)
        .. ", " .. diag.leashState(c.jet))
end

-- Logging-only events, used where this DCS build defines them.
diag.events = {
    { name = "S_EVENT_HIT", label = "hit", handler = diag.onHit },
    { name = "S_EVENT_AI_ABORT_MISSION", label = "abort", handler = diag.onAbort },
    { name = "S_EVENT_DETAILED_FAILURE", label = "failure", handler = diag.onFailure },
}

local eventHandler = {}
function eventHandler:onEvent(event)
    local id = event.id
    if id == world.event.S_EVENT_SHOT then
        local ok, err = pcall(onShot, event)
        if not ok then
            log("ERROR|shot: " .. tostring(err))
        end
        return
    end
    for _, entry in ipairs(diag.events) do
        local eventId = world.event[entry.name]
        if eventId ~= nil and id == eventId then
            local ok, err = pcall(entry.handler, event)
            if not ok then
                log("ERROR|" .. entry.label .. ": " .. tostring(err))
            end
            return
        end
    end
    local object = nil
    if id == world.event.S_EVENT_DEAD or id == world.event.S_EVENT_UNIT_LOST then
        object = event.initiator
    elseif id == world.event.S_EVENT_KILL then
        object = event.target
    end
    if object then
        local ok, name = pcall(function() return object:getName() end)
        if ok and name then
            onUnitGone(name)
        end
    end
end

local function scheduledTick(_, time)
    tick()
    return time + CHECK_INTERVAL
end

local function start()
    if init() then
        world.addEventHandler(eventHandler)
        timer.scheduleFunction(scheduledTick, nil, timer.getTime() + 1)
    end
    return nil
end

-- Exposed for unit tests.
samLeash._test = {
    init = init,
    tick = tick,
    sites = function() return sites end,
    flights = function() return flights end,
    drag = drag,
    hardTurn = hardTurn,
    onUnitGone = onUnitGone,
    escapePoint = escapePoint,
    worstThreat = worstThreat,
    clearOfAll = clearOfAll,
    resumeTask = resumeTask,
    jobBlockedBy = jobBlockedBy,
    onShot = onShot,
    onEvent = function(event) eventHandler:onEvent(event) end,
    config = function()
        return {
            predictSeconds = PREDICT_SECONDS,
            flowColdTime = FLOW_COLD_TIME,
            releaseBuffer = RELEASE_BUFFER,
            leadInDistance = LEAD_IN_DISTANCE,
            selfDefenceDistance = SELF_DEFENCE_DISTANCE,
            coldRouteEngage = coldRouteEngage,
        }
    end,
    setColdRouteEngage = function(on) coldRouteEngage = on end,
    orderCold = function(flightName, unitName, event, why)
        local flight = flightForGroup(flightName)
        local c = findJet(flightName, unitName, flight.jets[unitName])
        orderCold(c, event, c.jet.mainSite, why)
    end,
    release = function(flightName, unitName, reason)
        local flight = flightForGroup(flightName)
        release(findJet(flightName, unitName, flight.jets[unitName]), reason)
    end,
}

if not samLeash.noAutoStart then
    timer.scheduleFunction(start, nil, timer.getTime() + START_DELAY)
end
