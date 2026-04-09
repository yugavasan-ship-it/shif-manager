import threading
import time
import requests
import sys

# Patch sys.argv so Flask doesn't try to read command line args from this test runner
sys.argv = ['app.py']

try:
    import app

    def run_flask():
        app.app.run(debug=False, port=5000)

    t = threading.Thread(target=run_flask)
    t.daemon = True
    t.start()

    time.sleep(3) # Wait for startup

    try:
        response = requests.get('http://127.0.0.1:5000/')
        print("SUCCESS! Flask is running. Response code:", response.status_code)
        with open('success.log', 'w') as f:
            f.write(f"Server is up and responded with: {response.status_code}")
    except Exception as e:
        print("FAILED TO CONNECT TO FLASK:", str(e))
        with open('failure.log', 'w') as f:
            f.write(str(e))
except Exception as e:
    import traceback
    with open('import_error.log', 'w') as f:
        f.write(traceback.format_exc())
