import base64, io, os, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, leaves, koinotypa, imerologio
from test_compose import type_doc


class Shared(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'
        self.share = Path(self.tmp.name) / 'grafis'
        (self.share / 'Αναπληρωτές').mkdir(parents=True)
        (self.share / 'ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx').write_bytes(type_doc())
        (self.share / 'Αναπληρωτές' / 'ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx').write_bytes(type_doc(anapl=True))
        (self.share / 'σημειώσεις.docx').write_bytes(type_doc())          # δεν αναγνωρίζεται είδος
        (self.share / '~$ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx').write_bytes(b'lock')     # προσωρινό αρχείο Word

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def test_folder_check_apply_and_changes(self):
        koinotypa.set_source(str(self.share))
        r = koinotypa.check()
        st = {(x['rel'], x['status']) for x in r['items']}
        self.assertIn(('ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx', 'new'), st)
        self.assertIn(('Αναπληρωτές/ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx', 'new'), st)
        self.assertIn(('σημειώσεις.docx', 'unknown'), st)
        self.assertEqual(len(r['items']), 3)
        self.assertEqual(koinotypa.cached_summary()['new'], 2)
        out = koinotypa.apply(['ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx', 'Αναπληρωτές/ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx'])
        self.assertEqual(len(out['results']), 2)
        self.assertTrue(leaves.template('blood', '') and leaves.template('blood', 'a'))
        self.assertTrue(leaves._meta('blood')['shared'])
        self.assertEqual({x['status'] for x in koinotypa.check()['items'] if x['status'] != 'unknown'}, {'same'})
        # η υπεύθυνη αλλάζει το αρχείο → «άλλαξε»
        (self.share / 'ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx').write_bytes(type_doc(law='ν.4999/2026'))
        st = {x['rel']: x['status'] for x in koinotypa.check()['items']}
        self.assertEqual(st['ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx'], 'changed')
        self.assertEqual(koinotypa.cached_summary()['changed'], 1)
        res = koinotypa.apply(['ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx'])['results'][0]
        self.assertTrue(res['changes'] and res['changes']['added'])          # τα νέα σχετικά φαίνονται
        self.assertTrue(any((leaves.tpl_dir() / 'palia').iterdir()))       # το παλιό κρατήθηκε

    def test_own_template_not_preselected(self):
        leaves.save_template('blood', 'δικό μου αιμοδοσίας.docx', base64.b64encode(type_doc(own=True)).decode(), '')
        koinotypa.set_source(str(self.share))
        st = {x['rel']: x['status'] for x in koinotypa.check()['items']}
        self.assertEqual(st['ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx'], 'own')

    def test_link_download_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('Υποδείγματα/ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx', type_doc())
            z.writestr('Υποδείγματα/readme.txt', 'x')
        class Resp(io.BytesIO):
            headers = {'Content-Disposition': 'attachment; filename="Υποδείγματα.zip"'}
            def __enter__(self): return self
            def __exit__(self, *a): pass
        link = 'https://grafis.sch.gr/nextcloud/index.php/s/AbC123xyz'
        self.assertEqual(koinotypa.download_url(link + '?dir=/'), link + '/download')
        with mock.patch('urllib.request.urlopen', return_value=Resp(buf.getvalue())) as u:
            koinotypa.set_source(link)
            r = koinotypa.check()
            self.assertEqual(u.call_args[0][0].full_url, link + '/download')
        self.assertEqual([(x['rel'], x['status']) for x in r['items']], [('Υποδείγματα/ΥΠΟΔΕΙΓΜΑ ΑΙΜΟΔΟΣΙΑΣ.docx', 'new')])
        with self.assertRaises(ValueError):
            koinotypa.set_source('https://example.com/file.docx')
        with self.assertRaises(ValueError):
            koinotypa.set_source('σχετικός/φάκελος')

    def test_level_hides_oloimero(self):
        self.assertTrue(core.has_oloimero())
        tasks = {o['key'].split('@')[0] for o in imerologio.occurrences('2026-10-01', '2026-10-31')}
        self.assertIn('olo_dnsi', tasks)
        core.save_school({'level': 'gymnasio'})
        self.assertFalse(core.has_oloimero())
        tasks = {o['key'].split('@')[0] for o in imerologio.occurrences('2026-10-01', '2026-10-31')}
        self.assertNotIn('olo_dnsi', tasks); self.assertIn('myschool', tasks)
        self.assertNotIn('oloimero', imerologio.month('2026-10')['pages'])
        with self.assertRaises(ValueError):
            core.save_school({'level': 'epal'})



class Programs(unittest.TestCase):
    """0.2.39: υποφάκελος = πρόγραμμα αναπληρωτών· λατινικά γράμματα στα ονόματα· νέα είδη."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'
        self.share = Path(self.tmp.name) / 'Διευθυνση'
        a = self.share / '01 - ΕΣΠΑ -Παράλληλη – Αγγλικά'; b = self.share / '03 - Γενική Παιδεία χωρίς λογότυπο'
        a.mkdir(parents=True); b.mkdir()
        (self.share / 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΓΑΜΟΥ.docx').write_bytes(type_doc())
        (a / '08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY.docx').write_bytes(type_doc(anapl=True))          # λατινικό Y
        (b / '08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY-ΑΘΜΙΑ.docx').write_bytes(type_doc(anapl=True, law='ν.4808/2021'))
        (a / '11-ΑΠΟΦΑΣΗ-ΑΔΕΙΑΣ-ΠΡΟΓΕΝΝΗΤΙΚΏΝ-ΕΞΕΤΑΣΕΩΝ.docx').write_bytes(type_doc(anapl=True))

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def test_program_folders(self):
        import compose
        koinotypa.set_source(str(self.share))
        items = {x['rel']: x for x in koinotypa.check()['items']}
        self.assertTrue(all(x['status'] == 'new' for x in items.values()))
        g = items['01 - ΕΣΠΑ -Παράλληλη – Αγγλικά/08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY.docx']
        self.assertEqual((g['type'], g['variant'], g['program']), ('marriage', 'p?', 'ΕΣΠΑ -Παράλληλη – Αγγλικά'))
        self.assertEqual(items['01 - ΕΣΠΑ -Παράλληλη – Αγγλικά/11-ΑΠΟΦΑΣΗ-ΑΔΕΙΑΣ-ΠΡΟΓΕΝΝΗΤΙΚΏΝ-ΕΞΕΤΑΣΕΩΝ.docx']['type'], 'prenatal')
        koinotypa.apply(list(items))
        names = sorted(p['name'] for p in compose.programs())
        self.assertEqual(names, ['Γενική Παιδεία χωρίς λογότυπο', 'ΕΣΠΑ -Παράλληλη – Αγγλικά'])
        for p in compose.programs():
            self.assertTrue(leaves.template('marriage', 'p:' + p['id']))
        self.assertTrue(leaves.template('marriage', '') and not leaves.template('marriage', 'a'))
        self.assertEqual({x['status'] for x in koinotypa.check()['items']}, {'same'})
        # δεύτερο πέρασμα: δεν δημιουργούνται ξανά προγράμματα
        koinotypa.apply(list(items))
        self.assertEqual(len(compose.programs()), 2)

    def test_existing_program_by_name(self):
        import compose
        p = compose.save_program({'name': 'ΕΣΠΑ -Παράλληλη – Αγγλικά'})
        koinotypa.set_source(str(self.share))
        v = {x['rel']: x['variant'] for x in koinotypa.check()['items']}
        self.assertEqual(v['01 - ΕΣΠΑ -Παράλληλη – Αγγλικά/08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY.docx'], 'p:' + p['id'])

    def test_name_variants_year_and_duplicates(self):
        import compose
        old = compose.save_program({'name': 'ΕΣΠΑ  Παράλληλη - Αγγλικά', 'year': '2026-2027'})       # άλλα κενά/παύλες
        core.save_teacher({'name': 'Ιωάννα Βαΐτση', 'klados': 'ΠΕ70', 'relation': 'αναπληρωτής', 'program': old['id']})
        koinotypa.set_source(str(self.share))
        v = {x['rel']: x['variant'] for x in koinotypa.check()['items']}
        self.assertEqual(v['01 - ΕΣΠΑ -Παράλληλη – Αγγλικά/08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY.docx'], 'p:' + old['id'])
        koinotypa.apply([x['rel'] for x in koinotypa.check()['items']])
        new = [p for p in compose.programs() if p['id'] != old['id']]
        self.assertEqual(len(new), 1)                                     # μόνο η Γενική Παιδεία, όχι δεύτερο ΕΣΠΑ
        self.assertRegex(new[0]['year'], r'^\d{4}-\d{4}$')               # με σχολικό έτος
        # δύο ίδια ονόματα: προτιμάται αυτό με τους αναπληρωτές, και η εφαρμογή το λέει
        dup = compose.save_program({'name': 'ΕΣΠΑ -Παράλληλη – Αγγλικά'})
        items = {x['rel']: x for x in koinotypa.check()['items']}
        it = items['01 - ΕΣΠΑ -Παράλληλη – Αγγλικά/08-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΔΕΙΑΣ-ΓΑΜΟY.docx']
        self.assertEqual((it['variant'], it['same_name']), ('p:' + old['id'], 2))

    def test_zip_top_folder_stripped(self):
        files = [('Υποδείγματα/a.docx', b''), ('Υποδείγματα/01 - ΕΣΠΑ/b.docx', b'')]
        self.assertEqual([(f, n) for f, n, _ in koinotypa._norm(files)], [('', 'a.docx'), ('01 - ΕΣΠΑ', 'b.docx')])


class Names(unittest.TestCase):
    def test_latin_lookalikes_and_new_types(self):
        g = leaves.guess_type
        self.assertEqual(g('06-ΥΠ.ΕΙΔΙΚΗΣ-ΘΑΝΑΤOY.docx'), 'death')
        self.assertEqual(g('05-ΑΔΕΙΑ-AΙΜΟΔΟΣΙΑΣ-ΑΝΑΠΛΗΡΩΤH.docx'), 'blood')
        self.assertEqual(g('09-ΥΠ.ΑΠΟΦΑΣΗΣ-ΑΣΘΕΝΕΙΑΣ-ΤΕΚΝOΥ.docx'), 'child_sick')
        self.assertEqual(g('11-ΑΠΟΦΑΣΗ-ΑΔΕΙΑΣ-ΠΡΟΓΕΝΝΗΤΙΚΏΝ-ΕΞΕΤΑΣΕΩΝ.docx'), 'prenatal')
        self.assertEqual(g('ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΕΞΕΤΑΣΕΩΝ.docx'), 'exams')
        self.assertEqual(g('ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΠΑΤΡΟΤΗΤΑΣ.docx'), 'paternity')
        self.assertEqual(g('ΥΠΟΔΕΙΓ.-ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΥΠΟΒΟΗΘΟΥΜΕΝΗΣ-ΑΝΑΠΑΡΑΓΩΓΗΣ.docx'), 'ivf')
        self.assertEqual(g('03-ΓΟΝΙΚΗ-ΑΝΑΠΛΗΡΩΤH.docx'), 'parental')
        self.assertEqual(g('ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔΙΚΗΣ-ΣΥΝΔΙΚΑΛΙΣΤΙΚΗΣ.docx'), 'union')
        self.assertEqual(leaves.guess_variant('01-ΚΑΝΟΝΙΚΗ-ΑΝΑΠΛΗΡΩΤH.docx'), 'a')
        self.assertEqual(core.greek_fix('Report ΓΑΜΟY v2'), 'Report ΓΑΜΟΥ v2')

    def test_long_dots_no_hang(self):
        import docgen, re, time
        s = 'Χορηγούμε στον/στην κ ' + '.' * 200 + ', αναπληρωτ…… εκπαιδευτικό ΕΣΠΑ, ' + '.' * 200 + 'x'
        t = time.time()
        for pat in (r'(κ\.)' + docgen.G, r'(εκπαιδευτικό)' + docgen.G, r'από' + docgen.G + r'(?!\s*έως)'):
            re.sub(pat, 'X', s)
        self.assertLess(time.time() - t, 1)

if __name__ == '__main__':
    unittest.main()
