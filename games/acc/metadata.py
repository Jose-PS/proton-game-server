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
        "enums": {
            "sessionType": [{"value": value, "label": label, "code": code} for value, label, code in _SESSION_TYPES]
        },
        "limits": {key: {"min": low, "max": high} for key, (low, high) in LIMITS.items()},
        "defaults": load_defaults()["form"],
    }
