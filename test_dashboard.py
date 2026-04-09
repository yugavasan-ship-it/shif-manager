import requests

# Test with manager login and check HTML structure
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
            
            # Check if the dashboard sections are actually in the HTML
            if role_value == 'manager':
                if 'manager-dashboard' in main_response.text:
                    print('Manager dashboard section FOUND in HTML')
                else:
                    print('Manager dashboard section NOT FOUND in HTML')
                    
                # Look for manager dashboard content
                if 'Manager Dashboard' in main_response.text:
                    print('Manager Dashboard title FOUND')
                else:
                    print('Manager Dashboard title NOT FOUND')
                    
                # Look for dashboard grid structure
                if 'dashboard-grid' in main_response.text:
                    print('Dashboard grid structure FOUND')
                else:
                    print('Dashboard grid structure NOT FOUND')
    else:
        print('No role data found in HTML')
else:
    print('Login failed:', login_response.status_code)
