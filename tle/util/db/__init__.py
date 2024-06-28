from .cache_db_conn import *
from .user_db_conn import *
# from .vjudge_db_conn import *
# from .xp_db_conn import *
# from .league_db_conn import *
from .bcs_db_conn import XPDbConn, LeagueDBConn, VjudgeDbConn

# xp_db = tle.util.db.XPDbConn(tle.constants.XP_DB_FILE_PATH)
# vjudge_db = tle.util.db.VjudgeDbConn(tle.constants.VJUDGE_DB_FILE_PATH)
# league_db = tle.util.db.LeagueDBConn(tle.constants.LEAGUE_DB_FILE_PATH)
xp_db = XPDbConn()
vjudge_db = VjudgeDbConn()
league_db = LeagueDBConn()
league_db.dbfor = "BOT"