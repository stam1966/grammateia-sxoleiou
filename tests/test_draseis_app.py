"""Δράσεις μέσα στη Γραμματεία: αποθήκευση σε JSON, δύο υπολογιστές μαζί, μεταφορά από την παλιά εφαρμογή, δικαιώματα."""
import base64, json, os, sqlite3, sys, threading, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import access, core, draseis, server, store, suite
from draseis import base
import test_access

A = lambda t, d='2026-11-17', **k: {'title': t, 'action_date': d, 'category': 'Εκδηλώσεις', **k}


class Dr(unittest.TestCase):
    setUp0, tearDown0, post, connect, as_deputy, as_director = test_access.Access.setUp, test_access.Access.tearDown, test_access.Access.post, test_access.Access.connect, test_access.Access.as_deputy, test_access.Access.as_director

    def setUp(self):
        self.setUp0(); os.environ['PDS_MACHINE_DIR'] = str(Path(self.tmp.name) / 'pds'); os.environ['PDS_DATA_DIR'] = str(Path(self.tmp.name) / 'palia')
        draseis._open.update(db=None, unlocked=False); draseis.PENDING.clear(); draseis.FAILS.update(n=0, until=0.0)

    def tearDown(self):
        draseis._open.update(db=None, unlocked=False); os.environ.pop('PDS_MACHINE_DIR', None); os.environ.pop('PDS_DATA_DIR', None); self.tearDown0()

    def dr(self, name, body=None, ok=True):
        return self.post('/api/dr/' + name, body, ok)

    def titles(self):
        return [r['title'] for r in self.dr('actions/list')['rows']]

    def old_app(self, n=5):
        """Η παλιά εφαρμογή με ψεύτικα στοιχεία."""
        f = Path(os.environ['PDS_DATA_DIR']) / 'data' / base.DB_NAME; d = base.Database(f)
        ids = [d.save_action(A('Δράση %d' % i, '2026-10-%02d' % (i + 1), status='Ολοκληρώθηκε', description='Περιγραφή «%d»\nδεύτερη γραμμή' % i)) for i in range(n)]
        d.delete_actions([ids[-1]])                                    # ο τελευταίος αριθμός έχει ήδη χρησιμοποιηθεί
        d.lifelog_set_password('mystiko'); d.lifelog_transfer([ids[0]]); d.lifelog_save({'log_date': '2026-10-09', 'description': 'Σύσκεψη προσωπικού'})
        d.set_setting('site_url', 'https://sxoleio.example'); d.set_setting('site_key', 'k' * 40); d.set_setting('school_name', 'Παλιό όνομα')
        d.save_guide_item({'day': 5, 'month': 5, 'title': 'Δική μας ημέρα', 'category': 'Εκδηλώσεις', 'description': ''}); d.add_school_year('2024-2025')
        d.close(); return f, ids

    # ---- αποθήκευση
    def test_saved_as_json_and_reopened(self):
        self.post('/api/school/save', {'name': 'Δοκιμαστικό'})
        self.assertFalse((core.data_dir() / draseis.FILE).exists())      # το άνοιγμα μόνο δεν γράφει τίποτα
        self.dr('state'); self.dr('actions/list'); self.dr('brief'); self.assertFalse((core.data_dir() / draseis.FILE).exists())
        a = self.dr('actions/save', {'action': A('Γιορτή Πολυτεχνείου', start_time='09:00')})['action']
        raw = json.loads((core.data_dir() / draseis.FILE).read_text(encoding='utf-8')); self.assertEqual(raw['actions'][0]['title'], 'Γιορτή Πολυτεχνείου')
        self.assertEqual([p.name for p in core.data_dir().glob('*.db')], [])
        draseis._open['db'] = None
        self.assertEqual(self.dr('actions/list')['rows'][0]['id'], a['id']); self.assertEqual(self.dr('state')['school_name'], 'Δοκιμαστικό')

    def test_ids_never_reused(self):
        """Ο αριθμός μιας δράσης είναι και ο αριθμός της στην ιστοσελίδα: δεν ξαναδίνεται ούτε μετά από διαγραφή και επανεκκίνηση."""
        i = self.dr('actions/save', {'action': A('Α')})['id']; self.dr('actions/delete', {'ids': [i]}); draseis._open['db'] = None
        self.assertGreater(self.dr('actions/save', {'action': A('Β')})['id'], i)

    def test_two_computers_at_once(self):
        folder = core.data_dir(); one, two = draseis.JsonDatabase(folder), draseis.JsonDatabase(folder); err = []

        def work(d, name):
            try:
                for i in range(25):
                    d.save_action(A('%s %d' % (name, i)))
            except Exception as ex:
                err.append(ex)
        t = [threading.Thread(target=work, args=x) for x in ((one, 'Διεύθυνση'), (two, 'Υποδιεύθυνση'))]
        [x.start() for x in t]; [x.join() for x in t]; self.assertEqual(err, [])
        rows = draseis.JsonDatabase(folder).list_actions(); self.assertEqual(len(rows), 50); self.assertEqual(len({r['id'] for r in rows}), 50)
        self.assertEqual(len(one.list_actions()), 50); self.assertFalse(list(folder.glob('*.lock')))

    def test_failed_change_leaves_nothing(self):
        self.dr('actions/save', {'action': A('Α')}); d = draseis.db()
        with self.assertRaises(RuntimeError):
            with d.lock:
                d.save_action(A('Μισή')); raise RuntimeError()
        self.assertEqual(self.titles(), ['Α']); old = store.write

        def full(*a):
            raise OSError('Ο δίσκος είναι γεμάτος')
        store.write = full
        try:
            self.dr('actions/save', {'action': A('Δεν χωράει')}, ok=False)
        finally:
            store.write = old
        self.assertEqual(self.titles(), ['Α']); self.dr('actions/save', {'action': A('Β')}); self.assertEqual(len(self.titles()), 2)

    def test_damaged_file_is_not_overwritten(self):
        self.dr('actions/save', {'action': A('Α')}); f = core.data_dir() / draseis.FILE; f.write_text('{μισό', encoding='utf-8')
        self.assertIn('κατεστραμμένο', self.dr('actions/save', {'action': A('Β')}, ok=False)['error']); self.assertEqual(f.read_text(encoding='utf-8'), '{μισό')
        self.assertEqual(self.post('/api/state')['dr'], {})              # η υπόλοιπη εφαρμογή ανοίγει κανονικά

    def test_test_mode_is_separate(self):
        self.post('/api/school/save', {'name': 'Χ'}); self.dr('actions/save', {'action': A('Πραγματική')}); core.set_test_mode(True)
        try:
            self.assertEqual(self.titles(), []); self.dr('actions/save', {'action': A('Δοκιμή')})
        finally:
            core.set_test_mode(False)
        self.assertEqual(self.titles(), ['Πραγματική'])

    # ---- μεταφορά
    def test_move_from_old_app(self):
        f, ids = self.old_app(); before = f.read_bytes()
        self.assertEqual(self.dr('old/find')['path'], str(f)); p = self.dr('old/preview')
        self.assertEqual((p['actions'], p['zoi'], p['site'], p['password']), (4, 2, True, True)); self.assertEqual(self.titles(), [])
        self.dr('old/import', {'id': 'άλλο'}, ok=False)
        self.assertEqual(self.dr('old/import', {'id': p['id']}), {'actions': 4, 'zoi': 2})
        self.assertEqual(f.read_bytes(), before); self.assertEqual([x.name for x in f.parent.iterdir()], [base.DB_NAME])
        con = sqlite3.connect('file:%s?mode=ro' % f, uri=True); con.row_factory = sqlite3.Row
        old = [dict(r) for r in con.execute('SELECT * FROM actions ORDER BY id')]; con.close()
        self.assertEqual(store.read(core.data_dir() / draseis.FILE)['actions'], old)      # ίδιοι αριθμοί, κείμενα, ημερομηνίες
        s = self.dr('state'); self.assertTrue(s['site']['connected']); self.assertIn('2024-2025', s['school_years']); self.assertNotIn('k' * 40, json.dumps(s))
        self.assertTrue(any(i['title'] == 'Δική μας ημέρα' for i in self.dr('guide/list')['items']))
        self.assertTrue(self.dr('lifelog/list', ok=False)['locked']); self.dr('lifelog/unlock', {'password': 'λάθος'}, ok=False)
        self.dr('lifelog/unlock', {'password': 'mystiko'}); self.assertEqual(len(self.dr('lifelog/list')['rows']), 2)
        self.assertGreater(self.dr('actions/save', {'action': A('Νέα')})['id'], ids[-1])

    def test_move_twice_keeps_copy(self):
        self.dr('actions/save', {'action': A('Γράφτηκε εδώ')}); f, _ = self.old_app()
        p = self.dr('old/preview', {'name': 'antigrafo.db', 'data': base64.b64encode(f.read_bytes()).decode()}); self.assertEqual(p['here']['actions'], 1)
        self.dr('old/import', {'id': p['id']}); self.assertNotIn('Γράφτηκε εδώ', self.titles())
        b = self.dr('backup/list')['backups']; self.assertEqual(b[0]['kind'], 'πριν από μεταφορά')
        self.dr('backup/restore', {'name': b[0]['name']}); self.assertEqual(self.titles(), ['Γράφτηκε εδώ'])
        self.dr('backup/restore', {'name': '../sxoleio.json'}, ok=False)

    def test_wrong_file(self):
        self.assertIn('school_actions.db', self.dr('old/preview', {'name': 'x.db', 'data': base64.b64encode(b'abc').decode()}, ok=False)['error'])
        self.assertIn('Δεν βρέθηκε', self.dr('old/preview', ok=False)['error'])

    # ---- δικαιώματα
    def test_rights(self):
        self.dr('actions/save', {'action': A('Α')}); self.connect(); self.assertEqual(self.titles(), ['Α'])         # ήρθε στον κοινό φάκελο
        self.as_deputy(); self.dr('actions/save', {'action': A('Β')})
        for n in ('lifelog/list', 'lifelog/unlock', 'site/status', 'site/connect', 'old/find', 'old/import', 'backup/list', 'backup/restore'):
            self.dr(n, ok=False)
        s = self.dr('state'); self.assertEqual((s['may']['draseis'], s['may']['zoi'], s['may']['director']), ('edit', 'off', False))
        self.as_director(); self.post('/api/access/save', {'deputy': {**access.load()['deputy'], 'draseis': 'view', 'zoi': 'view'}, 'pin': '1234'}); self.as_deputy()
        self.dr('actions/save', {'action': A('Γ')}, ok=False); self.dr('actions/bulk', {'ids': [1], 'status': 'Ακυρώθηκε'}, ok=False)
        self.dr('settings/save', ok=False); self.assertEqual(len(self.titles()), 2); self.dr('lifelog/save', {'entry': {}}, ok=False)

    def test_school_without_website(self):
        self.old_app(); self.dr('old/import', {'id': self.dr('old/preview')['id']})
        self.post('/api/access/save', {'on': {'site': False}}); s = self.dr('state')
        self.assertFalse(s['site']['connected']); self.assertFalse(s['may']['site_on']); self.dr('site/preview', ok=False);
        self.post('/api/access/save', {'on': {'site': True}}); self.assertTrue(self.dr('state')['site']['connected'])
        self.post('/api/access/save', {'on': {'draseis': False}}); self.assertEqual(self.post('/api/state')['may']['site'], 'off'); self.dr('actions/list', ok=False)

    def test_one_export_for_excel(self):
        self.dr('export', ok=False); self.dr('actions/save', {'action': A('Εσωτερική', category='Εσωτερική Αξιολόγηση', start_time='09:00')})
        x = self.dr('export'); t = base64.b64decode(x['data']).decode('utf-8-sig'); self.assertTrue(x['filename'].endswith('.csv')); self.assertIn('Εσωτερική', t); self.assertNotIn('google', t.lower())
        self.assertEqual(len(self.dr('import/preview', {'name': 'x.csv', 'data': x['data']})['duplicates']), 1)

    def test_old_google_marks_stay_untouched(self):
        """Οι παλιές σημάνσεις για Google δεν φαίνονται πια, αλλά δεν σβήνονται όταν αλλάζει μια δράση."""
        i = self.dr('actions/save', {'action': A('Α', calendar_flag='Περάστηκε')})['id']; a = self.dr('actions/list')['rows'][0]
        self.dr('actions/save', {'action': {**a, 'title': 'Β'}}); r = draseis.db().get_action(i); self.assertEqual((r['title'], r['calendar_flag']), ('Β', 'Περάστηκε'))

    def test_every_action_has_rights(self):
        for n, (fn, ro) in draseis.ACTIONS.items():
            p = '/api/dr/' + n; self.assertTrue(access.modules_of(p), n)
            if access.READ.match(p):
                self.assertNotEqual(ro, 0, n + ': γράφει, αλλά επιτρέπεται σε όποιον μόνο βλέπει')
            elif ro == 1:
                self.assertTrue(access.DIRECTOR.match(p), n)

    def test_package_lists_every_file(self):
        root = Path(__file__).resolve().parents[1]; b = root / 'tools' / 'build_package.py'
        if not b.exists():
            self.skipTest('εγκατεστημένη εφαρμογή')
        t = b.read_text(encoding='utf-8')
        for f in (root / 'src' / 'draseis').iterdir():
            if f.is_file():
                self.assertIn("'draseis/%s'" % f.name, t)

    def test_backup_and_transfer_include_actions(self):
        import metafora, zipfile, io
        self.post('/api/school/save', {'name': 'Χ'}); self.dr('actions/save', {'action': A('Α')})
        self.assertIn(draseis.FILE, zipfile.ZipFile(core.daily_backup(force=True)).namelist())
        self.assertIn(draseis.FILE, zipfile.ZipFile(io.BytesIO(metafora.export(False)[1])).namelist())


if __name__ == '__main__':
    unittest.main()
