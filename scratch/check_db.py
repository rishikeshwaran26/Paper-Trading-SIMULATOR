import sqlite3

conn = sqlite3.connect('data/band_studies.db')
rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
print("Tables:", [r[0] for r in rows])

# Grab schema for band_touches if it exists
for r in rows:
    if 'band' in r[0].lower() or 'touch' in r[0].lower():
        cols = conn.execute(f"PRAGMA table_info({r[0]})").fetchall()
        print(f"\n{r[0]} columns:", [c[1] for c in cols])
