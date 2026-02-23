import sqlite3
import json

def check_last_enrich_results():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE type = 'enrich' AND status = 'completed' ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Number of enriched leads: {len(data)}")
        if data:
            print("Sample enriched lead:")
            print(json.dumps(data[0], indent=2))
    else:
        print("No results found for the last enrichment task.")

if __name__ == '__main__':
    check_last_enrich_results()
