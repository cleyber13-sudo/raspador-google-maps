import sqlite3
import json

def dump_tasks():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, results FROM tasks WHERE id IN (11, 12)")
    rows = cursor.fetchall()
    conn.close()
    
    with open('tasks_dump.json', 'w', encoding='utf-8') as f:
        data = {str(row[0]): {"type": row[1], "results": json.loads(row[2]) if row[2] else []} for row in rows}
        json.dump(data, f, indent=2, ensure_ascii=False)
    print("Dumped tasks 11 and 12 to tasks_dump.json")

if __name__ == '__main__':
    dump_tasks()
