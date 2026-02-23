import sqlite3
import json
from collections import Counter

def exhaustive_check(task_id):
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = ?", (task_id,))
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Task {task_id} exhaustive check ({len(data)} items):")
        
        counts = Counter([(lead.get('empresa') or lead.get('Empresa'), lead.get('telefone') or lead.get('Telefone')) for lead in data])
        
        for (name, tel), count in counts.items():
            print(f"Count: {count} | Name: {name} | Tel: {tel}")
    else:
        print(f"Task {task_id} not found.")

if __name__ == '__main__':
    exhaustive_check(11)
    print("\nNext checking Task 12:")
    exhaustive_check(12)
