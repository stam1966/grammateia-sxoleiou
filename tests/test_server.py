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
        server.ROOT = core.ROOT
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
        suite.save_machine({'root': str(root), 'role': 'deputy', 'confirmed': True})
        try:
            st, r = self.post('/api/school/save', {'name': 'Χ'}); self.assertEqual(st, 400)
            st, r = self.post('/api/protocol/add', {'kind': 'out', 'fields': {'to': 'Χ', 'summary': 'Υ'}}); self.assertEqual(st, 200)
            self.assertTrue((root / 'Γραμματεία' / 'protokollo').exists())
        finally:
            suite.save_machine({'root': '', 'role': 'director', 'confirmed': True})


if __name__ == '__main__':
    unittest.main()
