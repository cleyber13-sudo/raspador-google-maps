import sqlite3
import json

def check_results(task_id):
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Task {task_id} has {len(data)} results.")
        for idx, lead in enumerate(data):
            print(f"Lead {idx+1}: Empresa='{lead.get('empresa')}', Cidade='{lead.get('cidade')}', Tel='{lead.get('telefone')}'")
    else:
        print(f"Task {task_id} not found or has no results.")

if __name__ == '__main__':
    check_results(7)
