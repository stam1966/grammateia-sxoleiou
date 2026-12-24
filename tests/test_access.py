"""Λειτουργίες και δικαιώματα του δεύτερου υπολογιστή: ο έλεγχος γίνεται στην υπηρεσία, όχι μόνο στο μενού."""
import json, os, re, sys, tempfile, threading, unittest, urllib.request, urllib.error
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
SRC = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(SRC))
import access, anaplirwseis, core, server, store, suite

LEGACY_DEPUTY = {'draseis': 'off', 'zoi': 'off', 'site': 'off', 'leaves': 'off', 'espa': 'off', 'inbox': 'off'}       # ό,τι ίσχυε έως την 0.3.10


class Access(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); t = Path(self.tmp.name)
        os.environ['SCHOOLAPPS_CONFIG'] = str(t / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = server.ROOT = t / 'app'
        (core.ROOT / 'src').mkdir(parents=True); (core.ROOT / 'src' / 'index.html').write_text('x', encoding='utf-8')
        self.sib = suite.siblings; suite.siblings = lambda: {'orologio': False, 'efimeries': False}
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = 'http://127.0.0.1:%d' % self.srv.server_port
        self.share = t / 'κοινός'; self.share.mkdir()

    def tearDown(self):
        access.PREVIEW[0] = False; suite.siblings = self.sib
        self.srv.shutdown(); self.srv.server_close()
        core.ROOT = server.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def post(self, path, body=None, ok=True):
        req = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method='POST',
                                     headers={'Content-Type': 'application/json', 'X-App-Token': server.TOKEN})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                out = json.loads(r.read()); st = 200
        except urllib.error.HTTPError as ex:
            out = json.loads(ex.read() or b'{}'); st = ex.code
        if ok is not None:
            self.assertEqual(st == 200, ok, (path, out))
        return out

    def connect(self):
        self.post('/api/school/save', {'name': 'Δοκιμαστικό', 'level': 'dimotiko'})
        self.post('/api/suite/connect', {'root': str(self.share), 'role': 'director', 'pin': '1234'})

    def as_deputy(self):
        suite.save_machine({'role': 'deputy', 'confirmed': False})

    def as_director(self):
        suite.save_machine({'role': 'director', 'confirmed': True})

    def test_every_address_is_mapped(self):
        """Κάθε διεύθυνση της υπηρεσίας ανήκει σε λειτουργία ή στα κοινά· αλλιώς θα απαντούσε «άγνωστη ενέργεια»."""
        src = (SRC / 'server.py').read_text(encoding='utf-8')
        found = set(re.findall(r"'(/(?:api|print|export)/[a-z/_-]*[a-z])'", src)); self.assertGreater(len(found), 120)
        self.assertEqual([p for p in sorted(found) if not access.CORE.match(p) and not access.modules_of(p)], [])
        page = (SRC / 'index.html').read_text(encoding='utf-8')
        used = set(re.findall(r"['`](/(?:api|print|export)/[a-z/_-]*[a-z])[?'`]", page))
        self.assertEqual([p for p in sorted(used) if not access.CORE.match(p) and not access.modules_of(p)], [])
        self.assertRaises(ValueError, access.check, '/api/kati/neo', False)

    def test_update_changes_nothing(self):
        """Παλιά εγκατάσταση χωρίς leitourgies.json: ίδια πρόσβαση με πριν, και στους δύο υπολογιστές."""
        d = access.levels(False); self.assertEqual({k for k, v in d.items() if v != 'edit'}, {'protocol'})
        core.save_school({'protocol_on': True})
        self.assertTrue(all(v == 'edit' for v in access.levels(False).values()))
        self.assertEqual({k: v for k, v in access.levels(True).items() if v != 'edit'}, LEGACY_DEPUTY)

    def test_close_and_reopen_keeps_data(self):
        self.post('/api/access/save', {'on': {'protocol': True}})
        self.post('/api/protocol/add', {'kind': 'in', 'fields': {'authority': 'ΔΙΠΕ', 'summary': 'Χ'}})
        self.post('/api/access/save', {'on': {'protocol': False, 'law': False}})
        self.assertIn('δεν χρησιμοποιείται', self.post('/api/protocol/list', ok=False)['error'])
        self.post('/api/law/status', ok=False)
        s = self.post('/api/state'); self.assertEqual(s['may']['protocol'], 'off'); self.assertEqual(s['may']['law'], 'off'); self.assertEqual(s['may']['dv'], 'edit')
        self.post('/api/access/save', {'on': {'protocol': True}})
        self.assertEqual(len(self.post('/api/protocol/list')['entries']), 1)
        self.assertEqual(self.post('/api/state')['may']['law'], 'off')         # ό,τι δεν στάλθηκε μένει όπως ήταν

    def test_deputy_rights(self):
        self.connect()
        self.assertEqual(access.load()['deputy'], {m[0]: m[4] for m in access.MODULES})   # νέος κοινός φάκελος: προτεινόμενα
        self.as_deputy()
        for p in ('/api/leaves/list', '/api/espa/month', '/api/inbox/list', '/api/tpl/list', '/api/transfer/inspect', '/api/cloud/setup'):
            self.post(p, {}, ok=False)
        self.post('/api/students/list'); self.assertIn('προβολή', self.post('/api/students/clear', ok=False)['error'])
        self.post('/api/dv/state'); self.post('/api/school/save', {'name': 'Άλλο'}, ok=False)
        self.post('/api/access/save', {'deputy': {'leaves': 'edit'}, 'pin': '1234'}, ok=False)     # ούτε με το PIN, αν δεν αλλάξει ρόλο
        self.post('/api/access/preview', {'on': False}, ok=None); self.post('/api/leaves/list', ok=False)
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(self.base + '/api/leaves/print?t=' + server.TOKEN, timeout=10)
        s = self.post('/api/state'); self.assertFalse(s['leaves_ok']); self.assertEqual(s['leave_types'], [])
        self.as_director()
        self.assertIn('PIN', self.post('/api/access/save', {'deputy': {**access.load()['deputy'], 'students': 'off'}, 'pin': '0000'}, ok=False)['error'])
        self.post('/api/access/save', {'deputy': {**access.load()['deputy'], 'students': 'off', 'oloimero': 'off', 'dv': 'off', 'leaves': 'view'}, 'pin': '1234'})
        self.as_deputy()
        self.post('/api/students/list', ok=False); self.post('/api/leaves/list'); self.post('/api/leaves/delete', {'year': '2026-2027', 'id': 'x'}, ok=False)

    def test_wrong_level_rejected(self):
        self.post('/api/access/save', {'deputy': {'leaves': 'ό,τι να ναι'}}, ok=False)

    def test_preview_is_read_only(self):
        self.connect(); self.post('/api/access/preview', {'on': True})
        s = self.post('/api/state'); self.assertEqual(s['may']['leaves'], 'off'); self.assertTrue(s['access']['preview'])
        self.post('/api/school/save', {'name': 'Χ'}, ok=False); self.post('/api/subs/save', {}, ok=False); self.post('/api/suite/disconnect', {'pin': '1234'}, ok=False)
        self.post('/api/subs/day', {'date': core.today()})
        self.post('/api/access/preview', {'on': False}); self.assertEqual(self.post('/api/state')['may']['leaves'], 'edit')

    def test_connect_copies_and_disconnect_returns(self):
        self.post('/api/teachers/save', {'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ70'}, ok=None)
        self.post('/api/suite/connect', {'root': str(self.share), 'role': 'deputy'}, ok=False)               # πρώτα η Διεύθυνση
        self.post('/api/suite/connect', {'root': str(self.share), 'role': 'director', 'pin': '12'}, ok=False)
        self.assertFalse(suite.shared())
        import inbox
        store.write(inbox.path(), {'items': [{'id': 'm1', 'status': 'new'}]})                                  # αίτηση που περιμένει
        self.connect(); root = self.share / 'Σχολικές Εφαρμογές'
        self.assertEqual(inbox.counts()['new'], 1)
        self.assertEqual(core.school()['name'], 'Δοκιμαστικό'); self.assertTrue((root / 'Γραμματεία' / core.SCHOOL_FILE).exists())
        self.assertTrue((core.ROOT / 'data' / core.SCHOOL_FILE).exists())                                      # το τοπικό αντίγραφο μένει
        self.post('/api/school/save', {'name': 'Νέο όνομα'})
        self.post('/api/suite/disconnect', {'pin': '9999'}, ok=False)
        self.post('/api/suite/disconnect', {'pin': '1234'})
        self.assertFalse(suite.shared()); self.assertEqual(core.school()['name'], 'Νέο όνομα')
        self.post('/api/suite/connect', {'root': str(self.share), 'role': 'deputy'})
        self.assertEqual(suite.effective_role(), 'deputy'); self.post('/api/leaves/list', ok=False)

    def test_not_from_here_when_orologio_exists(self):
        suite.siblings = lambda: {'orologio': True, 'efimeries': False}
        self.assertIn('Ωρολόγιο', self.post('/api/suite/connect', {'root': str(self.share), 'role': 'director', 'pin': '1234'}, ok=False)['error'])

    def test_leave_type_hidden(self):
        """Χωρίς πρόσβαση στις Άδειες, στις Αναπληρώσεις φαίνεται ποιος λείπει αλλά όχι το είδος της άδειας."""
        import leaves
        self.connect(); core.save_teacher({'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ70'}); t = core.teachers()[0]
        today = core.today(); sy = core.school_year_of(today)
        store.write(leaves.book_path(sy), {'entries': [{'id': 'a', 'teacher_id': t['id'], 'type': 'sick', 'from': today, 'to': today, 'days': 1}]})
        # Σάββατο/Κυριακή δεν υπάρχουν απουσίες
        if date.fromisoformat(today).weekday() > 4: self.skipTest('Σαββατοκύριακο')
        D = json.dumps(server.subs_day(today), ensure_ascii=False); self.assertIn('Νικολάου', D); full = server.subs_day(today)['absent'][0]
        self.as_deputy()
        mine = self.post('/api/subs/day', {'date': today})['absent'][0]
        self.assertEqual(mine['name'], full['name']); self.assertNotEqual(mine['reason'], full['reason']); self.assertEqual(mine['reason'], 'άδεια')


if __name__ == '__main__':
    unittest.main()
