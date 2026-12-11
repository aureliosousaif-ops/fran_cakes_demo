import urllib.request
try:
    r = urllib.request.urlopen('http://127.0.0.1:8001/health/', timeout=5)
    print(r.status)
    print(r.read().decode()[:200])
except Exception as e:
    print('ERR', e)
