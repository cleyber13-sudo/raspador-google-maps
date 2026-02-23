import sqlite3, json, sys

DB_PATH = "tasks.db"

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cur = conn.cursor()
cur.execute("SELECT id, type, status, status_message, error, results FROM tasks ORDER BY id DESC LIMIT 5")
for row in cur.fetchall():
    r = dict(row)
    results_preview = ''
    if r['results']:
        leads = json.loads(r['results'])
        if isinstance(leads, list):
            ig_links = [(l.get('empresa','?')[:30], l.get('instagram','?')) for l in leads[:15]]
            results_preview = ig_links
    print(f"ID={r['id']} type={r['type']} status={r['status']}")
    print(f"  msg: {r['status_message']}")
    print(f"  err: {r['error']}")
    if results_preview:
        for emp, ig in results_preview:
            print(f"    {emp:30s} -> {ig}")
    print()
conn.close()
