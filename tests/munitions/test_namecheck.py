"""The munitions name-check missions and result analysis."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from dcs.planes import F_4E_45MC

from game.munitions.catalog import Munition, MunitionCatalog
from game.munitions.namecheck import (
    LOG_MARKER,
    ClsidResult,
    MunitionResult,
    TestLoad as Load,
    analyse,
    apply_results,
    batch_file_name,
    batch_loads,
    find_carriers,
    lua_script,
    plan_loads,
    read_results,
    short_dcs_name,
    split_header,
    stock_companions,
    updated_munition_data,
)

MAV_LAU117 = "{444BA8AE-82A7-4345-842E-76154EFCCA46}"
MAV_LAU88X3 = "{DAC53A2F-79CA-42FF-A77A-F5649B601308}"


def _catalog() -> MunitionCatalog:
    return MunitionCatalog(
        [
            Munition(
                "AGM-65D",
                groups=("AGM-65D", "3xAGM-65D"),
                dcs_names=("AGM_65D_OLD",),
                counts={MAV_LAU88X3: 3, "Herc_Ammo_AGM_65D_missiles": 0},
            ),
            Munition("GBU-12", groups=("GBU-12",), dcs_names=("GBU_12",)),
        ]
    )


def _load(unit: str, clsid: str, munition: str, mod: str = "") -> Load:
    return Load(unit, clsid, munition, 1, (), "F-4E-45MC", 1, mod)


def test_find_carriers_lists_base_game_pylons() -> None:
    carriers = find_carriers([F_4E_45MC])
    assert MAV_LAU117 in carriers or any(
        "AGM-65" in str(c) for c in carriers
    ), "F-4E should carry some Maverick launcher"
    for pairs in carriers.values():
        for unit_type, pylon in pairs:
            assert unit_type is F_4E_45MC
            assert isinstance(pylon, int)


def test_plan_loads_skips_cargo_and_reports_uncarried() -> None:
    groups = {
        "AGM-65D": [MAV_LAU117, "Herc_Ammo_AGM_65D_missiles"],
        "3xAGM-65D": [MAV_LAU88X3],
        "GBU-12": ["{nobody-carries-this}"],
    }
    carriers: dict[str, Any] = {
        MAV_LAU117: [(F_4E_45MC, 1)],
        MAV_LAU88X3: [(F_4E_45MC, 1)],
    }
    loads, uncarried = plan_loads(_catalog(), groups, carriers)
    assert [(load.clsid, load.expected_rounds) for load in loads] == [
        (MAV_LAU117, 1),
        (MAV_LAU88X3, 3),
    ]
    assert uncarried == [("GBU-12", "{nobody-carries-this}")]


def test_batches_split_base_game_and_each_mod() -> None:
    loads = [_load("", f"{{b{i}}}", "AGM-65D") for i in range(5)]
    loads += [
        _load("", "{m1}", "AGM-65D", mod="f4"),
        _load("", "{m2}", "GBU-12", "a7e"),
    ]
    batches = batch_loads(loads, batch_size=2)
    assert [batch_id for batch_id, _ in batches] == [
        "base1",
        "base2",
        "base3",
        "mod-a7e1",
        "mod-f41",
    ]
    assert batches[0][1][0].unit_name == "NC-base1-001"
    assert batches[3][1][0].clsid == "{m2}"


def _run_script(script: str, units: dict[str, Any]) -> list[str]:
    """Run the mission script under Lua 5.1 (as DCS does) with fake DCS objects.

    Returns the lines it wrote to dcs.log (file writing is blocked, as with a
    sanitized MissionScripting.lua).
    """
    lupa = pytest.importorskip("lupa.lua51")
    lua = lupa.LuaRuntime()
    log_lines: list[str] = []

    def get_unit(name: str) -> Any:
        unit = units.get(name)
        if unit is None:
            return None
        ammo = lua.table_from(
            [
                lua.table_from({"count": count, "desc": lua.table_from(desc)})
                for count, desc in unit
            ]
        )
        return lua.table_from(
            {
                "isExist": lambda self: True,
                "getTypeName": lambda self: "F-4E-45MC",
                "getAmmo": lambda self: ammo,
            }
        )

    g = lua.globals()
    g.Unit = lua.table_from({"getByName": get_unit})
    g.env = lua.table_from({"info": lambda s: log_lines.append(str(s))})
    g.trigger = lua.table_from(
        {"action": lua.table_from({"outText": lambda s, t: None})}
    )
    g.timer = lua.table_from(
        {"getTime": lambda: 0, "scheduleFunction": lambda f, a, t: f(a, t)}
    )
    lua.execute(script)
    return log_lines


def test_lua_script_reports_ammo_through_dcs_log(tmp_path: Path) -> None:
    script = lua_script("base1", ["NC-1", "NC-2"])
    log_lines = _run_script(
        script,
        {
            "NC-1": [
                (
                    3,
                    {
                        "typeName": "weapons.missiles.AGM_65D",
                        "displayName": 'Mav "D"',
                        "category": 1,
                    },
                ),
                (639, {"typeName": "weapons.shells.M61", "category": 0}),
            ]
        },
    )
    # One short line per aircraft, because DCS truncates long dcs.log lines.
    assert len(log_lines) == 2
    assert all(len(line) < 1000 for line in log_lines)
    log_file = tmp_path / "dcs.log"
    log_file.write_text(
        "".join(f"2026-12-10 INFO    SCRIPTING (Main): {line}\n" for line in log_lines)
    )
    results = read_results([log_file])
    assert set(results) == {"base1"}
    nc1 = results["base1"]["NC-1"]
    assert nc1["exists"] is True
    assert nc1["ammo"][0] == {
        "typeName": "weapons.missiles.AGM_65D",
        "displayName": 'Mav "D"',
        "category": 1,
        "count": 3,
    }
    assert results["base1"]["NC-2"] == {"exists": False}


def test_read_results_from_json_and_dcs_log(tmp_path: Path) -> None:
    payload = {"batch": "base1", "units": {"NC-1": {"exists": False}}}
    json_file = tmp_path / "munitions_name_check_base1.json"
    json_file.write_text(json.dumps(payload))
    log_file = tmp_path / "dcs.log"
    unit = {"batch": "base2", "unit": "NC-7", "data": {"exists": False}}
    log_file.write_text(
        "2026-12-10 INFO    SCRIPTING: unrelated\n"
        f"2026-12-10 INFO    SCRIPTING: {LOG_MARKER}{json.dumps(unit)}\n"
        # A line DCS cut off part-way is skipped rather than failing the check.
        f'2026-12-10 INFO    SCRIPTING: {LOG_MARKER}{{"batch":"base2","unit":"NC-8","da\n'
        # The old single-line format (as cut off by DCS) is ignored too.
        '2026-12-10 INFO    SCRIPTING: MUNITIONS_NAME_CHECK {"batch":"base1","units":{\n'
    )
    results = read_results([json_file, log_file])
    assert results == {
        "base1": {"NC-1": {"exists": False}},
        "base2": {"NC-7": {"exists": False}},
    }


def test_analyse_and_apply(tmp_path: Path) -> None:
    catalog = _catalog()
    manifests = {
        "base1": {
            "NC-1": {"clsid": MAV_LAU117, "munition": "AGM-65D", "aircraft": "F-4E"},
            "NC-2": {"clsid": MAV_LAU88X3, "munition": "AGM-65D", "aircraft": "F-4E"},
            "NC-3": {"clsid": "DIS_GBU_12", "munition": "GBU-12", "aircraft": "JF-17"},
            "NC-4": {"clsid": "{GBU12}", "munition": "GBU-12", "aircraft": "F-16"},
        }
    }
    mav = {"typeName": "weapons.missiles.AGM_65D", "category": 1}
    shells = {"typeName": "weapons.shells.M61", "category": 0, "count": 500}
    results = {
        "base1": {
            "NC-1": {"exists": True, "ammo": [dict(mav, count=1), shells]},
            # The 3-round rack really holds 2 in this (made-up) DCS version.
            "NC-2": {"exists": True, "ammo": [dict(mav, count=2)]},
            "NC-3": {"exists": True, "ammo": [shells]},  # load rejected by DCS
            "NC-4": {"exists": False},
        }
    }
    report = analyse(catalog, manifests, results)

    mav_result = report["AGM-65D"]
    assert mav_result.names_changed
    assert mav_result.new_names == ("AGM_65D",)
    assert mav_result.count_changes() == [(MAV_LAU88X3, 3, 2)]

    gbu = report["GBU-12"]
    assert [r.status for r in gbu.clsids] == ["empty", "not_spawned"]
    assert gbu.observed == []

    path = tmp_path / "limited_munitions.yaml"
    path.write_text("# header line\n\nmunitions:\n  old: {}\n", encoding="utf8")
    apply_results(path, catalog, report)
    text = path.read_text(encoding="utf8")
    assert split_header(text).startswith("# header line")
    updated = MunitionCatalog.from_data(__import__("yaml").safe_load(text))
    mav_entry = updated.munitions["AGM-65D"]
    assert mav_entry.dcs_names == ("AGM_65D",)
    assert mav_entry.verified and mav_entry.source == "dcs_run"
    assert mav_entry.rounds_for_clsid(MAV_LAU88X3) == 2
    assert mav_entry.rounds_for_clsid("Herc_Ammo_AGM_65D_missiles") == 0
    # Nothing observed for GBU-12, so it is left exactly as it was.
    gbu_entry = updated.munitions["GBU-12"]
    assert gbu_entry.dcs_names == ("GBU_12",) and not gbu_entry.verified


def test_short_dcs_name() -> None:
    assert short_dcs_name("weapons.missiles.AGM_65D") == "AGM_65D"
    assert short_dcs_name("weapons.bombs.Generic Crate [20000lb]") == (
        "Generic Crate [20000lb]"
    )
    assert short_dcs_name("AGM_65D") == "AGM_65D"


HOT_L1, HOT_R1 = "{HOT3_L1}", "{HOT3_R1}"
KH31P = "{D8F2C90B-887B-4B9E-9FE2-996BC9E9AF03}"
L081_POD = "{0519A264-0AB6-11d6-9193-00A0249B6F00}"


class _FakeAircraft:
    """Stands in for a pydcs aircraft type with stock payloads."""

    id = "Su-24M"
    __module__ = "dcs.planes"

    def __init__(self, payloads: list[list[tuple[int, str]]]) -> None:
        self._payloads = {
            f"p{i}": {
                "pylons": {
                    n: {"num": num, "CLSID": clsid}
                    for n, (num, clsid) in enumerate(stores, start=1)
                }
            }
            for i, stores in enumerate(payloads)
        }

    def load_payloads(self) -> dict[str, Any]:
        return self._payloads


def test_stock_companions_keeps_what_every_payload_shares() -> None:
    aircraft: Any = _FakeAircraft(
        [
            [(1, "{R60}"), (2, KH31P), (5, L081_POD), (7, KH31P)],
            [(2, KH31P), (5, L081_POD), (7, KH31P), (3, "{KH25}")],
            [(2, "{OTHER}"), (5, "{TANK}")],  # launcher not on pylon 2
        ]
    )
    assert stock_companions(aircraft, 2, KH31P) == {(5, L081_POD), (7, KH31P)}
    assert stock_companions(aircraft, 4, KH31P) is None


def test_stock_companions_falls_back_to_known_rules() -> None:
    gazelle: Any = _FakeAircraft([])
    gazelle.id = "SA342L"
    assert stock_companions(gazelle, 2, HOT_L1) == {(1, HOT_R1)}
    assert stock_companions(gazelle, 1, HOT_L1) is None


def _companions(found: dict[str, frozenset[tuple[int, str]]]) -> Any:
    return lambda unit_type, pylon, clsid: found.get(clsid)


def test_plan_loads_adds_companions() -> None:
    catalog = MunitionCatalog(
        [
            Munition("HOT-3", groups=("HOT-3",), dcs_names=("HOT3",)),
            Munition("Kh-31P", groups=("Kh-31P",), dcs_names=("X_31P",)),
            Munition("Kh-25ML", groups=("Kh-25ML",), dcs_names=("X_25ML",)),
        ]
    )
    groups = {"HOT-3": [HOT_L1], "Kh-31P": [KH31P], "Kh-25ML": ["{KH25}"]}
    carriers: dict[str, Any] = {
        HOT_L1: [(F_4E_45MC, 2)],
        KH31P: [(F_4E_45MC, 2)],
        "{KH25}": [(F_4E_45MC, 3)],
    }
    found = {
        # HOT3_R1 isn't a HOT-3 launcher in this catalogue, so it's a control
        # store; the mirror pair case is covered by the Kh-31P below.
        HOT_L1: frozenset({(1, HOT_R1), (3, "<CLEAN>")}),
        # Mirror Kh-31P, the L-081 pod, and a Kh-25ML (another limited munition,
        # which is left out).
        KH31P: frozenset({(7, KH31P), (5, L081_POD), (3, "{KH25}")}),
    }
    loads, _ = plan_loads(catalog, groups, carriers, companions=_companions(found))
    by_clsid = {load.clsid: load for load in loads}

    hot = by_clsid[HOT_L1]
    assert hot.companions == ((1, HOT_R1), (3, "<CLEAN>"))
    assert hot.control_stores == ((1, HOT_R1),)
    assert hot.copies == 1

    kh31 = by_clsid[KH31P]
    assert kh31.companions == ((5, L081_POD), (7, KH31P))
    assert kh31.copies == 2
    assert kh31.control_stores == ((5, L081_POD),)
    assert kh31.stores() == [(2, KH31P), (5, L081_POD), (7, KH31P)]

    assert by_clsid["{KH25}"].companions == ()  # no stock payload found


def test_plan_loads_counts_other_launchers_of_the_same_munition() -> None:
    catalog = MunitionCatalog(
        [
            Munition(
                "HOT-3",
                groups=("HOT-3",),
                dcs_names=("HOT3",),
                counts={"{HOT3_L2}": 2, "{HOT3_R2}": 2},
            )
        ]
    )
    groups = {"HOT-3": ["{HOT3_L2}", "{HOT3_R2}"]}
    carriers: dict[str, Any] = {
        "{HOT3_L2}": [(F_4E_45MC, 2)],
        "{HOT3_R2}": [(F_4E_45MC, 1)],
    }
    found = {
        "{HOT3_L2}": frozenset({(1, "{HOT3_R2}")}),
        "{HOT3_R2}": frozenset({(2, "{HOT3_L2}")}),
    }
    loads, _ = plan_loads(catalog, groups, carriers, companions=_companions(found))
    assert [(l.copies, l.companion_rounds, l.control_stores) for l in loads] == [
        (1, 2, ()),
        (1, 2, ()),
    ]


def test_batches_get_run_code_and_shared_control_aircraft() -> None:
    pod = ((5, L081_POD),)
    loads = [
        replace(_load("", KH31P, "Kh-31P"), control_stores=pod),
        replace(_load("", "{other}", "Kh-31P"), control_stores=pod),
        _load("", "{plain}", "Kh-31P"),
    ]
    [(batch_id, batch)] = batch_loads(loads, batch_size=10, run="ab12")
    assert batch_id == "base1@ab12"
    assert batch_file_name(batch_id) == "base1"
    names = [(load.unit_name, load.is_control, load.control_unit) for load in batch]
    assert names == [
        ("NC-base1@ab12-001", True, ""),
        ("NC-base1@ab12-002", False, "NC-base1@ab12-001"),
        ("NC-base1@ab12-003", False, "NC-base1@ab12-001"),
        ("NC-base1@ab12-004", False, ""),
    ]
    control = batch[0]
    assert control.stores() == [(5, L081_POD)]
    assert control.to_json()["control"] is True


def test_analyse_with_companions() -> None:
    catalog = MunitionCatalog(
        [
            Munition("Kh-31P", groups=("Kh-31P",), dcs_names=("X_31P",)),
            Munition("HOT-3", groups=("HOT-3",), dcs_names=("HOT3",)),
        ]
    )
    pair = {"munition": "Kh-31P", "aircraft": "Su-24M", "copies": 2}
    manifests = {
        "b@1": {
            "C": {"control": True, "clsid": "", "munition": "", "aircraft": "Su-24M"},
            # Pair plus pod: the pod's (made-up) ammo is subtracted.
            "A": dict(pair, clsid=KH31P, control_unit="C"),
            # Three rounds over two launchers doesn't split.
            "B": dict(pair, clsid="{odd}"),
            # Its control aircraft never reported.
            "D": dict(pair, clsid="{lost}", control_unit="gone"),
            # HOT3 L2 with its R2 mirror (2 rounds) on the other side.
            "E": {
                "munition": "HOT-3",
                "aircraft": "SA342M",
                "clsid": "{HOT3_L2}",
                "companion_rounds": 2,
            },
        }
    }

    def ammo(*entries: tuple[str, int]) -> dict[str, Any]:
        return {
            "exists": True,
            "ammo": [
                {"typeName": f"weapons.missiles.{n}", "category": 1, "count": c}
                for n, c in entries
            ],
        }

    results = {
        "b@1": {
            "C": ammo(("POD_FLARE", 4)),
            "A": ammo(("X_31P", 2), ("POD_FLARE", 4)),
            "B": ammo(("X_31P", 3)),
            "D": ammo(("X_31P", 2)),
            "E": ammo(("HOT3", 4)),
        }
    }
    report = analyse(catalog, manifests, results)
    kh31 = {r.unit_name: r for r in report["Kh-31P"].clsids}
    assert kh31["A"].status == "ok"
    assert kh31["A"].names == {"X_31P": 2}
    assert kh31["A"].rounds == 1
    assert kh31["B"].status == "odd_count"
    assert kh31["D"].status == "no_control"
    assert not report["Kh-31P"].complete
    hot = report["HOT-3"]
    assert hot.complete and hot.clsids[0].rounds == 2


def test_partial_results_add_names_without_verifying() -> None:
    munition = Munition(
        "AGM-65D", groups=("AGM-65D",), dcs_names=("AGM_65D",), counts={"{x3}": 3}
    )
    result = MunitionResult("AGM-65D", munition.dcs_names, dict(munition.counts))
    result.clsids = [
        ClsidResult("{x3}", "NC-1", "F-16C", "ok", {"AGM_65D_NEW": 3}),
        ClsidResult("{f4e}", "NC-2", "F-4E", "empty"),
    ]
    entry = updated_munition_data(munition, result)
    assert entry["dcs_names"] == ["AGM_65D", "AGM_65D_NEW"]
    assert entry["verified"] is False
    assert entry["counts"] == {"{x3}": 3}

    result.clsids = result.clsids[:1]
    entry = updated_munition_data(munition, result)
    assert entry["dcs_names"] == ["AGM_65D_NEW"]
    assert entry["verified"] is True and entry["source"] == "dcs_run"
