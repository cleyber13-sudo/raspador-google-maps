import sqlite3
import json
from collections import Counter

def check_task_duplicates():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, results FROM tasks ORDER BY id DESC LIMIT 1")
    row = cursor.fetchone()
    conn.close()
    
    if row:
        task_id, t_type, results = row
        print(f"Task ID: {task_id}")
        print(f"Type: {t_type}")
        if results:
            data = json.loads(results)
            print(f"Number of results: {len(data)}")
            
            # Count occurrences by (empresa, telefone)
            counter = Counter([(lead.get('empresa'), lead.get('telefone')) for lead in data])
            duplicates = {k: v for k, v in counter.items() if v > 1}
            
            if duplicates:
                print("\nDuplicates found in task results:")
                for (name, tel), count in duplicates.items():
                    print(f"  - Count: {count} | Name: {name} | Tel: {tel}")
            else:
                print("\nNo duplicates found in this task's results payload.")
        else:
            print("No results found in database for this task.")
    else:
        print("No tasks found.")

if __name__ == '__main__':
    check_task_duplicates()
