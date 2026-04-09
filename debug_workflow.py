import requests

# Test with manager login and debug the role interface
session = requests.Session()

# Step 1: Login
login_data = {'username': 'manager', 'password': 'password'}
login_response = session.post('http://localhost:8080/api/login', json=login_data)
print('Login Status:', login_response.status_code)

if login_response.status_code == 200:
    # Step 2: Access main page with session
    main_response = session.get('http://localhost:8080/')
    print('Main Page Status:', main_response.status_code)
    
    # Check if role data is in HTML
    if 'window.USER_ROLE' in main_response.text:
        print('Role data found in HTML!')
        
        # Extract role value
        import re
        match = re.search(r'window\.USER_ROLE = [\'\"]([^\'\"]+)[\'\"]', main_response.text)
        if match:
            role_value = match.group(1)
            print(f'Role detected: {role_value}')
            
            # Check if the correct dashboard should be active
            expected_dashboard = f'{role_value}-dashboard'
            print(f'Expected active dashboard: {expected_dashboard}')
            
            # Check if the active class is being applied
            if f'class="dashboard-grid" id="{expected_dashboard}"' in main_response.text:
                print(f'Dashboard HTML structure found')
                
                # Look for active class
                if f'id="{expected_dashboard}" class="dashboard-grid active"' in main_response.text:
                    print(f'Active class properly applied to {expected_dashboard}')
                else:
                    print(f'Active class NOT applied to {expected_dashboard}')
                    print('Dashboard HTML snippet:', main_response.text[main_response.text.find(expected_dashboard)-100:main_response.text.find(expected_dashboard)+200])
            else:
                print(f'Dashboard HTML structure NOT found')
    else:
        print('No role data found in HTML')
else:
    print('Login failed:', login_response.status_code)
