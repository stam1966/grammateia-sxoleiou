"""Εικόνες του οδηγού χρήσης (src/assets/manual/*.jpg), μόνο με ψεύτικα στοιχεία.

  python tools/manual_shots.py [όνομα ...]     (χρειάζεται playwright + chromium· δεν μπαίνει στα πακέτα)

Κανένα πραγματικό στοιχείο σχολείου ή προσώπου: ονόματα, υποδείγματα και αιτήσεις φτιάχνονται εδώ."""
import base64, io, json, os, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'src' / 'assets' / 'manual'
sys.path.insert(0, str(ROOT / 'tests'))
os.environ['GRAMMATEIA_TEST_PLAIN_KEY'] = '1'

TEACHERS = [('Αθανασίου Ελένη', 'ΠΕ70'), ('Βασιλείου Γιώργος', 'ΠΕ70'), ('Γεωργίου Άννα', 'ΠΕ06'),
            ('Δημητρίου Κώστας', 'ΠΕ11'), ('Ευαγγέλου Σοφία', 'ΠΕ70'), ('Ζαχαρίου Νίκος', 'ΠΕ79.01')]


def setup(app):
    """Ψεύτικο σχολείο στον φάκελο app/data."""
    import test_leaves, test_eforms, test_inbox_students
    code = r'''
import sys, json, base64; sys.path.insert(0, 'src'); sys.path.insert(0, %r)
import core, leaves, inbox, compose, students
import test_leaves, test_eforms, test_inbox_students as T
core.save_school({'name': 'Δημοτικό Σχολείο Παραδείγματος', 'city': 'Λαμία', 'director': 'Ιωάννου Μαρία'})
ids = {}
for i, (n, k) in enumerate(%r):
    rel = 'αναπληρωτής' if k == 'ΠΕ79.01' else 'μόνιμος'
    ids[n] = core.save_teacher({'name': n, 'klados': k, 'am': str(600100 + i * 137), 'relation': rel})['id']
core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'klados': 'ΠΕ06'})
tpl = base64.b64encode(test_leaves.dipe_template()).decode()
for tid in ('regular', 'sick_short', 'sick', 'child_sick'):
    leaves.save_template(tid, 'Απόφαση.dotx', tpl)
fields = dict(test_eforms.FIELDS)
inbox.add(inbox.parse_message(T.mail(pdf=test_eforms.plain_pdf(fields))))
students.import_xlsx(T.xlsx([T.section('_Α ΤΑΞΗ', 'Α', [('Αλεξίου', 'Νίκος'), ('Βασιλείου', 'Άννα'), ('Γεωργίου', 'Ελένη')]),
                             T.section('_Β ΤΑΞΗ', 'Β', [('Δημητρίου', 'Κώστας'), ('Ζαχαρίου', 'Μαρία')])]))
print(json.dumps(ids, ensure_ascii=False))
''' % (str(ROOT / 'tests'), TEACHERS)
    env = dict(os.environ, SCHOOLAPPS_CONFIG=str(app.parent / 'cfg' / 'suite.json'), GRAMMATEIA_TEST_PLAIN_KEY='1')
    r = subprocess.run([sys.executable, '-c', code], cwd=str(app), env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    return env, json.loads(r.stdout.strip().splitlines()[-1])


def main(only):
    from playwright.sync_api import sync_playwright
    from PIL import Image
    tmp = Path(tempfile.mkdtemp()); app = tmp / 'app'
    shutil.copytree(ROOT / 'src', app / 'src', ignore=shutil.ignore_patterns('manual'))
    env, ids = setup(app)
    pr = subprocess.Popen([sys.executable, '-X', 'utf8', str(app / 'src' / 'server.py'), '--no-browser', '--stay'], cwd=str(app), env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(100):
            time.sleep(0.2)
            if (app / 'data' / 'app.url').exists():
                break
        url = (app / 'data' / 'app.url').read_text().strip()
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': 1366, 'height': 768})
            pg.on('dialog', lambda d: d.accept())
            pg.goto(url); pg.wait_for_selector('#side button'); pg.wait_for_timeout(600)
            api = lambda path, body: pg.evaluate('([p,b])=>api(p,b)', [path, body])

            def shot(name, clip=None):
                if only and name not in only:
                    return
                png = pg.screenshot(clip=clip) if clip else pg.screenshot()
                im = Image.open(io.BytesIO(png)).convert('RGB')
                im.save(OUT / (name + '.jpg'), quality=78, optimize=False, progressive=True)
                print('shot', name)

            def go(page, wait=700):
                pg.evaluate('p=>go(p)', page); pg.wait_for_timeout(wait)

            # μερικές άδειες στο βιβλίο
            T = list(ids.values())
            for t, ty, a, z, rn in ((T[0], 'regular', '2026-12-14', '2026-12-16', '101'), (T[1], 'sick_short', '2026-12-15', '2026-12-15', '108'),
                                    (T[3], 'regular', '2026-12-17', '2026-12-18', '112'), (T[4], 'child_sick', '2026-12-10', '2026-12-11', '95')):
                body = {'type': ty, 'teacher_id': t, 'from': a, 'to': z, 'req_no': rn, 'req_date': '2026-12-09', 'dec_date': '2026-12-12',
                        'dec_no': str(int(rn) + 1)}
                body['extra'] = {'cert_date': '2026-12-09', 'doc_date': '2026-12-15', 'doc_kind': 'decl'}
                api('/api/leaves/save', body)
            pg.evaluate('load()'); pg.wait_for_timeout(500)
            go('home'); shot('arxiki')
            api('/api/inbox/config', {'on': False, 'host': 'mail.sch.gr', 'port': 993, 'user': ''})
            go('inbox'); shot('eiserxomena_rythmisi')
            api('/api/inbox/config', {'on': True, 'host': 'mail.sch.gr', 'port': 993, 'user': 'mail-sxoleiou', 'password': 'x'})
            pg.evaluate('load()'); pg.wait_for_timeout(300)
            go('inbox'); shot('eiserxomena')
            pg.click('[data-take]'); pg.wait_for_timeout(1800)
            pg.evaluate("document.querySelectorAll('*').forEach(e=>{if(e.scrollTop)e.scrollTop=0})"); pg.wait_for_timeout(200)
            shot('apofasi_apo_aitisi')
            pg.fill('#lv-rno', '120'); pg.wait_for_timeout(1500)
            pg.evaluate("document.querySelector('.pvwrap').scrollIntoView({block:'start'})"); pg.wait_for_timeout(300)
            shot('apofasi_proepiskopisi')
            pg.evaluate("ui.form=null;ui.imp=null"); go('leave', 900)
            pg.select_option('#lv-t', ids['Βασιλείου Γιώργος']); pg.wait_for_timeout(300)
            pg.select_option('#lv-type', 'regular'); pg.wait_for_timeout(500)
            for d in ('21', '23'):
                pg.click('[data-d="2026-12-%s"]' % d); pg.wait_for_timeout(400)
            pg.fill('#lv-rno', '131'); pg.wait_for_timeout(1500)
            shot('nea_apofasi')
            pg.evaluate("document.querySelector('#lv-from').closest('.field').scrollIntoView({block:'start'})"); pg.wait_for_timeout(300)
            shot('imerologio')
            go('leavebook'); shot('vivlio_adeion')
            go('templates'); shot('ypodeigmata')
            go('programs'); shot('anaplirotes')
            go('teachers'); shot('ekpaideftikoi')
            go('school'); shot('stoixeia_sxoleiou')
            go('students'); shot('mathites')
            law = os.environ.get('LAW_ROOT')                          # δημόσια νομοθεσία (legislation.db), αν δοθεί
            if law:
                api('/api/law/root', {'path': law}); pg.evaluate('ui.law=null')
                go('law', 900); pg.fill('#lw-q', 'εφημερ'); pg.click('#lw-go'); pg.wait_for_timeout(1500); shot('nomothesia')
                go('lawcat', 1200); shot('nomothesia_katalogos')
            go('settings', 1200)
            pg.evaluate(r"""document.querySelectorAll('#content p').forEach(p=>{p.innerHTML=p.innerHTML.replace(/Φάκελος δεδομένων της Γραμματείας: [^<]*/,'Φάκελος δεδομένων της Γραμματείας: C:\\Users\\Διεύθυνση\\AppData\\Local\\Programs\\GrammateiaSxoleiou\\data')})""")
            pg.evaluate("document.querySelectorAll('.lrst,#lrst').forEach(e=>e.innerHTML=e.innerHTML)")
            shot('rythmiseis')
            pg.evaluate("document.querySelector('#xfer').scrollIntoView({block:'start'})"); pg.wait_for_timeout(300)
            shot('metafora')
            pg.evaluate("document.querySelector('#lawset').scrollIntoView({block:'start'})"); pg.wait_for_timeout(300)
            pg.evaluate(r"""(()=>{const i=document.querySelector('#lr');if(i)i.value='C:\\Users\\Διεύθυνση\\Documents\\Νομοθεσία'})()""")
            shot('rythmiseis_2')
            b.close()
    finally:
        pr.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main(set(sys.argv[1:]))
