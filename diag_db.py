
import sqlite3
import os
import sys

DB_PATH = 'database.db'

def check_db():
    if not os.path.exists(DB_PATH):
        print(f"Error: {DB_PATH} not found.")
        return
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check users table
    try:
        cursor.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in cursor.fetchall()]
        print(f"Users columns: {columns}")
        
        required = ['email', 'phone', 'role', 'salary', 'skills', 'behavior_patterns']
        missing = [c for c in required if c not in columns]
        if missing:
            print(f"Missing columns in users: {missing}")
        else:
            print("All required columns in users exist.")
            
    except Exception as e:
        print(f"Error checking users table: {e}")
    
    # Check other tables
    tables = ['notifications', 'audit_logs', 'employee_departments', 'departments']
    for table in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            print(f"Table {table} has {count} rows.")
        except Exception as e:
            print(f"Error checking table {table}: {e}")
            
    conn.close()

if __name__ == "__main__":
    print("--- Diagnostic Check ---")
    check_db()
