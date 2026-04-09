import sqlite3
import os

DB_PATH = 'database.db'

def check_db():
    if not os.path.exists(DB_PATH):
        print("Database file does not exist.")
        return

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("--- TABLES ---")
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    for table in tables:
        print(f"Table: {table['name']}")
        
    print("\n--- USERS ---")
    try:
        cursor.execute("SELECT id, username, role FROM users")
        users = cursor.fetchall()
        for user in users:
            print(f"ID: {user['id']}, Username: {user['username']}, Role: {user['role']}")
    except Exception as e:
        print(f"Error checking users: {e}")
        
    conn.close()

if __name__ == "__main__":
    check_db()
