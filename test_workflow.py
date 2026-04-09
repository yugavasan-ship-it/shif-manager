import requests
import json

print('=== TESTING COMPLETE WORKFLOW ===')

# Test each role with proper login flow
roles = [
    {'username': 'admin', 'password': 'password', 'expected_role': 'admin'},
    {'username': 'manager', 'password': 'password', 'expected_role': 'manager'},
    {'username': 'supervisor', 'password': 'password', 'expected_role': 'supervisor'},
    {'username': 'employee', 'password': 'password', 'expected_role': 'employee'},
    {'username': 'teamlead', 'password': 'password', 'expected_role': 'manager'}  # AI detection test
]

for role_test in roles:
    print(f'\n--- Testing {role_test["username"]} ---')
    
    # Create new session for each test
    session = requests.Session()
    
    # Step 1: Login
    login_data = {'username': role_test['username'], 'password': role_test['password']}
    login_response = session.post('http://localhost:8080/api/login', json=login_data)
    
    if login_response.status_code == 200:
        print(f'  Login: SUCCESS')
        
        # Step 2: Access main page
        main_response = session.get('http://localhost:8080/')
        
        if main_response.status_code == 200:
            # Check if role data is in HTML
            if 'window.USER_ROLE' in main_response.text:
                print(f'  Role Data: FOUND')
                
                # Check if expected dashboard is present
                expected_dashboard = f'{role_test["expected_role"]}-dashboard'
                if f'id="{expected_dashboard}"' in main_response.text:
                    print(f'  Dashboard: {expected_dashboard.upper()} FOUND')
                else:
                    print(f'  Dashboard: {expected_dashboard.upper()} MISSING')
                
                # Check if all dashboards are present
                all_dashboards = ['admin-dashboard', 'manager-dashboard', 'supervisor-dashboard', 'employee-dashboard']
                found_dashboards = [d for d in all_dashboards if f'id="{d}"' in main_response.text]
                print(f'  Total Dashboards Found: {len(found_dashboards)}/4')
                
            else:
                print(f'  Role Data: NOT FOUND')
        else:
            print(f'  Main Page: FAILED ({main_response.status_code})')
    else:
        print(f'  Login: FAILED ({login_response.status_code})')

print('\n=== WORKFLOW TESTING COMPLETE ===')
