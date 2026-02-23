import sqlite3
import json

def check_payload():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, payload FROM tasks ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if row:
        task_id, payload = row
        print(f"Task ID: {task_id}")
        if payload:
            print(json.dumps(json.loads(payload), indent=2))
        else:
            print("No payload found.")
    else:
        print("No tasks found.")

if __name__ == '__main__':
    check_payload()
