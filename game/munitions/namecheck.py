"""Name-check missions: confirm the DCS names and rack counts of limited munitions.

``Unit.getAmmo()`` reports DCS's internal weapon names, which must be mapped to
Retribution's weapon data (resources/munitions/limited_munitions.yaml). This module
builds small DCS missions in which every AI aircraft carries exactly one limited
launcher type (one CLSID). A few seconds after the mission starts, a script calls
``getAmmo()`` on every aircraft and writes what DCS reports to a JSON file (and to
dcs.log as a fallback). ``analyse`` then compares that with the mapping, and
``apply_results`` writes the confirmed names and counts back to the YAML file.

The command-line front end is resources/tools/munitions_name_check.py.
"""

from __future__ import annotations

import inspect
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional, Type

from dcs.payloads import PayloadDirectories
from dcs.unittype import FlyingType

from game.munitions.catalog import Munition, MunitionCatalog, normalize_dcs_name

#: DCS Weapon.Category value for gun shells, which getAmmo() also reports.
SHELL_CATEGORY = 0

RESULT_PREFIX = "munitions_name_check_"
#: dcs.log marker for one aircraft's result. DCS truncates log lines at roughly
#: 4000 characters, so every aircraft is logged on its own short line.
LOG_MARKER = "MUNITIONS_NAME_CHECK_UNIT "


@dataclass(frozen=True)
class TestLoad:
    """One aircraft in a name-check mission, carrying one launcher (CLSID)."""

    unit_name: str
    clsid: str
    munition: str
    expected_rounds: int
    expected_names: tuple[str, ...]
    aircraft: str
    pylon: int
    #: The pydcs_extensions package the aircraft comes from, or "" for base game.
    mod: str
    #: Other (pylon, CLSID) stores DCS requires alongside this launcher, e.g.
    #: "<CLEAN>" neighbour stations, the mirror launcher of a pair, or a guidance
    #: pod. Taken from DCS's own stock payloads (see ``stock_companions``).
    companions: tuple[tuple[int, str], ...] = ()
    #: How many stations carry this CLSID (it plus any mirror on the other side).
    copies: int = 1
    #: Rounds that companions of the same munition but another CLSID add.
    companion_rounds: int = 0
    #: Companions that aren't this munition (pods, other weapons). A control
    #: aircraft carries just these, and its ammo is subtracted.
    control_stores: tuple[tuple[int, str], ...] = ()
    #: Name of that control aircraft.
    control_unit: str = ""
    #: True for a control aircraft itself.
    is_control: bool = False

    @property
    def is_mod(self) -> bool:
        return bool(self.mod)

    def stores(self) -> list[tuple[int, str]]:
        """Every (pylon, CLSID) this aircraft carries."""
        if self.is_control:
            return list(self.control_stores)
        return [(self.pylon, self.clsid)] + list(self.companions)

    def to_json(self) -> dict[str, Any]:
        return {
            "clsid": self.clsid,
            "munition": self.munition,
            "expected_rounds": self.expected_rounds,
            "expected_names": list(self.expected_names),
            "aircraft": self.aircraft,
            "pylon": self.pylon,
            "mod": self.mod,
            "stores": [list(store) for store in self.stores()],
            "copies": self.copies,
            "companion_rounds": self.companion_rounds,
            "control_unit": self.control_unit,
            "control": self.is_control,
        }


def _mod_of(unit_type: Type[FlyingType]) -> str:
    """The pydcs_extensions package an aircraft type comes from ("" if base game)."""
    parts = unit_type.__module__.split(".")
    if parts[0] == "pydcs_extensions" and len(parts) > 1:
        return parts[1]
    return ""


def _is_mod_type(unit_type: Type[FlyingType]) -> bool:
    return bool(_mod_of(unit_type))


def configure_payload_dirs(
    dcs_install: Optional[Path], saved_games: Path, fallback: Optional[Path] = None
) -> None:
    """Point pydcs at the stock payloads of this DCS install and its mods.

    pydcs finds the DCS install through the registry, which isn't always set
    (e.g. a copied or moved install), so use Retribution's own settings instead.
    ``fallback`` is Retribution's resources/customized_payloads. Call this before
    anything loads payloads: pydcs caches each aircraft's payloads on first use.
    """
    dcs_dirs: list[Path] = []
    if dcs_install is not None and (dcs_install / "CoreMods" / "aircraft").exists():
        dcs_dirs.append(
            dcs_install / "MissionEditor" / "data" / "scripts" / "UnitPayloads"
        )
        for entry in (dcs_install / "CoreMods" / "aircraft").iterdir():
            if (entry / "UnitPayloads").exists():
                dcs_dirs.append(entry / "UnitPayloads")
    mod_dirs: list[Path] = []
    mods = saved_games / "Mods" / "Aircraft"
    if mods.exists():
        mod_dirs = [
            e / "UnitPayloads" for e in mods.iterdir() if (e / "UnitPayloads").exists()
        ]
    # pydcs has no setters for these; it fills them lazily from the registry.
    PayloadDirectories._dcs = dcs_dirs
    PayloadDirectories._mod = mod_dirs
    PayloadDirectories._user = saved_games / "MissionEditor" / "UnitPayloads"
    if fallback is not None:
        PayloadDirectories.set_fallback(fallback)
    FlyingType._payload_cache = {}  # empty: pydcs rescans the folders set above


def find_carriers(
    unit_types: Iterable[Type[FlyingType]],
) -> dict[str, list[tuple[Type[FlyingType], int]]]:
    """Map each CLSID to the (aircraft type, pylon number) pairs that can carry it.

    Base-game aircraft are listed before mod aircraft, so a mission only depends on
    a mod when no base-game aircraft can carry the weapon.
    """
    carriers: dict[str, list[tuple[Type[FlyingType], int]]] = defaultdict(list)
    ordered = sorted(unit_types, key=lambda t: (_is_mod_type(t), t.id))
    for unit_type in ordered:
        for value in vars(unit_type).values():
            if not (inspect.isclass(value) and value.__name__.startswith("Pylon")):
                continue
            for key, entry in vars(value).items():
                if key.startswith("__"):
                    continue
                try:
                    pylon_number, weapon = entry
                    clsid = weapon["clsid"]
                except (TypeError, ValueError, KeyError):
                    continue
                pair = (unit_type, pylon_number)
                if pair not in carriers[clsid]:
                    carriers[clsid].append(pair)
    return carriers


CLEAN = "<CLEAN>"

#: Finds the stores DCS requires next to a launcher: (aircraft, pylon, CLSID) ->
#: (pylon, CLSID) stores, or None when no stock payload has that launcher there.
CompanionFinder = Callable[
    [Type[FlyingType], int, str], Optional[frozenset[tuple[int, str]]]
]

#: Companions for launchers that no readable stock payload carries, copied from
#: the "required = ..." rules in DCS's aircraft definitions. Keyed by (aircraft,
#: pylon, CLSID).
KNOWN_COMPANIONS: dict[tuple[str, int, str], frozenset[tuple[int, str]]] = {
    # CoreMods/aircraft/SA342/SA342.lua: each single HOT-3 rail requires the
    # other. The stock "2x HOT3" payload in UnitPayloads/SA342L.lua shares its
    # index with "4x Mistral", so Lua (and DCS) only keep the Mistral one.
    ("SA342L", 2, "{HOT3_L1}"): frozenset({(1, "{HOT3_R1}")}),
    ("SA342L", 1, "{HOT3_R1}"): frozenset({(2, "{HOT3_L1}")}),
}


def stock_companions(
    unit_type: Type[FlyingType], pylon: int, clsid: str
) -> Optional[frozenset[tuple[int, str]]]:
    """The stores that every stock payload with this launcher on this pylon has.

    Some launchers are only accepted by DCS together with other stores: the
    F-4E's inner-wing Mavericks need "<CLEAN>" on the shoulder stations, HOT-3
    and Kh-66 come in pairs, and the Su-24M's Kh-31P/Kh-59M need a pod. A store
    on its own is silently dropped. The rules live in DCS's aircraft definitions
    ("required = ..."), which aren't machine-readable, but every payload DCS
    ships satisfies them. So whatever all those payloads share with this
    launcher is a safe set of companions.

    Returns ``KNOWN_COMPANIONS`` (or None) when no payload carries the launcher
    on that pylon.
    """
    shared: Optional[frozenset[tuple[int, str]]] = None
    for payload in (unit_type.load_payloads() or {}).values():
        try:
            stores = frozenset(
                (int(station["num"]), str(station["CLSID"]))
                for station in payload["pylons"].values()
            )
        except (KeyError, TypeError, ValueError):
            continue
        if (pylon, clsid) not in stores:
            continue
        others = frozenset(s for s in stores if s[0] != pylon)
        shared = others if shared is None else shared & others
    if shared is None:
        return KNOWN_COMPANIONS.get((unit_type.id, pylon, clsid))
    return shared


def plan_loads(
    catalog: MunitionCatalog,
    groups_by_name: Mapping[str, Iterable[str]],
    carriers: Mapping[str, list[tuple[Type[FlyingType], int]]],
    only: Optional[set[str]] = None,
    companions: Optional[CompanionFinder] = None,
) -> tuple[list[TestLoad], list[tuple[str, str]]]:
    """One test load per CLSID of every limited munition.

    ``groups_by_name`` maps a weapon group name to its CLSIDs. ``companions``
    (normally ``stock_companions``) adds the stores DCS requires next to each
    launcher; a carrier that has a stock payload for the launcher is preferred.
    Returns the loads and a list of (munition, clsid) pairs that no aircraft can
    carry.
    """
    clsids_of = {
        munition.name: {
            clsid
            for group in munition.groups
            for clsid in groups_by_name.get(group, [])
        }
        for munition in catalog
    }
    all_limited = set().union(*clsids_of.values()) if clsids_of else set()

    loads: list[TestLoad] = []
    uncarried: list[tuple[str, str]] = []
    for munition in sorted(catalog, key=lambda m: m.name.lower()):
        if only and munition.name not in only:
            continue
        own = clsids_of[munition.name]
        for group in munition.groups:
            for clsid in groups_by_name.get(group, []):
                rounds = munition.rounds_for_clsid(clsid)
                if rounds <= 0:
                    continue  # cargo crates etc. are never pylon loads
                options = carriers.get(clsid)
                if not options:
                    uncarried.append((munition.name, clsid))
                    continue
                unit_type, pylon = options[0]
                extra: frozenset[tuple[int, str]] = frozenset()
                if companions is not None:
                    # Prefer a carrier with a stock payload, but never swap a
                    # base-game aircraft for a mod one (missions would need it).
                    same_source = [
                        option
                        for option in options
                        if _is_mod_type(option[0]) == _is_mod_type(unit_type)
                    ]
                    for option_type, option_pylon in same_source:
                        found = companions(option_type, option_pylon, clsid)
                        if found is not None:
                            unit_type, pylon, extra = option_type, option_pylon, found
                            break
                # Never mix in another limited munition: its ammo would be
                # indistinguishable from this one's.
                kept = sorted(
                    (num, c)
                    for num, c in extra
                    if c == CLEAN or c in own or c not in all_limited
                )
                control = tuple(
                    (num, c) for num, c in kept if c != CLEAN and c not in own
                )
                loads.append(
                    TestLoad(
                        unit_name="",
                        clsid=clsid,
                        munition=munition.name,
                        expected_rounds=rounds,
                        expected_names=munition.dcs_names,
                        aircraft=unit_type.id,
                        pylon=pylon,
                        mod=_mod_of(unit_type),
                        companions=tuple(kept),
                        copies=1 + sum(1 for _, c in kept if c == clsid),
                        companion_rounds=sum(
                            munition.rounds_for_clsid(c)
                            for _, c in kept
                            if c in own and c != clsid
                        ),
                        control_stores=control,
                    )
                )
    return loads, uncarried


#: Separates a batch's file name from its run code in a batch id ("base1@k3f2").
RUN_SEPARATOR = "@"


def batch_file_name(batch_id: str) -> str:
    """ "base1@k3f2" -> "base1", the name the mission and manifest files use."""
    return batch_id.split(RUN_SEPARATOR, 1)[0]


def batch_loads(
    loads: list[TestLoad], batch_size: int, run: str = ""
) -> list[tuple[str, list[TestLoad]]]:
    """Split loads into batches: base-game aircraft first, then one set per mod.

    A mission containing a mod aircraft fails to load without that mod, so each
    mod gets its own batches ("mod-<name>1", ...) that can be skipped when the mod
    isn't installed.

    ``run`` is appended to every batch id ("base1@k3f2"), so results of missions
    from an earlier ``generate`` never match the new manifests. Loads that need a
    control aircraft get one in the same batch (shared by identical loads).
    """
    batches: list[tuple[str, list[TestLoad]]] = []
    mods = sorted({load.mod for load in loads if load.mod})
    for mod in [""] + mods:
        prefix = f"mod-{mod}" if mod else "base"
        subset = [load for load in loads if load.mod == mod]
        for index in range(0, len(subset), batch_size):
            batch_id = f"{prefix}{index // batch_size + 1}"
            if run:
                batch_id += RUN_SEPARATOR + run
            named: list[TestLoad] = []
            controls: dict[tuple[str, tuple[tuple[int, str], ...]], TestLoad] = {}

            def next_name() -> str:
                return f"NC-{batch_id}-{len(named) + 1:03d}"

            for load in subset[index : index + batch_size]:
                if not load.control_stores:
                    named.append(replace(load, unit_name=next_name()))
                    continue
                key = (load.aircraft, load.control_stores)
                control = controls.get(key)
                if control is None:
                    control = replace(
                        load,
                        unit_name=next_name(),
                        clsid="",
                        munition="",
                        expected_rounds=0,
                        expected_names=(),
                        companions=(),
                        copies=0,
                        companion_rounds=0,
                        is_control=True,
                    )
                    controls[key] = control
                    named.append(control)
                named.append(
                    replace(load, unit_name=next_name(), control_unit=control.unit_name)
                )
            batches.append((batch_id, named))
    return batches


def lua_script(batch_id: str, unit_names: list[str]) -> str:
    """Mission script: 5 s after start, record getAmmo() for every test aircraft."""
    names = ",".join(json.dumps(name) for name in unit_names)
    return f"""
-- Retribution munitions name check, batch {batch_id}
local batch = {json.dumps(batch_id)}
local units = {{{names}}}
local function esc(s)
  return (string.gsub(tostring(s), '[%c"\\\\]', function(c)
    return string.format("\\\\u%04x", string.byte(c))
  end))
end
local function run()
  local parts = {{}}
  for _, name in ipairs(units) do
    local u = Unit.getByName(name)
    local data
    if u and u:isExist() then
      local entries = {{}}
      for _, a in ipairs(u:getAmmo() or {{}}) do
        local d = a.desc or {{}}
        entries[#entries + 1] = string.format(
          '{{"typeName":"%s","displayName":"%s","category":%d,"count":%d}}',
          esc(d.typeName), esc(d.displayName), tonumber(d.category) or -1,
          tonumber(a.count) or 0)
      end
      data = string.format('{{"exists":true,"type":"%s","ammo":[%s]}}',
        esc(u:getTypeName()), table.concat(entries, ","))
    else
      data = '{{"exists":false}}'
    end
    parts[#parts + 1] = string.format('"%s":%s', esc(name), data)
    -- One short line per aircraft: DCS truncates long dcs.log lines.
    env.info(string.format('{LOG_MARKER}{{"batch":"%s","unit":"%s","data":%s}}',
      esc(batch), esc(name), data))
  end
  local text = '{{"batch":"' .. batch .. '","units":{{' .. table.concat(parts, ",") .. '}}}}'
  local written = false
  if io and lfs then
    local path = lfs.writedir() .. "Logs\\\\{RESULT_PREFIX}" .. batch .. ".json"
    local f = io.open(path, "w")
    if f then
      f:write(text)
      f:close()
      written = true
    end
  end
  if written then
    trigger.action.outText("Munitions name check " .. batch .. " done (" .. #units ..
      " aircraft). Results saved in Saved Games\\\\DCS\\\\Logs. You can quit now.", 60)
  else
    trigger.action.outText("Munitions name check " .. batch .. " done. DCS blocked " ..
      "writing the result file (MissionScripting.lua), but the results are in " ..
      "dcs.log. You can quit now.", 60)
  end
end
timer.scheduleFunction(function()
  local ok, err = pcall(run)
  if not ok then
    trigger.action.outText("Munitions name check failed: " .. tostring(err), 60)
  end
end, nil, timer.getTime() + 5)
"""


def build_mission(
    batch_id: str,
    loads: list[TestLoad],
    unit_types: Mapping[str, Type[FlyingType]],
    path: Path,
) -> None:
    """Write a .miz with one airborne AI aircraft per test load."""
    from dcs import Mission
    from dcs.action import DoScript
    from dcs.countries import CombinedJointTaskForcesBlue
    from dcs.terrain import Caucasus
    from dcs.translation import String
    from dcs.triggers import TriggerStart
    from dcs.helicopters import HelicopterType

    mission = Mission(terrain=Caucasus())
    country = mission.country(CombinedJointTaskForcesBlue.name)
    if country is None:
        country = CombinedJointTaskForcesBlue()
        for side in mission.coalition.values():
            side.countries.pop(country.name, None)
        mission.coalition["blue"].add_country(country)
    # Over the Black Sea, west of Batumi, well away from everything.
    origin = mission.terrain.airports["Batumi"].position.point_from_heading(270, 90000)
    columns = 12
    spacing = 4000
    for index, load in enumerate(loads):
        unit_type = unit_types[load.aircraft]
        position = origin.point_from_heading(
            0, (index // columns) * spacing
        ).point_from_heading(90, (index % columns) * spacing)
        is_helicopter = issubclass(unit_type, HelicopterType)
        group = mission.flight_group_inflight(
            country,
            load.unit_name,
            unit_type,
            position,
            altitude=1000 if is_helicopter else 6000,
            group_size=1,
        )
        unit = group.units[0]
        unit.name = load.unit_name
        unit.pylons = {}
        for pylon, clsid in load.stores():
            # Set directly: pydcs's load_pylon rejects pylon numbers it doesn't
            # list, and "<CLEAN>" stations must still be written out.
            unit.pylons[pylon] = {"CLSID": clsid}

    trigger = TriggerStart(comment=f"Munitions name check {batch_id}")
    trigger.add_action(
        DoScript(String(lua_script(batch_id, [load.unit_name for load in loads])))
    )
    mission.triggerrules.triggers.append(trigger)
    path.parent.mkdir(parents=True, exist_ok=True)
    mission.save(str(path))


def write_manifest(batch_id: str, loads: list[TestLoad], path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "batch": batch_id,
                "units": {load.unit_name: load.to_json() for load in loads},
            },
            indent=1,
        ),
        encoding="utf8",
    )


def read_results(paths: Iterable[Path]) -> dict[str, dict[str, Any]]:
    """Read result JSON files (or dcs.log files) into {batch: {unit: data}}.

    In dcs.log each aircraft is on its own line. Lines that don't parse (e.g. cut
    off by DCS) are skipped, so a damaged log never stops the check.
    """
    results: dict[str, dict[str, Any]] = {}
    for path in paths:
        text = path.read_text(encoding="utf8", errors="replace")
        if path.suffix.lower() != ".log":
            data = json.loads(text)
            results.setdefault(str(data["batch"]), {}).update(data.get("units", {}))
            continue
        for line in text.splitlines():
            marker = line.find(LOG_MARKER)
            if marker < 0:
                continue
            try:
                entry = json.loads(line[marker + len(LOG_MARKER) :])
                batch, unit, unit_data = entry["batch"], entry["unit"], entry["data"]
            except (ValueError, KeyError, TypeError):
                continue
            results.setdefault(str(batch), {})[str(unit)] = unit_data
    return results


@dataclass
class ClsidResult:
    clsid: str
    unit_name: str
    aircraft: str
    #: "ok", "not_spawned", "empty", "no_control" (its control aircraft is
    #: missing) or "odd_count" (the rounds don't split evenly over a pair).
    status: str
    names: dict[str, int] = field(default_factory=dict)  # short DCS name -> count
    #: Rounds one launcher of this CLSID holds, once companions are accounted
    #: for. None means the plain total of ``names``.
    measured: Optional[int] = None

    @property
    def rounds(self) -> int:
        if self.measured is not None:
            return self.measured
        return sum(self.names.values())


@dataclass
class MunitionResult:
    munition: str
    old_names: tuple[str, ...]
    old_counts: dict[str, int]
    clsids: list[ClsidResult] = field(default_factory=list)

    @property
    def observed(self) -> list[ClsidResult]:
        return [r for r in self.clsids if r.status == "ok"]

    @property
    def complete(self) -> bool:
        """True when every tested launcher of this munition gave a result."""
        return bool(self.clsids) and all(r.status == "ok" for r in self.clsids)

    @property
    def new_names(self) -> tuple[str, ...]:
        names: set[str] = set()
        for result in self.observed:
            names.update(result.names)
        return tuple(sorted(names))

    @property
    def names_changed(self) -> bool:
        old = {normalize_dcs_name(n) for n in self.old_names}
        new = {normalize_dcs_name(n) for n in self.new_names}
        return bool(self.observed) and old != new

    def count_changes(self) -> list[tuple[str, int, int]]:
        changes = []
        for result in self.observed:
            old = self.old_counts.get(result.clsid, 1)
            if result.rounds != old:
                changes.append((result.clsid, old, result.rounds))
        return changes


def short_dcs_name(type_name: str) -> str:
    """ "weapons.missiles.AGM_65D" -> "AGM_65D", keeping the original case."""
    if type_name.lower().startswith("weapons."):
        parts = type_name.split(".", 2)
        if len(parts) == 3:
            return parts[2]
    return type_name


def _weapon_counts(data: Mapping[str, Any]) -> dict[str, int]:
    """Short DCS name -> count of everything an aircraft carries but its gun."""
    names: dict[str, int] = defaultdict(int)
    for ammo in data.get("ammo", []):
        if ammo.get("category") == SHELL_CATEGORY:
            continue
        names[short_dcs_name(str(ammo.get("typeName", "")))] += int(
            ammo.get("count", 0)
        )
    return dict(names)


def _measure(
    load: Mapping[str, Any],
    data: Mapping[str, Any],
    control: Optional[Mapping[str, Any]],
) -> tuple[str, dict[str, int], Optional[int]]:
    """(status, names, rounds per launcher) for one test aircraft."""
    if not data.get("exists"):
        return "not_spawned", {}, None
    names = _weapon_counts(data)
    if load.get("control_unit"):
        if not control or not control.get("exists"):
            return "no_control", names, None
        for name, count in _weapon_counts(control).items():
            left = names.get(name, 0) - count
            if left > 0:
                names[name] = left
            else:
                names.pop(name, None)
    if not names:
        return "empty", names, None
    copies = int(load.get("copies", 1))
    companion_rounds = int(load.get("companion_rounds", 0))
    if copies == 1 and companion_rounds == 0:
        return "ok", names, None
    # Mirror launchers (and other launchers of this munition) are part of the
    # load; take their rounds out to get one launcher's.
    net = sum(names.values()) - companion_rounds
    if net <= 0 or net % copies:
        return "odd_count", names, None
    return "ok", names, net // copies


def analyse(
    catalog: MunitionCatalog,
    manifests: Mapping[str, Mapping[str, Mapping[str, Any]]],
    results: Mapping[str, Mapping[str, Any]],
) -> dict[str, MunitionResult]:
    """Compare what DCS reported with the mapping, per munition."""
    report: dict[str, MunitionResult] = {}
    for batch_id, units in manifests.items():
        batch_results = results.get(batch_id)
        if batch_results is None:
            continue  # batch not flown
        for unit_name, load in units.items():
            if load.get("control"):
                continue
            munition = catalog.munitions.get(load["munition"])
            if munition is None:
                continue
            entry = report.setdefault(
                munition.name,
                MunitionResult(
                    munition.name, munition.dcs_names, dict(munition.counts)
                ),
            )
            control_unit = load.get("control_unit")
            status, names, measured = _measure(
                load,
                batch_results.get(unit_name) or {},
                batch_results.get(control_unit) if control_unit else None,
            )
            entry.clsids.append(
                ClsidResult(
                    load["clsid"], unit_name, load["aircraft"], status, names, measured
                )
            )
    return report


def updated_munition_data(
    munition: Munition, result: Optional[MunitionResult]
) -> dict[str, Any]:
    """The YAML entry for a munition, with confirmed names/counts applied.

    Names are replaced, and the munition marked verified, only when every tested
    launcher gave a result. Otherwise the names DCS reported are added to the
    existing ones (a launcher that failed may use a name not seen yet), and the
    counts of the launchers that did work are still recorded.
    """
    names = list(munition.dcs_names)
    counts = dict(munition.counts)
    verified = munition.verified
    source = munition.source
    if result is not None and result.observed:
        if result.complete:
            names = list(result.new_names)
            verified = True
            source = "dcs_run"
        else:
            known = {normalize_dcs_name(n) for n in names}
            names += [n for n in result.new_names if normalize_dcs_name(n) not in known]
        for clsid_result in result.observed:
            if clsid_result.rounds == 1:
                counts.pop(clsid_result.clsid, None)
            else:
                counts[clsid_result.clsid] = clsid_result.rounds
    return {
        "groups": sorted(munition.groups),
        "dcs_names": sorted(names),
        "verified": verified,
        "source": source,
        "counts": dict(sorted(counts.items())),
    }


def render_yaml(header: str, entries: Mapping[str, Mapping[str, Any]]) -> str:
    """Render the munitions YAML in the same layout as the hand-maintained file."""

    def q(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [header.rstrip("\n"), "", "munitions:"]
    for name in sorted(entries, key=str.lower):
        entry = entries[name]
        lines.append(f"  {q(name)}:")
        lines.append("    groups: [" + ", ".join(q(g) for g in entry["groups"]) + "]")
        lines.append(
            "    dcs_names: [" + ", ".join(q(n) for n in entry["dcs_names"]) + "]"
        )
        lines.append(f"    verified: {'true' if entry['verified'] else 'false'}")
        lines.append(f"    source: {entry['source']}")
        if entry["counts"]:
            lines.append("    counts:")
            for clsid, count in entry["counts"].items():
                lines.append(f"      {q(clsid)}: {count}")
    return "\n".join(lines) + "\n"


def split_header(text: str) -> str:
    """Everything before the top-level ``munitions:`` key (the comment block)."""
    match = re.search(r"^munitions:\s*$", text, flags=re.M)
    return text[: match.start()] if match else ""


def apply_results(
    path: Path, catalog: MunitionCatalog, report: Mapping[str, MunitionResult]
) -> None:
    header = split_header(path.read_text(encoding="utf8"))
    entries = {
        munition.name: updated_munition_data(munition, report.get(munition.name))
        for munition in catalog
    }
    path.write_text(render_yaml(header, entries), encoding="utf8")
