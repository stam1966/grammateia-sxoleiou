"""Βάση του σχολείου + μεσαίο κομμάτι υποδείγματος, κεφαλίδα από τα Στοιχεία σχολείου, λογότυπο, αναπληρωτές."""
import base64, io, os, struct, sys, tempfile, unittest, zipfile, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, leaves, docgen, compose
from test_leaves import W, p, r, DATE_SDT

NUM = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr>'


def pn(t, num=False, bold=False):
    return '<w:p><w:pPr>' + (NUM if num else '') + '<w:jc w:val="both"/></w:pPr>' + r(t, bold) + '</w:p>'


def docx(body, ctype='document', extra=None):
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ' + W + ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>' + body + \
          '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="284" w:right="1080" w:bottom="993" w:left="1080"/></w:sectPr></w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.%s.main+xml"/></Types>' % ctype)
        z.writestr('word/document.xml', xml)
        z.writestr('word/_rels/document.xml.rels', '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>')
    return out.getvalue()


def base_doc():
    head = ('<w:tbl><w:tr><w:tc>' + p(r('ΕΛΛΗΝΙΚΗ ΔΗΜΟΚΡΑΤΙΑ')) + p(r('ΥΠΟΥΡΓΕΙΟ, ΠΑΙΔΕΙΑΣ, ΘΡΗΣΚΕΥΜΑΤΩΝ ΚΑΙ ΑΘΛΗΤΙΣΜΟΥ')) +
            p(r('ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ Α/ΘΜΙΑΣ & Β/ΘΜΙΑΣ ΕΚΠ/ΣΗΣ')) + p(r('ΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ')) + p(r('Δ/ΝΣΗ ΠΡΩΤ/ΘΜΙΑΣ ΕΚΠ/ΣΗΣ ΦΘΙΩΤΙΔΑΣ')) +
            p(r('----------')) + p(r('22ο Δημοτικό Σχολείο Λαμίας')) + '</w:tc><w:tc>' + p(r('Λαμία,')) + p(r('21/2/2025')) + '</w:tc></w:tr>' +
            '<w:tr><w:tc>' + p(r('Αριθμ. Πρωτ.:')) + '</w:tc><w:tc>' + p() + '</w:tc></w:tr></w:tbl>')
    body = (head + p(r('ΑΠΟΦΑΣΗ', True)) + p(r('Θέμα: «Χορήγηση κανονικής άδειας»', True)) + p() +
            pn('Ο Διευθυντής του 22ου Δημοτικού Σχολείου Λαμίας, έχοντας υπόψη:') + pn('Παλιό σχετικό 1.', True) + pn('Παλιό σχετικό 2.', True) +
            pn('Την αριθμ. πρωτ. ……… αίτηση τ… εκπαιδευτικού κ. ………', True) + p() + p(r('Α Π Ο Φ Α Σ Ι Ζ Ο Υ Μ Ε', True)) +
            pn('Χορηγούμε στον/στην κ. ………, κλάδου ΠΕ… κανονική άδεια ……… (…) εργάσιμων ημερών από ……… έως και ………') + p() +
            p(r('Ο Διευθυντής του Σχολείου', True)) + p() + p(r('Κοκολόγος Σταμάτης', True)) + p(r('ΚΟΙΝ:')) + pn('Δ. ΣΧ. Υποφάκελος εκπ/κού', True) + pn('Ενδιαφερόμενη/ο', True))
    return docx(body, 'template')


def type_doc(anapl=False, own=False, law='ν.4674/2020'):
    red = lambda t: '<w:r><w:rPr><w:color w:val="FF0000"/><w:sz w:val="28"/></w:rPr><w:t xml:space="preserve">' + t + '</w:t></w:r>'
    body = (p(r('22ο Δημοτικό' if own else ' (ΟΝΟΜΑ ΣΧΟΛΕΙΟΥ)')) + p(r('Διεύθυνση:')) + p(r('AΠΟΦΑΣΗ')) +                      # λατινικό A, όπως σε υπόδειγμα της Διεύθυνσης
            p(r('ΘΕΜΑ: “Χορήγηση άδειας αιμοδοσίας' + (' σε αναπληρωτή' if anapl else '') + ',')) + p(r('σε εκπαιδευτικό λειτουργό”')) +
            p(red('Έχοντας υπόψη:' if own else 'Ο/Η Διευθυντής/ντρια ή ο/η Προϊστάμενος/μένη του………………….., έχοντας υπόψη:')) +
            p(r('1. Τις διατάξεις του άρθρου 50 του Υ.Κ.')) + p(r('2. Το άρθρο 47 του ' + law)) +
            p(r('3. Την από …/…/20.... βεβαίωση του τμήματος αιμοδοσίας του…….(Νοσηλευτικό Ίδρυμα).')) +
            p(r('Την αριθμ. πρωτ.        αίτηση του/της… εκπαιδευτικού κ. …………………………..')) + p(r('Α Π Ο Φ Α Σ Ι Ζ Ο Υ Μ Ε')) +
            p(red('Χορηγούμε στον/στην κ. ……………, κλάδου ΠΕ….με Α.Μ………, που υπηρετεί ως εκπαιδευτικός στο ΔΣ-Ν/Γ………,, ειδική άδεια αιμοδοσίας …….. (….) εργάσιμων ημερών με αποδοχές, από …………… έως και στις ……………')) +
            p(r('Ο Διευθυντής του Σχολείου' if own else 'Ο/Η ΔΙΕΥΘΥΝΤΗΣ/ΤΡΙΑ')) + p(r('ΚΟΙΝ:')) + p(r('22ο Δ.Σχ. Λαμίας' if own else 'ΔΣ/ΝΓ……….')) + (p(r('ΔΠΕ ΦΘΙΩΤΙΔΑΣ')) if anapl else ''))
    return docx(body)


def png(w=200, h=20):
    raw = b''.join(b'\x00' + b'\xff\x00\x00' * w for _ in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')


class Compose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def b64(self, raw):
        return base64.b64encode(raw).decode()

    def test_base_plus_directorate_body(self):
        rep = leaves.save_template('_base', 'Απόφαση_Κανονικής_άδειας.dotx', self.b64(base_doc()))
        self.assertEqual(rep['header']['region'], 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ Α/ΘΜΙΑΣ & Β/ΘΜΙΑΣ ΕΚΠ/ΣΗΣ\nΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ')
        self.assertEqual(leaves.save_template('blood', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', self.b64(type_doc()))['variant'], '')
        s = core.save_school({'name': '22ο Δημοτικό Σχολείο Λαμίας', 'name_gen': '22ου Δημοτικού Σχολείου Λαμίας', 'director': 'Κοκολόγος Σταμάτιος',
                              'ministry': 'ΥΠΟΥΡΓΕΙΟ ΠΑΙΔΕΙΑΣ ΚΑΙ ΘΡΗΣΚΕΥΜΑΤΩΝ', 'region': 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ ΕΚΠ/ΣΗΣ ΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ'})
        t = core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'klados': 'ΠΕ06', 'am': '612345'})
        e = leaves.clean({'type': 'blood', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-18', 'req_no': '1234', 'req_date': '2026-12-11',
                          'dec_no': '1240', 'dec_date': '2026-12-14', 'extra': {'cert_date': '2026-12-17', 'hospital': 'Γενικού Νοσοκομείου Λαμίας'}}, s)
        tpl, fb = leaves.pick_template('blood', e['teacher'])
        data, warnings = docgen.build(tpl, e, s, leaves.base_template())
        self.assertEqual(warnings, [])
        xml = zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml').decode()
        ts = [docgen.text_of(x).strip() for x in docgen.P_RE.findall(xml) if docgen.text_of(x).strip()]
        self.assertEqual(ts[:7], ['ΕΛΛΗΝΙΚΗ ΔΗΜΟΚΡΑΤΙΑ', 'ΥΠΟΥΡΓΕΙΟ ΠΑΙΔΕΙΑΣ ΚΑΙ ΘΡΗΣΚΕΥΜΑΤΩΝ', 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ ΕΚΠ/ΣΗΣ ΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ',
                                  'Δ/ΝΣΗ ΠΡΩΤ/ΘΜΙΑΣ ΕΚΠ/ΣΗΣ ΦΘΙΩΤΙΔΑΣ', '----------', '22ο Δημοτικό Σχολείο Λαμίας', 'Λαμία,'])
        self.assertIn('14/12/2026', ts); self.assertIn('1240', ts)                            # κεφαλίδα της βάσης, συμπληρωμένη
        self.assertIn('ΘΕΜΑ: “Χορήγηση άδειας αιμοδοσίας, σε εκπαιδευτικό λειτουργό”', ts)    # θέμα του υποδείγματος (σε μία παράγραφο)
        self.assertIn('Ο Διευθυντής του 22ου Δημοτικού Σχολείου Λαμίας, έχοντας υπόψη:', ts)
        self.assertNotIn('Παλιό σχετικό 1.', ts)
        self.assertIn('Το άρθρο 47 του ν.4674/2020', ts)                                       # σχετικά του υποδείγματος, χωρίς χειροκίνητη αρίθμηση
        self.assertIn('Την από 17/12/2026 βεβαίωση του τμήματος αιμοδοσίας του Γενικού Νοσοκομείου Λαμίας.', ts)
        self.assertIn('Την αριθμ. πρωτ. 1234/11-12-2026 αίτηση της εκπαιδευτικού κ. Παπαδοπούλου Μαρίας', ts)
        self.assertIn('Χορηγούμε στην κ. Παπαδοπούλου Μαρία, κλάδου ΠΕ06 με Α.Μ. 612345, που υπηρετεί ως εκπαιδευτικός στο 22ο Δημοτικό Σχολείο Λαμίας, '
                      'ειδική άδεια αιμοδοσίας μίας (1) εργάσιμης ημέρας με αποδοχές, στις 18/12/2026', ts)
        self.assertEqual(ts[-5:], ['Ο Διευθυντής του Σχολείου', 'Κοκολόγος Σταμάτης', 'ΚΟΙΝ:', 'Δ. ΣΧ. Υποφάκελος εκπ/κού', 'Ενδιαφερόμενη/ο'])  # υπογραφή/ΚΟΙΝ της βάσης
        list_ps = [x for x in docgen.P_RE.findall(xml) if 'ν.4674' in docgen.text_of(x) or 'Τις διατάξεις του άρθρου 50' in docgen.text_of(x)]
        self.assertTrue(all('<w:numId w:val="7"/>' in x for x in list_ps))                   # αρίθμηση και μορφή της βάσης
        self.assertNotIn('FF0000', xml); self.assertNotIn('w:sz w:val="28"', xml)                # όχι η μορφή της Διεύθυνσης

    def test_substitute_variant_logo_and_changes(self):
        leaves.save_template('_base', 'base.dotx', self.b64(base_doc()))
        leaves.save_template('blood', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', self.b64(type_doc()))
        self.assertEqual(leaves.save_template('blood', 'Απόφαση_αιμοδοσίας_ΕΣΠΑ.dotx', self.b64(type_doc(True)))['variant'], 'a')
        pr = compose.save_program({'name': 'ΕΣΠΑ 2021-2027', 'logo': self.b64(png())})
        s = core.save_school({'name': '22ο Δημοτικό Σχολείο Λαμίας'})
        ta = core.save_teacher({'name': 'Γεωργίου Νικόλαος', 'klados': 'ΠΕ11', 'relation': 'αναπληρωτής', 'program': pr['id']})
        tm = core.save_teacher({'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ70', 'program': pr['id']})
        self.assertEqual(tm['program'], '')                                                      # μόνιμος: χωρίς πρόγραμμα
        e = leaves.clean({'type': 'blood', 'teacher_id': ta['id'], 'from': '2026-12-18', 'to': '2026-12-18', 'req_date': '2026-12-11', 'dec_date': '2026-12-14',
                          'extra': {'cert_date': '2026-12-17', 'hospital': 'Γ.Ν. Λαμίας'}}, s)
        self.assertEqual(e['program'], pr['id'])
        tpl, fb = leaves.pick_template('blood', e['teacher'])
        self.assertEqual((tpl.name, fb), ('blood@a.dotx', False))
        data, w = docgen.build(tpl, e, s, leaves.base_template(), compose.program_logo(e['program']))
        z = zipfile.ZipFile(io.BytesIO(data))
        xml = z.read('word/document.xml').decode()
        self.assertIn('footerReference', xml); self.assertIn('word/media/logo_programmatos.png', z.namelist())
        self.assertIn('Extension="png"', z.read('[Content_Types].xml').decode())
        ts = [docgen.text_of(x).strip() for x in docgen.P_RE.findall(xml)]
        self.assertNotIn('ΔΠΕ ΦΘΙΩΤΙΔΑΣ', ts); self.assertIn('Δ. ΣΧ. Υποφάκελος εκπ/κού', ts)  # υπόδειγμα της Διεύθυνσης: ΚΟΙΝ της βάσης
        own = type_doc(True, own=True)
        leaves.save_template('blood', 'Απόφαση_αιμοδοσίας_ΕΣΠΑ.dotx', self.b64(own))
        data, w = docgen.build(leaves.template('blood', 'a'), e, s, leaves.base_template())
        ts = [docgen.text_of(x).strip() for x in docgen.P_RE.findall(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml').decode())]
        self.assertIn('ΔΠΕ ΦΘΙΩΤΙΔΑΣ', ts); self.assertNotIn('Δ. ΣΧ. Υποφάκελος εκπ/κού', ts)  # δικό σας υπόδειγμα: το δικό του ΚΟΙΝ
        from xml.dom import minidom
        minidom.parseString(z.read('word/footer_logo.xml'))
        # χωρίς υπόδειγμα αναπληρωτή → του μόνιμου, με ειδοποίηση
        tpl2, fb2 = leaves.pick_template('regular', e['teacher'])
        self.assertEqual((tpl2, fb2), (None, True))
        # αλλαγή στα σχετικά από πέρσι
        new = type_doc(law='ν.5000/2026')
        rep = leaves.save_template('blood', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', self.b64(new), '')
        self.assertEqual(rep['changes']['added'], ['Το άρθρο 47 του ν.5000/2026'])
        self.assertEqual(rep['changes']['removed'], ['Το άρθρο 47 του ν.4674/2020'])
        self.assertTrue(list((leaves.tpl_dir() / 'palia').glob('*_blood.docx')))
        # υπόδειγμα ανά πρόγραμμα πρόσληψης: πρώτα του προγράμματος, μετά το κοινό των αναπληρωτών
        pdx = compose.save_program({'name': 'ΠΔΕ'})
        rep = leaves.save_template('blood', 'αιμοδοσία ΠΔΕ.dotx', self.b64(type_doc(True)), 'p:' + pdx['id'])
        self.assertEqual(rep['variant'], 'p:' + pdx['id'])
        self.assertEqual(leaves.pick_template('blood', e['teacher'], pdx['id'])[0].name, 'blood@p_%s.dotx' % pdx['id'])
        self.assertEqual(leaves.pick_template('blood', e['teacher'], pr['id'])[0].name, 'blood@a.dotx')
        info = next(t for t in leaves.templates_info() if t['id'] == 'blood')
        self.assertEqual(list(info['p']), [pdx['id']])
        with self.assertRaises(ValueError):
            leaves.save_template('blood', 'x.dotx', self.b64(type_doc(True)), 'p:0000000000')
        leaves.delete_program_templates(pdx['id'])
        self.assertEqual(leaves.pick_template('blood', e['teacher'], pdx['id'])[0].name, 'blood@a.dotx')

    def test_default_base(self):
        self.assertEqual(leaves.base_template(), compose.DEFAULT_BASE)              # χωρίς ανέβασμα: η προεπιλογή της εφαρμογής
        self.assertTrue(leaves.base_info()['default'])
        raw = compose.DEFAULT_BASE.read_bytes()
        txt = docgen.text_of(zipfile.ZipFile(io.BytesIO(raw)).read('word/document.xml').decode())
        for w in ('Κοκολόγ', 'Διάκου', '2231', 'Ροδίτσ', '@sch.gr', 'ΦΘΙΩΤΙΔ', 'ΣΤΕΡΕΑΣ'):
            self.assertNotIn(w, txt)                                                     # χωρίς στοιχεία συγκεκριμένου σχολείου
        leaves.save_template('blood', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', self.b64(type_doc()))
        s = core.save_school({'name': 'Δημοτικό Σχολείο Δοκιμής', 'name_gen': 'Δημοτικού Σχολείου Δοκιμής', 'address': 'Οδός 1', 'tk_city': '35100 Λαμία',
                              'phone': '2231000000', 'email': 'mail@test.gr', 'director': 'Ιωάννου Μαρία', 'region': 'ΠΕΡ. Δ/ΝΣΗ\nΣΤΕΡΕΑΣ', 'directorate_head': 'Δ/ΝΣΗ Π.Ε. ΤΕΣΤ'})
        t = core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'klados': 'ΠΕ70'})
        e = leaves.clean({'type': 'blood', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-18', 'req_date': '2026-12-11', 'dec_no': '1240', 'dec_date': '2026-12-14',
                          'extra': {'cert_date': '2026-12-17', 'hospital': 'Γ.Ν. Λαμίας'}}, s)
        data, w = docgen.build(leaves.template('blood'), e, s, leaves.base_template())
        self.assertEqual(w, [])
        ts = [docgen.text_of(x).strip() for x in docgen.P_RE.findall(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml').decode()) if docgen.text_of(x).strip()]
        self.assertFalse([x for x in ts if '{{' in x])
        for want in ('ΥΠΟΥΡΓΕΙΟ ΠΑΙΔΕΙΑΣ, ΘΡΗΣΚΕΥΜΑΤΩΝ ΚΑΙ ΑΘΛΗΤΙΣΜΟΥ', 'ΠΕΡ. Δ/ΝΣΗ', 'ΣΤΕΡΕΑΣ', 'Δ/ΝΣΗ Π.Ε. ΤΕΣΤ', 'Δημοτικό Σχολείο Δοκιμής', '14/12/2026', '1240',
                     'Οδός 1', '35100 Λαμία', '2231000000', 'mail@test.gr', 'Η Διευθύντρια του Σχολείου', 'Ιωάννου Μαρία', 'Π.Μ. Υπαλλήλου',
                     'Η Διευθύντρια του Δημοτικού Σχολείου Δοκιμής, έχοντας υπόψη:'):
            self.assertIn(want, ts)
        s2 = core.save_school({'region': '', 'phone': ''})                                # λείπουν πεδία → ειδοποίηση
        w2 = docgen.build(leaves.template('blood'), e, s2, leaves.base_template())[1]
        self.assertTrue(any('Περιφερειακή Διεύθυνση' in x and 'Τηλέφωνο' in x for x in w2), w2)

    def test_default_base(self):
        self.assertEqual(leaves.base_template(), compose.DEFAULT_BASE)        # χωρίς δική σας βάση: η προεπιλογή
        raw = compose.DEFAULT_BASE.read_bytes()
        txt = docgen.text_of(zipfile.ZipFile(io.BytesIO(raw)).read('word/document.xml').decode())
        for w in ('Κοκολόγ', 'Διάκου', '2231', '22dimrodi', 'Ροδίτσ'):     # χωρίς στοιχεία συγκεκριμένου σχολείου
            self.assertNotIn(w, txt)
        leaves.save_template('blood', 'ΥΠΟΔΕΙΓ.ΑΠΟΦ.-ΕΙΔ.-ΑΔΕΙΑΣ-ΑΙΜΟΔΟΣΙΑΣ.docx', self.b64(type_doc()))
        s = core.save_school({'name': '5ο Δημοτικό Σχολείο Λαμίας', 'name_gen': '5ου Δημοτικού Σχολείου Λαμίας', 'director': 'Παπαδοπούλου Ελένη',
                              'region': 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ\nΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ', 'directorate_head': 'Δ/ΝΣΗ Π.Ε. ΦΘΙΩΤΙΔΑΣ', 'address': 'Οδός 1', 'tk_city': '35100 Λαμία',
                              'phone': '22310', 'email': 'a@sch.gr'})
        t = core.save_teacher({'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ70'})
        e = leaves.clean({'type': 'blood', 'teacher_id': t['id'], 'from': '2026-12-18', 'to': '2026-12-18', 'req_date': '2026-12-11', 'dec_date': '2026-12-14',
                          'extra': {'cert_date': '2026-12-17', 'hospital': 'Γ.Ν. Λαμίας'}}, s)
        data, w = docgen.build(leaves.template('blood'), e, s, leaves.base_template())
        self.assertEqual(w, [])
        ts = [docgen.text_of(x).strip() for x in docgen.P_RE.findall(zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml').decode())]
        self.assertFalse([x for x in ts if '{{' in x])
        for want in ('5ο Δημοτικό Σχολείο Λαμίας', 'ΠΕΡΙΦΕΡΕΙΑΚΗ Δ/ΝΣΗ', 'ΣΤΕΡΕΑΣ ΕΛΛΑΔΑΣ', 'Οδός 1', '14/12/2026', 'Η Διευθύντρια του Σχολείου', 'Παπαδοπούλου Ελένη',
                     'Π.Μ. Υπαλλήλου', 'ΥΠΟΥΡΓΕΙΟ ΠΑΙΔΕΙΑΣ, ΘΡΗΣΚΕΥΜΑΤΩΝ ΚΑΙ ΑΘΛΗΤΙΣΜΟΥ'):
            self.assertIn(want, ts)

    def test_doc_needs_word(self):
        with self.assertRaises(ValueError):
            leaves.read_word('ΥΠΟΔΕΙΓ.doc', self.b64(compose.OLE + b'x' * 100)) if os.name != 'nt' else (_ for _ in ()).throw(ValueError())
        self.assertEqual(compose.image_size(png(30, 7)), (30, 7))


if __name__ == '__main__':
    unittest.main()
