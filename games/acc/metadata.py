"""Static ACC catalogue (tracks, car groups, enums) and form limits, from the Server Admin Handbook 1.10.2."""

from __future__ import annotations

import json
from pathlib import Path

DEFAULTS_PATH = Path(__file__).resolve().parent / "config" / "defaults.json"

# (server id, display name, DLC, unique pit boxes, private server slots)
_TRACKS = (
    ("monza", "Monza", False, 29, 60),
    ("zolder", "Zolder", False, 34, 50),
    ("brands_hatch", "Brands Hatch", False, 32, 50),
    ("silverstone", "Silverstone", False, 36, 60),
    ("paul_ricard", "Paul Ricard", False, 33, 80),
    ("misano", "Misano", False, 30, 50),
    ("spa", "Spa-Francorchamps", False, 82, 82),
    ("nurburgring", "Nürburgring", False, 30, 50),
    ("barcelona", "Barcelona", False, 29, 50),
    ("hungaroring", "Hungaroring", False, 27, 50),
    ("zandvoort", "Zandvoort", False, 25, 50),
    ("kyalami", "Kyalami", True, 40, 50),
    ("mount_panorama", "Mount Panorama", True, 36, 50),
    ("suzuka", "Suzuka", True, 51, 105),
    ("laguna_seca", "Laguna Seca", True, 30, 50),
    ("imola", "Imola", False, 30, 50),
    ("oulton_park", "Oulton Park", True, 28, 50),
    ("donington", "Donington Park", True, 37, 50),
    ("snetterton", "Snetterton", True, 26, 50),
    ("cota", "Circuit of the Americas", True, 30, 70),
    ("indianapolis", "Indianapolis", True, 30, 60),
    ("watkins_glen", "Watkins Glen", True, 30, 60),
    ("valencia", "Valencia", False, 29, 50),
    ("nurburgring_24h", "Nürburgring 24h", True, 50, 110),
)

_CAR_GROUPS = (
    ("GT3", "GT3", False),
    ("GT4", "GT4", True),
    ("GT2", "GT2", True),
    ("GTC", "Cup (Porsche Cup, Lamborghini ST, Ferrari CHL)", True),
    ("TCX", "TCX (BMW M2)", True),
    ("FreeForAll", "Free for all", False),
)

# (carModel id, display name, car group, DLC)
_CARS = (
    (0, "Porsche 991 GT3 R", "GT3", False),
    (1, "Mercedes-AMG GT3", "GT3", False),
    (2, "Ferrari 488 GT3", "GT3", False),
    (3, "Audi R8 LMS", "GT3", False),
    (4, "Lamborghini Huracan GT3", "GT3", False),
    (5, "McLaren 650S GT3", "GT3", False),
    (6, "Nissan GT-R Nismo GT3 2018", "GT3", False),
    (7, "BMW M6 GT3", "GT3", False),
    (8, "Bentley Continental GT3 2018", "GT3", False),
    (9, "Porsche 991 II GT3 Cup", "GTC", True),
    (10, "Nissan GT-R Nismo GT3 2017", "GT3", False),
    (11, "Bentley Continental GT3 2016", "GT3", False),
    (12, "Aston Martin V12 Vantage GT3", "GT3", False),
    (13, "Lamborghini Gallardo R-EX", "GT3", False),
    (14, "Jaguar G3", "GT3", False),
    (15, "Lexus RC F GT3", "GT3", False),
    (16, "Lamborghini Huracan Evo (2019)", "GT3", True),
    (17, "Honda NSX GT3", "GT3", False),
    (18, "Lamborghini Huracan Super Trofeo", "GTC", True),
    (19, "Audi R8 LMS Evo (2019)", "GT3", True),
    (20, "AMR V8 Vantage (2019)", "GT3", True),
    (21, "Honda NSX GT3 Evo (2019)", "GT3", True),
    (22, "McLaren 720S GT3 (2019)", "GT3", True),
    (23, "Porsche 911 II GT3 R (2019)", "GT3", True),
    (24, "Ferrari 488 GT3 Evo 2020", "GT3", False),
    (25, "Mercedes-AMG GT3 2020", "GT3", False),
    (26, "Ferrari 488 Challenge Evo", "GTC", True),
    (27, "BMW M2 CS Racing", "TCX", True),
    (28, "Porsche 911 GT3 Cup (Type 992)", "GTC", True),
    (29, "Lamborghini Huracan Super Trofeo EVO2", "GTC", True),
    (30, "BMW M4 GT3", "GT3", True),
    (31, "Audi R8 LMS GT3 Evo II", "GT3", True),
    (32, "Ferrari 296 GT3", "GT3", True),
    (33, "Lamborghini Huracan GT3 Evo2", "GT3", True),
    (34, "Porsche 992 GT3 R", "GT3", True),
    (35, "McLaren 720S GT3 Evo 2023", "GT3", True),
    (36, "Ford Mustang GT3", "GT3", True),
    (50, "Alpine A110 GT4", "GT4", True),
    (51, "AMR V8 Vantage GT4", "GT4", True),
    (52, "Audi R8 LMS GT4", "GT4", True),
    (53, "BMW M4 GT4", "GT4", True),
    (55, "Chevrolet Camaro GT4", "GT4", True),
    (56, "Ginetta G55 GT4", "GT4", True),
    (57, "KTM X-Bow GT4", "GT4", True),
    (58, "Maserati MC GT4", "GT4", True),
    (59, "McLaren 570S GT4", "GT4", True),
    (60, "Mercedes-AMG GT4", "GT4", True),
    (61, "Porsche 718 Cayman GT4", "GT4", True),
    (80, "Audi R8 LMS GT2", "GT2", True),
    (82, "KTM XBOW GT2", "GT2", True),
    (83, "Maserati MC20 GT2", "GT2", True),
    (84, "Mercedes-AMG GT2", "GT2", True),
    (85, "Porsche 911 GT2 RS CS Evo", "GT2", True),
    (86, "Porsche 935", "GT2", True),
)

_SESSION_TYPES = (
    ("P", "Practice", 0),
    ("Q", "Qualifying", 4),
    ("R", "Race", 10),
)

TRACK_IDS = tuple(track[0] for track in _TRACKS)
CAR_GROUP_IDS = tuple(group[0] for group in _CAR_GROUPS)
SESSION_TYPE_IDS = tuple(session[0] for session in _SESSION_TYPES)
LIMITS = {
    "maxCarSlots": (1, 110),
    "ambientTemp": (0, 50),
    "cloudLevel": (0.0, 1.0),
    "rain": (0.0, 1.0),
    "weatherRandomness": (0, 7),
    "preRaceWaitingTimeSeconds": (30, 3600),
    "sessionOverTimeSeconds": (10, 3600),
    "hourOfDay": (0, 23),
    "dayOfWeekend": (1, 3),
    "timeMultiplier": (0, 24),
    "sessionDurationMinutes": (1, 1440),
    "sessions": (1, 10),
}


def load_defaults() -> dict:
    return json.loads(DEFAULTS_PATH.read_text(encoding="utf-8"))


def build_metadata() -> dict:
    return {
        "tracks": [
            {"id": track_id, "name": name, "dlc": dlc, "pit_boxes": pit_boxes, "max_slots": max_slots}
            for track_id, name, dlc, pit_boxes, max_slots in _TRACKS
        ],
        "carGroups": [{"id": group_id, "name": name, "dlc": dlc} for group_id, name, dlc in _CAR_GROUPS],
        "cars": [
            {"id": car_id, "name": name, "carGroup": car_group, "dlc": dlc} for car_id, name, car_group, dlc in _CARS
        ],
        "enums": {
            "sessionType": [{"value": value, "label": label, "code": code} for value, label, code in _SESSION_TYPES]
        },
        "limits": {key: {"min": low, "max": high} for key, (low, high) in LIMITS.items()},
        "defaults": load_defaults()["form"],
    }
