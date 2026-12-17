from __future__ import annotations

import itertools
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from typing import (
    Any,
    Dict,
    Iterator,
    List,
    Optional,
    TYPE_CHECKING,
    Union,
)
from uuid import UUID

from game.dcs.aircrafttype import AircraftType
from game.dcs.groundunittype import GroundUnitType
from game.theater import Airfield, ControlPoint, Player

if TYPE_CHECKING:
    from game import Game
    from game.ato.flight import Flight
    from game.munitions.reconcile import MunitionsDebrief
    from game.sim.simulationresults import SimulationResults
    from game.transfers import CargoShip
    from game.unitmap import (
        AirliftUnits,
        ConvoyUnit,
        FlyingUnit,
        FrontLineUnit,
        TheaterUnitMapping,
        UnitMap,
        SceneryObjectMapping,
    )

DEBRIEFING_LOG_EXTENSION = "log"

#: An aircraft hit on the ground whose health, read about a second after its
#: latest hit, is at or below this is destroyed. Uncontrolled (parked) aircraft
#: often have a health floor of 1 and DCS never reports them dead, so DCS's own
#: "alive at >= 1" rule would leave wrecks on the ramp. Ported from DCS
#: Liberation 11.0.0 (UnitHitpointUpdate.is_dead in game/debriefing.py).
PARKED_AIRCRAFT_DEAD_HEALTH = 1.0


@dataclass(frozen=True)
class AirLosses:
    #: Player-side losses that count.
    player: list[FlyingUnit]
    #: Enemy-side losses that count.
    enemy: list[FlyingUnit]
    #: AI aircraft (either side) lost without a weapon hit or kill credit while
    #: "Non-combat aircraft losses don't count" is on. Not counted: the aircraft
    #: and pilot return to the squadron.
    non_combat: list[FlyingUnit] = field(default_factory=list)

    @property
    def losses(self) -> Iterator[FlyingUnit]:
        return itertools.chain(self.player, self.enemy)

    def by_type(self, player: Player) -> Dict[AircraftType, int]:
        losses_by_type: Dict[AircraftType, int] = defaultdict(int)
        losses = self.player if player.is_blue else self.enemy
        for loss in losses:
            losses_by_type[loss.flight.unit_type] += 1
        return losses_by_type

    def non_combat_summary(self, player: Player) -> List[str]:
        """One entry per aircraft type and base, e.g. "2× MiG-23MLD (Novorossiysk)",
        for the given side's forgiven losses."""
        counts: Dict[tuple[str, str], int] = defaultdict(int)
        for loss in self.non_combat:
            # Same side test as Debriefing.dead_aircraft.
            if loss.flight.departure.captured.is_blue != player.is_blue:
                continue
            aircraft = loss.flight.unit_type.display_name
            base = loss.flight.squadron.location.name
            counts[(aircraft, base)] += 1
        return [
            f"{count}× {aircraft} ({base})"
            for (aircraft, base), count in sorted(counts.items())
        ]

    def surviving_flight_members(self, flight: Flight) -> int:
        losses = 0
        for loss in self.losses:
            if loss.flight == flight:
                losses += 1
        return flight.count - losses


@dataclass
class GroundLosses:
    player_front_line: List[FrontLineUnit] = field(default_factory=list)
    enemy_front_line: List[FrontLineUnit] = field(default_factory=list)

    player_motorpool: List[FrontLineUnit] = field(default_factory=list)
    enemy_motorpool: List[FrontLineUnit] = field(default_factory=list)

    player_convoy: List[ConvoyUnit] = field(default_factory=list)
    enemy_convoy: List[ConvoyUnit] = field(default_factory=list)

    player_cargo_ships: List[CargoShip] = field(default_factory=list)
    enemy_cargo_ships: List[CargoShip] = field(default_factory=list)

    player_airlifts: List[AirliftUnits] = field(default_factory=list)
    enemy_airlifts: List[AirliftUnits] = field(default_factory=list)

    player_ground_objects: List[TheaterUnitMapping] = field(default_factory=list)
    enemy_ground_objects: List[TheaterUnitMapping] = field(default_factory=list)

    player_scenery: List[SceneryObjectMapping] = field(default_factory=list)
    enemy_scenery: List[SceneryObjectMapping] = field(default_factory=list)

    player_airfields: List[Airfield] = field(default_factory=list)
    enemy_airfields: List[Airfield] = field(default_factory=list)


@dataclass(frozen=True)
class BaseCaptureEvent:
    control_point: ControlPoint
    captured_by_player: Player


@dataclass(frozen=True)
class SideLossCounts:
    aircraft: int
    front_line: int
    motorpool: int
    convoy: int
    cargo_ships: int
    airlift_cargo: int
    ground_objects: int
    scenery: int
    bases_captured: int
    bases_lost: int
    runways_destroyed: int


@dataclass(frozen=True)
class StateData:
    #: True if the mission ended. If False, the mission exited abnormally.
    mission_ended: bool

    #: Names of aircraft units that were killed during the mission.
    killed_aircraft: List[str]

    #: Names of vehicles, ships or buildings that were killed during the mission.
    killed_ground_units: List[str]

    #: List of descriptions of destroyed statics. Format of each element is a mapping of
    #: the coordinate type ("x", "y", "z", "type", "orientation") to the value.
    destroyed_statics: List[dict[str, Union[float, str]]]

    #: Mangled names of bases that were captured during the mission.
    base_capture_events: List[str]

    #: Limited precision munitions: what each tracked player aircraft still
    #: carried when it last landed or at mission end. Unit name -> DCS weapon type
    #: name -> count.
    ammo_reports: Dict[str, Dict[str, int]] = field(default_factory=dict)

    #: Names of aircraft a kill was credited against (S_EVENT_KILL). A subset of
    #: killed_aircraft.
    kill_credited_aircraft: frozenset[str] = frozenset()

    #: Names of aircraft hit by any weapon at least once (S_EVENT_HIT).
    hit_aircraft: frozenset[str] = frozenset()

    #: False if state.json predates hit tracking. Kill credit alone then decides
    #: whether a loss was in combat.
    hit_data_available: bool = False

    #: Aircraft hit on the ground: name -> health about a second after the
    #: latest hit (0 if the wreck disappeared).
    parked_health: Dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: Dict[str, Any], unit_map: UnitMap) -> StateData:
        def clean_unit_list(unit_list: List[Any]) -> List[str]:
            # Cleans list of units in state.json by
            # - Removing duplicates. Airfields emit a new "dead" event every time a bomb
            #   is dropped on them when they've already dead.
            # - Normalise dead map objects (which are ints) to strings. The unit map
            #   only stores strings
            units = set()
            for unit in unit_list:
                units.add(str(unit))
            return list(units)

        killed_aircraft = []
        killed_ground_units = []

        # Process killed units from S_EVENT_UNIT_LOST, S_EVENT_CRASH, S_EVENT_DEAD & S_EVENT_KILL
        # Try to process every event that could indicate a unit was killed, even if it is
        # inefficient and results in duplication as the logic DCS uses to trigger the various
        # event types is not clear and may change over time.
        # Kills from a collision (DCS names the other object as the weapon) are
        # deaths too, but are kept out of kill_events so they credit no kill.
        killed_units = clean_unit_list(
            data.get("unit_lost_events", [])
            + data.get("kill_events", [])
            + data.get("collision_kill_events", [])
            + data.get("crash_events", [])
            + data.get("dead_events", [])
        )
        for unit in killed_units:  # organize killed units into aircraft vs ground
            if unit_map.flight(unit) is not None:
                killed_aircraft.append(unit)
            else:
                killed_ground_units.append(unit)

        aircraft_names = set(killed_aircraft)
        kill_credited = frozenset(
            name
            for name in (str(n) for n in data.get("kill_events", []))
            if name in aircraft_names
        )

        return cls(
            mission_ended=data.get("mission_ended", False),
            killed_aircraft=killed_aircraft,
            killed_ground_units=killed_ground_units,
            destroyed_statics=data.get("destroyed_objects_positions", []),
            base_capture_events=data.get("base_capture_events", []),
            ammo_reports=parse_ammo_reports(data.get("ammo_reports")),
            kill_credited_aircraft=kill_credited,
            hit_aircraft=parse_hit_aircraft(data.get("hit_aircraft")),
            hit_data_available="hit_aircraft" in data,
            parked_health=parse_parked_health(data.get("parked_health")),
        )


def parse_hit_aircraft(raw: Any) -> frozenset[str]:
    """Read state.json's hit_aircraft (name -> true). The JSON encoder writes an
    empty table as a list, so anything that isn't a mapping is "no hits"."""
    if not isinstance(raw, dict):
        return frozenset()
    return frozenset(str(name) for name, hit in raw.items() if hit)


def parse_parked_health(raw: Any) -> Dict[str, float]:
    """Read state.json's parked_health (name -> health), skipping bad values."""
    health: Dict[str, float] = {}
    if not isinstance(raw, dict):
        return health
    for name, value in raw.items():
        try:
            health[str(name)] = float(value)
        except (TypeError, ValueError):
            continue
    return health


def parse_ammo_reports(raw: Any) -> Dict[str, Dict[str, int]]:
    """Read state.json's ammo_reports, tolerating whatever the JSON encoder made
    of empty tables (lists) and dropping the script's "__reported" marker."""
    reports: Dict[str, Dict[str, int]] = {}
    if not isinstance(raw, dict):
        return reports
    for unit_name, counts in raw.items():
        weapons: Dict[str, int] = {}
        if isinstance(counts, dict):
            for weapon, count in counts.items():
                if weapon == "__reported":
                    continue
                try:
                    weapons[str(weapon)] = int(count)
                except (TypeError, ValueError):
                    continue
        reports[str(unit_name)] = weapons
    return reports


def classify_aircraft_loss(
    unit_name: str, loss: FlyingUnit, state: StateData, forgive_non_combat: bool
) -> tuple[bool, str]:
    """Decide whether an aircraft DCS reported dead counts as a loss.

    Returns (counts, reason). With "Non-combat aircraft losses don't count" on,
    an AI aircraft lost without ever being hit by a weapon (friendly fire
    included) and without a kill credited against it is forgiven. Unlike a kill
    credit alone, the hit flag also catches a damaged aircraft that crashes or
    ejects later. Based on the idea in the DCS Retribution Escalation fork (PR #1).
    """
    if not forgive_non_combat:
        return True, "non-combat losses setting is off"
    if loss.pilot is not None and loss.pilot.player:
        return True, "human-flown"
    if unit_name in state.kill_credited_aircraft:
        return True, "kill credited"
    if not state.hit_data_available:
        return False, "no kill credited (mission data has no hit information)"
    if unit_name in state.hit_aircraft:
        return True, "hit by a weapon during the mission"
    return False, "never hit by a weapon and no kill credited"


class Debriefing:
    def __init__(
        self, state_data: Dict[str, Any], game: Game, unit_map: UnitMap
    ) -> None:
        self.state_data = StateData.from_json(state_data, unit_map)
        self.game = game
        self.unit_map = unit_map

        self.player_country = game.blue.faction.country.name
        self.enemy_country = game.red.faction.country.name

        #: Aircraft lost in combat, including parked aircraft destroyed by damage.
        self.combat_killed_aircraft: set[str] = set()
        #: AI aircraft whose loss was forgiven (no weapon hit and no kill credit
        #: with "Non-combat aircraft losses don't count" on).
        self.forgiven_aircraft: set[str] = set()
        #: Aircraft hit on the ground and wrecked (health <= 1) that DCS never
        #: reported dead. Kept apart so nothing is counted twice.
        self.units_killed_by_damage: set[str] = set()

        self.air_losses = self.dead_aircraft()
        self.ground_losses = self.dead_ground_units()
        self.base_captures = self.base_capture_events()

        #: Limited precision munitions used and returned; set when the results
        #: are committed, if the setting is on.
        self.munitions: Optional[MunitionsDebrief] = None

    def merge_simulation_results(self, results: SimulationResults) -> None:
        for air_loss in results.air_losses:
            if air_loss.flight.squadron.player.is_blue:
                self.air_losses.player.append(air_loss)
            else:
                self.air_losses.enemy.append(air_loss)

    @property
    def front_line_losses(self) -> Iterator[FrontLineUnit]:
        yield from self.ground_losses.player_front_line
        yield from self.ground_losses.enemy_front_line

    @property
    def motorpool_losses(self) -> Iterator[FrontLineUnit]:
        yield from self.ground_losses.player_motorpool
        yield from self.ground_losses.enemy_motorpool

    @property
    def convoy_losses(self) -> Iterator[ConvoyUnit]:
        yield from self.ground_losses.player_convoy
        yield from self.ground_losses.enemy_convoy

    @property
    def cargo_ship_losses(self) -> Iterator[CargoShip]:
        yield from self.ground_losses.player_cargo_ships
        yield from self.ground_losses.enemy_cargo_ships

    @property
    def airlift_losses(self) -> Iterator[AirliftUnits]:
        yield from self.ground_losses.player_airlifts
        yield from self.ground_losses.enemy_airlifts

    @property
    def ground_object_losses(self) -> Iterator[TheaterUnitMapping]:
        yield from self.ground_losses.player_ground_objects
        yield from self.ground_losses.enemy_ground_objects

    @property
    def scenery_object_losses(self) -> Iterator[SceneryObjectMapping]:
        yield from self.ground_losses.player_scenery
        yield from self.ground_losses.enemy_scenery

    @property
    def damaged_runways(self) -> Iterator[Airfield]:
        yield from self.ground_losses.player_airfields
        yield from self.ground_losses.enemy_airfields

    @cached_property
    def _casualties_by_origin(self) -> Dict[ControlPoint, int]:
        # commit_front_line_battle_impact() calls casualty_count() twice per
        # front-line pair; computing this once avoids re-scanning every
        # front-line loss on each call (O(pairs x losses), thousands per mission).
        counts: Dict[ControlPoint, int] = defaultdict(int)
        for loss in self.front_line_losses:
            counts[loss.origin] += 1
        return counts

    def casualty_count(self, control_point: ControlPoint) -> int:
        return self._casualties_by_origin.get(control_point, 0)

    def front_line_losses_by_type(self, player: Player) -> dict[GroundUnitType, int]:
        losses_by_type: dict[GroundUnitType, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_front_line
        else:
            losses = self.ground_losses.enemy_front_line
        for loss in losses:
            losses_by_type[loss.unit_type] += 1
        return losses_by_type

    def motorpool_losses_by_type(self, player: Player) -> dict[GroundUnitType, int]:
        losses_by_type: dict[GroundUnitType, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_motorpool
        else:
            losses = self.ground_losses.enemy_motorpool
        for loss in losses:
            losses_by_type[loss.unit_type] += 1
        return losses_by_type

    def convoy_losses_by_type(self, player: Player) -> dict[GroundUnitType, int]:
        losses_by_type: dict[GroundUnitType, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_convoy
        else:
            losses = self.ground_losses.enemy_convoy
        for loss in losses:
            losses_by_type[loss.unit_type] += 1
        return losses_by_type

    def cargo_ship_losses_by_type(self, player: Player) -> dict[GroundUnitType, int]:
        losses_by_type: dict[GroundUnitType, int] = defaultdict(int)
        if player.is_blue:
            ships = self.ground_losses.player_cargo_ships
        else:
            ships = self.ground_losses.enemy_cargo_ships
        for ship in ships:
            for unit_type, count in ship.units.items():
                losses_by_type[unit_type] += count
        return losses_by_type

    def airlift_losses_by_type(self, player: Player) -> dict[GroundUnitType, int]:
        losses_by_type: dict[GroundUnitType, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_airlifts
        else:
            losses = self.ground_losses.enemy_airlifts
        for loss in losses:
            for unit_type in loss.cargo:
                losses_by_type[unit_type] += 1
        return losses_by_type

    def ground_object_losses_by_type(self, player: Player) -> Dict[str, int]:
        losses_by_type: Dict[str, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_ground_objects
        else:
            losses = self.ground_losses.enemy_ground_objects
        for loss in losses:
            losses_by_type[loss.theater_unit.type.id] += 1
        return losses_by_type

    def scenery_losses_by_type(self, player: Player) -> Dict[str, int]:
        losses_by_type: Dict[str, int] = defaultdict(int)
        if player.is_blue:
            losses = self.ground_losses.player_scenery
        else:
            losses = self.ground_losses.enemy_scenery
        for loss in losses:
            losses_by_type[loss.trigger_zone.name] += 1
        return losses_by_type

    def loss_counts(self, player: Player) -> SideLossCounts:
        gl = self.ground_losses
        if player.is_blue:
            air = self.air_losses.player
            front_line = gl.player_front_line
            motorpool = gl.player_motorpool
            convoy = gl.player_convoy
            cargo_ships = gl.player_cargo_ships
            airlifts = gl.player_airlifts
            ground_objects = gl.player_ground_objects
            scenery = gl.player_scenery
            airfields = gl.player_airfields
        else:
            air = self.air_losses.enemy
            front_line = gl.enemy_front_line
            motorpool = gl.enemy_motorpool
            convoy = gl.enemy_convoy
            cargo_ships = gl.enemy_cargo_ships
            airlifts = gl.enemy_airlifts
            ground_objects = gl.enemy_ground_objects
            scenery = gl.enemy_scenery
            airfields = gl.enemy_airfields
        return SideLossCounts(
            aircraft=len(air),
            front_line=len(front_line),
            motorpool=len(motorpool),
            convoy=len(convoy),
            cargo_ships=len(cargo_ships),
            airlift_cargo=sum(len(loss.cargo) for loss in airlifts),
            ground_objects=len(ground_objects),
            scenery=len(scenery),
            bases_captured=sum(
                1
                for capture in self.base_captures
                if capture.captured_by_player == player
            ),
            bases_lost=sum(
                1
                for capture in self.base_captures
                if capture.captured_by_player == player.opponent
            ),
            runways_destroyed=len(airfields),
        )

    def dead_aircraft(self) -> AirLosses:
        forgive = self.game.settings.forgive_non_combat_aircraft_losses
        # The debriefing is rebuilt every time DCS saves state.json during the
        # mission; only the final one logs each decision at INFO.
        log_level = logging.INFO if self.state_data.mission_ended else logging.DEBUG
        player_losses: list[FlyingUnit] = []
        enemy_losses: list[FlyingUnit] = []
        non_combat: list[FlyingUnit] = []

        def add_combat_loss(unit_name: str, aircraft: FlyingUnit) -> None:
            self.combat_killed_aircraft.add(unit_name)
            if aircraft.flight.departure.captured.is_blue:
                player_losses.append(aircraft)
            else:
                enemy_losses.append(aircraft)

        # Aircraft DCS reported dead (crash, dead, unit lost or kill events).
        for unit_name in self.state_data.killed_aircraft:
            aircraft = self.unit_map.flight(unit_name)
            if aircraft is None:
                logging.error(f"Could not find Flight matching {unit_name}")
                continue
            combat, reason = classify_aircraft_loss(
                unit_name, aircraft, self.state_data, forgive
            )
            logging.log(
                log_level,
                "Aircraft loss %s (%s, %s): %s (%s)",
                unit_name,
                aircraft.flight.unit_type,
                aircraft.flight.squadron,
                "combat, counted" if combat else "non-combat, not counted",
                reason,
            )
            if combat:
                add_combat_loss(unit_name, aircraft)
            else:
                self.forgiven_aircraft.add(unit_name)
                non_combat.append(aircraft)

        # Aircraft hit on the ground and left as wrecks that DCS never reported
        # dead (usually parked, uncontrolled aircraft). Always combat losses.
        reported_dead = set(self.state_data.killed_aircraft)
        for unit_name, health in self.state_data.parked_health.items():
            if unit_name in reported_dead or unit_name in self.units_killed_by_damage:
                continue
            aircraft = self.unit_map.flight(unit_name)
            if aircraft is None:
                continue
            if health > PARKED_AIRCRAFT_DEAD_HEALTH:
                logging.log(
                    log_level,
                    "Aircraft %s (%s) hit on the ground survived (health %.2f)",
                    unit_name,
                    aircraft.flight.unit_type,
                    health,
                )
                continue
            logging.log(
                log_level,
                "Aircraft loss %s (%s, %s): combat, counted (wrecked on the ground, "
                "health %.2f <= %.0f)",
                unit_name,
                aircraft.flight.unit_type,
                aircraft.flight.squadron,
                health,
                PARKED_AIRCRAFT_DEAD_HEALTH,
            )
            self.units_killed_by_damage.add(unit_name)
            add_combat_loss(unit_name, aircraft)

        return AirLosses(player_losses, enemy_losses, non_combat)

    def dead_ground_units(self) -> GroundLosses:
        losses = GroundLosses()
        untracked: List[str] = []
        for unit_name in self.state_data.killed_ground_units:
            front_line_unit = self.unit_map.front_line_unit(unit_name)
            if front_line_unit is not None:
                if front_line_unit.origin.captured.is_blue:
                    losses.player_front_line.append(front_line_unit)
                else:
                    losses.enemy_front_line.append(front_line_unit)
                continue

            motorpool_unit = self.unit_map.motorpool_unit(unit_name)
            if motorpool_unit is not None:
                if motorpool_unit.origin.captured.is_blue:
                    losses.player_motorpool.append(motorpool_unit)
                else:
                    losses.enemy_motorpool.append(motorpool_unit)
                continue

            convoy_unit = self.unit_map.convoy_unit(unit_name)
            if convoy_unit is not None:
                if convoy_unit.convoy.player_owned.is_blue:
                    losses.player_convoy.append(convoy_unit)
                else:
                    losses.enemy_convoy.append(convoy_unit)
                continue

            cargo_ship = self.unit_map.cargo_ship(unit_name)
            if cargo_ship is not None:
                if cargo_ship.player_owned.is_blue:
                    losses.player_cargo_ships.append(cargo_ship)
                else:
                    losses.enemy_cargo_ships.append(cargo_ship)
                continue

            ground_object = self.unit_map.theater_units(unit_name)
            if ground_object is not None:
                if ground_object.theater_unit.ground_object.is_friendly(
                    to_player=Player.BLUE
                ):
                    losses.player_ground_objects.append(ground_object)
                else:
                    losses.enemy_ground_objects.append(ground_object)
                continue

            scenery_object = self.unit_map.scenery_object(unit_name)
            # Try appending object to the name, because we do this for building statics.
            if scenery_object is not None:
                if scenery_object.ground_unit.ground_object.is_friendly(
                    to_player=Player.BLUE
                ):
                    losses.player_scenery.append(scenery_object)
                else:
                    losses.enemy_scenery.append(scenery_object)
                continue

            airfield = self.unit_map.airfield(unit_name)
            if airfield is not None:
                if airfield.captured.is_blue:
                    losses.player_airfields.append(airfield)
                elif airfield.captured.is_red:
                    losses.enemy_airfields.append(airfield)
                continue

            # We don't track infantry or map/scenery objects, so a mission can
            # end with thousands of these unclaimed deaths. Collect them and log
            # one summary instead of a line each: per-unit logging here floods
            # the handlers (a file stat + flush per line, plus the log-window UI
            # hook) and froze the debrief for ~20s on busy missions.
            untracked.append(unit_name)

        if untracked:
            logging.debug(
                "%d untracked ground unit deaths had no effect (untracked "
                "infantry or map/scenery objects). First few: %s",
                len(untracked),
                ", ".join(untracked[:10]),
            )

        for unit_name in self.state_data.killed_aircraft:
            if unit_name in self.forgiven_aircraft:
                # The loss was forgiven, so the cargo on board survives too.
                continue
            airlift_unit = self.unit_map.airlift_unit(unit_name)
            if airlift_unit is not None:
                if airlift_unit.transfer.player.is_blue:
                    losses.player_airlifts.append(airlift_unit)
                else:
                    losses.enemy_airlifts.append(airlift_unit)
                continue

        return losses

    def base_capture_events(self) -> List[BaseCaptureEvent]:
        """Keeps only the last instance of a base capture event for each base ID."""
        blue_coalition_id = 2
        seen = set()
        captures = []
        for capture in reversed(self.state_data.base_capture_events):
            # The ID string in the JSON file will be the UUID generated from retribution
            cp_id, new_owner_id_str, _name = capture.split("||")

            # Only the most recent capture event matters.
            if cp_id in seen:
                continue
            seen.add(cp_id)

            try:
                control_point = self.game.theater.find_control_point_by_id(UUID(cp_id))
            except (KeyError, ValueError):
                # Captured base is not a part of the campaign. This happens when neutral
                # bases are near the conflict. Nothing to do.
                continue
            if int(new_owner_id_str) == blue_coalition_id:
                captured_by_player = Player.BLUE
            else:
                captured_by_player = Player.RED
            if control_point.is_friendly(to_player=captured_by_player):
                # Base is currently friendly to the new owner. Was captured and
                # recaptured in the same mission. Nothing to do.
                continue

            captures.append(BaseCaptureEvent(control_point, captured_by_player))
        return captures
