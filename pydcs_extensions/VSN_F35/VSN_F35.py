from typing import Any, Dict, List, Set

from dcs import task
from dcs.planes import PlaneType
from dcs.weapon_settings_data import weapon_settings_registry
from dcs.weapons_data import Weapons

from game.modsupport import planemod
from pydcs_extensions.weapon_injector import inject_weapons


class VSNF35_Weapons:
    AGM_154_JSOW = {
        "clsid": "{ZF35_AGM154L}",
        "name": "AGM-154 JSOW",
        "weight": 934,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    AGM_65D_Maverick = {
        "clsid": "{ZF35_AGM65DL}",
        "name": "AGM-65D Maverick",
        "weight": 220,
    }
    AGM_65G_Maverick = {
        "clsid": "{ZF35_AGM65GL}",
        "name": "AGM-65G Maverick",
        "weight": 306,
    }
    AGM_65K_Maverick = {
        "clsid": "{ZF35_AGM65KL}",
        "name": "AGM-65K Maverick",
        "weight": 305,
    }
    AGM_84E_SLAM_ER = {
        "clsid": "{ZF35_AGM84EL}",
        "name": "AGM-84E SLAM-ER",
        "weight": 725,
    }
    AGM_88C_HARM = {
        "clsid": "{ZF35_AGM88CL}",
        "name": "AGM-88C HARM",
        "weight": 360,
    }
    AGM_88G_AARGM_ER = {
        "clsid": "{ZF35_AGM88GL}",
        "name": "AGM-88G AARGM-ER",
        "weight": 355,
    }
    AIM_260A___Active_Radar_AAM = {
        "clsid": "{ZF35_AIM-260A}",
        "name": "AIM-260A - Active Radar AAM",
        "weight": 160,
    }
    AIM_9X_Sidewinder = {
        "clsid": "{ZF35_AIM-9X_RADAR}",
        "name": "AIM-9X Sidewinder",
        "weight": 86,
    }
    AMBER_2x_AIM_260A___Active_Radar_AAM = {
        "clsid": "{ZF35_AMBER_2xAIM260A}",
        "name": "AMBER 2x AIM-260A - Active Radar AAM",
        "weight": 370,
    }
    AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = {
        "clsid": "{ZF35_AMBER_2xMeteor}",
        "name": "AMBER 2x Meteor BVRAAM Active Rdr AAM",
        "weight": 430,
    }
    BRU_61_A_with_2_x_GBU_39_SDB = {
        "clsid": "{ZF35_BRU61_2xGBU39L}",
        "name": "BRU-61/A with 2 x GBU-39 SDB",
        "weight": 389,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    B_61_100_kt = {
        "clsid": "{ZF35_B61L_100KT}",
        "name": "B-61 100 kt",
        "weight": 320,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    B_61_10_kt = {
        "clsid": "{ZF35_B61L_10KT}",
        "name": "B-61 10 kt",
        "weight": 320,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    B_61_1_kt = {
        "clsid": "{ZF35_B61L_1KT}",
        "name": "B-61 1 kt",
        "weight": 320,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    B_61_340_kt = {
        "clsid": "{ZF35_B61L_340KT}",
        "name": "B-61 340 kt",
        "weight": 320,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    Drag_chute_pod__Zilla_ = {
        "clsid": "{ZF35_DRAG_CHUTE}",
        "name": "Drag chute pod (Zilla)",
        "weight": 60,
    }
    F35_GAU_22_gun_pod = {
        "clsid": "{VSN_F35_Gunpod}",
        "name": "F35 GAU-22 gun pod",
        "weight": 112.35,
    }
    Fuel_tank_610_gal__ = {
        "clsid": "{VSN_F35A_PTB}",
        "name": "Fuel tank 610 gal",
        "weight": 1960,
    }
    GAU_22_Gunpod_w_AP_M79 = {
        "clsid": "{VSN_GAU_22_Equalizer_AP}",
        "name": "GAU 22 Gunpod w/AP M79",
        "weight": 283.9,
    }
    GAU_22_Gunpod_w_HE_M792 = {
        "clsid": "{VSN_GAU_22_Equalizer_HE}",
        "name": "GAU 22 Gunpod w/HE M792",
        "weight": 283.9,
    }
    GAU_22_Gunpod_w_SAPHEI_T = {
        "clsid": "{VSN_GAU_22_Equalizer}",
        "name": "GAU 22 Gunpod w/SAPHEI-T",
        "weight": 244.46,
    }
    GBU_31_V_1_B_JDAM = {
        "clsid": "{ZF35_GBU31L}",
        "name": "GBU-31(V)1/B JDAM",
        "weight": 934,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    GBU_38_V_1_B_JDAM = {
        "clsid": "{ZF35_GBU38L}",
        "name": "GBU-38(V)1/B JDAM",
        "weight": 241,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    GBU_39_SDB = {
        "clsid": "{ZF35_GBU39L}",
        "name": "GBU-39 SDB",
        "weight": 122,
        "settings": weapon_settings_registry["c0be62e6"],
    }
    Meteor_BVRAAM_Active_Rdr_AAM = {
        "clsid": "{ZF35_Meteor}",
        "name": "Meteor BVRAAM Active Rdr AAM",
        "weight": 191,
    }
    SIDEKICK_2x_AIM_120C = {
        "clsid": "{ZF35_SIDEKICK_2xAIM-120C}",
        "name": "SIDEKICK 2x AIM-120C",
        "weight": 323,
    }
    SIDEKICK_2x_AIM_260A = {
        "clsid": "{ZF35_SIDEKICK_2xAIM-260A}",
        "name": "SIDEKICK 2x AIM-260A",
        "weight": 320,
    }
    _2x_AIM_260A___Active_Radar_AAM = {
        "clsid": "{ZF35_LAU_115_2xAIM-260A}",
        "name": "2x AIM-260A - Active Radar AAM",
        "weight": 370,
    }
    _2x_Meteor_BVRAAM_Active_Rdr_AAM = {
        "clsid": "{ZF35_LAU_115_2xMeteor}",
        "name": "2x Meteor BVRAAM Active Rdr AAM",
        "weight": 430,
    }


inject_weapons(VSNF35_Weapons)


@planemod
class VSN_F35A(PlaneType):
    id = "VSN_F35A"
    flyable = True
    height = 4.39
    width = 10.7
    length = 15.7
    fuel_max = 8278
    max_speed = 1975.68
    chaff = 120
    flare = 120
    charge_total = 240
    chaff_charge_size = 1
    flare_charge_size = 1
    category = "Interceptor"  # {78EFB7A2-FD52-4b57-A6A6-3BF0E1D6555F}

    livery_name = "VSN_F35A"  # from type

    class Pylon1:
        AIM_9X_Sidewinder = (1, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (1, Weapons.Smokewinder___red)
        Smokewinder___green = (1, Weapons.Smokewinder___green)
        Smokewinder___blue = (1, Weapons.Smokewinder___blue)
        Smokewinder___white = (1, Weapons.Smokewinder___white)
        Smokewinder___yellow = (1, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (1, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon2:
        AIM_9X_Sidewinder = (2, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            2,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (2, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (2, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (2, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            2,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (2, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (2, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (2, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            2,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (2, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (2, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (2, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (2, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (2, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (2, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (2, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (2, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            2,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            2,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (2, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon3:
        AIM_9X_Sidewinder = (3, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            3,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (3, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (3, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (3, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (3, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (3, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (3, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (3, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (3, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            3,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (3, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (3, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (3, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (3, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (3, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (3, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (3, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (3, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            3,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            3,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (3, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (3, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (3, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (3, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (3, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (3, VSNF35_Weapons.B_61_340_kt)

    class Pylon4:
        AIM_9X_Sidewinder = (4, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            4,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (4, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (4, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        SIDEKICK_2x_AIM_120C = (4, VSNF35_Weapons.SIDEKICK_2x_AIM_120C)
        SIDEKICK_2x_AIM_260A = (4, VSNF35_Weapons.SIDEKICK_2x_AIM_260A)
        GBU_12___500lb_Laser_Guided_Bomb = (4, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            4,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (4, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (4, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (4, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (4, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            4,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            4,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (4, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        B_61_1_kt = (4, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (4, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (4, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (4, VSNF35_Weapons.B_61_340_kt)

    class Pylon5:
        AIM_9X_Sidewinder = (5, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            5,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (5, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (5, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (5, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (5, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (5, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (5, VSNF35_Weapons.B_61_340_kt)

    class Pylon6:
        Smoke_Generator___red_ = (6, Weapons.Smoke_Generator___red_)
        Smoke_Generator___green_ = (6, Weapons.Smoke_Generator___green_)
        Smoke_Generator___blue_ = (6, Weapons.Smoke_Generator___blue_)
        Smoke_Generator___white_ = (6, Weapons.Smoke_Generator___white_)
        Smoke_Generator___yellow_ = (6, Weapons.Smoke_Generator___yellow_)
        Smoke_Generator___orange_ = (6, Weapons.Smoke_Generator___orange_)

    class Pylon7:
        AIM_9X_Sidewinder = (7, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            7,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (7, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (7, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (7, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (7, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (7, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (7, VSNF35_Weapons.B_61_340_kt)

    class Pylon8:
        AIM_9X_Sidewinder = (8, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            8,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (8, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (8, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        SIDEKICK_2x_AIM_120C = (8, VSNF35_Weapons.SIDEKICK_2x_AIM_120C)
        SIDEKICK_2x_AIM_260A = (8, VSNF35_Weapons.SIDEKICK_2x_AIM_260A)
        GBU_12___500lb_Laser_Guided_Bomb = (8, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            8,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (8, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (8, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (8, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (8, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            8,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            8,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (8, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        B_61_1_kt = (8, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (8, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (8, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (8, VSNF35_Weapons.B_61_340_kt)

    class Pylon9:
        AIM_9X_Sidewinder = (9, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            9,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (9, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (9, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (9, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (9, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (9, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (9, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (9, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (9, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            9,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (9, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (9, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (9, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (9, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (9, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (9, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (9, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (9, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            9,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            9,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (9, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (9, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (9, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (9, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (9, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (9, VSNF35_Weapons.B_61_340_kt)

    class Pylon10:
        AIM_9X_Sidewinder = (10, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            10,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (10, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (10, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (10, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            10,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (10, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (10, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (10, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            10,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (10, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (10, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (10, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (10, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (
            10,
            Weapons.GBU_12___500lb_Laser_Guided_Bomb,
        )
        GBU_31_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (10, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (10, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (10, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            10,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            10,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (10, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon11:
        AIM_9X_Sidewinder = (11, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (11, Weapons.Smokewinder___red)
        Smokewinder___green = (11, Weapons.Smokewinder___green)
        Smokewinder___blue = (11, Weapons.Smokewinder___blue)
        Smokewinder___white = (11, Weapons.Smokewinder___white)
        Smokewinder___yellow = (11, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (11, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon12:
        L005_Sorbtsiya_ECM_pod__left_ = (12, Weapons.L005_Sorbtsiya_ECM_pod__left_)

    class Pylon13:
        L_081_Fantasmagoria_ELINT_pod = (13, Weapons.L_081_Fantasmagoria_ELINT_pod)

    class Pylon14:
        Drag_chute_pod__Zilla_ = (14, VSNF35_Weapons.Drag_chute_pod__Zilla_)

    pylons: Set[int] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}

    tasks = [
        task.CAP,
        task.Escort,
        task.FighterSweep,
        task.Intercept,
        task.Reconnaissance,
        task.GroundAttack,
        task.CAS,
        task.AFAC,
        task.RunwayAttack,
    ]
    task_default = task.CAS


@planemod
class VSN_F35B(PlaneType):
    id = "VSN_F35B"
    flyable = True
    height = 4.39
    width = 10.7
    length = 15.7
    fuel_max = 8278
    max_speed = 1975.68
    chaff = 120
    flare = 120
    charge_total = 240
    chaff_charge_size = 1
    flare_charge_size = 1
    category = "Interceptor"  # {78EFB7A2-FD52-4b57-A6A6-3BF0E1D6555F}

    livery_name = "VSN_F35B"  # from type

    class Pylon1:
        AIM_9X_Sidewinder = (1, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (1, Weapons.Smokewinder___red)
        Smokewinder___green = (1, Weapons.Smokewinder___green)
        Smokewinder___blue = (1, Weapons.Smokewinder___blue)
        Smokewinder___white = (1, Weapons.Smokewinder___white)
        Smokewinder___yellow = (1, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (1, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon2:
        AIM_9X_Sidewinder = (2, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            2,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (2, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (2, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (2, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            2,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (2, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (2, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (2, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            2,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (2, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (2, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (2, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (2, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (2, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (2, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (2, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (2, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            2,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            2,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (2, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon3:
        AIM_9X_Sidewinder = (3, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            3,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (3, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (3, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (3, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (3, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (3, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (3, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (3, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (3, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            3,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (3, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (3, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (3, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (3, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (3, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (3, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (3, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (3, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            3,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            3,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (3, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (3, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (3, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (3, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (3, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (3, VSNF35_Weapons.B_61_340_kt)

    class Pylon4:
        AIM_9X_Sidewinder = (4, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            4,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (4, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        GBU_12___500lb_Laser_Guided_Bomb = (4, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            4,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (4, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (4, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (4, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (4, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            4,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            4,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (4, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        Meteor_BVRAAM_Active_Rdr_AAM = (4, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (4, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (4, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (4, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (4, VSNF35_Weapons.B_61_340_kt)

    class Pylon5:
        AIM_9X_Sidewinder = (5, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            5,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (5, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (5, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (5, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (5, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (5, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (5, VSNF35_Weapons.B_61_340_kt)

    class Pylon6:
        Smoke_Generator___red_ = (6, Weapons.Smoke_Generator___red_)
        Smoke_Generator___green_ = (6, Weapons.Smoke_Generator___green_)
        Smoke_Generator___blue_ = (6, Weapons.Smoke_Generator___blue_)
        Smoke_Generator___white_ = (6, Weapons.Smoke_Generator___white_)
        Smoke_Generator___yellow_ = (6, Weapons.Smoke_Generator___yellow_)
        Smoke_Generator___orange_ = (6, Weapons.Smoke_Generator___orange_)
        GAU_22_Gunpod_w_SAPHEI_T = (6, VSNF35_Weapons.GAU_22_Gunpod_w_SAPHEI_T)
        GAU_22_Gunpod_w_AP_M79 = (6, VSNF35_Weapons.GAU_22_Gunpod_w_AP_M79)
        GAU_22_Gunpod_w_HE_M792 = (6, VSNF35_Weapons.GAU_22_Gunpod_w_HE_M792)

    class Pylon7:
        AIM_9X_Sidewinder = (7, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            7,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (7, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (7, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (7, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (7, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (7, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (7, VSNF35_Weapons.B_61_340_kt)

    class Pylon8:
        AIM_9X_Sidewinder = (8, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            8,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (8, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        GBU_12___500lb_Laser_Guided_Bomb = (8, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            8,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (8, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (8, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (8, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (8, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            8,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            8,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (8, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        Meteor_BVRAAM_Active_Rdr_AAM = (8, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (8, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (8, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (8, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (8, VSNF35_Weapons.B_61_340_kt)

    class Pylon9:
        AIM_9X_Sidewinder = (9, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            9,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (9, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (9, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (9, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (9, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (9, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (9, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (9, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (9, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            9,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (9, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (9, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (9, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (9, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (9, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (9, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (9, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (9, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            9,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            9,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (9, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (9, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (9, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (9, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (9, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (9, VSNF35_Weapons.B_61_340_kt)

    class Pylon10:
        AIM_9X_Sidewinder = (10, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            10,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (10, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (10, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (10, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            10,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (10, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (10, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (10, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            10,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (10, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (10, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (10, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (10, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (
            10,
            Weapons.GBU_12___500lb_Laser_Guided_Bomb,
        )
        GBU_31_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (10, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (10, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (10, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            10,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            10,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (10, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon11:
        AIM_9X_Sidewinder = (11, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (11, Weapons.Smokewinder___red)
        Smokewinder___green = (11, Weapons.Smokewinder___green)
        Smokewinder___blue = (11, Weapons.Smokewinder___blue)
        Smokewinder___white = (11, Weapons.Smokewinder___white)
        Smokewinder___yellow = (11, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (11, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon12:
        L005_Sorbtsiya_ECM_pod__left_ = (12, Weapons.L005_Sorbtsiya_ECM_pod__left_)

    class Pylon13:
        L_081_Fantasmagoria_ELINT_pod = (13, Weapons.L_081_Fantasmagoria_ELINT_pod)

    class Pylon14:
        Drag_chute_pod__Zilla_ = (14, VSNF35_Weapons.Drag_chute_pod__Zilla_)

    pylons: Set[int] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}

    tasks = [
        task.CAP,
        task.Escort,
        task.FighterSweep,
        task.Intercept,
        task.Reconnaissance,
        task.GroundAttack,
        task.CAS,
        task.AFAC,
        task.RunwayAttack,
        task.AntishipStrike,
    ]
    task_default = task.CAS


@planemod
class VSN_F35C(PlaneType):
    id = "VSN_F35C"
    flyable = True
    height = 4.39
    width = 10.7
    length = 15.7
    fuel_max = 8278
    max_speed = 1975.68
    chaff = 120
    flare = 120
    charge_total = 240
    chaff_charge_size = 1
    flare_charge_size = 1
    category = "Interceptor"  # {78EFB7A2-FD52-4b57-A6A6-3BF0E1D6555F}

    livery_name = "VSN_F35C"  # from type

    class Pylon1:
        AIM_9X_Sidewinder = (1, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (1, Weapons.Smokewinder___red)
        Smokewinder___green = (1, Weapons.Smokewinder___green)
        Smokewinder___blue = (1, Weapons.Smokewinder___blue)
        Smokewinder___white = (1, Weapons.Smokewinder___white)
        Smokewinder___yellow = (1, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (1, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon2:
        AIM_9X_Sidewinder = (2, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            2,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (2, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (2, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (2, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            2,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (2, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (2, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (2, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            2,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (2, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (2, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (2, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (2, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (2, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (2, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (2, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (2, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (2, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            2,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            2,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (2, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon3:
        AIM_9X_Sidewinder = (3, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            3,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (3, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (3, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            3,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (3, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            3,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (3, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (3, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            3,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (3, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (3, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (3, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            3,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (3, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (3, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (3, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (3, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (3, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (3, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (3, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (3, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (3, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            3,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            3,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (3, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (3, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (3, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (3, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (3, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (3, VSNF35_Weapons.B_61_340_kt)

    class Pylon4:
        AIM_9X_Sidewinder = (4, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            4,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (4, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (4, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        SIDEKICK_2x_AIM_120C = (4, VSNF35_Weapons.SIDEKICK_2x_AIM_120C)
        SIDEKICK_2x_AIM_260A = (4, VSNF35_Weapons.SIDEKICK_2x_AIM_260A)
        GBU_12___500lb_Laser_Guided_Bomb = (4, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            4,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (4, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (4, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (4, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (4, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (4, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            4,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            4,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (4, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        B_61_1_kt = (4, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (4, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (4, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (4, VSNF35_Weapons.B_61_340_kt)

    class Pylon5:
        AIM_9X_Sidewinder = (5, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            5,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (5, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (5, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (5, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (5, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (5, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (5, VSNF35_Weapons.B_61_340_kt)

    class Pylon6:
        Smoke_Generator___red_ = (6, Weapons.Smoke_Generator___red_)
        Smoke_Generator___green_ = (6, Weapons.Smoke_Generator___green_)
        Smoke_Generator___blue_ = (6, Weapons.Smoke_Generator___blue_)
        Smoke_Generator___white_ = (6, Weapons.Smoke_Generator___white_)
        Smoke_Generator___yellow_ = (6, Weapons.Smoke_Generator___yellow_)
        Smoke_Generator___orange_ = (6, Weapons.Smoke_Generator___orange_)
        GAU_22_Gunpod_w_SAPHEI_T = (6, VSNF35_Weapons.GAU_22_Gunpod_w_SAPHEI_T)
        GAU_22_Gunpod_w_AP_M79 = (6, VSNF35_Weapons.GAU_22_Gunpod_w_AP_M79)
        GAU_22_Gunpod_w_HE_M792 = (6, VSNF35_Weapons.GAU_22_Gunpod_w_HE_M792)

    class Pylon7:
        AIM_9X_Sidewinder = (7, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            7,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (7, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (7, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        B_61_1_kt = (7, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (7, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (7, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (7, VSNF35_Weapons.B_61_340_kt)

    class Pylon8:
        AIM_9X_Sidewinder = (8, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            8,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (8, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (8, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        SIDEKICK_2x_AIM_120C = (8, VSNF35_Weapons.SIDEKICK_2x_AIM_120C)
        SIDEKICK_2x_AIM_260A = (8, VSNF35_Weapons.SIDEKICK_2x_AIM_260A)
        GBU_12___500lb_Laser_Guided_Bomb = (8, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_16___1000lb_Laser_Guided_Bomb = (
            8,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        Mk_84___2000lb_GP_Bomb_LD = (8, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        GBU_31_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (8, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (8, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (8, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (8, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            8,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            8,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        CBU_97___10_x_SFW_Cluster_Bomb = (8, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        B_61_1_kt = (8, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (8, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (8, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (8, VSNF35_Weapons.B_61_340_kt)

    class Pylon9:
        AIM_9X_Sidewinder = (9, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            9,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (9, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (9, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        _2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons._2x_AIM_260A___Active_Radar_AAM,
        )
        _2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons._2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        AMBER_2x_AIM_260A___Active_Radar_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_AIM_260A___Active_Radar_AAM,
        )
        AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM = (
            9,
            VSNF35_Weapons.AMBER_2x_Meteor_BVRAAM_Active_Rdr_AAM,
        )
        LAU_115_2_LAU_127_AIM_120C = (9, Weapons.LAU_115_2_LAU_127_AIM_120C)
        GBU_10___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_10___2000lb_Laser_Guided_Bomb,
        )
        GBU_16___1000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_16___1000lb_Laser_Guided_Bomb,
        )
        GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb = (
            9,
            Weapons.GBU_24A_B_Paveway_III___2000lb_Laser_Guided_Bomb,
        )
        Mk_82___500lb_GP_Bomb_LD = (9, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (9, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD = (
            9,
            Weapons.MER2_with_2_x_Mk_83___1000lb_GP_Bombs_LD,
        )
        Mk_84___2000lb_GP_Bomb_LD = (9, Weapons.Mk_84___2000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (9, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (9, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            9,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (9, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (9, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (9, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (9, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (9, Weapons.GBU_12___500lb_Laser_Guided_Bomb)
        GBU_31_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (9, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (9, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (9, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (9, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            9,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            9,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (9, VSNF35_Weapons.AGM_84E_SLAM_ER)
        Fuel_tank_610_gal__ = (9, VSNF35_Weapons.Fuel_tank_610_gal__)
        B_61_1_kt = (9, VSNF35_Weapons.B_61_1_kt)
        B_61_10_kt = (9, VSNF35_Weapons.B_61_10_kt)
        B_61_100_kt = (9, VSNF35_Weapons.B_61_100_kt)
        B_61_340_kt = (9, VSNF35_Weapons.B_61_340_kt)

    class Pylon10:
        AIM_9X_Sidewinder = (10, VSNF35_Weapons.AIM_9X_Sidewinder)
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            10,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        AIM_260A___Active_Radar_AAM = (10, VSNF35_Weapons.AIM_260A___Active_Radar_AAM)
        Meteor_BVRAAM_Active_Rdr_AAM = (10, VSNF35_Weapons.Meteor_BVRAAM_Active_Rdr_AAM)
        Mk_82___500lb_GP_Bomb_LD = (10, Weapons.Mk_82___500lb_GP_Bomb_LD)
        MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD = (
            10,
            Weapons.MER2_with_2_x_Mk_82___500lb_GP_Bombs_LD,
        )
        Mk_83___1000lb_GP_Bomb_LD = (10, Weapons.Mk_83___1000lb_GP_Bomb_LD)
        CBU_97___10_x_SFW_Cluster_Bomb = (10, Weapons.CBU_97___10_x_SFW_Cluster_Bomb)
        AGM_65D_Maverick = (10, VSNF35_Weapons.AGM_65D_Maverick)
        LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_ = (
            10,
            Weapons.LAU_117___AGM_65E___Maverick_E__Laser_ASM___Lg_Whd_,
        )
        AGM_65K_Maverick = (10, VSNF35_Weapons.AGM_65K_Maverick)
        AGM_65G_Maverick = (10, VSNF35_Weapons.AGM_65G_Maverick)
        AGM_88C_HARM = (10, VSNF35_Weapons.AGM_88C_HARM)
        AGM_88G_AARGM_ER = (10, VSNF35_Weapons.AGM_88G_AARGM_ER)
        GBU_12___500lb_Laser_Guided_Bomb = (
            10,
            Weapons.GBU_12___500lb_Laser_Guided_Bomb,
        )
        GBU_31_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_31_V_1_B_JDAM)
        GBU_38_V_1_B_JDAM = (10, VSNF35_Weapons.GBU_38_V_1_B_JDAM)
        GBU_39_SDB = (10, VSNF35_Weapons.GBU_39_SDB)
        BRU_61_A_with_2_x_GBU_39_SDB = (10, VSNF35_Weapons.BRU_61_A_with_2_x_GBU_39_SDB)
        AGM_154_JSOW = (10, VSNF35_Weapons.AGM_154_JSOW)
        CBU_103___202_x_CEM__CBU_with_WCMD = (
            10,
            Weapons.CBU_103___202_x_CEM__CBU_with_WCMD,
        )
        CBU_105___10_x_SFW__CBU_with_WCMD = (
            10,
            Weapons.CBU_105___10_x_SFW__CBU_with_WCMD,
        )
        AGM_84E_SLAM_ER = (10, VSNF35_Weapons.AGM_84E_SLAM_ER)

    class Pylon11:
        AIM_9X_Sidewinder = (11, VSNF35_Weapons.AIM_9X_Sidewinder)
        Smokewinder___red = (11, Weapons.Smokewinder___red)
        Smokewinder___green = (11, Weapons.Smokewinder___green)
        Smokewinder___blue = (11, Weapons.Smokewinder___blue)
        Smokewinder___white = (11, Weapons.Smokewinder___white)
        Smokewinder___yellow = (11, Weapons.Smokewinder___yellow)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (11, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon12:
        L005_Sorbtsiya_ECM_pod__left_ = (12, Weapons.L005_Sorbtsiya_ECM_pod__left_)

    class Pylon13:
        L_081_Fantasmagoria_ELINT_pod = (13, Weapons.L_081_Fantasmagoria_ELINT_pod)

    class Pylon14:
        Drag_chute_pod__Zilla_ = (14, VSNF35_Weapons.Drag_chute_pod__Zilla_)

    pylons: Set[int] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14}

    tasks = [
        task.CAP,
        task.Escort,
        task.FighterSweep,
        task.Intercept,
        task.Reconnaissance,
        task.GroundAttack,
        task.CAS,
        task.AFAC,
        task.RunwayAttack,
    ]
    task_default = task.CAS
