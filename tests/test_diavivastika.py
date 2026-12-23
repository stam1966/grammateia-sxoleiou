"""Διαβιβαστικά: συμπλήρωση υποδείγματος από τις ετικέτες, έτοιμα, μεταβλητές, ιστορικό (ψεύτικα στοιχεία)."""
import io, re, sys, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, diavivastika as D
from test_inbox_students import Base


def cell(t):
    return '<w:tc><w:tcPr><w:tcW w:w="2000" w:type="dxa"/></w:tcPr><w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">%s</w:t></w:r></w:p></w:tc>' % t


EMPTY = '<w:tc><w:tcPr><w:tcW w:w="4000" w:type="dxa"/></w:tcPr><w:p><w:pPr><w:jc w:val="left"/></w:pPr></w:p></w:tc>'
DATE = ('<w:sdt><w:sdtPr><w:id w:val="1"/><w:showingPlcHdr/><w:date><w:dateFormat w:val="d/M/yyyy"/></w:date></w:sdtPr>'
        '<w:sdtContent><w:r><w:rPr><w:rStyle w:val="PlaceholderText"/></w:rPr><w:t>Κάντε κλικ</w:t></w:r><w:r><w:t> εδώ</w:t></w:r></w:sdtContent></w:sdt>')


def template():
    body = ('<w:tbl><w:tr>%s%s</w:tr><w:tr><w:tc><w:p><w:r><w:t xml:space="preserve">Λαμία, </w:t></w:r>%s</w:p></w:tc></w:tr>'
            '<w:tr>%s%s</w:tr><w:tr>%s%s</w:tr><w:tr>%s<w:tc><w:p><w:r><w:t>«»</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '<w:p><w:pPr><w:spacing w:before="240" w:after="240"/><w:ind w:firstLine="567"/><w:jc w:val="both"/></w:pPr></w:p>'
            '<w:tbl><w:tr>%s<w:tc><w:p><w:r><w:t>2231000000</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
            '<w:p><w:r><w:t>Ο Διευθυντής του Σχολείου</w:t></w:r></w:p><w:p/><w:p><w:r><w:t>Παλιός Διευθυντής</w:t></w:r></w:p>') % (
        cell('Αριθμ. Πρωτ.: '), EMPTY, DATE, cell('ΠΡΟΣ:  '), EMPTY, cell('Κοιν: '), EMPTY, cell('Θέμα:'), cell('Τηλέφωνο:'))
    xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:body>%s<w:sectPr/></w:body></w:document>') % body
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types/>'); z.writestr('word/document.xml', xml)
    return b.getvalue()


def text(raw):
    xml = zipfile.ZipFile(io.BytesIO(raw)).read('word/document.xml').decode('utf-8')
    return xml, ''.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', xml))


class Diavivastika(Base):
    def test_seed_and_template_check(self):
        st = D.state()
        self.assertGreaterEqual(len(st['ready']), 12); self.assertFalse(st['template'])
        with self.assertRaises(ValueError):
            D.build({'subject': 'x', 'to': 'y'})
        info = D.save_template(template())
        self.assertTrue(all(info['fields'].values()), info)
        with self.assertRaises(ValueError):
            D.save_template(b'not a docx')

    def test_fill(self):
        D.save_template(template())
        raw = D.build({'date': '2026-12-03', 'prot': '215', 'to': 'Διεύθυνση Π.Ε.\nΤμήμα Α', 'cc': 'Σύμβουλο', 'subject': 'Πίνακας μηνός {προηγούμενου μηνός}',
                       'body': 'Πρώτη παράγραφος.\n{πίνακας}\nΤελευταία & <τέλος>.', 'attachments': 'Ένα αρχείο',
                       'cols': ['Ονοματεπώνυμο', 'Τάξη'], 'rows': [['Παπάς Νίκος', 'Β΄']]})
        xml, t = text(raw)
        self.assertIn('3/12/2026', t); self.assertNotIn('Κάντε κλικ', t); self.assertNotIn('showingPlcHdr', xml)
        self.assertIn('215', t); self.assertIn('Τμήμα Α', t); self.assertIn('Σύμβουλο', t)
        self.assertIn('«Πίνακας μηνός Νοεμβρίου»', t)
        self.assertLess(t.index('Πρώτη'), t.index('Παπάς Νίκος')); self.assertLess(t.index('Παπάς Νίκος'), t.index('Τελευταία'))
        self.assertIn('Τελευταία &amp; &lt;τέλος&gt;.', xml)
        self.assertIn('Συνημμένα: Ένα αρχείο', t)
        self.assertLess(t.index('Συνημμένα'), t.index('Διευθ'))

    def test_school_from_app(self):
        D.save_template(template())
        sch = {'name': 'Δοκ. Σχολείο', 'place': 'Στυλίδα', 'phone': '2238099999', 'director': 'Γεωργίου Ελένη', 'director_formal': 'Γεωργίου Ελένη'}
        raw, miss = D.build_ex({'date': '2026-12-03', 'to': 'Χ', 'subject': 'Θ', 'body': 'Κ'}, school=sch)
        xml, t = text(raw)
        self.assertIn('Στυλίδα, ', t); self.assertNotIn('Λαμία', t); self.assertIn('3/12/2026', t)
        self.assertIn('2238099999', t); self.assertNotIn('2231000000', t)
        self.assertIn('Η Διευθύντρια του Σχολείου', t); self.assertIn('Γεωργίου Ελένη', t); self.assertNotIn('Παλιός', t)
        raw, miss = D.build_ex({'date': '2026-12-03', 'to': 'Χ', 'subject': 'Θ', 'body': 'Κ'}, school={})
        self.assertIn('2231000000', text(raw)[1]); self.assertIn('phone', miss)

    def test_ready_crud_and_make(self):
        D.save_template(template())
        st = D.save_ready({'name': 'Δοκιμή', 'to': 'Κάπου', 'subject': 'Θέμα {σχολικό έτος}', 'body': 'Κείμενο'})
        r = next(x for x in st['ready'] if x['name'] == 'Δοκιμή')
        D.save_ready(dict(r, body='Άλλο'))
        self.assertEqual(sum(1 for x in D.state()['ready'] if x['name'] == 'Δοκιμή'), 1)
        rec = D.make(dict(r, date=core.today(), prot='9'))
        self.assertTrue((core.data_dir() / rec['file']).exists())
        self.assertIn(core.school_year_of(core.today()), rec['subject_out'])
        st = D.state(); self.assertEqual(st['history'][0]['id'], rec['id']); self.assertIn('Κάπου', st['recipients'])
        with self.assertRaises(ValueError):
            D.make({'to': 'x'})
        D.delete_ready(r['id']); self.assertFalse(any(x['name'] == 'Δοκιμή' for x in D.state()['ready']))

    def test_real_template(self):
        p = Path('/tmp/dv/ypo.docx')
        if not p.exists():
            self.skipTest('χωρίς το υπόδειγμα του σχολείου')
        info = D.save_template(p.read_bytes()); self.assertTrue(all(info['fields'].values()), info)


if __name__ == '__main__':
    unittest.main()
