import requests

# Test with manager login
session = requests.Session()
login_data = {'username': 'manager', 'password': 'password'}
login_response = session.post('http://localhost:8080/api/login', json=login_data)

if login_response.status_code == 200:
    main_response = session.get('http://localhost:8080/')
    html_content = main_response.text
    
    # Check for dashboards with different patterns
    dashboards = ['admin-dashboard', 'manager-dashboard', 'supervisor-dashboard', 'employee-dashboard']
    
    print('Checking dashboard presence:')
    for dashboard in dashboards:
        if f'id="{dashboard}"' in html_content:
            print(f'  {dashboard}: FOUND')
        elif f"id='{dashboard}'" in html_content:
            print(f'  {dashboard}: FOUND (single quotes)')
        elif f'id={dashboard}' in html_content:
            print(f'  {dashboard}: FOUND (no quotes)')
        else:
            print(f'  {dashboard}: NOT FOUND')
    
    # Show a snippet of HTML around dashboards
    print('\nHTML snippet around dashboards:')
    start = html_content.find('dashboard')
    if start != -1:
        print(html_content[start:start+500])
