"""Έλεγχοι αδειών: αργίες, μέτρηση ημερών, συμπλήρωση υποδείγματος Word (συνθετικό υπόδειγμα)."""
import base64, io, os, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, docgen, leaves

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DATE_SDT = ('<w:sdt><w:sdtPr><w:showingPlcHdr/><w:date w:fullDate="2026-10-16T00:00:00Z"><w:dateFormat w:val="d/M/yyyy"/></w:date></w:sdtPr>'
            '<w:sdtContent><w:r><w:rPr><w:rStyle w:val="a9"/></w:rPr><w:t>Κάντε κλικ ή πατήστε για να εισαγάγετε ημερομηνία.</w:t></w:r></w:sdtContent></w:sdt>')


def p(*runs):
    return '<w:p><w:pPr><w:jc w:val="both"/></w:pPr>' + ''.join(runs) + '</w:p>'


def r(t, b=False):
    return '<w:r>' + ('<w:rPr><w:b/></w:rPr>' if b else '<w:rPr><w:sz w:val="22"/></w:rPr>') + '<w:t xml:space="preserve">' + t + '</w:t></w:r>'


def template(extra=''):
    header = ('<w:tbl><w:tr><w:tc>' + p(r('Λαμία,')) + '</w:tc>' + DATE_SDT.replace('<w:sdtContent>', '<w:sdtContent><w:tc>').replace('</w:sdtContent>', '</w:tc></w:sdtContent>').replace('<w:r>', '<w:p><w:r>').replace('</w:r></w:tc>', '</w:r></w:p></w:tc>') +
              '</w:tr><w:tr><w:tc>' + p(r('Αριθμ. Πρωτ.:')) + '</w:tc><w:tc>' + p(r('156')) + '</w:tc></w:tr></w:tbl>')
    body = (p(r('Τις διατάξεις του Υ.Κ.')) + p(r(' Την αριθμ. πρωτ. '), r('……………'), r(' αίτηση του/της εκπαιδευτικού κ. '), r('……………')) + extra +
            p(r('Α Π Ο Φ Α Σ Ι Ζ Ο Υ Μ Ε', True)) +
            p(r('Χορηγούμε στον/στην κ. '), r('…………'), r(', κλάδου ΠΕ70 κανονική άδεια ……… (…) εργάσιμων ημερών από '), DATE_SDT, r(' έως και '), DATE_SDT, r('.')) +
            p(r('Ο Διευθυντής του Σχολείου')))
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ' + W + '><w:body>' + header + body + '<w:sectPr/></w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml"/></Types>')
        z.writestr('word/document.xml', xml)
    return out.getvalue()


def dipe_template():
    """Υπόδειγμα «όπως έρχεται από τη Διεύθυνση»: κενή κεφαλίδα, κόκκινα σημεία προς συμπλήρωση."""
    red = lambda t: '<w:r><w:rPr><w:color w:val="FF0000"/></w:rPr><w:t xml:space="preserve">' + t + '</w:t></w:r>'
    body = (p(r(' (ΟΝΟΜΑ ΣΧΟΛΕΙΟΥ)          -----')) + p(r('Διεύθυνση:'), r('')) + p(r('Πληροφορίες:')) + p(r('Τηλέφωνο:')) + p(r('E-mail:')) +
            p(r('      Λαμία       12-9-2013')) + p(r('   Αρ.Πρωτ.'), r(':')) + p(r('ΑΠΟΦΑΣΗ')) +
            p(red('Ο/Η Διευθυντής/ντρια ή ο/η Προϊστάμενος/μένη'), red(' του………………….., έχοντας υπόψη:')) +
            p(r(' Την αριθμ. πρωτ. ……………… αίτηση τ… εκπαιδευτικού κ. ……………')) +
            p(r('Χορηγούμε στον/στην κ. ……………, κλάδου ΠΕ… κανονική άδεια ……… εργάσιμων ημερών.')) +
            p(r('        '), red('Ο/Η ΔΙΕΥΘΥΝΤΗΣ/ΤΡΙΑ ή Ο/Η ΠΡΟΪΣΤ/ΝΟΣ/Η')) + p() + p() + p() + p(r('ΚΟΙΝ:')) + p(red('ΔΣ/ΝΓ………..')))
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ' + W + '><w:body>' + body + '<w:sectPr/></w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types/>')
        z.writestr('word/document.xml', xml)
    return out.getvalue()


class Days(unittest.TestCase):
    def test_easter_and_holidays(self):
        self.assertEqual(str(leaves.orthodox_easter(2026)), '2026-04-12')
        self.assertEqual(str(leaves.orthodox_easter(2027)), '2027-05-02')
        h = leaves.holidays(2027, ['23/4 Αγίου Γεωργίου'])
        import datetime as dt
        self.assertIn(dt.date(2027, 3, 15), h)            # Καθαρά Δευτέρα 2027
        self.assertEqual(h[dt.date(2027, 4, 23)], 'Αγίου Γεωργίου')

    def test_child_certificate_text(self):
        e = {'type': 'child_sick', 'days': 1, 'from': '2026-12-15', 'to': '2026-12-15', 'req_no': '7', 'req_date': '2026-12-14',
             'teacher': {'acc': 'Παπαδόπουλο Γιώργο', 'gen': 'Παπαδόπουλου Γιώργου', 'gender': 'm', 'klados': 'ΠΕ70', 'am': ''},
             'extra': {'cert_date': '2026-12-14', 'cert_no': '45'}}
        self.assertEqual(docgen.texts(e, {})['child_cert'], 'Την αριθμ. 45/14-12-2026 ιατρική βεβαίωση.')
        e['extra'] = {'cert_date': '2026-12-14'}
        self.assertEqual(docgen.texts(e, {})['child_cert'], 'Την από 14/12/2026 ιατρική βεβαίωση.')
        self.assertEqual(docgen.role_of('Την αριθμ.  …………..  ιατρική βεβαίωση.'), 'child_cert')

    def test_count(self):
        self.assertEqual(leaves.count_days('2026-11-20', '2026-11-25')[0], 4)      # χωρίς Σ/Κ
        self.assertEqual(leaves.count_days('2026-12-18', '2026-12-23')[0], 4)      # 24/12 αρχίζουν τα Χριστούγεννα
        self.assertEqual(leaves.count_days('2026-12-19', '2026-12-21', 'cal')[0], 3)
        self.assertEqual(leaves.count_days('2027-01-07', '2027-01-08')[0], 1)      # 7/1 αργία
        with self.assertRaises(ValueError):
            leaves.count_days('2026-12-10', '2026-12-01')

    def test_words_and_names(self):
        self.assertEqual(docgen.days_text(3, 'work'), 'τριών (3) εργάσιμων ημερών')
        self.assertEqual(docgen.days_text(1, 'work'), 'μίας (1) εργάσιμης ημέρας')
        self.assertEqual(docgen.days_text(24, 'cal'), 'είκοσι τεσσάρων (24) ημερών')
        self.assertEqual(docgen.days_text(14, 'cal'), 'δεκατεσσάρων (14) ημερών')
        self.assertEqual(leaves.guess_type('Απόφαση Κανονικής άδειας.dotx'), 'regular')
        self.assertEqual(leaves.guess_type('Απόφαση Βραχυχρόνιας Αναρρωτικής_νεο.dotx'), 'sick_short')
        self.assertEqual(leaves.guess_type('Απόφαση Αναρρωτικής_νεο.dotx'), 'sick')
        self.assertEqual(leaves.guess_type('Απόφαση ειδικής άδειας αναπηρίας.dotx'), 'disability')
        self.assertEqual(leaves.guess_type('Απόφαση ειδικής άδειας (δίκη).dotx'), 'trial')
        self.assertEqual(leaves.guess_type('Απόφαση ειδικής συνδικαλιστικής άδειας.dotx'), 'union')


class Generate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def test_full_flow(self):
        rep = leaves.save_template('regular', 'Απόφαση Κανονικής άδειας.dotx', base64.b64encode(template()).decode())
        self.assertIn('grant', rep['roles']); self.assertIn('request', rep['roles'])
        t = core.save_teacher({'name': 'Κοκολόγος Σταμάτιος', 'gender': 'm', 'klados': 'ΠΕ70', 'am': '612345'})
        s = core.save_school({'name': '22ο Δημοτικό Σχολείο Λαμίας'})
        e = leaves.clean({'type': 'regular', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-23', 'req_no': '1234',
                          'req_date': '2026-12-11', 'dec_no': '1240', 'dec_date': '2026-12-12'}, s)
        self.assertEqual(e['days'], 4)
        sy, saved = leaves.save(e)
        self.assertEqual(sy, '2026-2027')
        data, warnings = docgen.build(leaves.template('regular'), saved, s)
        self.assertEqual(warnings, [])
        z = zipfile.ZipFile(io.BytesIO(data)); xml = z.read('word/document.xml').decode()
        txt = docgen.text_of(xml)
        # η διατύπωση του υποδείγματος, με τα κενά συμπληρωμένα
        self.assertIn('Χορηγούμε στον κ. Κοκολόγο Σταμάτιο, κλάδου ΠΕ70 κανονική άδεια τεσσάρων (4) εργάσιμων ημερών από 18/12/2026 έως και 23/12/2026.', txt)
        self.assertIn('Την αριθμ. πρωτ. 1234/11-12-2026 αίτηση του εκπαιδευτικού κ. Κοκολόγου Σταματίου', txt)
        self.assertIn('1240', txt); self.assertNotIn('156', txt); self.assertIn('12/12/2026', txt)
        self.assertNotIn('Κάντε κλικ', txt); self.assertNotIn('…', txt)
        self.assertIn('Α Π Ο Φ Α Σ Ι Ζ Ο Υ Μ Ε', txt); self.assertIn('<w:b/>', xml)          # τα υπόλοιπα μένουν
        self.assertIn(b'document.main+xml', z.read('[Content_Types].xml'))
        from xml.dom import minidom
        minidom.parseString(xml.encode())                                             # έγκυρο XML
        self.assertEqual(leaves.totals(leaves.load(sy)['entries'])[0]['total'], 4)

    def test_directorate_template_gets_school_data(self):
        leaves.save_template('regular', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΚΑΝΟΝΙΚΗΣ-ΑΔΕΙΑΣ.docx', base64.b64encode(dipe_template()).decode())
        self.assertEqual(docgen.inspect(dipe_template())['unknown'], [])
        t = core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'klados': 'ΠΕ70'})
        s = core.save_school({'name': '22ο Δημοτικό Σχολείο Λαμίας', 'name_gen': '22ου Δημοτικού Σχολείου Λαμίας', 'address': 'Αθανασίου Διάκου 1',
                              'info': 'Κοκολόγος Σταμάτιος', 'phone': '2231022859', 'director': 'Κοκολόγος Σταμάτιος'})
        e = leaves.clean({'type': 'regular', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-18', 'req_date': '2026-12-11',
                          'dec_no': '1240', 'dec_date': '2026-12-14'}, s)
        data, warnings = docgen.build(leaves.template('regular'), e, s)
        xml = zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml').decode()
        ts = [docgen.text_of(x) for x in docgen.P_RE.findall(xml)]
        for want in (' 22ο Δημοτικό Σχολείο Λαμίας', 'Διεύθυνση: Αθανασίου Διάκου 1', 'Πληροφορίες: Κοκολόγος Σταμάτιος', 'Τηλέφωνο: 2231022859',
                     '      Λαμία, 14/12/2026', '   Αρ.Πρωτ.: 1240', 'Ο Διευθυντής του 22ου Δημοτικού Σχολείου Λαμίας, έχοντας υπόψη:',
                     '        Ο ΔΙΕΥΘΥΝΤΗΣ', '        Κοκολόγος Σταμάτιος', '22ο Δημοτικό Σχολείο Λαμίας (φάκελος εκπαιδευτικού)'):
            self.assertIn(want, ts)
        self.assertNotIn('FF0000', xml)                                     # χωρίς το κόκκινο των σημείων συμπλήρωσης
        self.assertTrue(any('Ηλεκτρ. ταχυδρομείο' in w for w in warnings), warnings)   # λείπει το email
        self.assertIn('E-mail:', ts)

    def test_validation(self):
        t = core.save_teacher({'name': 'Παπαδοπούλου Μαρία'})
        s = core.school()
        with self.assertRaises(ValueError):
            leaves.clean({'type': 'regular', 'teacher_id': t['id'], 'from': '2026-12-19', 'to': '2026-12-20', 'req_date': '2026-12-11'}, s)  # μόνο Σ/Κ
        with self.assertRaises(ValueError):
            leaves.clean({'type': 'sick', 'teacher_id': t['id'], 'from': '2026-12-19', 'req_date': '2026-12-11'}, s)  # λείπει ιατρική γνωμάτευση
        e = leaves.clean({'type': 'gyn', 'teacher_id': t['id'], 'from': '2026-12-14', 'to': '2026-12-18', 'req_date': '2026-12-11'}, s)
        self.assertEqual((e['to'], e['days']), ('2026-12-14', 1))                 # μίας ημέρας
        with self.assertRaises(ValueError):
            leaves.save_template('regular', 'x.pdf', base64.b64encode(b'%PDF').decode())


if __name__ == '__main__':
    unittest.main()
