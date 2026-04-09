import sqlite3
import os
import json
import traceback
import random
from datetime import datetime
from werkzeug.utils import secure_filename
try:
    from dotenv import load_dotenv
    # Load environment variables
    load_dotenv()
    
    from flask import Flask, render_template, request, jsonify, session, redirect, url_for
    from werkzeug.security import generate_password_hash, check_password_hash
    from scheduler import generate_schedule, find_replacement, CustomScheduleSolver
    from ai_predictor import predictor
    from database import init_db, get_db_connection
    from notifications import NotificationEngine
    from auth import generate_token, decode_token, token_required, role_required, department_access_required, audit_log
    import pandas as pd
    import threading
except Exception as e:
    with open('STARTUP_ERROR.log', 'w') as f:
        f.write("ERROR during import/startup. Ensure 'python-dotenv' and 'flask' are installed.\n")
        f.write(traceback.format_exc())
    print("Startup Error: See STARTUP_ERROR.log for details.")
    raise

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY', 'default_secret_for_local_only')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'uploads'

EMERGENCY_MODE = False

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

init_db()

@app.errorhandler(500)
def handle_500(e):
    return jsonify({"status": "error", "message": "Internal Server Error", "error": str(e)}), 500

@app.errorhandler(Exception)
def handle_exception(e):
    return jsonify({"status": "error", "message": str(e), "traceback": traceback.format_exc()}), 500

TIMINGS_3_SHIFT = ["Morning (08:00 AM - 04:00 PM)", "Afternoon (04:00 PM - 12:00 AM)", "Night (12:00 AM - 08:00 AM)"]
TIMINGS_2_SHIFT = ["Day (08:00 AM - 08:00 PM)", "Night (08:00 PM - 08:00 AM)"]

@app.route('/ping', methods=['GET'])
def ping():
    return jsonify({"status": "ok", "version": "v1.2.1-port-fix"})

@app.route('/favicon.ico')
def favicon():
    return '', 204  # Return no content to prevent 500 error

@app.route('/api/get_schedule', methods=['GET'])
@token_required
def get_schedule():
    """Get current schedule with optional role filtering"""
    try:
        role_filter = request.args.get('role', '')
        
        # Read existing schedule file if it exists
        schedule_data = []
        try:
            with open('schedule.json', 'r') as f:
                schedule_data = json.load(f)
        except FileNotFoundError:
            # Generate a sample schedule if none exists
            employees = get_all_employees()
            if employees:
                needs = get_predicted_needs(7, 3)
                result = generate_schedule(employees, 7, 3, needs)
                if result.get('status') == 'success':
                    schedule_data = result['schedule']
                    with open('schedule.json', 'w') as f:
                        json.dump(schedule_data, f)
        
        # Apply role filter if specified
        if role_filter and schedule_data:
            filtered_schedule = []
            for day_schedule in schedule_data:
                filtered_day = []
                for shift_workers in day_schedule:
                    filtered_shift = [w for w in shift_workers if w.get('role') == role_filter]
                    filtered_day.append(filtered_shift)
                filtered_schedule.append(filtered_day)
            schedule_data = filtered_schedule
        
        return jsonify({
            'status': 'success',
            'data': {
                'new_schedule': schedule_data,
                'generated_at': datetime.now().isoformat()
            }
        })
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/login', methods=['GET'])
def login_page():
    return render_template('login.html')

@app.route('/register', methods=['GET'])
def register_page():
    return render_template('register.html')

def get_all_employees():
    conn = get_db_connection()
    users = conn.execute('SELECT * FROM users').fetchall()
    conn.close()
    
    users_list = []
    for u in users:
        try: prefs = json.loads(u['preferences'])
        except: prefs = []
        try: leaves = json.loads(u['leave_days'])
        except: leaves = []
        try: skills = json.loads(u['skills'])
        except: skills = []
        try: behaviors = json.loads(u['behavior_patterns'])
        except: behaviors = {}
        users_list.append({
            "id": u['id'], 
            "name": u['username'], 
            "preferences": prefs, 
            "leave_days": leaves,
            "email": u['email'],
            "phone": u['phone'],
            "role": u['role'],
            "salary": u['salary'],
            "skills": skills,
            "behavior_patterns": behaviors,
            "skill_level": u['skill_level']
        })
    return users_list
    
def get_predicted_needs(num_days=7, num_shifts=3):
    """Helper to generate a needs matrix using the AI predictor."""
    needs = []
    for d in range(num_days):
        day_needs = []
        for s in range(num_shifts):
            # Map day index to something predictor understands if necessary, 
            # but usually it expects 0-6 or similar.
            prediction = predictor.predict_staff_needed(d, s)
            day_needs.append(prediction.get('required_staff', 5)) # Default to 5 if unknown
        needs.append(day_needs)
    return needs


def notify_leadership_stakeholders(subject, message):
    """Notify all HR and Supervisors of significant system changes."""
    leadership_roles = ['hr', 'supervisor']
    try:
        conn = get_db_connection()
        # Find all users with HR or Supervisor roles
        leaders = conn.execute('SELECT * FROM users WHERE role IN (?, ?)', leadership_roles).fetchall()
        
        for leader in leaders:
            # Persistent In-App Notification
            conn.execute('''
                INSERT INTO notifications (user_id, title, message, type, created_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (leader['id'], subject, message, 'priority', datetime.now().isoformat()))
            
            # Mock Real-time Dispatch (visible in terminal logs)
            NotificationEngine.send_email(leader['email'], f"[LEADERSHIP ALERT] {subject}", message)
            NotificationEngine.send_sms(leader['phone'], f"LEADERSHIP ALERT: {subject}. Check dashboard for details.")
            
        conn.commit()
    except Exception as e:
        print(f"FAILED TO NOTIFY STAKEHOLDERS: {str(e)}")
    finally:
        if 'conn' in locals():
            conn.close()

@app.route('/api/users', methods=['GET'])
def get_users():
    return jsonify({"status": "success", "data": get_all_employees()})

def generate_ai_notification_text(event_type, context):
    """Generate high-quality, professional notification descriptions using AI logic (heuristics)."""
    if event_type == 'NEW_REGISTRATION':
        return f"New team member alert: '{context.get('username')}' has registered as '{context.get('role')}'. System identity validated."
    elif event_type == 'EMPLOYEE_UPDATE':
        return f"Personnel record modified: Details for '{context.get('username')}' (Role: {context.get('role')}) have been updated by administration."
    elif event_type == 'EMPLOYEE_DELETE':
        return f"Account deactivated: Employee '{context.get('username')}' (ID: {context.get('emp_id')}) has been removed from the system."
    elif event_type == 'LEAVE_PROCESSED':
        return f"Schedule impact detected: Leave for ID {context.get('emp_id')} on Day {context.get('day')} processed. {context.get('replacements')} shifts automatically rebalanced."
    elif event_type == 'DEPT_CHANGE':
        return f"Organizational shift: Department '{context.get('dept_name')}' has been updated or a new assignment has been made."
    return f"System update: {event_type} event occurred."

@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    email = data.get('email')
    phone = data.get('phone')
    
    # Make the first user an admin dynamically if DB is essentially empty
    conn = get_db_connection()
    count = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    assigned_role = "admin" if count == 0 else "employee"
    
    role = data.get('role', assigned_role) # Use requested role or fallback to assigned_role
    
    if not username or not password:
        return jsonify({"status": "failed", "message": "Username and password required"}), 400
        
    user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    if user:
        conn.close()
        return jsonify({"status": "failed", "message": "Username already exists"}), 400
        
    hashed_password = generate_password_hash(password)
    try:
        cursor = conn.execute('INSERT INTO users (username, password, email, phone, role) VALUES (?, ?, ?, ?, ?)', 
                              (username, hashed_password, email, phone, role))
        conn.commit()
        emp_id = cursor.lastrowid
        conn.close()
        
        # Standardize session management
        role_to_level = {'admin': 4, 'hr': 3, 'supervisor': 2, 'employee': 1}
        role_to_desc = {
            'admin': 'System Administrator',
            'hr': 'HR Manager', 
            'supervisor': 'Shift Supervisor',
            'employee': 'Staff Employee'
        }
        
        session['role_description'] = role_to_desc.get(role, 'Staff Employee')
        
        # Notify leadership of new registration
        notify_leadership_stakeholders(
            "New Staff Registration", 
            generate_ai_notification_text('NEW_REGISTRATION', {'username': username, 'role': role})
        )
        
        return jsonify({"status": "success", "message": "Account created successfully", "data": {"emp_id": emp_id}})
    except Exception as e:
        conn.close()
        return jsonify({"status": "failed", "message": "Database error"}), 500

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    username = data.get('username', '').strip()
    password = data.get('password', '')
    
    print(f"--- LOGIN ATTEMPT: {username} ---")
    try:
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        print(f"User found: {user['username'] if user else 'None'}")
    except Exception as e:
        print(f"DB ERROR in api_login: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": "Database error", "details": str(e)}), 500
    
    if user and check_password_hash(user['password'], password):
        try:
            print("Password verified. Fetching departments...")
            # Get department assignment
            conn = get_db_connection()
            dept_assignment = conn.execute('''
                SELECT department_id FROM employee_departments WHERE employee_id = ? LIMIT 1
            ''', (user['id'],)).fetchone()
            conn.close()
            
            department_id = dept_assignment['department_id'] if dept_assignment else None
            
            # Use existing role from database or detect if not set
            detected_role = user['role'] if 'role' in user.keys() else 'employee'
            if detected_role == 'employee':
                # Enhanced AI Role Detection System for fallback
                detected_role_level = detect_role_ai(username, user['email'] if 'email' in user.keys() else '')
                
                # Convert role level to role name
                if detected_role_level == 4:
                    detected_role = 'admin'
                    role_description = 'System Administrator'
                elif detected_role_level == 3:
                    detected_role = 'hr'
                    role_description = 'HR Manager'
                elif detected_role_level == 2:
                    detected_role = 'supervisor'
                    role_description = 'Shift Supervisor'
                else:
                    detected_role = 'employee'
                    role_description = 'Staff Employee'
            else:
                role_description = {
                    'admin': 'System Administrator',
                    'hr': 'HR Manager', 
                    'supervisor': 'Shift Supervisor',
                    'employee': 'Staff Employee'
                }.get(detected_role, 'Staff Employee')
            
            # Logic for detected_role_level when role is already set in DB
            role_to_level = {'admin': 4, 'hr': 3, 'supervisor': 2, 'employee': 1}
            final_role_level = role_to_level.get(detected_role, 1)

            # Generate JWT token
            token = generate_token(user['id'], user['username'], detected_role, department_id)
            
            # Set Session for Dashboard access
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = detected_role
            session['role_level'] = final_role_level
            session['role_description'] = role_description
            
            # Log authentication
            audit_log(user['id'], 'LOGIN', ip_address=request.remote_addr)
            
            return jsonify({
                'status': 'success',
                'message': f'Welcome {role_description}!',
                'token': token,
                'user': {
                    'id': user['id'],
                    'username': user['username'],
                    'email': user['email'] if 'email' in user.keys() else '',
                    'role': detected_role,
                    'role_description': role_description,
                    'department_id': department_id
                }
            })
        except Exception as e:
            print(f"LOGIC ERROR in api_login: {str(e)}")
            import traceback
            traceback.print_exc()
            return jsonify({"status": "error", "message": str(e)}), 500
    else:
        return jsonify({'status': 'error', 'message': 'Invalid credentials'}), 401

def detect_role_ai(username, email):
    """Enhanced AI-based role detection with multiple algorithms"""
    username_lower = username.lower()
    email_lower = email.lower() if email else ''
    
    # Enhanced keyword matching with weights
    role_scores = {
        'admin': 0,
        'manager': 0,
        'supervisor': 0,
        'employee': 0
    }
    
    # Admin indicators (highest weight)
    admin_keywords = ['admin', 'administrator', 'root', 'super', 'sysadmin', 'system']
    admin_domains = ['admin', 'administrator', 'root', 'system']
    
    # Manager indicators (high weight)
    manager_keywords = ['manager', 'lead', 'head', 'chief', 'director', 'coordinator', 'teamlead']
    manager_domains = ['manager', 'lead', 'head', 'chief', 'director']
    
    # Supervisor indicators (medium weight)
    supervisor_keywords = ['supervisor', 'team', 'crew', 'shift', 'floor', 'operation']
    supervisor_domains = ['supervisor', 'team', 'crew', 'shift']
    
    # Employee indicators (default weight)
    employee_keywords = ['staff', 'worker', 'member', 'user', 'emp']
    employee_domains = ['staff', 'worker', 'member', 'user']
    
    # Calculate scores based on username
    for keyword in admin_keywords:
        if keyword in username_lower:
            role_scores['admin'] += 10
    
    for keyword in manager_keywords:
        if keyword in username_lower:
            role_scores['manager'] += 8
    
    for keyword in supervisor_keywords:
        if keyword in username_lower:
            role_scores['supervisor'] += 6
    
    for keyword in employee_keywords:
        if keyword in username_lower:
            role_scores['employee'] += 2
    
    # Calculate scores based on email domain
    for domain in admin_domains:
        if domain in email_lower:
            role_scores['admin'] += 8
    
    for domain in manager_domains:
        if domain in email_lower:
            role_scores['manager'] += 6
    
    for domain in supervisor_domains:
        if domain in email_lower:
            role_scores['supervisor'] += 4
    
    for domain in employee_domains:
        if domain in email_lower:
            role_scores['employee'] += 1
    
    # Pattern-based detection
    import re
    
    # Username patterns
    if re.match(r'^admin', username_lower):
        role_scores['admin'] += 12
    elif re.match(r'^mgr|manager', username_lower):
        role_scores['manager'] += 10
    elif re.match(r'^sup|supervisor', username_lower):
        role_scores['supervisor'] += 8
    elif re.match(r'^emp|employee|staff', username_lower):
        role_scores['employee'] += 3
    
    # Email patterns
    if re.search(r'admin@|administrator@', email_lower):
        role_scores['admin'] += 15
    elif re.search(r'manager@|lead@|head@', email_lower):
        role_scores['manager'] += 12
    elif re.search(r'supervisor@|team@|crew@', email_lower):
        role_scores['supervisor'] += 10
    
    # Length and complexity analysis
    if len(username) > 10:
        role_scores['admin'] += 2
        role_scores['manager'] += 1
    
    # Determine role based on highest score
    max_score = max(role_scores.values())
    
    if max_score >= 10:  # High confidence threshold
        for role, score in role_scores.items():
            if score == max_score:
                return {4: 4, 3: 3, 2: 2, 1: 1}.get(
                    {'admin': 4, 'manager': 3, 'supervisor': 2, 'employee': 1}.get(role, 1), 1
                )
    
    # Default to employee for low confidence
    return 1

@app.route('/api/logout', methods=['POST'])
def api_logout():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('role', None)
    session.pop('role_level', None)
    session.pop('role_description', None)
    return jsonify({"status": "success", "message": "Logged out"})

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    
    # Get user information with enhanced role data
    user_id = session['user_id']
    username = session['username']
    role = session.get('role', 'employee')
    role_level = session.get('role_level', 1)
    role_description = session.get('role_description', 'Staff Employee')
    
    return render_template('index.html', 
                         username=username, 
                         role=role,
                         role_level=role_level,
                         role_description=role_description)

@app.route('/api/predict', methods=['POST'])
def predict_needs():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    data = request.json
    num_days = data.get('num_days', 7)
    num_shifts = data.get('num_shifts', 3)
    
    daily_shift_needs = []
    for d in range(num_days):
        day_needs = []
        day_of_week = d % 7
        is_holiday = 1 if d % 14 == 0 else 0
        for s in range(num_shifts):
            prediction = predictor.predict_staff_needed(day_of_week, s, is_holiday)
            day_needs.append(prediction)
        daily_shift_needs.append(day_needs)
        
    return jsonify({"status": "success", "data": {"daily_shift_needs": daily_shift_needs}})

def broadcast_schedule(schedule_payload, num_shifts, employees):
    assignments = {}
    total_assignments_made = 0
    
    for d_idx, day_plan in enumerate(schedule_payload):
        for s_idx, shift_workers in enumerate(day_plan):
            for worker in shift_workers:
                wid = worker['id']
                if wid not in assignments:
                    emp_ref = next((e for e in employees if e['id'] == wid), None)
                    if not emp_ref: continue
                    assignments[wid] = {"user": emp_ref, "shifts": []}
                
                label = TIMINGS_3_SHIFT[s_idx] if num_shifts == 3 else TIMINGS_2_SHIFT[s_idx]
                
                coworkers = [w['name'] for w in shift_workers if w['id'] != wid]
                cw_str = f" [Working alongside: {', '.join(coworkers)}]" if coworkers else " [Solo Shift]"
                
                assignments[wid]['shifts'].append(f"Day {d_idx+1}: {label}{cw_str}")
                total_assignments_made += 1

    emails_dispatched = 0
    for wid, data in assignments.items():
        user = data["user"]
        if not user.get('email') and not user.get('phone'): continue
        
        email_body = f"Hello {user['name']},\n\nYour Master Schedule has been generated and validated with specific workflow timings.\nHere are your active shift assignments:\n"
        for shift_str in data['shifts']: email_body += f"- {shift_str}\n"
        email_body += "\nPlease verify your co-workers via the dashboard. Have a great week!"
        
        NotificationEngine.send_email(user.get('email'), "Your Workflow Timing Schedule Details", email_body)
        NotificationEngine.send_sms(user.get('phone'), f"ALL STAFF ALERT: New Master Schedule posted containing {len(data['shifts'])} timed workflow blocks for you. Check email!")
        emails_dispatched += 1

    # Master Admin Notification
    admins = [e for e in employees if e['role'] == 'admin' and e.get('email')]
    if admins:
        admin_body = f"Hello Administration,\n\nThe Google OR-Tools AI engine successfully executed a Generation Loop.\n\nStats:\n- Total Active Shifts Assigned: {total_assignments_made}\n- Total Unique Staff Notified: {emails_dispatched}\n\nThe system is fully compliant."
        for a in admins:
            NotificationEngine.send_email(a['email'], "[ADMIN SUMMARY] Schedule Generation Complete", admin_body)

def process_schedule(data, is_smart_reschedule=False):
    num_days = data.get('num_days', 7)
    num_shifts = data.get('num_shifts', 3)
    complex_needs = data.get('daily_shift_needs')
    old_schedule = data.get('existing_schedule') if is_smart_reschedule else None
    
    if not complex_needs: return {"status": "failed", "message": "Missing daily shift needs."}
        
    max_demand_per_shift = 0
    numerical_needs = []
    for d in range(num_days):
        day_nums = []
        for s in range(num_shifts):
            req = complex_needs[d][s]
            if type(req) is dict: req = req['required_staff']
            day_nums.append(req)
        numerical_needs.append(day_nums)
        if sum(day_nums) > max_demand_per_shift: max_demand_per_shift = sum(day_nums)
            
    conn = get_db_connection()
    user_count = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    
    virtual_added = 0
    while user_count < max_demand_per_shift:
        vname = f"Virtual-Emp-{user_count+1}"
        hpwd = generate_password_hash("virtual")
        conn.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (vname, hpwd, "virtual"))
        conn.commit()
        user_count += 1
        virtual_added += 1
    conn.close()
    
    employees = get_all_employees()
    result = generate_schedule(employees, num_days, num_shifts, numerical_needs, old_schedule)
    
    if result.get('status') == 'success':
        # AI Insights: Fatigue & Compatibility Analysis
        for d_idx, day in enumerate(result['schedule']):
            for s_idx, shift in enumerate(day):
                # Calculate team compatibility for this specific shift group
                worker_ids = [w['id'] for w in shift]
                compatibility = predictor.get_team_compatibility(worker_ids)
                
                for worker in shift:
                    # Add risk analysis
                    worker['risk'] = predictor.predict_absence_risk(worker['id'])
                    # Add team chemistry insight
                    worker['team_compatibility'] = compatibility
                    # Calculate worker fatigue (simulation of last 7 days)
                    # In a production app, we would pull actual shift history from the DB
                    mock_history = [random.randint(0, 2) if random.random() > 0.3 else -1 for _ in range(7)]
                    worker['fatigue'] = predictor.calculate_fatigue(worker['id'], mock_history)
                    
        if not data.get('is_simulation'):
            # Only broadcast if not a simulation or draft
            if not data.get('is_draft'):
                broadcast_schedule(result['schedule'], num_shifts, employees)
                result['message'] = "Workflow Schedule Generated securely and Broadcasted."
                notify_leadership_stakeholders("Schedule Finalized", f"A new master schedule for {num_days} days has been approved and broadcasted to all employees.")
            else:
                result['message'] = "Schedule Draft created successfully."
                notify_leadership_stakeholders("Draft Created", "A new AI-generated schedule draft is ready for administrative review.")
                
            # Save if requested
            import os
            filename = 'schedule_draft.json' if data.get('is_draft') else 'schedule.json'
            with open(filename, 'w') as f:
                json.dump(result['schedule'], f)
        else:
            result['message'] = "AI Simulation completed. No changes applied."
            
    return result

@app.route('/api/schedule/simulate', methods=['POST'])
def simulate_schedule():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    data = request.json
    data['is_simulation'] = True
    result = process_schedule(data, False)
    return jsonify({"status": result['status'], "data": result})

@app.route('/api/schedule/draft', methods=['POST'])
def create_draft():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    data = request.json
    data['is_draft'] = True
    result = process_schedule(data, False)
    
    if result['status'] == 'success':
        conn = get_db_connection()
        conn.execute('''
            INSERT INTO schedule_versions (version_name, schedule_data, status, created_by, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (f"Draft_{datetime.now().strftime('%Y%m%d_%H%M')}", json.dumps(result['schedule']), 'draft', session.get('user_id'), datetime.now().isoformat()))
        conn.commit()
        conn.close()
        
    return jsonify({"status": result['status'], "data": result})

@app.route('/api/schedule/approve', methods=['POST'])
def approve_schedule():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    version_id = request.json.get('version_id')
    
    conn = get_db_connection()
    version = conn.execute('SELECT * FROM schedule_versions WHERE id = ?', (version_id,)).fetchone()
    
    if not version:
        conn.close()
        return jsonify({"status": "failed", "message": "Version not found"}), 404
        
    schedule_data = json.loads(version['schedule_data'])
    
    # Save to main schedule.json
    with open('schedule.json', 'w') as f:
        json.dump(schedule_data, f)
        
    # Update status
    conn.execute('UPDATE schedule_versions SET status = ?, approved_by = ?, approved_at = ? WHERE id = ?',
                 ('approved', session.get('user_id'), datetime.now().isoformat(), version_id))
    
    # Trigger broadcast
    employees = get_all_employees()
    broadcast_schedule(schedule_data, len(schedule_data[0]), employees)
    
    notify_leadership_stakeholders("Schedule Approved", f"Schedule version '{version['version_name']}' has been officially approved.")
    
    conn.commit()
    conn.close()
    
    return jsonify({"status": "success", "message": "Schedule approved and broadcasted."})

@app.route('/api/emergency/toggle', methods=['POST'])
def toggle_emergency():
    global EMERGENCY_MODE
    EMERGENCY_MODE = not EMERGENCY_MODE
    
    status = "ACTIVATED" if EMERGENCY_MODE else "DEACTIVATED"
    audit_log(session.get('user_id'), f'EMERGENCY_MODE_{status}', 'system')
    
    # Log a system event
    conn = get_db_connection()
    conn.execute('INSERT INTO system_events (event_type, description, created_at) VALUES (?, ?, ?)',
                 ('EMERGENCY_TOGGLE', f"Emergency mode {status.lower()}", datetime.now().isoformat()))
    conn.commit()
    conn.close()
    
    notify_leadership_stakeholders("Emergency Mode Changed", f"Emergency mode has been switched to {status.lower()} by an administrator.")
    
    return jsonify({"status": "success", "emergency_mode": EMERGENCY_MODE, "message": f"Emergency mode {status.lower()}"})

@app.route('/api/schedule/assign_backups', methods=['POST'])
def assign_backups():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    
    with open('schedule.json', 'r') as f:
        schedule = json.load(f)
    
    employees = get_all_employees()
    conn = get_db_connection()
    
    backups_created = 0
    for d_idx, day in enumerate(schedule):
        for s_idx, shift in enumerate(day):
            if len(shift) > 0:
                # Find someone not working this shift
                working_ids = [w['id'] for w in shift]
                available_backups = [e for e in employees if e['id'] not in working_ids and e['role'] == 'employee']
                
                if available_backups:
                    # Sort by reliability score (fetched from performance_scores)
                    # For now just pick the first available
                    backup = available_backups[0]
                    conn.execute('''
                        INSERT INTO backup_assignments (date, shift_index, employee_id, backup_employee_id, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (f"Day {d_idx+1}", s_idx, shift[0]['id'], backup['id'], 'active', datetime.now().isoformat()))
                    backups_created += 1
                    
    conn.commit()
    conn.close()
    
    notify_leadership_stakeholders("Backups Assigned", f"Automated backup assignment complete. {backups_created} standby positions filled.")
    
    return jsonify({"status": "success", "message": f"Assigned {backups_created} backup employees."})

@app.route('/api/performance/scores', methods=['GET'])
def get_performance_scores():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    conn = get_db_connection()
    scores = conn.execute('''
        SELECT p.*, u.username 
        FROM performance_scores p
        JOIN users u ON p.employee_id = u.id
    ''').fetchall()
    conn.close()
    return jsonify({"status": "success", "data": [dict(row) for row in scores]})

@app.route('/api/reschedule/logs', methods=['GET'])
def get_reschedule_logs():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    conn = get_db_connection()
    logs = conn.execute('SELECT * FROM reschedule_logs ORDER BY created_at DESC').fetchall()
    conn.close()
    return jsonify({"status": "success", "data": [dict(row) for row in logs]})
@app.route('/api/replace', methods=['POST'])
def replace_worker():
    if 'user_id' not in session: 
        return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    
    # Consolidate permission check
    role = session.get('role', 'employee')
    if role not in ['admin', 'supervisor'] and session.get('role_level', 1) < 2:
        return jsonify({"status": "failed", "message": "Forbidden. Only an admin or supervisor can replace workers."}), 403
        
    data = request.json
    day = data.get('day')
    shift = data.get('shift')
    dropped_id = data.get('worker_id') or data.get('dropped_employee')
    num_shifts = data.get('num_shifts', 3)
    
    # Load current schedule
    try:
        with open('schedule.json', 'r') as f:
            current_schedule = json.load(f)
    except:
        return jsonify({"status": "failed", "message": "Current schedule not found."}), 404

    if day is None or shift is None or dropped_id is None:
        return jsonify({"status": "failed", "message": "Missing parameters (day, shift, worker_id)."}), 400
        
    conn = get_db_connection()
    user_db = conn.execute('SELECT username, email, phone FROM users WHERE id = ?', (dropped_id,)).fetchone()
    dropped_email = user_db['email'] if user_db else None
    dropped_name = user_db['username'] if user_db else "Unknown"
    
    # Auto-adjust preferences to avoid this shift in future (AI behavior learning)
    if user_db:
        try:
            prefs = conn.execute('SELECT preferences FROM users WHERE id = ?', (dropped_id,)).fetchone()['preferences']
            curr_prefs = json.loads(prefs) if prefs else []
        except: curr_prefs = []
        if shift not in curr_prefs:
            curr_prefs.append(shift)
            conn.execute('UPDATE users SET preferences = ? WHERE id = ?', (json.dumps(curr_prefs), dropped_id))
            conn.commit()
    conn.close()
        
    employees = get_all_employees()
    res = find_replacement(current_schedule, day, shift, dropped_id, employees)
    
    if res['success']:
        # Save updated schedule
        with open('schedule.json', 'w') as f:
            json.dump(res['new_schedule'], f)
            
        timing_label = TIMINGS_3_SHIFT[shift] if num_shifts == 3 else TIMINGS_2_SHIFT[shift]
        
        # Notify the person who dropped out
        if dropped_email:
            NotificationEngine.send_email(
                dropped_email, 
                "Shift Reassigned Successfully", 
                f"Hello {dropped_name}, you have been released from your shift on Day {day+1} during the {timing_label} block."
            )
        
        # Notify the replacement
        rep_id = res['replacement_id']
        rep_user = next((e for e in employees if e['id'] == rep_id), None)
        if rep_user:
            NotificationEngine.send_sms(
                rep_user['phone'], 
                f"URGENT: You've been mapped into a new shift for Day {day+1} ({timing_label}). Details on dashboard."
            )
            
        # Notify Leadership
        notify_leadership_stakeholders(
            "Shift Replacement Executed", 
            f"AI Rescheduler balanced Day {day+1} ({timing_label}). '{dropped_name}' replaced by '{rep_user['name'] if rep_user else rep_id}'."
        )

        return jsonify({"status": "success", "data": res})
    else:
        return jsonify({"status": "failed", "message": res.get('message', 'No suitable replacement found.')}), 400

@app.route('/api/admin/employees', methods=['GET', 'POST', 'PUT', 'DELETE'])
def admin_employee_management():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    
    # Only admin can access employee management
    role_level = session.get('role_level', 1)
    if role_level < 4:
        return jsonify({'status': 'error', 'message': 'Insufficient permissions'}), 403
    
    if request.method == 'GET':
        # Get all employees with enhanced data
        conn = get_db_connection()
        employees = conn.execute('''
            SELECT id, username, email, phone, role, salary, skills, skill_level, created_at 
            FROM users 
            WHERE role != 'admin'
            ORDER BY created_at DESC
        ''').fetchall()
        conn.close()
        
        employees_list = []
        for emp in employees:
            employees_list.append({
                "id": emp['id'], 
                "username": emp['username'], 
                "email": emp['email'],
                "phone": emp['phone'],
                "role": emp['role'],
                "salary": emp['salary'],
                "skills": json.loads(emp['skills'] if emp['skills'] else '[]'),
                "skill_level": emp['skill_level'],
                "created_at": emp['created_at']
            })
        
        return jsonify({
            'status': 'success', 
            'data': employees_list,
            'total_count': len(employees_list)
        })
    
    elif request.method == 'POST':
        # Add new employee
        data = request.get_json()
        username = data.get('username', '').strip()
        email = data.get('email', '').strip()
        phone = data.get('phone', '').strip()
        role = data.get('role', 'employee')
        password = data.get('password', 'password123')
        salary = data.get('salary', 0.0)
        skills = json.dumps(data.get('skills', []))
        skill_level = data.get('skill_level', 0.5)
        
        if not username or not email:
            return jsonify({'status': 'error', 'message': 'Username and email required'}), 400
        
        try:
            conn = get_db_connection()
            
            # Check if user already exists
            existing = conn.execute('SELECT id FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
            if existing:
                conn.close()
                return jsonify({'status': 'error', 'message': 'User already exists'}), 400
            
            # Insert new employee
            hashed_password = generate_password_hash(password)
            emp_id = f"EMP{datetime.now().strftime('%Y%m%d%H%M%S')}"
            
            conn.execute('''
                INSERT INTO users (emp_id, username, email, phone, password, role, salary, skills, skill_level, is_active, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (emp_id, username, email, phone, hashed_password, role, salary, skills, skill_level, 1, datetime.now()))
            
            conn.commit()
            conn.close()
            
            # Notify leadership
            notify_leadership_stakeholders(
                "New Employee Profile Created", 
                generate_ai_notification_text('NEW_REGISTRATION', {'username': username, 'role': role})
            )
            
            return jsonify({
                'status': 'success', 
                'message': 'Employee added successfully',
                'data': {'emp_id': emp_id, 'username': username, 'role': role}
            })
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    elif request.method == 'PUT':
        # Update employee
        data = request.get_json()
        emp_id = data.get('emp_id')
        
        if not emp_id:
            return jsonify({'status': 'error', 'message': 'Employee ID required'}), 400
        
        try:
            conn = get_db_connection()
            
            # Update employee data
            update_fields = []
            update_values = []
            
            if 'username' in data:
                update_fields.append('username = ?')
                update_values.append(data['username'])
            if 'email' in data:
                update_fields.append('email = ?')
                update_values.append(data['email'])
            if 'phone' in data:
                update_fields.append('phone = ?')
                update_values.append(data['phone'])
            if 'role' in data:
                update_fields.append('role = ?')
                update_values.append(data['role'])
            
            if update_fields:
                update_fields.append('updated_at = ?')
                update_values.append(datetime.now())
                update_values.append(emp_id)
                
                query = f"UPDATE users SET {', '.join(update_fields)} WHERE emp_id = ?"
                conn.execute(query, update_values)
                conn.commit()
                
                # Notify leadership of update
                user_context = {'username': data.get('username', emp_id), 'role': data.get('role', 'Updated')}
                notify_leadership_stakeholders(
                    "Personnel Record Updated", 
                    generate_ai_notification_text('EMPLOYEE_UPDATE', user_context)
                )
            
            conn.close()
            return jsonify({'status': 'success', 'message': 'Employee updated successfully'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    elif request.method == 'DELETE':
        # Delete employee
        emp_id = request.args.get('emp_id')
        
        if not emp_id:
            return jsonify({'status': 'error', 'message': 'Employee ID required'}), 400
        
        try:
            conn = get_db_connection()
            # Get user info for notification before delete
            user_info = conn.execute('SELECT username FROM users WHERE emp_id = ?', (emp_id,)).fetchone()
            username = user_info['username'] if user_info else emp_id
            
            conn.execute('DELETE FROM users WHERE emp_id = ?', (emp_id,))
            conn.commit()
            conn.close()
            
            # Notify leadership
            notify_leadership_stakeholders(
                "Employee Account Deactivated", 
                generate_ai_notification_text('EMPLOYEE_DELETE', {'username': username, 'emp_id': emp_id})
            )
            
            return jsonify({'status': 'success', 'message': 'Employee deleted successfully'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/supervisor/daily_report', methods=['GET'])
def get_daily_report():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    
    # Only supervisors and above can access daily reports
    role_level = session.get('role_level', 1)
    if role_level < 2:
        return jsonify({'status': 'error', 'message': 'Insufficient permissions'}), 403
    
    try:
        # Generate daily monitoring report
        today = datetime.now().strftime('%Y-%m-%d')
        
        conn = get_db_connection()
        
        # Today's schedule summary
        today_schedule = conn.execute(
            'SELECT COUNT(*) as total_shifts FROM schedules WHERE date = ?', 
            (today,)
        ).fetchone()
        
        # Active employees today
        active_employees = conn.execute(
            'SELECT COUNT(DISTINCT employee_id) as active FROM schedules WHERE date = ?', 
            (today,)
        ).fetchone()
        
        # Leave requests today
        leave_today = conn.execute(
            'SELECT COUNT(*) as leave_count FROM leave_requests WHERE date = ?', 
            (today,)
        ).fetchone()
        
        conn.close()
        
        return jsonify({
            'status': 'success',
            'data': {
                'date': today,
                'total_shifts': today_schedule['total_shifts'] if today_schedule else 0,
                'active_employees': active_employees['active'] if active_employees else 0,
                'leave_requests': leave_today['leave_count'] if leave_today else 0,
                'report_type': 'daily_monitoring'
            }
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/supervisor/realtime_monitoring', methods=['GET'])
def supervisor_realtime_monitoring():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    
    # Only supervisor and above can access real-time monitoring
    role_level = session.get('role_level', 1)
    if role_level < 2:
        return jsonify({'status': 'error', 'message': 'Insufficient permissions'}), 403
    
    try:
        # Get real-time monitoring data
        today = datetime.now().strftime('%Y-%m-%d')
        current_time = datetime.now().strftime('%H:%M:%S')
        current_hour = datetime.now().hour
        
        # Determine current shift
        if 6 <= current_hour < 14:
            current_shift = 'morning'
            shift_index = 0
        elif 14 <= current_hour < 22:
            current_shift = 'afternoon'
            shift_index = 1
        else:
            current_shift = 'night'
            shift_index = 2
        
        conn = get_db_connection()
        
        # Current shift status
        current_shift_query = '''
            SELECT COUNT(*) as assigned_staff,
                   GROUP_CONCAT(username) as staff_names
            FROM schedules s
            JOIN users u ON s.employee_id = u.id
            WHERE s.date = ? AND s.shift_index = ?
        '''
        current_shift_data = conn.execute(current_shift_query, (today, shift_index)).fetchone()
        
        # Today's overall status
        today_query = '''
            SELECT 
                COUNT(DISTINCT employee_id) as total_staff_today,
                COUNT(*) as total_shifts_today,
                SUM(CASE WHEN assigned_staff > 0 THEN 1 ELSE 0 END) as covered_shifts
            FROM (
                SELECT 
                    s.employee_id,
                    s.shift_index,
                    COUNT(*) as assigned_staff
                FROM schedules s
                WHERE s.date = ?
                GROUP BY s.employee_id, s.shift_index
            ) shift_data
        '''
        today_data = conn.execute(today_query, (today,)).fetchone()
        
        # Leave requests today
        leave_query = '''
            SELECT COUNT(*) as pending_leave,
                   GROUP_CONCAT(username) as leave_names
            FROM leave_requests lr
            JOIN users u ON lr.employee_id = u.id
            WHERE lr.date = ? AND lr.status = 'pending'
        '''
        leave_data = conn.execute(leave_query, (today,)).fetchone()
        
        # Staff availability
        availability_query = '''
            SELECT 
                u.username,
                u.is_available,
                CASE 
                    WHEN s.employee_id IS NOT NULL THEN 'working'
                    WHEN lr.employee_id IS NOT NULL THEN 'on_leave'
                    ELSE 'available'
                END as status
            FROM users u
            LEFT JOIN schedules s ON u.id = s.employee_id AND s.date = ? AND s.shift_index = ?
            LEFT JOIN leave_requests lr ON u.id = lr.employee_id AND lr.date = ?
            WHERE u.role != 'admin' AND u.is_active = 1
            ORDER BY u.username
        '''
        availability_data = conn.execute(availability_query, (today, shift_index, today)).fetchall()
        
        # Performance metrics
        performance_query = '''
            SELECT 
                AVG(CASE WHEN assigned_staff > 0 THEN 1.0 ELSE 0.0 END) * 100 as coverage_rate,
                COUNT(DISTINCT employee_id) as active_staff_count
            FROM (
                SELECT 
                    s.employee_id,
                    COUNT(*) as assigned_staff
                FROM schedules s
                WHERE s.date = ?
                GROUP BY s.employee_id, s.shift_index
            ) shift_data
        '''
        performance_data = conn.execute(performance_query, (today,)).fetchone()
        
        conn.close()
        
        # Process availability data
        staff_status = []
        for staff in availability_data:
            staff_status.append({
                'username': staff['username'],
                'is_available': bool(staff['is_available']),
                'current_status': staff['status']
            })
        
        return jsonify({
            'status': 'success',
            'data': {
                'timestamp': current_time,
                'current_shift': current_shift,
                'current_shift_index': shift_index,
                'current_shift_staff': current_shift_data['assigned_staff'] or 0,
                'current_shift_names': (current_shift_data['staff_names'] or '').split(',') if current_shift_data['staff_names'] else [],
                'total_staff_today': today_data['total_staff_today'] or 0,
                'total_shifts_today': today_data['total_shifts_today'] or 0,
                'covered_shifts': today_data['covered_shifts'] or 0,
                'pending_leave_requests': leave_data['pending_leave'] or 0,
                'leave_request_names': (leave_data['leave_names'] or '').split(',') if leave_data['leave_names'] else [],
                'staff_availability': staff_status,
                'coverage_rate': round(performance_data['coverage_rate'] or 0, 1),
                'active_staff_count': performance_data['active_staff_count'] or 0,
                'alerts': generate_supervisor_alerts(current_shift_data, today_data, leave_data)
            }
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

def generate_supervisor_alerts(shift_data, today_data, leave_data):
    """Generate real-time alerts for supervisor"""
    alerts = []
    
    # Understaffing alerts
    if shift_data and shift_data['assigned_staff'] < 3:
        alerts.append({
            'type': 'warning',
            'message': f"Current shift is understaffed: {shift_data['assigned_staff']} staff assigned",
            'priority': 'high'
        })
    
    # Coverage rate alerts
    if today_data and today_data['covered_shifts'] and today_data['total_shifts_today']:
        coverage_rate = (today_data['covered_shifts'] / today_data['total_shifts_today']) * 100
        if coverage_rate < 80:
            alerts.append({
                'type': 'warning',
                'message': f"Low coverage rate today: {coverage_rate:.1f}%",
                'priority': 'medium'
            })
    
    # Leave request alerts
    if leave_data and leave_data['pending_leave'] > 5:
        alerts.append({
            'type': 'info',
            'message': f"High number of pending leave requests: {leave_data['pending_leave']}",
            'priority': 'low'
        })
    
    return alerts

@app.route('/api/manager/reports', methods=['GET'])
def get_manager_reports():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    
    # Only manager and above can access reports
    role_level = session.get('role_level', 1)
    if role_level < 3:
        return jsonify({'status': 'error', 'message': 'Insufficient permissions'}), 403
    
    try:
        conn = get_db_connection()
        
        # Manager analytics
        total_employees = conn.execute('SELECT COUNT(*) as count FROM users WHERE role != "admin"').fetchone()['count']
        active_employees = conn.execute('SELECT COUNT(*) as count FROM users WHERE role != "admin" AND is_active = 1').fetchone()['count']
        
        # Role distribution
        role_stats = conn.execute('SELECT role, COUNT(*) as count FROM users WHERE role != "admin" GROUP BY role').fetchall()
        
        # Recent schedules
        recent_schedules = 5  # Mock data for now
        
        conn.close()
        
        return jsonify({
            'status': 'success',
            'data': {
                'total_employees': total_employees,
                'active_employees': active_employees,
                'recent_schedules': recent_schedules,
                'role_distribution': {r['role']: r['count'] for r in role_stats},
                'generated_at': datetime.now().isoformat()
            }
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/hr/bulk_import', methods=['POST'])
@token_required
@role_required('hr', 'admin')
def hr_bulk_import():
    """Import employees from Excel/CSV file - HR only"""
    if 'file' not in request.files:
        return jsonify({'status': 'error', 'message': 'No file uploaded'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'status': 'error', 'message': 'No file selected'}), 400
    
    if not file.filename.endswith(('.xlsx', '.xls', '.csv')):
        return jsonify({'status': 'error', 'message': 'Invalid file format. Please upload Excel or CSV file'}), 400
    
    try:
        # Save uploaded file
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        
        # Read Excel/CSV file
        if filename.endswith('.csv'):
            df = pd.read_csv(filepath)
        else:
            df = pd.read_excel(filepath)
        
        # Validate required columns
        required_columns = ['username', 'email', 'role']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            return jsonify({'status': 'error', 'message': f'Missing required columns: {missing_columns}'}), 400
        
        # Process employees
        conn = get_db_connection()
        imported_count = 0
        skipped_count = 0
        errors = []
        
        for index, row in df.iterrows():
            try:
                username = str(row['username']).strip()
                email = str(row['email']).strip()
                role = str(row['role']).strip().lower()
                phone = str(row.get('phone', '')).strip()
                salary = float(row.get('salary', 0))
                password = str(row.get('password', 'password123')).strip()
                
                if not username or not email:
                    errors.append(f"Row {index+1}: Username and email required")
                    skipped_count += 1
                    continue
                
                # Check if user already exists
                existing = conn.execute('SELECT id FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
                if existing:
                    skipped_count += 1
                    continue
                
                # Validate role
                if role not in ['admin', 'hr', 'supervisor', 'employee']:
                    role = 'employee'
                
                # Insert new employee
                hashed_password = generate_password_hash(password)
                emp_id = f"EMP{datetime.now().strftime('%Y%m%d%H%M%S')}{index}"
                skills = json.dumps([])
                
                conn.execute('''
                    INSERT INTO users (emp_id, username, email, phone, password, role, salary, skills, skill_level, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (emp_id, username, email, phone, hashed_password, role, salary, skills, 0.5, 1, datetime.now()))
                
                imported_count += 1
                
            except Exception as e:
                errors.append(f"Row {index+1}: {str(e)}")
                skipped_count += 1
        
        conn.commit()
        conn.close()
        
        # Clean up uploaded file
        os.remove(filepath)
        
        # Log the import action
        audit_log(request.current_user['user_id'], 'BULK_IMPORT', 'users', None, None, 
                 {'imported': imported_count, 'skipped': skipped_count}, request.remote_addr)
        
        return jsonify({
            'status': 'success',
            'message': f'Successfully imported {imported_count} employees. Skipped {skipped_count} duplicates.',
            'data': {
                'imported_count': imported_count,
                'skipped_count': skipped_count,
                'errors': errors[:10]  # Return first 10 errors
            }
        })
        
    except Exception as e:
        return jsonify({'status': 'error', 'message': f'Import failed: {str(e)}'}), 500

@app.route('/api/hr/leave_management', methods=['GET', 'POST', 'PUT', 'DELETE'])
@token_required
@role_required('hr', 'admin')
def hr_leave_management():
    """HR leave management - approve/reject/alter leave requests"""
    conn = get_db_connection()
    
    if request.method == 'GET':
        # Get all leave requests with filtering
        status_filter = request.args.get('status', 'all')
        limit = int(request.args.get('limit', 50))
        
        query = '''
            SELECT lr.*, u.username, u.email, u.role
            FROM leave_requests lr
            JOIN users u ON lr.employee_id = u.id
        '''
        params = []
        
        if status_filter != 'all':
            query += ' WHERE lr.status = ?'
            params.append(status_filter)
        
        query += ' ORDER BY lr.created_at DESC LIMIT ?'
        params.append(limit)
        
        leaves = conn.execute(query, params).fetchall()
        conn.close()
        
        leave_list = []
        for leave in leaves:
            leave_list.append({
                'id': leave['id'],
                'employee_id': leave['employee_id'],
                'employee_name': leave['username'],
                'employee_email': leave['email'],
                'employee_role': leave['role'],
                'leave_type': leave['leave_type'],
                'start_date': leave['start_date'],
                'end_date': leave['end_date'],
                'reason': leave['reason'],
                'status': leave['status'],
                'approved_by': leave['approved_by'],
                'created_at': leave['created_at']
            })
        
        return jsonify({
            'status': 'success',
            'data': leave_list,
            'total_count': len(leave_list)
        })
    
    elif request.method == 'POST':
        # Create new leave request (HR can create on behalf of employees)
        data = request.get_json()
        employee_id = data.get('employee_id')
        leave_type = data.get('leave_type', 'annual')
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        reason = data.get('reason', '')
        
        if not all([employee_id, start_date, end_date]):
            return jsonify({'status': 'error', 'message': 'Missing required fields'}), 400
        
        try:
            conn.execute('''
                INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, reason, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'pending', ?)
            ''', (employee_id, leave_type, start_date, end_date, reason, datetime.now()))
            
            conn.commit()
            conn.close()
            
            audit_log(request.current_user['user_id'], 'CREATE_LEAVE', 'leave_requests', None, None, data, request.remote_addr)
            
            return jsonify({'status': 'success', 'message': 'Leave request created'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    elif request.method == 'PUT':
        # Update leave request status (approve/reject)
        data = request.get_json()
        leave_id = data.get('leave_id')
        status = data.get('status')  # approved, rejected, pending
        
        if not leave_id or status not in ['approved', 'rejected', 'pending']:
            return jsonify({'status': 'error', 'message': 'Invalid leave ID or status'}), 400
        
        try:
            conn.execute('''
                UPDATE leave_requests 
                SET status = ?, approved_by = ?, updated_at = ?
                WHERE id = ?
            ''', (status, request.current_user['user_id'], datetime.now(), leave_id))
            
            conn.commit()
            conn.close()
            
            audit_log(request.current_user['user_id'], 'UPDATE_LEAVE_STATUS', 'leave_requests', leave_id, None, {'status': status}, request.remote_addr)
            
            return jsonify({'status': 'success', 'message': f'Leave request {status}'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    elif request.method == 'DELETE':
        # Delete leave request
        leave_id = request.args.get('leave_id')
        
        if not leave_id:
            return jsonify({'status': 'error', 'message': 'Leave ID required'}), 400
        
        try:
            conn.execute('DELETE FROM leave_requests WHERE id = ?', (leave_id,))
            conn.commit()
            conn.close()
            
            audit_log(request.current_user['user_id'], 'DELETE_LEAVE', 'leave_requests', leave_id, None, None, request.remote_addr)
            
            return jsonify({'status': 'success', 'message': 'Leave request deleted'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/supervisor/department_schedule', methods=['GET', 'POST'])
@token_required
@role_required('supervisor', 'hr', 'admin')
def supervisor_department_schedule():
    """Supervisor department schedule management"""
    conn = get_db_connection()
    user_id = request.current_user['user_id']
    user_role = request.current_user['role']
    
    if request.method == 'GET':
        # Get department schedule
        try:
            # For supervisors, get their department
            if user_role == 'supervisor':
                dept_query = 'SELECT department_id FROM employee_departments WHERE employee_id = ? LIMIT 1'
                dept_result = conn.execute(dept_query, (user_id,)).fetchone()
                if not dept_result:
                    return jsonify({'status': 'error', 'message': 'No department assigned'}), 400
                department_id = dept_result['department_id']
            else:
                # HR and Admin can see all schedules
                department_id = request.args.get('department_id')
            
            query = '''
                SELECT s.*, u.username, u.role
                FROM schedules s
                JOIN users u ON s.employee_id = u.id
                WHERE s.date >= date('now')
            '''
            params = []
            
            if department_id:
                query += ''' AND s.employee_id IN (
                    SELECT employee_id FROM employee_departments WHERE department_id = ?
                )'''
                params.append(department_id)
            
            query += ' ORDER BY s.date, s.shift_index'
            
            schedules = conn.execute(query, params).fetchall()
            conn.close()
            
            schedule_list = []
            for sched in schedules:
                schedule_list.append({
                    'id': sched['id'],
                    'employee_id': sched['employee_id'],
                    'employee_name': sched['username'],
                    'employee_role': sched['role'],
                    'date': sched['date'],
                    'shift_index': sched['shift_index'],
                    'shift_type': TIMINGS_3_SHIFT[sched['shift_index']] if sched['shift_index'] < 3 else 'Unknown',
                    'assigned_staff': sched['assigned_staff'],
                    'created_at': sched['created_at']
                })
            
            return jsonify({
                'status': 'success',
                'data': schedule_list,
                'total_count': len(schedule_list)
            })
            
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    
    elif request.method == 'POST':
        # Update schedule (supervisors can modify their department schedules)
        data = request.get_json()
        schedule_id = data.get('schedule_id')
        employee_id = data.get('employee_id')
        date = data.get('date')
        shift_index = data.get('shift_index')
        
        if not all([schedule_id, employee_id, date, shift_index is not None]):
            return jsonify({'status': 'error', 'message': 'Missing required fields'}), 400
        
        try:
            # Verify supervisor has authority for this department
            if user_role == 'supervisor':
                dept_query = '''
                    SELECT 1 FROM employee_departments ed1
                    JOIN employee_departments ed2 ON ed1.department_id = ed2.department_id
                    WHERE ed1.employee_id = ? AND ed2.employee_id = ?
                '''
                auth_check = conn.execute(dept_query, (user_id, employee_id)).fetchone()
                if not auth_check:
                    return jsonify({'status': 'error', 'message': 'No authority for this employee'}), 403
            
            conn.execute('''
                UPDATE schedules 
                SET employee_id = ?, updated_at = ?
                WHERE id = ?
            ''', (employee_id, datetime.now(), schedule_id))
            
            conn.commit()
            conn.close()
            
            audit_log(request.current_user['user_id'], 'UPDATE_SCHEDULE', 'schedules', schedule_id, None, data, request.remote_addr)
            
            return jsonify({'status': 'success', 'message': 'Schedule updated'})
            
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/admin/analytics', methods=['GET'])
def admin_analytics():
    if 'user_id' not in session:
        return jsonify({'status': 'error', 'message': 'Unauthorized'}), 401
    
    role_level = session.get('role_level', 1)
    if role_level < 4:
        return jsonify({'status': 'error', 'message': 'Insufficient permissions'}), 403
    
    try:
        conn = get_db_connection()
        
        # Employee analytics
        total_employees = conn.execute('SELECT COUNT(*) as count FROM users WHERE role != "admin"').fetchone()['count']
        active_employees = conn.execute('SELECT COUNT(*) as count FROM users WHERE role != "admin" AND is_active = 1').fetchone()['count']
        
        # Role distribution
        role_stats = conn.execute('SELECT role, COUNT(*) as count FROM users WHERE role != "admin" GROUP BY role').fetchall()
        
        # Recent registrations
        recent_registrations = conn.execute('''
            SELECT username, role, created_at 
            FROM users 
            WHERE role != "admin" 
            ORDER BY created_at DESC 
            LIMIT 10
        ''').fetchall()
        
        conn.close()
        
        return jsonify({
            'status': 'success',
            'data': {
                'total_employees': total_employees,
                'active_employees': active_employees,
                'inactive_employees': total_employees - active_employees,
                'role_distribution': {r['role']: r['count'] for r in role_stats},
                'recent_registrations': [
                    {
                        'username': r['username'],
                        'role': r['role'],
                        'created_at': r['created_at']
                    } for r in recent_registrations
                ],
                'generated_at': datetime.now().isoformat()
            }
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
@app.route('/api/admin/bulk-upload', methods=['POST'])
@token_required
@role_required('admin')
def admin_bulk_upload():
    if 'file' not in request.files:
        return jsonify({'status': 'failed', 'message': 'No file part'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'status': 'failed', 'message': 'No selected file'}), 400
    
    try:
        if file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        elif file.filename.endswith(('.xlsx', '.xls')):
            df = pd.read_excel(file)
        else:
            return jsonify({'status': 'failed', 'message': 'Unsupported file format'}), 400
        
        required_cols = ['username', 'email', 'phone', 'role', 'salary']
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            return jsonify({'status': 'failed', 'message': f'Missing columns: {", ".join(missing)}'}), 400
        
        conn = get_db_connection()
        added_count = 0
        for _, row in df.iterrows():
            # Basic validation and hashing
            username = str(row['username'])
            email = str(row['email'])
            phone = str(row['phone'])
            role = str(row['role'])
            salary = float(row['salary'])
            
            # Check if exists
            existing = conn.execute('SELECT id FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
            if not existing:
                emp_id = f"BULK{datetime.now().strftime('%Y%m%d%H%M%S')}{added_count}"
                hashed_password = generate_password_hash('Welcome123!') # Default password
                conn.execute('''
                    INSERT INTO users (emp_id, username, email, phone, password, role, salary, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (emp_id, username, email, phone, hashed_password, role, salary, 1, datetime.now().isoformat()))
                added_count += 1
        
        conn.commit()
        conn.close()
        
        audit_log(request.current_user['user_id'], 'BULK_UPLOAD', 'users', added_count)
        return jsonify({'status': 'success', 'message': f'Successfully imported {added_count} employees'})
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500

@app.route('/api/admin/schedule/update', methods=['POST'])
@token_required
@role_required('admin')
def admin_schedule_update():
    data = request.json
    day = data.get('day')
    shift = data.get('shift')
    worker_id = data.get('worker_id')
    new_worker_id = data.get('new_worker_id')
    
    if day is None or shift is None or not worker_id or not new_worker_id:
        return jsonify({'status': 'failed', 'message': 'Missing parameters'}), 400
    
    try:
        schedule_path = 'schedule.json'
        if not os.path.exists(schedule_path):
            return jsonify({'status': 'failed', 'message': 'No schedule file found'}), 404
            
        with open(schedule_path, 'r') as f:
            sch = json.load(f)
            
        # Perform manual replacement
        if day < len(sch) and shift < len(sch[day]):
            workers = sch[day][shift]
            new_worker = None
            
            # Fetch new worker details
            conn = get_db_connection()
            user_data = conn.execute('SELECT id, username, role FROM users WHERE id = ?', (new_worker_id,)).fetchone()
            conn.close()
            
            if user_data:
                new_worker = {
                    "id": user_data['id'],
                    "name": user_data['username'],
                    "role": user_data['role']
                }
            
            if new_worker:
                # Update the worker list
                sch[day][shift] = [w for w in workers if w['id'] != worker_id]
                sch[day][shift].append(new_worker)
                
                with open(schedule_path, 'w') as f:
                    json.dump(sch, f)
                    
                audit_log(request.current_user['user_id'], 'MANUAL_SCHEDULE_UPDATE', 'schedule', f"Day {day} Shift {shift}")
                return jsonify({'status': 'success', 'message': 'Schedule updated successfully'})
            
        return jsonify({'status': 'failed', 'message': 'Worker or schedule block not found'}), 404
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500

@app.route('/api/admin/schedule/auto-generate', methods=['POST'])
@token_required
@role_required('admin')
def admin_schedule_auto_generate():
    try:
        # 1. Predict Needs (7 days, 3 shifts)
        needs = get_predicted_needs(7, 3)
        
        # 2. Generate Schedule
        employees = get_all_employees()
        # Use the generate_schedule wrapper from scheduler.py which handles build_model and solve
        new_schedule = generate_schedule(employees, 7, 3, needs)
        
        if not new_schedule:
            return jsonify({'status': 'failed', 'message': 'AI could not find a valid schedule optimization. Try adjusting constraints.'}), 400

        
        # 3. Save to file (Master Schedule)
        with open('schedule.json', 'w') as f:
            json.dump(new_schedule, f)
            
        audit_log(request.current_user['user_id'], 'AUTO_GENERATE_SCHEDULE', 'schedule', '7 Days Optimized')
        return jsonify({'status': 'success', 'message': 'Schedule optimized and updated successfully.'})
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500

@app.route('/api/leave', methods=['POST'])
def process_leave():
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    
    role = session.get('role', 'employee')
    if role not in ['admin', 'supervisor']:
        return jsonify({"status": "failed", "message": "Forbidden. Only an admin or supervisor can submit leave or alter schedules."}), 403
    
    data = request.json
    emp_id = data.get('employee_id')
    day = data.get('day')
    current_schedule = data.get('current_schedule')
    num_shifts = data.get('num_shifts', 3)
    
    if emp_id is None or day is None: return jsonify({"status": "failed", "message": "Missing parameters"}), 400
        
    conn = get_db_connection()
    user_db = conn.execute('SELECT leave_days, email FROM users WHERE id = ?', (emp_id,)).fetchone()
    dropped_email = user_db['email'] if user_db else None
    if user_db:
        try: leaves = json.loads(user_db['leave_days'])
        except: leaves = []
        if day not in leaves:
            leaves.append(day)
            conn.execute('UPDATE users SET leave_days = ? WHERE id = ?', (json.dumps(leaves), emp_id))
            conn.commit()
    conn.close()
    
    if not current_schedule: return jsonify({"status": "success", "message": "Leave globally mapped."})
        
    employees = get_all_employees()
    sch = current_schedule
    replacements_made = 0
    
    if day < len(sch):
        for s_idx, shift_workers in enumerate(sch[day]):
            if any(w['id'] == emp_id for w in shift_workers):
                res = find_replacement(sch, day, s_idx, emp_id, employees)
                if res['success']:
                    sch = res['new_schedule']
                    replacements_made += 1
                    
                    with open('schedule.json', 'w') as f:
                        json.dump(sch, f)
                        
                    rep_id = res['replacement_id']
                    rep_user = next((e for e in employees if e['id'] == rep_id), None)
                    timing_label = TIMINGS_3_SHIFT[s_idx] if num_shifts == 3 else TIMINGS_2_SHIFT[s_idx]

                    if rep_user:
                        NotificationEngine.send_sms(
                            rep_user['phone'], 
                            f"URGENT: You've been assigned Day {day+1} {timing_label} internally due to external leave clearance."
                        )
                else:
                    return jsonify({"status": "failed", "message": f"Fatal blockage generating replacements."}), 400
    
    NotificationEngine.send_email(
        dropped_email, 
        "Leave Approved Natively", 
        f"Your Day {day+1} request processed successfully. {replacements_made} schedule blocks automatically adapted."
    )
    
    notify_leadership_stakeholders(
        "Leave Approved & Schedule Rebalanced", 
        generate_ai_notification_text('LEAVE_PROCESSED', {'emp_id': emp_id, 'day': day, 'replacements': replacements_made})
    )

    return jsonify({"status": "success", "message": f"Processed leave for Day {day+1} securely.", "data": {"new_schedule": sch}})

# Department Management APIs
@app.route('/api/departments', methods=['GET'])
@token_required
@role_required('hr', 'admin')
def get_departments():
    conn = get_db_connection()
    departments = conn.execute('SELECT * FROM departments ORDER BY name').fetchall()
    conn.close()
    
    dept_list = []
    for dept in departments:
        # Get employee count for each department
        conn = get_db_connection()
        emp_count = conn.execute(
            'SELECT COUNT(*) as count FROM employee_departments WHERE department_id = ?',
            (dept['id'],)
        ).fetchone()['count']
        conn.close()
        
        dept_list.append({
            'id': dept['id'],
            'name': dept['name'],
            'description': dept['description'],
            'min_staff_per_shift': dept['min_staff_per_shift'],
            'max_staff_per_shift': dept['max_staff_per_shift'],
            'employee_count': emp_count,
            'created_at': dept['created_at'],
            'updated_at': dept['updated_at']
        })
    
    return jsonify({'status': 'success', 'data': dept_list})

@app.route('/api/departments', methods=['POST'])
@token_required
@role_required('hr', 'admin')
def create_department():
    data = request.json
    name = data.get('name', '').strip()
    description = data.get('description', '')
    min_staff = data.get('min_staff_per_shift', 1)
    max_staff = data.get('max_staff_per_shift', 10)
    
    if not name:
        return jsonify({'status': 'failed', 'message': 'Department name is required'}), 400
    
    conn = get_db_connection()
    try:
        cursor = conn.execute('''
            INSERT INTO departments (name, description, min_staff_per_shift, max_staff_per_shift, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (name, description, min_staff, max_staff, datetime.now().isoformat(), datetime.now().isoformat()))
        
        dept_id = cursor.lastrowid
        conn.commit()
        
        # Log the action
        audit_log(request.current_user['user_id'], 'CREATE_DEPARTMENT', 'departments', dept_id)
        
        # Notify leadership
        notify_leadership_stakeholders(
            "New Department Created", 
            generate_ai_notification_text('DEPT_CHANGE', {'dept_name': name})
        )
        
        return jsonify({
            'status': 'success',
            'message': 'Department created successfully',
            'data': {'id': dept_id, 'name': name}
        })
    except sqlite3.IntegrityError:
        return jsonify({'status': 'failed', 'message': 'Department name already exists'}), 400
    finally:
        conn.close()

@app.route('/api/employees/assign-department', methods=['POST'])
@token_required
@role_required('hr', 'admin')
def assign_employee_department():
    data = request.json
    employee_id = data.get('employee_id')
    department_id = data.get('department_id')
    role_in_department = data.get('role_in_department', 'staff')
    
    if not employee_id or not department_id:
        return jsonify({'status': 'failed', 'message': 'Employee ID and Department ID are required'}), 400
    
    conn = get_db_connection()
    try:
        conn.execute('''
            INSERT OR REPLACE INTO employee_departments (employee_id, department_id, role_in_department, created_at)
            VALUES (?, ?, ?, ?)
        ''', (employee_id, department_id, role_in_department, datetime.now().isoformat()))
        
        conn.commit()
        
        # Log the action
        audit_log(request.current_user['user_id'], 'ASSIGN_DEPARTMENT', 'employee_departments', employee_id)
        
        # Notify leadership
        notify_leadership_stakeholders(
            "Employee Department Assignment", 
            generate_ai_notification_text('DEPT_CHANGE', {'dept_name': f"ID {department_id}"})
        )
        
        return jsonify({
            'status': 'success',
            'message': 'Employee assigned to department successfully'
        })
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500
    finally:
        conn.close()

# Role-based Dashboard APIs
@app.route('/api/dashboard/hr', methods=['GET'])
@token_required
@role_required('hr', 'admin')
def hr_dashboard():
    conn = get_db_connection()
    
    # Get overall statistics
    total_employees = conn.execute('SELECT COUNT(*) as count FROM users WHERE is_active = 1').fetchone()['count']
    total_departments = conn.execute('SELECT COUNT(*) as count FROM departments').fetchone()['count']
    pending_leaves = conn.execute('SELECT COUNT(*) as count FROM leave_requests WHERE status = "pending"').fetchone()['count']
    
    # Get department-wise statistics
    dept_stats = conn.execute('''
        SELECT d.name, COUNT(ed.employee_id) as employee_count
        FROM departments d
        LEFT JOIN employee_departments ed ON d.id = ed.department_id
        GROUP BY d.id, d.name
        ORDER BY employee_count DESC
    ''').fetchall()
    
    # Get recent activities
    recent_activities = conn.execute('''
        SELECT al.action, al.created_at, u.username
        FROM audit_logs al
        JOIN users u ON al.user_id = u.id
        ORDER BY al.created_at DESC
        LIMIT 10
    ''').fetchall()
    
    conn.close()
    
    return jsonify({
        'status': 'success',
        'data': {
            'total_employees': total_employees,
            'total_departments': total_departments,
            'pending_leaves': pending_leaves,
            'department_stats': [dict(row) for row in dept_stats],
            'recent_activities': [dict(row) for row in recent_activities]
        }
    })

@app.route('/api/dashboard/supervisor', methods=['GET'])
@token_required
@role_required('supervisor', 'hr', 'admin')
@department_access_required
def supervisor_dashboard():
    user_id = request.current_user['user_id']
    user_role = request.current_user['role']
    department_id = request.current_user.get('department_id')
    
    conn = get_db_connection()
    
    # If supervisor, get their department
    if user_role == 'supervisor' and department_id:
        dept_filter = f'WHERE ed.department_id = {department_id}'
    else:
        dept_filter = ''
    
    # Get department employees
    dept_employees = conn.execute(f'''
        SELECT u.id, u.username, u.email, u.role, ed.role_in_department
        FROM users u
        JOIN employee_departments ed ON u.id = ed.employee_id
        {dept_filter}
        WHERE u.is_active = 1
    ''').fetchall()
    
    # Get pending leave requests for department
    pending_leaves = conn.execute(f'''
        SELECT lr.*, u.username as employee_name
        FROM leave_requests lr
        JOIN users u ON lr.employee_id = u.id
        JOIN employee_departments ed ON u.id = ed.employee_id
        {dept_filter}
        WHERE lr.status = "pending"
        ORDER BY lr.created_at DESC
    ''').fetchall()
    
    # Get today's attendance
    today = datetime.now().strftime('%Y-%m-%d')
    attendance_today = conn.execute(f'''
        SELECT a.*, u.username as employee_name
        FROM attendance a
        JOIN users u ON a.employee_id = u.id
        JOIN employee_departments ed ON u.id = ed.employee_id
        {dept_filter}
        WHERE a.date = ?
    ''', (today,)).fetchall()
    
    conn.close()
    
    return jsonify({
        'status': 'success',
        'data': {
            'employees': [dict(row) for row in dept_employees],
            'pending_leaves': [dict(row) for row in pending_leaves],
            'attendance_today': [dict(row) for row in attendance_today]
        }
    })

@app.route('/api/dashboard/employee', methods=['GET'])
@token_required
def employee_dashboard():
    user_id = request.current_user['user_id']
    
    conn = get_db_connection()
    
    # Get employee's schedule for current week
    today = datetime.now()
    start_of_week = (today - datetime.timedelta(days=today.weekday())).strftime('%Y-%m-%d')
    
    schedule = conn.execute('''
        SELECT s.date, s.shift_index, d.name as department_name
        FROM schedules s
        JOIN employee_departments ed ON s.employee_id = ed.employee_id
        JOIN departments d ON ed.department_id = d.id
        WHERE s.employee_id = ? AND s.date >= ?
        ORDER BY s.date, s.shift_index
        LIMIT 7
    ''', (user_id, start_of_week)).fetchall()
    
    # Get employee's attendance for current month
    current_month = today.strftime('%Y-%m')
    attendance = conn.execute('''
        SELECT date, status, check_in_time, check_out_time, overtime_hours
        FROM attendance
        WHERE employee_id = ? AND date LIKE ?
        ORDER BY date DESC
    ''', (user_id, f'{current_month}%')).fetchall()
    
    # Get employee's leave requests
    leave_requests = conn.execute('''
        SELECT date, reason, status, created_at
        FROM leave_requests
        WHERE employee_id = ?
        ORDER BY created_at DESC
        LIMIT 5
    ''', (user_id,)).fetchall()
    
    conn.close()
    
    return jsonify({
        'status': 'success',
        'data': {
            'schedule': [dict(row) for row in schedule],
            'attendance': [dict(row) for row in attendance],
            'leave_requests': [dict(row) for row in leave_requests]
        }
    })

# Attendance Management APIs
@app.route('/api/attendance/check-in', methods=['POST'])
@token_required
def check_in():
    user_id = request.current_user['user_id']
    data = request.json
    shift_index = data.get('shift_index', 0)
    
    today = datetime.now().strftime('%Y-%m-%d')
    check_in_time = datetime.now().strftime('%H:%M:%S')
    
    conn = get_db_connection()
    try:
        # Check if already checked in today
        existing = conn.execute('''
            SELECT id FROM attendance 
            WHERE employee_id = ? AND date = ? AND shift_index = ?
        ''', (user_id, today, shift_index)).fetchone()
        
        if existing:
            return jsonify({'status': 'failed', 'message': 'Already checked in for this shift today'}), 400
        
        conn.execute('''
            INSERT INTO attendance (employee_id, date, shift_index, check_in_time, status, created_at)
            VALUES (?, ?, ?, ?, 'present', ?)
        ''', (user_id, today, shift_index, check_in_time, datetime.now().isoformat()))
        
        conn.commit()
        
        # Log the action
        audit_log(user_id, 'CHECK_IN', 'attendance')
        
        return jsonify({
            'status': 'success',
            'message': 'Checked in successfully',
            'data': {'check_in_time': check_in_time}
        })
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500
    finally:
        conn.close()

@app.route('/api/attendance/check-out', methods=['POST'])
@token_required
def check_out():
    user_id = request.current_user['user_id']
    data = request.json
    shift_index = data.get('shift_index', 0)
    
    today = datetime.now().strftime('%Y-%m-%d')
    check_out_time = datetime.now().strftime('%H:%M:%S')
    
    conn = get_db_connection()
    try:
        # Find today's attendance record
        attendance = conn.execute('''
            SELECT id, check_in_time FROM attendance 
            WHERE employee_id = ? AND date = ? AND shift_index = ?
        ''', (user_id, today, shift_index)).fetchone()
        
        if not attendance:
            return jsonify({'status': 'failed', 'message': 'No check-in record found for today'}), 400
        
        if attendance['check_out_time']:
            return jsonify({'status': 'failed', 'message': 'Already checked out for this shift today'}), 400
        
        # Calculate overtime (simplified - would need work rules in real implementation)
        # This is a placeholder calculation
        overtime_hours = 0  # Calculate based on shift timing and actual hours
        
        conn.execute('''
            UPDATE attendance 
            SET check_out_time = ?, overtime_hours = ?
            WHERE id = ?
        ''', (check_out_time, overtime_hours, attendance['id']))
        
        conn.commit()
        
        # Log the action
        audit_log(user_id, 'CHECK_OUT', 'attendance', attendance['id'])
        
        return jsonify({
            'status': 'success',
            'message': 'Checked out successfully',
            'data': {'check_out_time': check_out_time, 'overtime_hours': overtime_hours}
        })
    except Exception as e:
        return jsonify({'status': 'failed', 'message': str(e)}), 500
    finally:
        conn.close()

# Event Detection and Auto-Rescheduling
@app.route('/api/events/trigger', methods=['POST'])
@token_required
def trigger_event():
    """Trigger events like leave application, absence detection, etc."""
    user_id = request.current_user['user_id']
    data = request.json
    event_type = data.get('event_type')  # 'leave_applied', 'employee_absent', 'shift_swap', 'workload_change'
    
    if not event_type:
        return jsonify({'status': 'failed', 'message': 'Event type is required'}), 400
    
    # Log the event
    audit_log(user_id, f'EVENT_{event_type.upper()}', 'events')
    
    # Here you would implement the auto-rescheduling logic
    # For now, just return success
    notify_leadership_stakeholders("Critical Event Triggered", f"Alert: A '{event_type}' event has been logged in the system. Human intervention may be required.")
    
    return jsonify({
        'status': 'success',
        'message': f'Event {event_type} triggered successfully',
        'data': {'event_type': event_type, 'requires_reschedule': True}
    })

@app.route('/api/get_schedule', methods=['GET'])
def fetch_schedule():
    import os
    if 'user_id' not in session: return jsonify({"status": "failed", "message": "Unauthorized"}), 401
    if not os.path.exists('schedule.json'):
        return jsonify({"status": "failed", "message": "Schedule has not been generated by Admin yet."}), 404
        
    role_filter = request.args.get('role')
    
    with open('schedule.json', 'r') as f:
        sch = json.load(f)
        
    if role_filter:
        filtered_sch = []
        for day in sch:
            day_plan = []
            for shift_workers in day:
                # We need to check the role of each worker in the database
                # since the JSON might not have current role info if it changed
                conn = get_db_connection()
                actual_filtered = []
                for w in shift_workers:
                    u = conn.execute('SELECT role FROM users WHERE id = ?', (w['id'],)).fetchone()
                    if u and u['role'].lower() == role_filter.lower():
                        actual_filtered.append(w)
                conn.close()
                day_plan.append(actual_filtered)
            filtered_sch.append(day_plan)
        return jsonify({"status": "success", "data": {"new_schedule": filtered_sch}})
        
    return jsonify({"status": "success", "data": {"new_schedule": sch}})

# Server Routes and Initialization
def notify_leadership_stakeholders(subject, message):
    """
    Mock function to notify leadership/stakeholders about critical events.
    In a real app, this would send an email/SMS broadcast.
    """
    print(f"STAKEHOLDER ALERT: {subject} - {message}")
    try:
        from notifications import send_admin_alert
        send_admin_alert(subject, message)
    except Exception as e:
        print(f"Failed to send admin alert: {e}")

# Notification and Alerting
def notify_leadership_stakeholders(subject, message):
    """
    Mock function to notify leadership/stakeholders about critical events.
    In a real app, this would send an email/SMS broadcast.
    """
    print(f"STAKEHOLDER ALERT: {subject} - {message}")
    try:
        from notifications import send_admin_alert
        send_admin_alert(subject, message)
    except Exception as e:
        print(f"Failed to send admin alert: {e}")

if __name__ == '__main__':
    # Ensure tables exist ONCE before starting
    init_db()
    
    port = int(os.getenv('APP_PORT', 8081))
    debug_mode = os.getenv('DEBUG', 'True').lower() == 'true'
    print(f"Server starting on port {port}...")
    app.run(debug=debug_mode, port=port)
