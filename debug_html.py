import requests

# Test with manager login and get full HTML
session = requests.Session()

# Step 1: Login
login_data = {'username': 'manager', 'password': 'password'}
login_response = session.post('http://localhost:8080/api/login', json=login_data)
print('Login Status:', login_response.status_code)

if login_response.status_code == 200:
    # Step 2: Access main page with session
    main_response = session.get('http://localhost:8080/')
    print('Main Page Status:', main_response.status_code)
    
    # Save HTML to file for inspection
    with open('debug_html.html', 'w', encoding='utf-8') as f:
        f.write(main_response.text)
    
    print('HTML saved to debug_html.html for inspection')
    print('Search for dashboard elements:')
    
    # Check for all dashboard elements
    dashboards = ['admin-dashboard', 'manager-dashboard', 'supervisor-dashboard', 'employee-dashboard']
    for dashboard in dashboards:
        if f'id="{dashboard}"' in main_response.text:
            print(f'  {dashboard}: FOUND')
        else:
            print(f'  {dashboard}: NOT FOUND')
    
    # Show first 1000 characters of HTML
    print('\\nFirst 1000 chars of HTML:')
    print(main_response.text[:1000])
