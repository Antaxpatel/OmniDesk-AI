import subprocess
import time
import requests
import sys

p = subprocess.Popen(['python', 'app.py'], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
try:
    time.sleep(4)
    r = requests.get('http://127.0.0.1:5000/models', timeout=10)
    print('MODELS', r.status_code)
    r2 = requests.get('http://127.0.0.1:5000/', timeout=10)
    print('ROOT', r2.status_code)
except Exception as e:
    print('ERROR', repr(e))
    sys.exit(1)
finally:
    p.terminate()
    try:
        p.wait(timeout=5)
    except subprocess.TimeoutExpired:
        p.kill()
