import jwt
import datetime
from functools import wraps
from flask import request, jsonify, current_app
from database import get_db_connection

SECRET_KEY = 'shift_manager_jwt_secret_key_2024'

def generate_token(user_id, username, role, department_id=None):
    """Generate JWT token for authenticated user"""
    payload = {
        'user_id': user_id,
        'username': username,
        'role': role,
        'department_id': department_id,
        'exp': datetime.datetime.utcnow() + datetime.timedelta(hours=24),
        'iat': datetime.datetime.utcnow()
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm='HS256')
    return token.decode('utf-8') if isinstance(token, bytes) else token

def decode_token(token):
    """Decode JWT token and return payload"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def token_required(f):
    """Decorator to require JWT token for API endpoints"""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'status': 'failed', 'message': 'Token is missing'}), 401
        
        try:
            # Remove 'Bearer ' prefix if present
            if token.startswith('Bearer '):
                token = token[7:]
            
            payload = decode_token(token)
            if not payload:
                return jsonify({'status': 'failed', 'message': 'Token is invalid or expired'}), 401
            
            # Add user info to request context
            request.current_user = payload
            return f(*args, **kwargs)
        except Exception as e:
            return jsonify({'status': 'failed', 'message': 'Token validation failed'}), 401
    
    return decorated

def role_required(*allowed_roles):
    """Decorator to require specific roles"""
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not hasattr(request, 'current_user'):
                return jsonify({'status': 'failed', 'message': 'Authentication required'}), 401
            
            user_role = request.current_user.get('role')
            if user_role not in allowed_roles:
                return jsonify({'status': 'failed', 'message': 'Insufficient permissions'}), 403
            
            return f(*args, **kwargs)
        return decorated
    return decorator

def department_access_required(f):
    """Decorator to ensure user can access department data"""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not hasattr(request, 'current_user'):
            return jsonify({'status': 'failed', 'message': 'Authentication required'}), 401
        
        user_role = request.current_user.get('role')
        department_id = request.current_user.get('department_id')
        
        # HR and Admin can access all departments
        if user_role in ['hr', 'admin']:
            return f(*args, **kwargs)
        
        # Supervisors and Employees must have department
        if not department_id:
            return jsonify({'status': 'failed', 'message': 'Department assignment required'}), 403
        
        return f(*args, **kwargs)
    return decorated

def get_user_permissions(user_id):
    """Get user permissions based on role and department"""
    conn = get_db_connection()
    user = conn.execute('SELECT role, id FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    
    if not user:
        return {}
    
    role = user['role']
    permissions = {
        'hr': {
            'can_view_all_employees': True,
            'can_edit_schedules': True,
            'can_approve_leaves': True,
            'can_manage_departments': True,
            'can_view_reports': True,
            'can_manage_settings': True
        },
        'supervisor': {
            'can_view_department_employees': True,
            'can_edit_department_schedules': True,
            'can_approve_department_leaves': True,
            'can_view_department_reports': True
        },
        'employee': {
            'can_view_own_schedule': True,
            'can_request_leave': True,
            'can_view_own_attendance': True
        },
        'admin': {
            'can_view_all_employees': True,
            'can_edit_schedules': True,
            'can_approve_leaves': True,
            'can_manage_departments': True,
            'can_view_reports': True,
            'can_manage_settings': True,
            'can_manage_users': True
        }
    }
    
    return permissions.get(role, {})

def audit_log(user_id, action, table_name=None, record_id=None, old_values=None, new_values=None, ip_address=None):
    """Create audit log entry for security tracking"""
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO audit_logs (user_id, action, table_name, record_id, old_values, new_values, ip_address, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, action, table_name, record_id, old_values, new_values, ip_address, datetime.datetime.now().isoformat()))
    conn.commit()
    conn.close()
