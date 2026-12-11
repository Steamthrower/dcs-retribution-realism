"""The limited-munitions mapping (resources/munitions/limited_munitions.yaml)."""

import re
from typing import Any

import pytest
from dcs.weapons_data import weapon_ids

from game.data.weapons import Weapon, WeaponGroup, WeaponType
from game.munitions.catalog import (
    Munition,
    MunitionCatalog,
    munition_catalog,
    normalize_dcs_name,
)


@pytest.fixture(scope="module")
def catalog() -> MunitionCatalog:
    WeaponGroup.load_all()
    return munition_catalog()


def _weapon(clsid: str) -> Weapon:
    weapon = Weapon.with_clsid(clsid)
    assert weapon is not None, clsid
    return weapon


def test_every_listed_group_exists(catalog: MunitionCatalog) -> None:
    missing = [
        (munition.name, group)
        for munition in catalog
        for group in munition.groups
        if group not in WeaponGroup._by_name
    ]
    assert missing == []


def test_every_guided_weapon_group_is_listed(catalog: MunitionCatalog) -> None:
    """Drift guard: new standoff weapons and LGBs must be added to the mapping."""
    listed = {group for munition in catalog for group in munition.groups}
    unlisted = sorted(
        group.name
        for group in WeaponGroup._by_name.values()
        if (group.category == "standoff" or group.type is WeaponType.LGB)
        and group.name not in listed
    )
    assert unlisted == [], (
        "Add these weapon groups to resources/munitions/limited_munitions.yaml "
        f"(or confirm they should be unlimited): {unlisted}"
    )


def test_listed_clsid_counts_match_pydcs_rack_names(catalog: MunitionCatalog) -> None:
    """Drift guard: "LAU-88 - 3 x AGM-65D" must count as 3 rounds."""
    pattern = re.compile(r"(?:^|\s)(\d+)\s*x\s", re.I)
    wrong = []
    for munition in catalog:
        for group in munition.groups:
            for weapon in WeaponGroup.named(group).weapons:
                data: Any = weapon_ids.get(weapon.clsid) or {}
                name = str(data.get("name", ""))
                found = pattern.findall(name)
                rounds = munition.rounds_for_clsid(weapon.clsid)
                if len(found) == 1 and rounds not in (0, int(found[0])):
                    wrong.append((munition.name, weapon.clsid, name, rounds))
    assert wrong == []


@pytest.mark.parametrize(
    "clsid,munition,rounds",
    [
        ("{444BA8AE-82A7-4345-842E-76154EFCCA46}", "AGM-65D", 1),  # LAU-117
        ("{DAC53A2F-79CA-42FF-A77A-F5649B601308}", "AGM-65D", 3),  # LAU-88 x3
        ("{LAU_88A_AGM_65Dx3}", "AGM-65D", 3),  # 3-round rack in the 1x group
        ("Herc_Ammo_AGM_65D_missiles", "AGM-65D", 0),  # C-130 cargo crate
        ("{AGM_45A}", "AGM-45A Shrike ARM", 1),
        ("DIS_GBU_12", "GBU-12", 1),
        ("{LAU-131 - 7 AGR-20A}", "APKWS M151 (HE)", 7),
        ("{BRU_42A_x3_ADM_141A}", "ADM-141A TALD", 3),
    ],
)
def test_limited_weapons(
    catalog: MunitionCatalog, clsid: str, munition: str, rounds: int
) -> None:
    weapon = _weapon(clsid)
    found = catalog.munition_for(weapon)
    assert found is not None and found.name == munition
    assert catalog.rounds(weapon) == rounds


@pytest.mark.parametrize(
    "clsid",
    [
        "{BRU-32 MK-82}",  # Mk 82
        "{CFT_L_CBU_97_x_3}",  # CBU-97 cluster bombs (unlimited by design)
        "{FD90A1DC-9147-49FA-BF56-CB83EF0BD32B}",  # LAU-61 Hydra rockets
        "{9BFD8C90-F7AE-4e90-833B-BFD0CED0E536}",  # AIM-9P
    ],
)
def test_unlimited_weapons(catalog: MunitionCatalog, clsid: str) -> None:
    weapon = Weapon.with_clsid(clsid)
    if weapon is None:
        pytest.skip(f"{clsid} not in this pydcs version")
    assert not catalog.is_limited(weapon)
    assert catalog.rounds(weapon) == 0


def test_dcs_name_matching_accepts_long_and_short_forms(
    catalog: MunitionCatalog,
) -> None:
    assert normalize_dcs_name("weapons.missiles.AGM_65D") == "agm_65d"
    assert normalize_dcs_name("AGM_65D") == "agm_65d"
    long_form = catalog.for_dcs_name("weapons.missiles.AGM_65D")
    short_form = catalog.for_dcs_name("AGM_65D")
    assert long_form is not None and long_form.name == "AGM-65D"
    assert short_form is long_form
    assert catalog.for_dcs_name("weapons.bombs.Mk_82") is None


def test_no_dcs_name_belongs_to_two_munitions(catalog: MunitionCatalog) -> None:
    seen: dict[str, str] = {}
    clashes = []
    for munition in catalog:
        for name in munition.dcs_names:
            key = normalize_dcs_name(name)
            if key in seen and seen[key] != munition.name:
                clashes.append((name, seen[key], munition.name))
            seen[key] = munition.name
    assert clashes == []


def test_find_by_typed_name(catalog: MunitionCatalog) -> None:
    found = catalog.find("AGM-65D")
    assert found is not None and found.name == "AGM-65D"
    lower = catalog.find("agm-65d")
    assert lower is not None and lower.name == "AGM-65D"
    # Unique prefix: "AGM-45A" -> "AGM-45A Shrike ARM"
    shrike = catalog.find("AGM-45A")
    assert shrike is not None and shrike.name == "AGM-45A Shrike ARM"
    # Ambiguous prefix and unknown names find nothing.
    assert catalog.find("AGM-65") is None
    assert catalog.find("Not a weapon") is None


def test_group_in_two_munitions_is_rejected() -> None:
    with pytest.raises(ValueError):
        MunitionCatalog(
            [
                Munition("A", groups=("G",), dcs_names=()),
                Munition("B", groups=("G",), dcs_names=()),
            ]
        )


def test_from_data_defaults() -> None:
    catalog = MunitionCatalog.from_data(
        {"munitions": {"X": {"groups": ["G"], "counts": {"{C}": 3}}}}
    )
    munition = catalog.munitions["X"]
    assert munition.dcs_names == ()
    assert munition.verified is False
    assert munition.source == "guess"
    assert munition.rounds_for_clsid("{C}") == 3
    assert munition.rounds_for_clsid("{other}") == 1
