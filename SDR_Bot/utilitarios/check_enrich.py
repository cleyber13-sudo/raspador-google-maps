import sqlite3
import json

def check_enrich_tasks():
    conn = sqlite3.connect('tasks.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, progress, status_message, error FROM tasks WHERE type = 'enrich' ORDER BY id DESC LIMIT 5")
    rows = cursor.fetchall()
    conn.close()
    
    if rows:
        print("Recent Enrichment Tasks:")
        for row in rows:
            print(f"ID: {row[0]} | Status: {row[2]} | Progress: {row[3]}% | Message: {row[4]}")
            if row[5]:
                print(f"  Error: {row[5]}")
    else:
        print("No enrichment tasks found.")

if __name__ == '__main__':
    check_enrich_tasks()
