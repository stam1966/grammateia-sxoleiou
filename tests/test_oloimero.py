import unittest.mock, io, shutil, sys, tempfile, unittest, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, leaves, oloimero as O

SY = '2026-2027'


def xlsx(sheets):
    """Ελάχιστο .xlsx με inline κείμενο: {όνομα φύλλου: [[κελιά]]}."""
    b = io.BytesIO(); z = zipfile.ZipFile(b, 'w')
    z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
    wb = ''.join('<sheet name="%s" sheetId="%d" r:id="r%d"/>' % (n, i, i) for i, n in enumerate(sheets, 1))
    z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>%s</sheets></workbook>' % wb)
    z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' %
               ''.join('<Relationship Id="r%d" Target="worksheets/s%d.xml"/>' % (i, i) for i in range(1, len(sheets) + 1)))
    for i, rows in enumerate(sheets.values(), 1):
        x = ''.join('<row r="%d">%s</row>' % (r, ''.join('<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % (chr(65 + c), r, v)
                                                         for c, v in enumerate(row) if v != '')) for r, row in enumerate(rows, 1))
        z.writestr('xl/worksheets/s%d.xml' % i, '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>' % x)
    z.close(); return b.getvalue()


class OloimeroTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.old = core.real_data_dir
        core.real_data_dir = lambda: self.tmp

    def tearDown(self):
        core.real_data_dir = self.old; shutil.rmtree(self.tmp, ignore_errors=True)

    def test_flow(self):
        H = ['Α / Α', 'ΟΝΟΜΑΤΕΠΩΝΥΜΟ ΠΑΙΔΙΟΥ', 'ΤΑΞΗ', 'ΩΡΑ ΑΠΟΧΩΡΗΣΗΣ', 'Δ / ΝΣΗ ΚΑΤΟΙΚΙΑΣ', 'ΤΗΛ / ΝΟ ΕΠΙΚΟΙΝΩΝΙΑΣ', 'ΦΥΛΟ *', 'ΦΟΙΤΗΣΗ ΣΤΟ ΤΜΗΜΑ ΠΡΟΩΡΗΣ ΥΠΟΔΟΧΗΣ']
        raw = xlsx({'ΠΙΝΑΚΑΣ': [['Δ/ΝΣΗ'], H, ['1', 'Αλφα Άννα', 'Α', '15:00', 'Οδός 1', '6900000000', 'ΚΟΡΙΤΣΙ', 'ΝΑΙ'],
                                ['2', 'Βήτα Βασίλης', "Β'", '4.00', '', '', 'ΑΓΟΡΙ', 'ΌΧΙ'], ['3', 'Γάμμα Γιώργος', 'ΣΤ', '16:00', '', '', 'ΑΓΟΡΙ', 'ΟΧΙ']],
                    'Πρωινό': [['Αρ', 'Ονοματεπώνυμο', 'Τάξη'], ['1', 'Δέλτα Δήμητρα', 'Δ'], ['2', 'ΑΛΦΑ ΑΝΝΑ', 'Α']]})
        st = O.import_xlsx(SY, raw)
        self.assertEqual(st['report'], {'new': 4, 'updated': 1})
        k = {x['name']: x for x in st['kids']}
        self.assertEqual((k['Βήτα Βασίλης']['exit'], k['Βήτα Βασίλης']['cls']), ('16:00', 'Β'))
        self.assertTrue(k['Δέλτα Δήμητρα']['early']); self.assertEqual(k['Δέλτα Δήμητρα']['exit'], '')
        self.assertEqual(st['totals']['early'], 2); self.assertEqual(st['totals']['by_exit'], {'15:00': 1, '16:00': 2})
        O.save_cfg(SY, {'exits': ['15:00', '16:00'], 'max_section': '2', 'min_section': '2'})
        self.assertTrue(any('χρειάζονται 2 τμήματα' in w for w in O.state(SY)['warnings']))
        st = O.auto_sections(SY, 2)
        self.assertEqual([s['count'] for s in st['sections']], [2, 1])
        self.assertTrue(any('λιγότερα από το ελάχιστο' in w for w in st['warnings']))
        with self.assertRaises(ValueError):
            O.save_kid(SY, {'name': 'Αλφα Άννα', 'cls': 'Α', 'exit': '15:00'})          # διπλή εγγραφή
        O.save_kid(SY, {'id': k['Γάμμα Γιώργος']['id'], 'name': 'Γάμμα Γιώργος', 'cls': 'ΣΤ', 'exit': '16:00', 'end': '2026-11-10'})
        st = O.state(SY, on='2026-12-01'); self.assertEqual(st['totals']['left'], 1)
        html = O.print_list(SY, 'exit:16:00', on='2026-12-01')
        self.assertIn('ΒΗΤΑ ΒΑΣΙΛΗΣ', html); self.assertNotIn('ΓΑΜΜΑ', html); self.assertIn('ΑΠΟΧΩΡΗΣΗ ΣΤΙΣ 16:00', html)
        m = O.print_month(SY, '2027-01', 'early')
        self.assertIn('ΔΕΛΤΑ ΔΗΜΗΤΡΑ', m); self.assertIn('1, 4–7: Χριστούγεννα', m); self.assertIn('ΙΑΝΟΥΑΡΙΟΣ 2027', m)
        days = O.month_days('2026-11')
        self.assertTrue(days[16]['off'])                                                   # 17 Νοεμβρίου: χωρίς ολοήμερο
        self.assertFalse(O.month_days('2029-01')[29]['off'])                                       # 30/1: εργάσιμη (απόφαση χρήστη)
        O.delete_kid(SY, k['Δέλτα Δήμητρα']['id']); self.assertEqual(O.state(SY)['totals']['early'], 1)

    def test_times(self):
        self.assertEqual([O._time(x) for x in ('15:00', '3.00', '04.00', '0.625', '17:30')], ['15:00', '15:00', '16:00', '15:00', '17:30'])
        with self.assertRaises(ValueError):
            O._time('αύριο')


if __name__ == '__main__':
    unittest.main()


class QuickTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.old = core.real_data_dir
        core.real_data_dir = lambda: self.tmp
        import students
        self.st = [{'id': 's1', 'surname': 'Αλφα', 'name': 'Άννα', 'grade': 'Α', 'section': 'Α1', 'gender': 'Κ',
                    'street': 'Οδός Παραδείγματος 1', 'tk': '35100', 'area': 'Λαμία', 'g1_mobile': '6900000001', 'g2_mobile': '6900000002'},
                   {'id': 's2', 'surname': 'Βήτα', 'name': 'Βασίλης', 'grade': 'Β', 'section': 'Β1', 'gender': 'Α'}]
        self.p = unittest.mock.patch.object(students, 'load', lambda: {'students': self.st})
        self.p.start()
        O.save_cfg(SY, {'exits': ['15:00', '16:00'], 'sections': []})

    def tearDown(self):
        self.p.stop(); core.real_data_dir = self.old; shutil.rmtree(self.tmp, ignore_errors=True)

    def kid(self, r, name):
        return next(k for k in r['kids'] if k['name'] == name)

    def test_one_click(self):
        r = O.quick(SY, {'student': 's1', 'exit': '15:00'})
        self.assertEqual(r['action'], 'added')
        k = self.kid(r, 'Αλφα Άννα'); self.assertEqual((k['exit'], k['early'], k['gender'], k['cls']), ('15:00', False, 'Κ', 'Α'))
        r = O.quick(SY, {'student': 's1', 'id': k['id'], 'exit': '16:00', 'early': True})
        self.assertEqual(r['action'], 'changed'); self.assertEqual(self.kid(r, 'Αλφα Άννα')['exit'], '16:00')
        r = O.quick(SY, {'student': 's1', 'id': k['id'], 'exit': '', 'early': False})       # γράφτηκε σήμερα → σβήνεται
        self.assertEqual(r['action'], 'removed'); self.assertEqual(r['kids'], [])

    def test_stop_and_back(self):
        r = O.quick(SY, {'student': 's2', 'exit': '', 'early': True})
        k = self.kid(r, 'Βήτα Βασίλης'); self.assertEqual(k['exit'], '')
        def old(d):
            d['kids'][0]['added'] = '2026-09-11'
        O.store.update(O.path(SY), old, {})
        r = O.quick(SY, {'id': k['id'], 'exit': '', 'early': False})
        self.assertEqual(r['action'], 'stopped'); self.assertEqual(self.kid(r, 'Βήτα Βασίλης')['end'], core.today())
        r = O.quick(SY, {'id': k['id'], 'exit': '15:00'})
        self.assertEqual(r['action'], 'back'); self.assertEqual(self.kid(r, 'Βήτα Βασίλης')['end'], '')

    def test_print_fills_from_students(self):
        r = O.quick(SY, {'student': 's1', 'exit': '15:00'})
        def wipe(d):
            d['kids'][0]['gender'] = ''
        O.store.update(O.path(SY), wipe, {})
        k = self.kid(O.state(SY), 'Αλφα Άννα')
        self.assertEqual((k['address'], k['phone'], k['gender']), ('Οδός Παραδείγματος 1, 35100 Λαμία', '6900000001 - 6900000002', 'Κ'))
        html = O.print_list(SY, 'all', core.today())
        self.assertIn('Οδός Παραδείγματος 1', html); self.assertIn('6900000001', html); self.assertIn('ΚΟΡΙΤΣΙ', html.upper())
