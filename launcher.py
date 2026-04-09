import subprocess
import sys

# Launch backend invisibly decoupled
subprocess.Popen([sys.executable, "app.py"], creationflags=subprocess.CREATE_NEW_CONSOLE)
print("Server decoupled and launched!")
