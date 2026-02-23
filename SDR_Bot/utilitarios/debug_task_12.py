import sqlite3
import json

def print_full_results(task_id):
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Task {task_id} results ({len(data)} items):")
        for i, lead in enumerate(data):
            print(f"{i+1}. Empresa: {lead.get('empresa')} | Tel: {lead.get('telefone')}")
    else:
        print(f"No results for task {task_id}")

if __name__ == '__main__':
    print_full_results(12)
