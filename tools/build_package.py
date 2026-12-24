"""Κατασκευή πακέτων της «Γραμματεία Σχολείου».

  python tools/build_package.py               → dist/Grammateia_Sxoleiou (φάκελος με runtime), dist/Grammateia_Enimerosi_*.zip
  python tools/build_package.py --arch x86    → dist/Grammateia_Sxoleiou_x86 (Windows 32-bit)
  python tools/build_package.py --update-only → μόνο το αρχείο ενημέρωσης

Runtime: Python 3.12 «embeddable» για Windows. Η εφαρμογή δεν χρειάζεται βιβλιοθήκες τρίτων.
Ποτέ δεν μπαίνουν δεδομένα σχολείου (φάκελος data) στα πακέτα."""
import io, json, re, shutil, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
PY_VERSION = '3.12.10'
X86 = '--arch' in sys.argv and sys.argv[sys.argv.index('--arch') + 1] == 'x86'
EMBED_URL = 'https://www.python.org/ftp/python/%s/python-%s-embed-%s.zip' % (PY_VERSION, PY_VERSION, 'win32' if X86 else 'amd64')
APP = 'Grammateia_Sxoleiou'
SRC_FILES = ['core.py', 'store.py', 'protocol.py', 'sheet.py', 'leaves.py', 'docgen.py', 'eforms.py', 'nomothesia.py', 'compose.py', 'preview.py', 'inbox.py', 'students.py', 'metafora.py', 'cloud.py', 'parousiologio.py', 'oloimero.py', 'imerologio.py', 'anafores.py', 'symmetoxes.py', 'analipsi.py', 'koinotypa.py', 'lawshare.py', 'ekp_myschool.py', 'anaplirwseis.py', 'diavivastika.py', 'access.py', 'draseis/__init__.py', 'draseis/base.py', 'draseis/diary.py', 'draseis/exports.py', 'draseis/reports.py', 'draseis/website.py', 'draseis/page.html', 'draseis/lifelog_phrases.json', 'draseis/ypodeigma_eisagogis_draseon.xlsx', 'server.py', 'suite.py', 'netshare.ps1', 'updater.py', 'preflight.py', 'index.html', 'manual.html', 'app.ico', 'assets/vasi_apofasis.dotx', 'assets/fonts/Literata.ttf', 'assets/fonts/Manrope.ttf', 'assets/fonts/OFL_Literata.txt', 'assets/fonts/OFL_Manrope.txt']
TOP_FILES = ['START.cmd', 'START_KONSOLA.cmd', 'CHECK.cmd', 'README_EL.txt', 'CHANGELOG.txt']
REPO = 'https://github.com/stam1966/grammateia-sxoleiou'


def version():
    return re.search(r"VERSION = '([^']+)'", (ROOT / 'src/core.py').read_text(encoding='utf-8')).group(1)


def app_files():
    files = {}
    for n in SRC_FILES:
        files['src/' + n] = (ROOT / 'src' / n).read_bytes()
    for p in sorted((ROOT / 'src' / 'assets' / 'manual').glob('*.jpg')):   # εικόνες του οδηγού χρήσης
        files['src/assets/manual/' + p.name] = p.read_bytes()
    for p in sorted((ROOT / 'tests').glob('test_*.py')):
        files['tests/' + p.name] = p.read_bytes()
    for n in TOP_FILES:
        if (ROOT / n).exists():
            files[n] = (ROOT / n).read_bytes()
    files['LICENSE.txt'] = (ROOT / 'LICENSE').read_bytes()   # .txt: η ενημέρωση δέχεται στη ρίζα μόνο .cmd/.txt/.json
    for p in sorted(ROOT.glob('UPDATE_*.txt')):
        files[p.name] = p.read_bytes()
    return files


def notes(v):
    p = ROOT / ('UPDATE_' + v.split('-')[0] + '.txt')
    return p.read_text(encoding='utf-8') if p.exists() else ''


def build_update(v, files):
    DIST.mkdir(exist_ok=True)
    out = DIST / ('Grammateia_Enimerosi_' + v.split('-')[0] + '.zip')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('grammateia-update.json', json.dumps({'app': 'grammateia-sxoleiou', 'version': v, 'notes': notes(v)}, ensure_ascii=False, indent=1))
        for n, b in sorted(files.items()):
            z.writestr(n, b)
    print('update:', out, out.stat().st_size)
    return out


def build_runtime(target):
    target.mkdir(parents=True, exist_ok=True)
    print('download', EMBED_URL)
    raw = urllib.request.urlopen(EMBED_URL, timeout=120).read()
    zipfile.ZipFile(io.BytesIO(raw)).extractall(target)
    (target / 'python312._pth').write_text('python312.zip\n.\nLib/site-packages\n../src\nimport site\n', encoding='ascii')
    (target / 'Lib' / 'site-packages').mkdir(parents=True, exist_ok=True)


def build_full(v, files):
    folder = DIST / (APP + ('_x86' if X86 else ''))
    if folder.exists():
        shutil.rmtree(folder)
    build_runtime(folder / 'runtime')
    for n, b in files.items():
        p = folder / n; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
    (folder / 'data').mkdir(exist_ok=True)
    (folder / 'data' / 'README.txt').write_text('Εδώ αποθηκεύονται τα δεδομένα της Γραμματείας (όταν δεν υπάρχει κοινός φάκελος της σουίτας).\n', encoding='utf-8')
    print('full:', folder)
    return folder


if __name__ == '__main__':
    v = version(); files = app_files()
    if not X86:
        build_update(v, files)
    if '--update-only' not in sys.argv:
        build_full(v, files)
    DIST.mkdir(exist_ok=True)
    (DIST / 'VERSION.txt').write_text(v, encoding='utf-8')
    (DIST / 'RELEASE_NOTES.md').write_text(
        '**Νέα εγκατάσταση:** κατεβάστε το `Grammateia_Sxoleiou_Setup.exe` και ανοίξτε το '
        '(Windows 32-bit: `Grammateia_Sxoleiou_Setup_x86.exe`).\n\n'
        'Μόνιμος σύνδεσμος λήψης: ' + REPO + '/releases/latest/download/Grammateia_Sxoleiou_Setup.exe\n\n'
        '**Ενημέρωση υπάρχουσας εγκατάστασης:** μέσα στην εφαρμογή «Ρυθμίσεις εφαρμογής → Ενημέρωση» '
        '(ή σύρετε το `Grammateia_Enimerosi.zip` στο παράθυρο).\n\n'
        'Άδεια: GPL-3.0 · Ιδέα και σχεδιασμός: Σταμάτης Κοκολόγος, εκπαιδευτικός ΠΕ70, 22ο Δημοτικό Σχολείο Λαμίας\n\n```\n' + notes(v) + '\n```\n',
        encoding='utf-8')
