import sqlite3
import json

def check_last_task():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, results FROM tasks ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if row:
        task_id, t_type, status, results = row
        print(f"Task ID: {task_id}")
        print(f"Type: {t_type}")
        print(f"Status: {status}")
        if results:
            data = json.loads(results)
            print(f"Number of results: {len(data)}")
            if data:
                print("First result sample:")
                print(json.dumps(data[0], indent=2))
        else:
            print("No results found in database for this task.")
    else:
        print("No tasks found.")

if __name__ == '__main__':
    check_last_task()
