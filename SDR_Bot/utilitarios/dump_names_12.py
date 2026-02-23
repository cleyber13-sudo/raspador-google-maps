import sqlite3
import json

def dump_names(task_id):
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Task {task_id} Names:")
        for i, lead in enumerate(data):
            # Print everything to see if keys are inconsistent
            print(f"{i+1}. {json.dumps(lead, ensure_ascii=False)}")
    else:
        print("Task not found.")

if __name__ == '__main__':
    dump_names(12)
