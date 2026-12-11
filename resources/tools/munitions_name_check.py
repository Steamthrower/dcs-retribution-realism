"""Confirm the DCS names and rack counts of limited precision munitions.

Step 1 - build the test missions:

    venv/Scripts/python.exe resources/tools/munitions_name_check.py generate

  This writes munitions_name_check_base1.miz, ..._base2.miz, ... (and
  ..._mod-<mod>1.miz etc. for weapons only mod aircraft can carry) into
  <Saved Games>/DCS/Missions/munitions_name_check/, replacing the previous run's
  missions. Every AI aircraft carries one limited launcher type, plus any stores
  DCS requires with it (taken from DCS's stock payloads); "control" aircraft
  carry those extra stores alone so their ammo can be subtracted. Use
  --only "<munition>" ... to test just some munitions.

Step 2 - in DCS, open each mission, unpause if needed, wait until the on-screen
  message says "Munitions name check ... done" (about 5 seconds), then quit. No
  flying is needed. Skip "mods" missions for mods you don't have installed.

Step 3 - compare what DCS reported with the mapping:

    venv/Scripts/python.exe resources/tools/munitions_name_check.py check
    venv/Scripts/python.exe resources/tools/munitions_name_check.py check --write

  Without --write it only prints the report. With --write it updates
  resources/munitions/limited_munitions.yaml (names, counts, verified: true).
  If the result files couldn't be written, pass dcs.log instead:
    ... check "<Saved Games>/DCS/Logs/dcs.log"
"""

from __future__ import annotations

import argparse
import json
import logging
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dcs.helicopters import helicopter_map  # noqa: E402
from dcs.planes import plane_map  # noqa: E402

from game.data.weapons import WeaponGroup  # noqa: E402
from game.munitions.catalog import MUNITIONS_FILE, MunitionCatalog  # noqa: E402
from game.munitions.namecheck import (  # noqa: E402
    RESULT_PREFIX,
    analyse,
    apply_results,
    batch_file_name,
    batch_loads,
    build_mission,
    configure_payload_dirs,
    find_carriers,
    plan_loads,
    read_results,
    stock_companions,
    write_manifest,
)
from qt_ui import liberation_install  # noqa: E402


def saved_games_dir() -> Path:
    """The DCS Saved Games folder from Retribution's preferences.

    Also sets up Retribution's own paths, which loading aircraft data needs (it
    reads user weapon injections from Saved Games).
    """
    from game import persistency

    liberation_install.init()
    configured = liberation_install.get_saved_game_dir()
    if not configured:
        sys.exit(
            "Retribution doesn't know your DCS Saved Games folder yet. Start "
            "Retribution once and set it under File > Preferences."
        )
    persistency.setup(
        configured,
        liberation_install.prefer_liberation_payloads(),
        liberation_install.server_port(),
    )
    return Path(configured)


def all_unit_types() -> dict[str, type]:
    import game.persistency  # noqa: F401  (registers mod aircraft and weapons)
    from game.dcs.aircrafttype import AircraftType

    # Loading Retribution's aircraft data applies its pylon injections (extra
    # weapons it adds to some aircraft), so those launchers can be tested too.
    list(AircraftType.iter_all())

    unit_types: dict[str, type] = {}
    unit_types.update(plane_map)
    unit_types.update(helicopter_map)
    return unit_types


def generate(args: argparse.Namespace) -> None:
    saved = saved_games_dir()
    out = Path(args.out) if args.out else saved / "Missions" / "munitions_name_check"
    dcs_install = liberation_install.get_dcs_install_directory()
    # pydcs logs a traceback per aircraft for payload files it can't index
    # (e.g. DCS's F-100D.lua). Those files are just skipped; keep the output
    # readable.
    logging.getLogger("pydcs").setLevel(logging.CRITICAL)
    # Before loading aircraft data: pydcs caches payloads on first use.
    configure_payload_dirs(
        Path(dcs_install) if dcs_install else None,
        saved,
        Path("resources/customized_payloads"),
    )
    if not dcs_install:
        print(
            "Warning: Retribution doesn't know your DCS install folder (File > "
            "Preferences), so launchers DCS only accepts with other stores may "
            "come back empty."
        )
    unit_types = all_unit_types()
    WeaponGroup.load_all()
    catalog = MunitionCatalog.load(MUNITIONS_FILE)
    groups = {
        name: [weapon.clsid for weapon in group.weapons]
        for name, group in WeaponGroup._by_name.items()
    }
    carriers = find_carriers(unit_types.values())
    loads, uncarried = plan_loads(
        catalog,
        groups,
        carriers,
        set(args.only) if args.only else None,
        companions=stock_companions,
    )
    # A run code in every batch id stops results of older missions (e.g. result
    # files left in Saved Games/DCS/Logs) being matched to these.
    batches = batch_loads(loads, args.batch_size, run=secrets.token_hex(2))
    old = sorted(out.glob(f"{RESULT_PREFIX}*.miz")) + sorted(
        out.glob(f"{RESULT_PREFIX}*.manifest.json")
    )
    for path in old:
        path.unlink()
    if old:
        print(f"Removed {len(old)} files from the previous run.")
    for batch_id, batch in batches:
        name = batch_file_name(batch_id)
        miz = out / f"{RESULT_PREFIX}{name}.miz"
        build_mission(batch_id, batch, unit_types, miz)
        write_manifest(batch_id, batch, out / f"{RESULT_PREFIX}{name}.manifest.json")
        print(f"  {miz.name}: {len(batch)} aircraft")
    print(f"\n{len(loads)} launchers in {len(batches)} missions, written to {out}")
    with_companions = sum(1 for load in loads if load.companions)
    controls = sum(1 for _, batch in batches for load in batch if load.is_control)
    print(
        f"{with_companions} launchers carry the extra stores DCS requires with "
        f"them; {controls} control aircraft carry those stores alone."
    )
    if uncarried:
        print(
            f"\n{len(uncarried)} launchers can't be tested because no aircraft in "
            "Retribution's data carries them:"
        )
        for munition, clsid in uncarried:
            print(f"  {munition}: {clsid}")


def check(args: argparse.Namespace) -> None:
    saved = None if args.missions else saved_games_dir()
    missions = (
        Path(args.missions)
        if args.missions
        else saved / "Missions" / "munitions_name_check"
    )
    if args.results:
        result_paths = [Path(p) for p in args.results]
    else:
        assert saved is not None
        result_paths = sorted((saved / "Logs").glob(f"{RESULT_PREFIX}*.json"))
        dcs_log = saved / "Logs" / "dcs.log"
        if dcs_log.exists():
            # Used when DCS blocked writing the result files. dcs.log only holds
            # the current/last DCS session, so fly the missions in one session.
            result_paths.append(dcs_log)
    if not result_paths:
        sys.exit("No result files found. Fly the name-check missions first.")
    manifests = {}
    for manifest in sorted(missions.glob(f"{RESULT_PREFIX}*.manifest.json")):
        data = json.loads(manifest.read_text(encoding="utf8"))
        manifests[data["batch"]] = data["units"]
    results = read_results(result_paths)
    print(f"Batches flown: {', '.join(sorted(results)) or 'none'}")
    missing = sorted(set(manifests) - set(results))
    if missing:
        print(f"Batches not flown yet: {', '.join(missing)}")

    WeaponGroup.load_all()
    catalog = MunitionCatalog.load(MUNITIONS_FILE)
    report = analyse(catalog, manifests, results)

    confirmed, changed, problems = [], [], []
    for name in sorted(report, key=str.lower):
        result = report[name]
        lines = []
        if result.names_changed:
            lines.append(f"names {list(result.old_names)} -> {list(result.new_names)}")
        for clsid, old, new in result.count_changes():
            lines.append(f"count {clsid}: {old} -> {new}")
        for r in result.clsids:
            if r.status == "not_spawned":
                lines.append(f"aircraft {r.aircraft} ({r.unit_name}) didn't spawn")
            elif r.status == "empty":
                lines.append(
                    f"{r.clsid} on {r.aircraft}: DCS reported no weapon "
                    "(load probably rejected)"
                )
            elif r.status == "no_control":
                lines.append(
                    f"{r.clsid} on {r.aircraft}: its control aircraft gave no "
                    "result, so the companion stores can't be subtracted"
                )
            elif r.status == "odd_count":
                lines.append(
                    f"{r.clsid} on {r.aircraft}: {dict(r.names)} doesn't split "
                    "evenly over the paired launchers"
                )
        for dcs_name in result.new_names:
            other = catalog.for_dcs_name(dcs_name)
            if other is not None and other.name != name:
                lines.append(f"DCS name {dcs_name} is also listed under {other.name}")
        if result.observed and not result.complete:
            lines.append(
                "not every launcher worked: names are added, not replaced, and it "
                "isn't marked verified"
            )
        if not result.observed:
            problems.append((name, lines or ["nothing observed"]))
        elif lines:
            changed.append((name, lines))
        else:
            confirmed.append(name)

    untested = sorted(m.name for m in catalog if m.name not in report)
    print(f"\nConfirmed unchanged ({len(confirmed)}): {', '.join(confirmed)}")
    print(f"\nUpdated from DCS ({len(changed)}):")
    for name, lines in changed:
        print(f"  {name}")
        for line in lines:
            print(f"    - {line}")
    print(f"\nCould not confirm ({len(problems)}):")
    for name, lines in problems:
        print(f"  {name}")
        for line in lines:
            print(f"    - {line}")
    print(f"\nNot in any flown mission ({len(untested)}): {', '.join(untested)}")

    if args.write:
        apply_results(MUNITIONS_FILE, catalog, report)
        print(f"\nUpdated {MUNITIONS_FILE}")
    else:
        print("\nRun again with --write to save these results to the mapping file.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Build the name-check missions.")
    gen.add_argument("--out", help="Folder for the .miz files.")
    gen.add_argument("--batch-size", type=int, default=120)
    gen.add_argument("--only", nargs="*", help="Only these munition names.")
    gen.set_defaults(func=generate)

    chk = sub.add_parser("check", help="Compare DCS results with the mapping.")
    chk.add_argument("results", nargs="*", help="Result .json files or dcs.log.")
    chk.add_argument("--missions", help="Folder with the .manifest.json files.")
    chk.add_argument("--write", action="store_true", help="Update the YAML file.")
    chk.set_defaults(func=check)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
