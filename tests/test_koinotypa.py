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


if __name__ == '__main__':
    unittest.main()
