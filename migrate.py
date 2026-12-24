import sqlite3

DB_PATH = "instance/smarteval.db"

def add_column(cur, table, col, coltype):
    # check if column exists
    cur.execute(f"PRAGMA table_info({table})")
    cols = [row[1] for row in cur.fetchall()]
    if col in cols:
        print(f"OK: {table}.{col} already exists")
        return
    cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {coltype}")
    print(f"ADDED: {table}.{col} ({coltype})")

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

add_column(cur, "projects", "judge_pending_id", "INTEGER")
add_column(cur, "projects", "judge_accept_token", "VARCHAR(100)")
add_column(cur, "projects", "judge_status", "VARCHAR(20) DEFAULT 'none'")

conn.commit()
conn.close()
print("Migration complete.")
