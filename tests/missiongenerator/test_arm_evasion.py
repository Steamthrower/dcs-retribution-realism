"""Tests for turning on DCS's "Evasion of ARM" option on air defence groups."""

from types import SimpleNamespace
from typing import Any

from dcs import vehicles

from game.dcs.groundunittype import GroundUnitType
from game.missiongenerator.armevasion import (
    EVASION_OF_ARM,
    OptEvasionOfArm,
    enable_arm_evasion,
    is_air_defence,
)


def _type(dcs_type: Any) -> GroundUnitType:
    return next(GroundUnitType.for_dcs_type(dcs_type))


def _group() -> Any:
    return SimpleNamespace(points=[SimpleNamespace(tasks=[])])


def test_option_serialises_as_evasion_of_arm_on() -> None:
    action = OptEvasionOfArm(True).dict()["params"]["action"]
    assert action == {"id": "Option", "params": {"name": EVASION_OF_ARM, "value": True}}
    assert EVASION_OF_ARM == 31


def test_sam_site_gets_option() -> None:
    group = _group()
    enable_arm_evasion(
        group,
        [
            _type(vehicles.AirDefence.Kub_1S91_str),
            _type(vehicles.AirDefence.Kub_2P25_ln),
        ],
    )
    tasks = group.points[0].tasks
    assert len(tasks) == 1
    assert isinstance(tasks[0], OptEvasionOfArm)
    assert tasks[0].value is True


def test_every_radar_sam_type_counts_as_air_defence() -> None:
    for dcs_type in (
        vehicles.AirDefence.SNR_75V,
        vehicles.AirDefence.snr_s_125_tr,
        vehicles.AirDefence.RPC_5N62V,
        vehicles.AirDefence.Osa_9A33_ln,
        vehicles.AirDefence.SA_11_Buk_SR_9S18M1,
        vehicles.AirDefence.S_300PS_40B6M_tr,
        vehicles.AirDefence.Tor_9A331,
        vehicles.AirDefence.x_2S6_Tunguska,
        vehicles.AirDefence.Hawk_tr,
        vehicles.AirDefence.Patriot_str,
        vehicles.AirDefence.NASAMS_Radar_MPQ64F1,
        vehicles.AirDefence.Roland_ADS,
        vehicles.AirDefence.rapier_fsa_blindfire_radar,
        vehicles.AirDefence.HQ_7_STR_SP,
    ):
        assert is_air_defence([_type(dcs_type)]), dcs_type.id


def test_mixed_group_with_one_air_defence_unit_gets_option() -> None:
    group = _group()
    enable_arm_evasion(
        group,
        [_type(vehicles.Armor.T_72B), _type(vehicles.AirDefence.Osa_9A33_ln)],
    )
    assert len(group.points[0].tasks) == 1


def test_non_air_defence_group_left_alone() -> None:
    group = _group()
    enable_arm_evasion(group, [_type(vehicles.Armor.T_72B), None])
    assert group.points[0].tasks == []
