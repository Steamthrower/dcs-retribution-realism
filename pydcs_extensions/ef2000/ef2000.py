from typing import Any, Dict, Set

from dcs import task
from dcs.planes import PlaneType
from dcs.unitpropertydescription import UnitPropertyDescription
from dcs.weapon_settings_data import weapon_settings_registry
from dcs.weapons_data import Weapons

from game.modsupport import planemod
from pydcs_extensions.weapon_injector import inject_weapons


class WeaponsEF2000:
    AIM_132_ASRAAM = {
        "clsid": "{aim132}",
        "name": "AIM-132 ASRAAM",
        "weight": 90,
    }
    CATM_120_BOGUS = {
        "clsid": "{BOGUS-120}",
        "name": "CATM-120 BOGUS",
        "weight": 0,
    }
    CATM_2000_Captive_AIM_2000_IRIS_T = {
        "clsid": "{CATM-2000}",
        "name": "CATM-2000 Captive AIM-2000/IRIS-T",
        "weight": 85,
    }
    Flight_Profile_Recorder_Pod__FPR_ = {
        "clsid": "{FPREF}",
        "name": "Flight Profile Recorder Pod (FPR)",
        "weight": 30,
    }
    Fuel_Tank_1000L = {
        "clsid": "{EF_FuelTank_1000L}",
        "name": "Fuel Tank 1000L",
        "weight": 897,
    }
    Fuel_Tank_1000L_weight = {
        "clsid": "{EF_FuelTank_1000Lw}",
        "name": "Fuel Tank 1000L weight",
        "weight": 3765,
    }
    GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb = {
        "clsid": "{GBU-48}",
        "name": "GBU-48 Enhanced Paveway II - 1000lb Laser Guided Bomb",
        "weight": 500,
        "settings": weapon_settings_registry["4a65f01a"],
    }
    GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_ = {
        "clsid": "{GBU-48I}",
        "name": "GBU-48 Enhanced Paveway II - 1000lb Laser Guided Bomb (Inert)",
        "weight": 934,
        "settings": weapon_settings_registry["bb285623"],
    }
    IrisT = {
        "clsid": "{irist}",
        "name": "IrisT",
        "weight": 85,
    }
    Mauser_Bk27_27mm_135rnd = {
        "clsid": "{Lenoxbk27mauser2}",
        "name": "Mauser Bk27 27mm 135rnd",
        "weight": 147.35,
    }
    Mauser_Bk27_27mm_150rnd = {
        "clsid": "{Lenoxbk27mauser}",
        "name": "Mauser Bk27 27mm 150rnd",
        "weight": 147.35,
    }
    MBDA_Meteor = {
        "clsid": "{Meteor}",
        "name": "MBDA Meteor",
        "weight": 190,
    }
    No_launcher = {
        "clsid": "{nolauncher}",
        "name": "No launcher",
        "weight": -85,
    }
    Paveway_IV___500lb_Laser_GPS_Guided_Bomb = {
        "clsid": "{Paveway4}",
        "name": "Paveway IV - 500lb Laser/GPS Guided Bomb",
        "weight": 1087,
        "settings": weapon_settings_registry["4a65f01a"],
    }
    Tanque_1000L = {
        "clsid": "{EF_CENTRAL_TANK}",
        "name": "Tanque_1000L",
        "weight": 1190,
    }


inject_weapons(WeaponsEF2000)


@planemod
class Eurofighter(PlaneType):
    id = "Eurofighter"
    flyable = True
    height = 5.29
    width = 10.95
    length = 15.96
    fuel_max = 4756
    max_speed = 2469.6
    chaff = 320
    flare = 36
    charge_total = 356
    chaff_charge_size = 1
    flare_charge_size = 1
    tacan = True
    category = "Interceptor"  # {78EFB7A2-FD52-4b57-A6A6-3BF0E1D6555F}
    radio_frequency = 127.5

    property_defaults: Dict[str, Any] = {
        "IRST": None,
        "Helmet": None,
        "DA": None,
    }

    class Properties:

        class IRST:
            id = "IRST"

        class Helmet:
            id = "Helmet"

        class DA:
            id = "DA"

    properties = {
        "IRST": UnitPropertyDescription(
            identifier="IRST",
            control="checkbox",
            label="PIRATE IRST System",
            player_only=False,
        ),
        "Helmet": UnitPropertyDescription(
            identifier="Helmet",
            control="checkbox",
            label="Striker II/ACS",
            player_only=False,
        ),
        "DA": UnitPropertyDescription(
            identifier="DA",
            control="checkbox",
            label="Is Development Aircraft 1",
            player_only=False,
        ),
    }

    livery_name = "EUROFIGHTER"  # from type

    class Pylon1:
        IrisT = (1, WeaponsEF2000.IrisT)
        Flight_Profile_Recorder_Pod__FPR_ = (
            1,
            WeaponsEF2000.Flight_Profile_Recorder_Pod__FPR_,
        )
        CATM_2000_Captive_AIM_2000_IRIS_T = (
            1,
            WeaponsEF2000.CATM_2000_Captive_AIM_2000_IRIS_T,
        )
        AIM_132_ASRAAM = (1, WeaponsEF2000.AIM_132_ASRAAM)
        AIM_9M_Sidewinder_IR_AAM = (1, Weapons.AIM_9M_Sidewinder_IR_AAM)
        Smokewinder___red = (1, Weapons.Smokewinder___red)
        Smokewinder___green = (1, Weapons.Smokewinder___green)
        Smokewinder___blue = (1, Weapons.Smokewinder___blue)
        Smokewinder___white = (1, Weapons.Smokewinder___white)
        Smokewinder___yellow = (1, Weapons.Smokewinder___yellow)
        Smokewinder___orange = (1, Weapons.Smokewinder___orange)
        AN_ASQ_T50_TCTS_Pod___ACMI_Pod = (1, Weapons.AN_ASQ_T50_TCTS_Pod___ACMI_Pod)

    class Pylon2:
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb = (
            2,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb,
        )
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_ = (
            2,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_,
        )
        Paveway_IV___500lb_Laser_GPS_Guided_Bomb = (
            2,
            WeaponsEF2000.Paveway_IV___500lb_Laser_GPS_Guided_Bomb,
        )
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            2,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        IrisT = (2, WeaponsEF2000.IrisT)
        Flight_Profile_Recorder_Pod__FPR_ = (
            2,
            WeaponsEF2000.Flight_Profile_Recorder_Pod__FPR_,
        )
        CATM_2000_Captive_AIM_2000_IRIS_T = (
            2,
            WeaponsEF2000.CATM_2000_Captive_AIM_2000_IRIS_T,
        )
        AIM_132_ASRAAM = (2, WeaponsEF2000.AIM_132_ASRAAM)
        AIM_9M_Sidewinder_IR_AAM = (2, Weapons.AIM_9M_Sidewinder_IR_AAM)
        MBDA_Meteor = (2, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            2,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )
        No_launcher = (2, WeaponsEF2000.No_launcher)

    class Pylon3:
        Fuel_Tank_1000L = (3, WeaponsEF2000.Fuel_Tank_1000L)

    class Pylon4:
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb = (
            4,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb,
        )
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_ = (
            4,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_,
        )
        Paveway_IV___500lb_Laser_GPS_Guided_Bomb = (
            4,
            WeaponsEF2000.Paveway_IV___500lb_Laser_GPS_Guided_Bomb,
        )

    class Pylon5:
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            5,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        CATM_120_BOGUS = (5, WeaponsEF2000.CATM_120_BOGUS)
        MBDA_Meteor = (5, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            5,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )

    class Pylon6:
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            6,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        CATM_120_BOGUS = (6, WeaponsEF2000.CATM_120_BOGUS)
        MBDA_Meteor = (6, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            6,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )

    class Pylon7:
        Fuel_Tank_1000L = (7, WeaponsEF2000.Fuel_Tank_1000L)
        AN_AAQ_28_LITENING___Targeting_Pod = (
            7,
            Weapons.AN_AAQ_28_LITENING___Targeting_Pod,
        )

    class Pylon8:
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            8,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        CATM_120_BOGUS = (8, WeaponsEF2000.CATM_120_BOGUS)
        MBDA_Meteor = (8, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            8,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )

    class Pylon9:
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            9,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        CATM_120_BOGUS = (9, WeaponsEF2000.CATM_120_BOGUS)
        MBDA_Meteor = (9, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            9,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )

    class Pylon10:
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb = (
            10,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb,
        )
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_ = (
            10,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_,
        )
        Paveway_IV___500lb_Laser_GPS_Guided_Bomb = (
            10,
            WeaponsEF2000.Paveway_IV___500lb_Laser_GPS_Guided_Bomb,
        )

    class Pylon11:
        Fuel_Tank_1000L = (11, WeaponsEF2000.Fuel_Tank_1000L)

    class Pylon12:
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb = (
            12,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb,
        )
        GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_ = (
            12,
            WeaponsEF2000.GBU_48_Enhanced_Paveway_II___1000lb_Laser_Guided_Bomb__Inert_,
        )
        Paveway_IV___500lb_Laser_GPS_Guided_Bomb = (
            12,
            WeaponsEF2000.Paveway_IV___500lb_Laser_GPS_Guided_Bomb,
        )
        AIM_120C_AMRAAM___Active_Radar_AAM = (
            12,
            Weapons.AIM_120C_AMRAAM___Active_Radar_AAM,
        )
        IrisT = (12, WeaponsEF2000.IrisT)
        CATM_2000_Captive_AIM_2000_IRIS_T = (
            12,
            WeaponsEF2000.CATM_2000_Captive_AIM_2000_IRIS_T,
        )
        Flight_Profile_Recorder_Pod__FPR_ = (
            12,
            WeaponsEF2000.Flight_Profile_Recorder_Pod__FPR_,
        )
        AIM_132_ASRAAM = (12, WeaponsEF2000.AIM_132_ASRAAM)
        AIM_9M_Sidewinder_IR_AAM = (12, Weapons.AIM_9M_Sidewinder_IR_AAM)
        MBDA_Meteor = (12, WeaponsEF2000.MBDA_Meteor)
        AIM_120B_AMRAAM___Active_Radar_AAM = (
            12,
            Weapons.AIM_120B_AMRAAM___Active_Radar_AAM,
        )
        No_launcher = (12, WeaponsEF2000.No_launcher)

    class Pylon13:
        IrisT = (13, WeaponsEF2000.IrisT)
        Flight_Profile_Recorder_Pod__FPR_ = (
            13,
            WeaponsEF2000.Flight_Profile_Recorder_Pod__FPR_,
        )
        CATM_2000_Captive_AIM_2000_IRIS_T = (
            13,
            WeaponsEF2000.CATM_2000_Captive_AIM_2000_IRIS_T,
        )
        AIM_132_ASRAAM = (13, WeaponsEF2000.AIM_132_ASRAAM)
        AIM_9M_Sidewinder_IR_AAM = (13, Weapons.AIM_9M_Sidewinder_IR_AAM)
        Smokewinder___red = (13, Weapons.Smokewinder___red)
        Smokewinder___green = (13, Weapons.Smokewinder___green)
        Smokewinder___blue = (13, Weapons.Smokewinder___blue)
        Smokewinder___white = (13, Weapons.Smokewinder___white)
        Smokewinder___yellow = (13, Weapons.Smokewinder___yellow)
        Smokewinder___orange = (13, Weapons.Smokewinder___orange)

    class Pylon14:
        Mauser_Bk27_27mm_150rnd = (14, WeaponsEF2000.Mauser_Bk27_27mm_150rnd)
        Mauser_Bk27_27mm_135rnd = (14, WeaponsEF2000.Mauser_Bk27_27mm_135rnd)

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
        task.SEAD,
        task.RunwayAttack,
        task.AntishipStrike,
    ]
    task_default = task.CAP
