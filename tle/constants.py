import os

DATA_DIR = "data"
LOGS_DIR = "logs"

ASSETS_DIR = os.path.join(DATA_DIR, "assets")
DB_DIR = os.path.join(DATA_DIR, "db")
MISC_DIR = os.path.join(DATA_DIR, "misc")
TEMP_DIR = os.path.join(DATA_DIR, "temp")

USER_DB_FILE_PATH = os.path.join(DB_DIR, "user.db")
CACHE_DB_FILE_PATH = os.path.join(DB_DIR, "cache.db")
VJUDGE_DB_FILE_PATH = os.path.join(DB_DIR, "vjudge.db")
XP_DB_FILE_PATH = os.path.join(DB_DIR, "xp.db")
LEAGUE_DB_FILE_PATH = os.path.join(DB_DIR, "league.db")

FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")

NOTO_SANS_CJK_BOLD_FONT_PATH = os.path.join(FONTS_DIR, "NotoSansCJK-Bold.ttc")
NOTO_SANS_CJK_REGULAR_FONT_PATH = os.path.join(FONTS_DIR, "NotoSansCJK-Regular.ttc")

CONTEST_WRITERS_JSON_FILE_PATH = os.path.join(MISC_DIR, "contest_writers.json")

LOG_FILE_PATH = os.path.join(LOGS_DIR, "tle.log")

ALL_DIRS = (
    attrib_value
    for attrib_name, attrib_value in list(globals().items())
    if attrib_name.endswith("DIR")
)

ALLOW_DUEL_SELF_REGISTER = False

TLE_ADMIN = os.environ.get("TLE_ADMIN", "Admin")
TLE_MODERATOR = os.environ.get("TLE_MODERATOR", "Moderator")


# REMIND -- start
CONTESTS_DB_FILE_PATH = os.path.join(DB_DIR, "contests.json")
GUILD_SETTINGS_MAP_PATH = os.path.join(DB_DIR, "guild_settings.json")
REMIND_MODERATOR_ROLE = os.environ.get("TLE_MODERATOR", "Moderator")

ALLOWED_ROLES = [
    "SUST",
    "BUET",
    "DU",
    "NUB",
    "DIIT",
    "NU",
    "EU",
    "DUET",
    "SUB",
    "PCIU",
    "BUBT",
    "BAIUST",
    "NEU",
    "IST",
    "BAUST",
    "RMSTU",
    "VIP",
    "MEC",
    "PUC",
    "JKKNIU",
    "CityU",
    "PSTU",
    "ULAB",
    "EDU",
    "SPI",
    "NUBTK",
    "IUBAT",
    "UIU",
    "IU",
    "IIUC",
    "BOU",
    "IUK",
    "JUST",
    "MBSTU",
    "HSTU",
    "SEU",
    "SEC",
    "MIST",
    "UAP",
    "LU",
    "SIU",
    "BRACU",
    "IUT",
    "JU",
    "MU",
    "RUET",
    "KUET",
    "CUET",
    "JnU",
    "IOI",
    "NSU",
    "AIUB",
    "CU",
    "RU",
    "KU",
    "CoU",
    "BUP",
    "BRU",
    "BSMRSTU",
    "NSTU",
    "BU",
    "AUST",
    "DIU",
    "IUB",
    "EWU",
    "GUB",
    "PUST",
    "REC",
    "SFMU",
    "SU",
    "CUB",
    "SBPGC",
    "ISTT",
    "ISU",
    "KIIT",
    "NUBT",
    "PU",
    "VU",
    "DCC",
    "BCPSC",
    "UITS",
    "BRUR",
    "BAUET",
    "BSMRUK",
    "UU",
    "SHU",
    "CCNUST",
    "CIU",
    "JSNU",
    "BAU",
    "BSFMSTU",
    "BDU",
]
