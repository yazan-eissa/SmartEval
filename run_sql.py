import sqlite3

DB_PATH = r".\instance\smarteval.db"

def column_exists(cur, table, column):
    cur.execute(f"PRAGMA table_info({table});")
    cols = [row[1] for row in cur.fetchall()]  # row[1] = column name
    return column in cols

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

# Columns we want to ensure exist
needed = [
    ("evaluations", "total_score", "INTEGER DEFAULT 0"),
    ("evaluations", "feedback", "VARCHAR(500)")
]

for table, col, col_def in needed:
    if column_exists(cur, table, col):
        print(f"✅ {table}.{col} already exists — skipping")
    else:
        sql = f"ALTER TABLE {table} ADD COLUMN {col} {col_def};"
        cur.execute(sql)
        print(f"➕ Added {table}.{col}")

conn.commit()
conn.close()

print("✅ Done.")
