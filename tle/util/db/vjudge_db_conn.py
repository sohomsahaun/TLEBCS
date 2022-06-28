import sqlite3

class VjudgeDbConn:
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.create_table()
        
    def create_table(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            handle TEXT
        )
        """)
        self.conn.commit()
        
    def add_vjudge_user(self, id, handle):
        self.cursor.execute("""
        INSERT INTO users (id, handle)
        VALUES (?, ?)
        """, (id, handle))
        self.conn.commit()
        
    def get_vjudge_user(self, id):
        self.cursor.execute("""
        SELECT id, handle FROM users
        WHERE id = ?
        """, (id,))
        return self.cursor.fetchone()
        
    def get_vjudge_handle_from_id(self, id):
        self.cursor.execute("""
        SELECT handle FROM users
        WHERE id = ?
        """, (id,))
        res = self.cursor.fetchone()
        return res[0] if res else None
    
    def get_all_vjudge_users(self):
        self.cursor.execute("""
        SELECT id, handle FROM users
        """)
        return self.cursor.fetchall()
    
    def get_id_from_vjudge_handle(self, handle):
        self.cursor.execute("""
        SELECT id FROM users
        WHERE handle = ?
        """, (handle,))
        res = self.cursor.fetchone()
        return res[0] if res else None
    
    def remove_vjudge_user(self, id):
        self.cursor.execute("""
        DELETE FROM users
        WHERE id = ?
        """, (id,))
        self.conn.commit()