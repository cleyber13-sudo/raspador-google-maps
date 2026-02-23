import sqlite3
import json

def check_recent_tasks():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, progress, status_message, payload, results FROM tasks ORDER BY id DESC LIMIT 5")
    rows = cursor.fetchall()
    conn.close()
    
    for row in rows:
        tid, t_type, status, progress, msg, payload, results = row
        print(f"ID: {tid} | Type: {t_type} | Status: {status} | Progress: {progress}% | Message: {msg}")
        if t_type == 'scrape':
            p = json.loads(payload)
            print(f"  Payload: Volume={p.get('volume')}, Nicho={p.get('nicho')}, Cidade={p.get('cidade')}")
            res = json.loads(results) if results else []
            print(f"  Results Count: {len(res)}")
        if t_type == 'enrich':
            res = json.loads(results) if results else []
            print(f"  Enriched Count: {len(res)}")

if __name__ == '__main__':
    check_recent_tasks()
