#!/usr/bin/env python3
"""
Initial setup script for Shift Manager AI
Creates default departments and assigns users to departments
"""

import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash
from database import get_db_connection

def setup_initial_data():
    """Create initial departments and users for testing"""
    conn = get_db_connection()
    
    try:
        # Create default departments
        departments = [
            ('Operations', 'Core operations team', 3, 8),
            ('Customer Service', 'Customer support team', 2, 6),
            ('Technical Support', 'Technical helpdesk team', 2, 5),
            ('Management', 'Management and administrative team', 1, 3)
        ]
        
        print("Creating departments...")
        for name, desc, min_staff, max_staff in departments:
            try:
                conn.execute('''
                    INSERT INTO departments (name, description, min_staff_per_shift, max_staff_per_shift, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (name, desc, min_staff, max_staff, datetime.now().isoformat(), datetime.now().isoformat()))
                print(f"+ Created department: {name}")
            except sqlite3.IntegrityError:
                print(f"- Department {name} already exists")
        
        # Create test users with different roles if they don't exist
        users = [
            ('admin', 'admin123', 'admin', 'admin@company.com', '555-0001', 120000, '["Management", "Security", "IT"]', 0.9),
            ('hr_manager', 'hr123', 'hr', 'hr@company.com', '555-0002', 85000, '["Recruitment", "Payroll", "Conflict Resolution"]', 0.8),
            ('ops_supervisor', 'sup123', 'supervisor', 'supervisor@company.com', '555-0003', 75000, '["Operations", "Logistics", "Scheduling"]', 0.85),
            ('john_employee', 'emp123', 'employee', 'john@company.com', '555-0004', 55000, '["Machinery", "Safety", "Lifting"]', 0.7),
            ('jane_employee', 'emp123', 'employee', 'jane@company.com', '555-0005', 52000, '["Communication", "Billing", "Data Entry"]', 0.75),
            ('mike_employee', 'emp123', 'employee', 'mike@company.com', '555-0006', 58000, '["Hardware", "Networking", "Troubleshooting"]', 0.8)
        ]
        
        print("\nCreating users...")
        user_ids = {}
        for username, password, role, email, phone, salary, skills, skill_level in users:
            try:
                hashed_password = generate_password_hash(password)
                cursor = conn.execute('''
                    INSERT INTO users (username, password, role, email, phone, salary, skills, skill_level, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (username, hashed_password, role, email, phone, salary, skills, skill_level, datetime.now().isoformat(), datetime.now().isoformat()))
                user_ids[username] = cursor.lastrowid
                print(f"+ Created user: {username} ({role})")
            except sqlite3.IntegrityError:
                # User already exists, get their ID
                existing = conn.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
                user_ids[username] = existing['id']
                print(f"- User {username} already exists")
        
        # Get department IDs
        dept_cursor = conn.execute('SELECT id, name FROM departments').fetchall()
        dept_ids = {row['name']: row['id'] for row in dept_cursor}
        
        # Assign users to departments
        assignments = [
            ('hr_manager', 'Management'),
            ('ops_supervisor', 'Operations'),
            ('john_employee', 'Operations'),
            ('jane_employee', 'Customer Service'),
            ('mike_employee', 'Technical Support')
        ]
        
        print("\nAssigning users to departments...")
        for username, dept_name in assignments:
            if username in user_ids and dept_name in dept_ids:
                try:
                    role_in_dept = 'supervisor' if 'supervisor' in username else 'staff'
                    conn.execute('''
                        INSERT OR REPLACE INTO employee_departments (employee_id, department_id, role_in_department, created_at)
                        VALUES (?, ?, ?, ?)
                    ''', (user_ids[username], dept_ids[dept_name], role_in_dept, datetime.now().isoformat()))
                    print(f"+ Assigned {username} to {dept_name}")
                except Exception as e:
                    print(f"x Error assigning {username} to {dept_name}: {e}")
        
        # Create some initial work rules
        print("\nCreating work rules...")
        rules = [
            ('Max Hours Per Week', 'weekly_hours', '40', None),
            ('Min Rest Between Shifts', 'rest_hours', '8', None),
            ('Max Consecutive Days', 'max_consecutive_days', '5', None)
        ]
        
        for rule_name, rule_type, rule_value, dept_id in rules:
            try:
                conn.execute('''
                    INSERT INTO work_rules (rule_name, rule_type, rule_value, department_id, created_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (rule_name, rule_type, rule_value, dept_id, datetime.now().isoformat()))
                print(f"+ Created rule: {rule_name}")
            except sqlite3.IntegrityError:
                print(f"- Rule {rule_name} already exists")
        
        # Create shift settings
        print("\nCreating shift settings...")
        shifts = [
            ('Morning', '08:00', '16:00', 30),
            ('Afternoon', '16:00', '00:00', 30),
            ('Night', '00:00', '08:00', 30)
        ]
        
        for shift_type, start_time, end_time, break_duration in shifts:
            try:
                conn.execute('''
                    INSERT INTO shift_settings (shift_type, start_time, end_time, break_duration, created_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (shift_type, start_time, end_time, break_duration, datetime.now().isoformat()))
                print(f"+ Created shift setting: {shift_type}")
            except sqlite3.IntegrityError:
                print(f"- Shift setting {shift_type} already exists")
        
        # Create some initial performance scores
        print("\nCreating performance scores...")
        for username in user_ids:
            if username == 'admin': continue
            conn.execute('''
                INSERT INTO performance_scores (employee_id, reliability_score, efficiency_score, compatibility_score, calculation_date)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_ids[username], 0.8 + 0.1*(user_ids[username]%3), 0.7 + 0.15*(user_ids[username]%2), 0.75 + 0.1*(user_ids[username]%3), datetime.now().isoformat()))
            print(f"+ Created performance scores for: {username}")

        # Create some backup assignments
        print("\nCreating backup assignments...")
        conn.execute('''
            INSERT INTO backup_assignments (date, shift_index, employee_id, backup_employee_id, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (datetime.now().strftime('%Y-%m-%d'), 0, user_ids['john_employee'], user_ids['mike_employee'], 'active', datetime.now().isoformat()))
        print("+ Created backup assignment: Mike for John")

        conn.commit()
        print("\n+ Initial setup completed successfully!")
        
        # Print login credentials for testing
        print("\nLogin Credentials for Testing:")
        print("=" * 40)
        print("Admin: admin / admin123")
        print("HR Manager: hr_manager / hr123")
        print("Operations Supervisor: ops_supervisor / sup123")
        print("Employee (Operations): john_employee / emp123")
        print("Employee (Customer Service): jane_employee / emp123")
        print("Employee (Technical Support): mike_employee / emp123")
        
    except Exception as e:
        print(f"\n! Error during setup: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == '__main__':
    setup_initial_data()
