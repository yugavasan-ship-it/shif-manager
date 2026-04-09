import app
from werkzeug.security import generate_password_hash
from database import get_db_connection
import traceback

def debug_login():
    print("Starting Login Debug...")
    with app.app.test_request_context(json={'username': 'admin', 'password': 'admin123'}):
        try:
            # Ensure admin exists
            conn = get_db_connection()
            user = conn.execute('SELECT * FROM users WHERE username = "admin"').fetchone()
            if not user:
                print("Admin not found. Creating...")
                hp = generate_password_hash('admin123')
                conn.execute('INSERT INTO users (username, password, role) VALUES ("admin", ?, "admin")', (hp,))
                conn.commit()
            conn.close()
            
            # Call login route
            resp = app.api_login()
            print("Response:", resp.get_json())
        except Exception as e:
            print("LOGIN FAILED WITH ERROR:")
            traceback.print_exc()

if __name__ == "__main__":
    debug_login()
