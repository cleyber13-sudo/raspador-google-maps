import sqlite3
import json

def check_task_11():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT results FROM tasks WHERE id = 11")
    row = cursor.fetchone()
    conn.close()
    
    if row and row[0]:
        data = json.loads(row[0])
        print(f"Task 11 results ({len(data)} items):")
        for i, lead in enumerate(data):
            name = lead.get('empresa') or lead.get('Empresa')
            tel = lead.get('telefone') or lead.get('Telefone')
            print(f"{i+1}. Name: {name} | Tel: {tel}")
    else:
        print("Task 11 not found.")

if __name__ == '__main__':
    check_task_11()
