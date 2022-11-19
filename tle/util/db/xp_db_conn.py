import sqlite3

class XPDbConn:
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.create_table()
        
    def create_table(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            level INTEGER
        )
        """)
        self.conn.commit()
    
    # add or update
    def add_user(self, id, level):
        self.cursor.execute("""
        INSERT OR REPLACE INTO users (id, level)
        VALUES (?, ?)
        """, (id, level))
        self.conn.commit()
        
    def get_level(self, id):
        self.cursor.execute("""
        SELECT level FROM users
        WHERE id = ?
        """, (id,))
        res = self.cursor.fetchone()
        return res[0] if res else 1
    
    def get_all_users(self):
        self.cursor.execute("""
        SELECT id, level FROM users
        """)
        return self.cursor.fetchall()