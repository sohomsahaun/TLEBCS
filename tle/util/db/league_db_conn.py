import time
import sqlite3

# - contestant
# - id
# - university : take from uni role, None if not set

# - league
# - id : auto inc
# - type : BPL, BCL, UCL ..
# - season : which season
# - season_start_time
# - season_end_time

# - contest
# - id : auto inc
# - contest_real_id : (e.g.  392343 for  https://vjudge.net/contest/392343)
# - type : Codeforces, SSC, CC, IUPC
# - timestamp : contest time


# - contest_result
# - id : auto inc
# - contestant_id: foreign key from contestant table
# - contest_id: foreign key from contest table
# - rank
# - point

class LeagueDBConn:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self.c = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        self.c.execute('''CREATE TABLE IF NOT EXISTS contestant
             (id integer primary key, university text)''')
        self.c.execute('''CREATE TABLE IF NOT EXISTS league
             (id integer primary key, type text, season integer, season_start_time integer, season_end_time integer)''')
        self.c.execute('''CREATE TABLE IF NOT EXISTS contest
             (id integer primary key, contest_real_id integer, type text, timestamp integer)''')
        self.c.execute('''CREATE TABLE IF NOT EXISTS contest_result (
            id integer primary key, 
            contestant_id integer,
            contest_id integer, 
            rank integer, 
            point integer,
            foreign key(contestant_id) references contestant(id),
            foreign key(contest_id) references contest(id)
        )
        ''')
        self.conn.commit()
        
    def add_contestant(self, contestant_id, university):
        self.c.execute('INSERT OR REPLACE INTO contestant (id, university) VALUES (?, ?)', (contestant_id, university))
        
    def start_new_league(self, league_type, season):
        self.c.execute('SELECT MAX(id) FROM league WHERE type = ?', (league_type,))
        last_league_id = self.c.fetchone()[0]
        if last_league_id:
            self.c.execute('UPDATE league SET season_end_time = ? WHERE id = ?', (int(time.time()), last_league_id))
        
        season_start_time = int(time.time())
        self.c.execute('INSERT INTO league (type, season, season_start_time) VALUES (?, ?, ?)', (league_type, season, season_start_time))
        self.conn.commit()
    
    def get_season(self, league_type):
        self.c.execute('SELECT MAX(season) FROM league WHERE type = ?', (league_type,))
        season = self.c.fetchone()[0]
        if season is None:
            season = 0
        return season
    
    def add_contest(self, contest_real_id, contest_type):
        timestamp = int(time.time())
        self.c.execute('SELECT id FROM contest WHERE contest_real_id = ? AND type = ?', (contest_real_id, contest_type))
        res = self.c.fetchone()
        contest_id = res[0] if res else None
        if contest_id is not None:
            self.c.execute('DELETE FROM contest_result WHERE contest_id = ?', (contest_id,))
            self.c.execute('DELETE FROM contest WHERE id = ?', (contest_id,))
        
        self.c.execute('INSERT INTO contest (contest_real_id, type, timestamp) VALUES (?, ?, ?)', (contest_real_id, contest_type, timestamp))
        self.c.execute('SELECT id FROM contest WHERE contest_real_id = ? AND type = ?', (contest_real_id, contest_type))
        contest_id = self.c.fetchone()[0]
        self.conn.commit()
        return contest_id
        
    def add_contest_result(self, contestant_id, contest_id, rank, point):
        self.c.execute('INSERT INTO contest_result (contestant_id, contest_id, rank, point) VALUES (?, ?, ?, ?)', (contestant_id, contest_id, rank, point))
        self.conn.commit()
        
    def get_season_results(self, season, league_type):
        self.c.execute('SELECT id FROM league WHERE season = ? AND type = ?', (season, league_type))
        league_id = self.c.fetchone()[0]
        # get start and end time of the season
        self.c.execute('SELECT season_start_time, season_end_time FROM league WHERE id = ?', (league_id,))
        start_time, end_time = self.c.fetchone()
        if end_time is None:
            end_time = int(time.time())
        
        self.c.execute('SELECT id FROM contest WHERE timestamp >= ? AND timestamp <= ?', (start_time, end_time))
        contest_ids = self.c.fetchall()
        contest_ids = [x[0] for x in contest_ids]
        self.c.execute('SELECT contestant_id, SUM(point) FROM contest_result WHERE contest_id IN ({0}) GROUP BY contestant_id'.format(','.join('?' * len(contest_ids))), contest_ids)
        results = self.c.fetchall()
        results = [(x[0], x[1]) for x in results]
        return results
    
    def get_contestant_university(self, contestant_id):
        self.c.execute('SELECT university FROM contestant WHERE id = ?', (contestant_id,))
        res = self.c.fetchone()
        university = res[0] if res else None
        return university
    
    def get_contestant_results(self, contestant_id):
        self.c.execute('SELECT contest_id, rank, point FROM contest_result WHERE contestant_id = ?', (contestant_id,))
        results = self.c.fetchall()
        return results