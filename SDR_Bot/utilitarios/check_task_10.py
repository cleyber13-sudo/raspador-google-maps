import sqlite3
import json

def check_task_10_payload():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT payload FROM tasks WHERE id = 10")
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        payload = json.loads(row[0])
        print(f"Task 10 Payload:")
        print(json.dumps(payload, indent=2))
        leads = payload.get('leads', [])
        print(f"Number of leads to enrich: {len(leads)}")
    else:
        print("Task 10 not found or no payload.")

if __name__ == '__main__':
    check_task_10_payload()
