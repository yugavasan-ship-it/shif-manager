import os
import subprocess

with open('server_stdout.log', 'w') as out, open('server_stderr.log', 'w') as err:
    p = subprocess.Popen('python app.py', shell=True, stdout=out, stderr=err)
    p.wait(timeout=10)
    
print("Process exited with code:", p.returncode)
