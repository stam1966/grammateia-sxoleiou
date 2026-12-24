"""Έλεγχοι της τοπικής υπηρεσίας: ασφάλεια (κλειδί, Host), ροή πρωτοκόλλου μέσω API, εκτυπώσεις."""
import json, os, sys, tempfile, threading, unittest, urllib.request, urllib.error
from http.server import ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, server, suite


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(cls.tmp.name) / 'cfg' / 'suite.json')
        cls.old = core.ROOT; core.ROOT = Path(cls.tmp.name) / 'app'
        (core.ROOT / 'src').mkdir(parents=True)
        (core.ROOT / 'src' / 'index.html').write_text('<title>Γραμματεία</title>__VERSION__ __TOKEN__', encoding='utf-8')
        server.ROOT = core.ROOT; core.save_school({'protocol_on': True})      # το πρωτόκολλο είναι κλειστό από την αρχή
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = 'http://127.0.0.1:%d' % cls.srv.server_port

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()
        core.ROOT = cls.old; server.ROOT = cls.old
        os.environ.pop('SCHOOLAPPS_CONFIG', None)
        cls.tmp.cleanup()

    def post(self, path, body=None, token=True):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method='POST',
                                     headers={'Content-Type': 'application/json', **({'X-App-Token': server.TOKEN} if token else {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as ex:
            return ex.code, json.loads(ex.read() or b'{}')

    def test_security(self):
        self.assertEqual(self.post('/api/state', token=False)[0], 403)
        page = urllib.request.urlopen(self.base + '/', timeout=10).read().decode()
        self.assertIn(core.VERSION, page); self.assertIn(server.TOKEN, page)
        with self.assertRaises(urllib.error.HTTPError):          # εκτύπωση χωρίς κλειδί
            urllib.request.urlopen(self.base + '/api/protocol/sheet?year=2026', timeout=10)

    def test_flow(self):
        st, s = self.post('/api/state'); self.assertEqual(st, 200)
        self.assertEqual(s['summary']['next'], 1)
        st, r = self.post('/api/protocol/add', {'kind': 'in', 'fields': {'received': core.today(), 'authority': 'ΔΙΠΕ', 'summary': 'Εγκύκλιος'}})
        self.assertEqual(st, 200); y, e = r['year'], r['entry']
        st, r = self.post('/api/protocol/side', {'year': y, 'id': e['id'], 'side': 'out', 'fields': {'to': 'ΔΙΠΕ', 'summary': 'Απάντηση'}})
        self.assertEqual(r['entry']['aa'], e['aa'])
        st, r = self.post('/api/protocol/add', {'kind': 'in', 'fields': {'authority': '', 'summary': 'x'}})
        self.assertEqual(st, 400); self.assertIn('αρχή', r['error'])
        st, L = self.post('/api/protocol/list', {'year': y})
        self.assertEqual(len(L['entries']), 1); self.assertEqual(L['summary']['pending'], 1)
        html = urllib.request.urlopen(self.base + '/api/protocol/sheet?t=%s&year=%s' % (server.TOKEN, y), timeout=10).read().decode()
        self.assertIn('Εγκύκλιος', html); self.assertIn('Απάντηση', html)
        st, r = self.post('/api/protocol/copied', {'year': y, 'ids': [e['id']], 'side': 'both'})
        self.assertEqual(r['changed'], 2)
        st, L = self.post('/api/protocol/list', {'year': y, 'only': 'pending'}); self.assertEqual(L['entries'], [])
        st, r = self.post('/api/poll', {'year': y}); self.assertGreater(r['protocol'], 0)

    def test_deputy_cannot_change_school(self):
        root = Path(self.tmp.name) / 'Σχολικές Εφαρμογές'
        suite.save_machine({'root': str(root), 'role': 'deputy', 'confirmed': True}); core.save_school({'protocol_on': True})
        try:
            st, r = self.post('/api/school/save', {'name': 'Χ'}); self.assertEqual(st, 400)
            st, r = self.post('/api/protocol/add', {'kind': 'out', 'fields': {'to': 'Χ', 'summary': 'Υ'}}); self.assertEqual(st, 200)
            self.assertTrue((root / 'Γραμματεία' / 'protokollo').exists())
        finally:
            suite.save_machine({'root': '', 'role': 'director', 'confirmed': True})


    def test_leaves(self):
        import base64, test_leaves
        st, r = self.post('/api/leaves/template', {'files': [{'name': 'Απόφαση Κανονικής άδειας.dotx', 'data': base64.b64encode(test_leaves.template()).decode()}]})
        self.assertEqual(st, 200); self.assertEqual(r['results'][0]['type'], 'regular')
        t = core.save_teacher({'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ70'})
        st, c = self.post('/api/leaves/count', {'type': 'regular', 'from': '2026-12-18', 'to': '2026-12-23'})
        self.assertEqual(c['days'], 4)
        body = {'type': 'regular', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-23', 'req_no': '7', 'req_date': '2026-12-11', 'dec_date': '2026-12-12'}
        st, p = self.post('/api/leaves/preview', {k: v for k, v in body.items() if k not in ('req_no', 'req_date')})
        self.assertEqual(st, 200, p); self.assertIn('<mark>', p['html']); self.assertIn('Νικολάου', p['html'])
        self.assertIn('αρ. πρωτ. απόφασης', p['missing']); self.assertIn('αρ. πρωτ. ή ημερομηνία αίτησης', p['missing'])
        self.assertEqual(self.post('/api/leaves/preview', {'type': 'regular'})[1]['html'], '')
        raw = urllib.request.urlopen(self.base + '/fonts/manrope.ttf', timeout=10).read(); self.assertGreater(len(raw), 10000)
        man = urllib.request.urlopen(self.base + '/manual', timeout=10).read().decode()
        self.assertIn('Οδηγός χρήσης', man)
        import re as _re
        for img in set(_re.findall(r'src="(/manual/[a-z0-9_]+\.jpg)"', man)):   # όλες οι εικόνες υπάρχουν
            self.assertGreater(len(urllib.request.urlopen(self.base + img, timeout=10).read()), 5000, img)
        with self.assertRaises(Exception):
            urllib.request.urlopen(self.base + '/manual/../server.py', timeout=10)
        st, r = self.post('/api/leaves/save', body); self.assertEqual(st, 200, r)
        self.assertTrue((core.data_dir() / r['entry']['file']).exists())
        st, L = self.post('/api/leaves/list', {'year': r['year']}); self.assertEqual(len(L['entries']), 1)
        dec = core.data_dir() / r['entry']['file']
        old_pdf = dec.with_name('Αίτηση παλιάς έκδοσης.pdf'); old_pdf.write_bytes(b'%PDF-1.4')
        import time as _t
        server.tidy_documents(now=_t.time() + 30)                 # η απόφαση της ημέρας μένει, η αίτηση φεύγει
        self.assertTrue(dec.exists()); self.assertFalse(old_pdf.exists())
        server.tidy_documents(now=_t.time() + 2 * 86400)          # μετά από μία ημέρα σβήνεται και η απόφαση
        self.assertFalse(dec.exists())
        opened, keep = [], server.protocol.open_file
        server.protocol.open_file = opened.append
        try:
            st, o = self.post('/api/leaves/open', {'year': r['year'], 'id': r['entry']['id']}); self.assertEqual(st, 200, o)
        finally:
            server.protocol.open_file = keep
        self.assertTrue(opened and opened[0].exists())            # ξαναφτιάχτηκε από την καταγραφή
        html = urllib.request.urlopen(self.base + '/api/leaves/print?t=%s&year=%s' % (server.TOKEN, r['year']), timeout=10).read().decode()
        self.assertIn('Νικολάου Ελένη', html)
        old = (server.suite.shared, server.role)                  # Υποδιευθυντής σε κοινό φάκελο: όχι άδειες
        server.suite.shared = lambda: True; server.role = lambda: 'deputy'
        try:
            st2, e2 = self.post('/api/leaves/list', {'year': r['year']}); self.assertEqual(st2, 400); self.assertIn('Διεύθυνσης', e2['error'])
            self.assertFalse(self.post('/api/state')[1]['leaves_ok'])
        finally:
            server.suite.shared, server.role = old
        st, _ = self.post('/api/leaves/delete', {'year': r['year'], 'id': r['entry']['id']}); self.assertEqual(st, 200)
        self.assertFalse(opened[0].exists())

    def test_base_template_and_programs(self):
        import base64, test_compose
        st, r = self.post('/api/leaves/template', {'files': [{'name': 'βάση.dotx', 'type': '_base', 'data': base64.b64encode(test_compose.base_doc()).decode()},
                                                              {'name': 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', 'data': base64.b64encode(test_compose.type_doc()).decode()}]})
        self.assertEqual(st, 200); self.assertTrue(r['base']['has']); self.assertEqual([x.get('error') for x in r['results']], [None, None])
        self.assertEqual(core.school()['region'], 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ Α/ΘΜΙΑΣ & Β/ΘΜΙΑΣ ΕΚΠ/ΣΗΣ\nΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ')   # από τη βάση
        st, r = self.post('/api/programs/save', {'name': 'ΕΣΠΑ', 'logo': base64.b64encode(test_compose.png()).decode()})
        self.assertEqual(st, 200)
        raw = urllib.request.urlopen(self.base + '/api/programs/logo?t=%s&id=%s' % (server.TOKEN, r['program']['id']), timeout=10).read()
        self.assertTrue(raw.startswith(b'\x89PNG'))
        st, r = self.post('/api/leaves/template/delete', {'type': 'blood'}); self.assertFalse(next(t for t in r['types'] if t['id'] == 'blood')['has'])

if __name__ == '__main__':
    unittest.main()
