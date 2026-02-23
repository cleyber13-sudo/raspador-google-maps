import sqlite3
import json

def list_last_tasks():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, results FROM tasks ORDER BY id DESC LIMIT 3")
    rows = cursor.fetchall()
    conn.close()
    
    for row in rows:
        task_id, t_type, status, results = row
        print(f"\n--- Task ID: {task_id} | Type: {t_type} | Status: {status} ---")
        if results:
            data = json.loads(results)
            print(f"Number of leads: {len(data)}")
            if data:
                print("Leads (first 2):")
                for lead in data[:2]:
                    # Handle both capitalized and lowercase keys
                    name = lead.get('empresa') or lead.get('Empresa')
                    tel = lead.get('telefone') or lead.get('Telefone')
                    print(f"  - Name: {name} | Tel: {tel}")
        else:
            print("No results.")

if __name__ == '__main__':
    list_last_tasks()
