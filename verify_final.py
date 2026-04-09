import sys
import os
import json

# Add the project dir to path to import app
sys.path.append(os.getcwd())

from app import notify_leadership_stakeholders, get_db_connection
from database import init_db

def verify():
    print("Initializing DB...")
    init_db()
    
    # Check if HR and Supervisor exist
    conn = get_db_connection()
    hr = conn.execute("SELECT * FROM users WHERE role = 'hr'").fetchone()
    supervisor = conn.execute("SELECT * FROM users WHERE role = 'supervisor'").fetchone()
    conn.close()
    
    if not hr or not supervisor:
        print("Missing HR or Supervisor. Running setup_initial_data...")
        from setup_initial_data import setup_initial_data
        setup_initial_data()
    
    print("\n[TEST] Triggering Leadership Notification...")
    notify_leadership_stakeholders("Security Alert", "A forced login attempt was detected on the main server.")
    
    print("\n[TEST] Verifying persistence in database...")
    conn = get_db_connection()
    logs = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 2").fetchall()
    conn.close()
    
    for log in logs:
        print(f"Log in DB: [{log['type'].upper()}] {log['title']}: {log['message']}")

if __name__ == "__main__":
    verify()
