"""Εισαγωγή αίτησης άδειας από το PDF του School e-Forms."""
import base64, json, os, sys, tempfile, unittest, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, eforms

FIELDS = {'surname': 'Παπαδοπούλου', 'name': 'Μαρία', 'father': 'Ιωάννης', 'branch': 'ΠΕ06', 'registry': '612345',
          'leave_type': 'regular', 'leave_type_label': 'Κανονική άδεια', 'days': '4', 'from': '2026-12-18', 'to': '2026-12-23',
          'date': '2026-12-11', 'attachments': ['Βεβαίωση']}


def payload(fields=FIELDS, form='teacher_leave'):
    js = json.dumps({'app': 'school-eforms', 'v': 1, 'form': form, 'fields': fields}, ensure_ascii=False)
    return b'SEFDATA1:' + base64.b64encode(js.encode()) + b':SEFEND'


def plain_pdf(fields=FIELDS):
    return b'%PDF-1.4\n1 0 obj\n<< /Title (x) /SEFData (' + payload(fields) + b') >>\nendobj\ntrailer << /Info 1 0 R >>\n%%EOF\n'


def compressed_pdf():
    body = zlib.compress(b'1 0 3 0 << /Type /Page /PieceInfo << /SchoolEForms << /Private (' + payload() + b') >> >> >>')
    return b'%PDF-1.7\n5 0 obj\n<< /Type /ObjStm /Filter /FlateDecode /Length ' + str(len(body)).encode() + b' >>\nstream\n' + body + b'\nendstream\nendobj\n%%EOF\n'


class Extract(unittest.TestCase):
    def test_plain_and_compressed(self):
        self.assertEqual(eforms.extract(plain_pdf())['fields']['surname'], 'Παπαδοπούλου')
        self.assertEqual(eforms.extract(compressed_pdf())['fields']['leave_type'], 'regular')
        self.assertIsNone(eforms.extract(b'%PDF-1.4\nnothing\n%%EOF'))
        with self.assertRaises(ValueError):
            eforms.extract(b'hello')
        hexed = b'%PDF-1.4\n<< /SEFData <' + payload().hex().encode() + b'> >>\n'
        self.assertEqual(eforms.extract(hexed)['fields']['name'], 'Μαρία')
        escaped = plain_pdf().replace(b'SEFDATA1:', b'SEFDATA1\\072').replace(b':SEFEND', b'\\072SEFEND')
        self.assertEqual(eforms.extract(escaped)['fields']['name'], 'Μαρία')

    def test_signed_and_types(self):
        self.assertFalse(eforms.signed(plain_pdf()))
        self.assertTrue(eforms.signed(plain_pdf() + b'<< /Type /Sig /Filter /Adobe.PPKLite /ByteRange [0 1 2 3] >>'))
        self.assertEqual(eforms.map_type({'leave_type': 'sick_decl'}), 'sick_short')
        self.assertEqual(eforms.map_type({'leave_type': 'bereavement'}), 'death')
        self.assertEqual(eforms.map_type({'leave_type': 'x1', 'leave_type_label': 'Ειδική άδεια για άσκηση εκλογικού δικαιώματος'}), 'election')
        self.assertEqual(eforms.map_type({'leave_type': 'paternity', 'leave_type_label': 'Άδεια πατρότητας'}), 'paternity')


class Prepare(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def test_match_and_fill(self):
        t = core.save_teacher({'name': 'Παπαδοπούλου Μαρία'})
        r = eforms.prepare(plain_pdf())
        self.assertEqual(r['form']['teacher_id'], t['id']); self.assertEqual(r['teacher_match'], 'exact')
        self.assertEqual(sorted(r['teacher_updated']), ['am', 'klados'])
        tt = next(x for x in core.teachers() if x['id'] == t['id'])
        self.assertEqual((tt['klados'], tt['am']), ('ΠΕ06', '612345'))
        self.assertEqual(r['form']['type'], 'regular'); self.assertEqual(r['form']['req_date'], '2026-12-11')
        self.assertNotIn('days', r['form'])                     # 4 = ό,τι μετρά και η εφαρμογή
        self.assertTrue(eforms.pdf_path(r['pdf']))
        self.assertIsNone(eforms.pdf_path('../x'))

    def test_unknown_teacher_and_days(self):
        f = dict(FIELDS, surname='Νέα', name='Εκπαιδευτικός', leave_type='sick', days='5', **{'from': '2026-12-18', 'to': '2026-12-22'})
        r = eforms.prepare(plain_pdf(f))
        self.assertEqual(r['form']['teacher_id'], ''); self.assertEqual(r['form']['type'], 'sick')
        self.assertEqual(r['form']['extra'], {'doc_kind': 'ιατρική γνωμάτευση'}); self.assertNotIn('days', r['form'])
        f = dict(FIELDS, days='6')                              # ζήτησε 6, η εφαρμογή μετρά 4 → κρατά το 6 για έλεγχο
        self.assertEqual(eforms.prepare(plain_pdf(f))['form']['days'], 6)
        with self.assertRaises(ValueError):
            eforms.prepare(b'%PDF-1.4\n%%EOF')


if __name__ == '__main__':
    unittest.main()
