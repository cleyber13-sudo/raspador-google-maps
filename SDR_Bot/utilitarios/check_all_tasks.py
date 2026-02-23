import sqlite3
import json

def list_all_tasks():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, created_at, results FROM tasks ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    
    print("Task History:")
    for row in rows:
        task_id, t_type, status, created_at, results = row
        count = len(json.loads(results)) if results else 0
        print(f"ID: {task_id} | Type: {t_type:7} | Status: {status:10} | Created: {created_at} | Count: {count}")

if __name__ == '__main__':
    list_all_tasks()
