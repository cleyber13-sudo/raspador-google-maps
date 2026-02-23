import sqlite3
import json

DB_PATH = "tasks.db"

def check_errors():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT id, type, status, error, status_message FROM tasks WHERE error IS NOT NULL ORDER BY id DESC LIMIT 5")
    rows = cursor.fetchall()
    conn.close()
    
    print("--- Últimos Erros no Banco de Dados ---")
    for row in rows:
        print(f"ID: {row['id']} | Tipo: {row['type']} | Status: {row['status']}")
        print(f"Mensagem: {row['status_message']}")
        print(f"Erro: {row['error']}")
        print("-" * 30)

if __name__ == '__main__':
    check_errors()
