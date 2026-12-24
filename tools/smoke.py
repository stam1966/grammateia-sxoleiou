"""Έλεγχος λειτουργίας σε Windows με το πραγματικό runtime (GitHub Actions): εκκίνηση υπηρεσίας,
καταχώριση, απάντηση, φύλλο αντιγραφής, αρχείο ενημέρωσης."""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ['SCHOOLAPPS_CONFIG'] = str(Path(tempfile.mkdtemp()) / 'suite.json')   # να μην αγγίξει ρυθμίσεις του υπολογιστή
sys.path.insert(0, str(ROOT / 'src'))
import core, updater

(ROOT / 'data').mkdir(exist_ok=True)
proc = subprocess.Popen([sys.executable, '-X', 'utf8', str(ROOT / 'src' / 'server.py'), '--no-browser', '--stay'], cwd=str(ROOT))
try:
    url = None
    for _ in range(80):
        time.sleep(0.5)
        f = ROOT / 'data' / 'app.url'
        if f.exists():
            url = f.read_text(encoding='utf-8').strip(); break
    assert url, 'server did not start'
    page = urllib.request.urlopen(url, timeout=10).read().decode('utf-8')
    assert 'Γραμματεία Σχολείου' in page and core.VERSION in page
    token = page.split("const TOKEN='", 1)[1].split("'", 1)[0]

    def post(path, body):
        req = urllib.request.Request(url.rstrip('/') + path, data=json.dumps(body).encode(), method='POST',
                                     headers={'Content-Type': 'application/json', 'X-App-Token': token})
        return json.loads(urllib.request.urlopen(req, timeout=20).read())
    post('/api/access/save', {'on': {'protocol': True}})
    r = post('/api/protocol/add', {'kind': 'in', 'fields': {'authority': 'Δ/νση Π.Ε.', 'summary': 'Δοκιμή'}})
    post('/api/protocol/side', {'year': r['year'], 'id': r['entry']['id'], 'side': 'out', 'fields': {'to': 'Δ/νση Π.Ε.', 'summary': 'Απάντηση'}})
    html = urllib.request.urlopen(url.rstrip('/') + '/api/protocol/sheet?t=%s&year=%s' % (token, r['year']), timeout=10).read().decode('utf-8')
    assert 'Δοκιμή' in html and 'Απάντηση' in html
    print('server OK', url, 'aa', r['entry']['aa'])
finally:
    proc.terminate()
    proc.wait(10)
for p in (ROOT / 'dist').glob('Grammateia_Enimerosi_*.zip') if (ROOT / 'dist').exists() else []:
    man, files = updater.read(p.read_bytes()); print('update zip OK', man['version'], len(files))
print('SMOKE OK')
