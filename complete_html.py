import requests

# Test with manager login and get complete HTML for inspection
session = requests.Session()

# Step 1: Login
login_data = {'username': 'manager', 'password': 'password'}
login_response = session.post('http://localhost:8080/api/login', json=login_data)
print('Login Status:', login_response.status_code)

if login_response.status_code == 200:
    # Step 2: Access main page with session
    main_response = session.get('http://localhost:8080/')
    print('Main Page Status:', main_response.status_code)
    
    # Save complete HTML to file for inspection
    with open('complete_html.html', 'w', encoding='utf-8') as f:
        f.write(main_response.text)
    
    print('Complete HTML saved to complete_html.html for inspection')
    print('Please open complete_html.html in browser to see the issue')
else:
    print('Login failed:', login_response.status_code)
