import sqlite3
import os
from datetime import datetime

DB_PATH = 'database.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'employee',
            preferences TEXT DEFAULT '{}',
            leave_days TEXT DEFAULT '[]',
            email TEXT,
            phone TEXT
        )
    ''')
    
    # Try to add preferences column if migrating from older version
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN preferences TEXT DEFAULT '{}'")
    except sqlite3.OperationalError:
        pass # Column already exists
        
    # Try to add leave_days column if migrating from older version
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN leave_days TEXT DEFAULT '[]'")
    except sqlite3.OperationalError:
        pass # Column already exists
        
    # Try to add email and phone columns
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN email TEXT")
        cursor.execute("ALTER TABLE users ADD COLUMN phone TEXT")
    except sqlite3.OperationalError:
        pass

    # Try to add role column if missing
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'employee'")
    except sqlite3.OperationalError:
        pass
    
    # Try to add emp_id column
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN emp_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Try to add skill_level column
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN skill_level REAL DEFAULT 0.5")
    except sqlite3.OperationalError:
        pass
    
    # Try to add is_active column
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN is_active INTEGER DEFAULT 1")
    except sqlite3.OperationalError:
        pass
    
    # Try to add created_at column
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN created_at TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Try to add updated_at column
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN updated_at TEXT")
    except sqlite3.OperationalError:
        pass
    
    # New columns for advanced HR and AI tracking
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN salary REAL DEFAULT 0.0")
    except sqlite3.OperationalError:
        pass
        
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN skills TEXT DEFAULT '[]'")
    except sqlite3.OperationalError:
        pass
        
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN behavior_patterns TEXT DEFAULT '{}'")
    except sqlite3.OperationalError:
        pass
        
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN is_available INTEGER DEFAULT 1")
    except sqlite3.OperationalError:
        pass
    
    # Create schedules table if it doesn't exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            date TEXT,
            shift_index INTEGER,
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id)
        )
    ''')
    
    # Create leave_requests table if it doesn't exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            date TEXT,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            approved_by INTEGER,
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id),
            FOREIGN KEY (approved_by) REFERENCES users (id)
        )
    ''')
    
    # Create departments table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT,
            min_staff_per_shift INTEGER DEFAULT 1,
            max_staff_per_shift INTEGER DEFAULT 10,
            created_at TEXT,
            updated_at TEXT
        )
    ''')
    
    # Create employee_departments table (many-to-many relationship)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS employee_departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            department_id INTEGER,
            role_in_department TEXT DEFAULT 'staff',
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id),
            FOREIGN KEY (department_id) REFERENCES departments (id),
            UNIQUE(employee_id, department_id)
        )
    ''')
    
    # Create attendance table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            date TEXT,
            shift_index INTEGER,
            check_in_time TEXT,
            check_out_time TEXT,
            break_duration INTEGER DEFAULT 0,
            overtime_hours REAL DEFAULT 0,
            status TEXT DEFAULT 'present',
            notes TEXT,
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id)
        )
    ''')
    
    # Create overtime table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS overtime (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            date TEXT,
            shift_index INTEGER,
            hours REAL,
            reason TEXT,
            approved_by INTEGER,
            status TEXT DEFAULT 'pending',
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id),
            FOREIGN KEY (approved_by) REFERENCES users (id)
        )
    ''')
    
    # Create schedule_versions table for approval workflow
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS schedule_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version_name TEXT,
            schedule_data TEXT,
            status TEXT DEFAULT 'draft',
            created_by INTEGER,
            approved_by INTEGER,
            created_at TEXT,
            approved_at TEXT,
            FOREIGN KEY (created_by) REFERENCES users (id),
            FOREIGN KEY (approved_by) REFERENCES users (id)
        )
    ''')
    
    # Create notifications table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT,
            message TEXT,
            type TEXT DEFAULT 'info',
            is_read INTEGER DEFAULT 0,
            created_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Create audit_logs table for security
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            table_name TEXT,
            record_id INTEGER,
            old_values TEXT,
            new_values TEXT,
            ip_address TEXT,
            created_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    # Create work_rules table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS work_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_name TEXT,
            rule_type TEXT,
            rule_value TEXT,
            department_id INTEGER,
            is_active INTEGER DEFAULT 1,
            created_at TEXT,
            FOREIGN KEY (department_id) REFERENCES departments (id)
        )
    ''')
    
    # Create shift_settings table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS shift_settings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shift_type TEXT,
            start_time TEXT,
            end_time TEXT,
            break_duration INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )
    ''')
    
    # Create RescheduleLogs table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reschedule_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            schedule_id INTEGER,
            action TEXT,
            reason TEXT,
            impact_score REAL,
            created_at TEXT,
            FOREIGN KEY (schedule_id) REFERENCES schedules (id)
        )
    ''')
    
    # Create PerformanceScores table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS performance_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            reliability_score REAL,
            efficiency_score REAL,
            compatibility_score REAL,
            calculation_date TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id)
        )
    ''')
    
    # Create Alerts table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT,
            message TEXT,
            severity TEXT,
            is_resolved INTEGER DEFAULT 0,
            created_at TEXT
        )
    ''')
    
    # Create BackupAssignments table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS backup_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            shift_index INTEGER,
            employee_id INTEGER,
            backup_employee_id INTEGER,
            status TEXT DEFAULT 'active',
            created_at TEXT,
            FOREIGN KEY (employee_id) REFERENCES users (id),
            FOREIGN KEY (backup_employee_id) REFERENCES users (id)
        )
    ''')

    # Create events table for detection
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS system_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT,
            description TEXT,
            status TEXT DEFAULT 'pending',
            created_at TEXT
        )
    ''')
    
    conn.commit()
    
    # Ensure default admin exists
    cursor.execute('SELECT COUNT(*) FROM users')
    count = cursor.fetchone()[0]
    if count == 0:
        from werkzeug.security import generate_password_hash
        admin_pass = generate_password_hash('password')
        cursor.execute('''
            INSERT INTO users (username, password, role, email, phone, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', ('admin', admin_pass, 'admin', 'admin@example.com', '0000000000', 1, datetime.now().isoformat()))
        conn.commit()
        print("Default admin created: admin/password")
        
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn
