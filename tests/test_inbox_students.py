"""Εισερχόμενα από το email (IMAP, με ψεύτικο διακομιστή) και μαθητές από την κατάσταση του myschool."""
import io, os, sys, tempfile, unittest, zipfile
from email.message import EmailMessage
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ['GRAMMATEIA_TEST_PLAIN_KEY'] = '1'
import core, inbox, students
from test_eforms import plain_pdf, FIELDS


def mail(subject='[e-Έντυπα] Αίτηση άδειας εκπαιδευτικού – Αίτηση κανονικής άδειας – ΠΑΠΑΔΟΠΟΥΛΟΥ ΜΑΡΙΑ · EF-1213-XASR',
         mid='<a1@test>', pdf=None):
    m = EmailMessage()
    m['Subject'], m['From'], m['To'], m['Message-ID'] = subject, 'school@sch.gr', 'school@sch.gr', mid
    m.set_content('Νέο έγγραφο\nΑποστολέας: Μαρία Παπαδοπούλου\nEmail αποστολέα: m@sch.gr\n'
                  'Ημερομηνία παραλαβής: 13/12/2026 08:42\nΚωδικός αποστολής: EF-1213-XASR\n')
    m.add_attachment(pdf if pdf is not None else plain_pdf(), maintype='application', subtype='pdf', filename='aitisi.pdf')
    return m.as_bytes()


class FakeIMAP:
    def __init__(self, msgs):
        self.msgs, self.readonly, self.fetched = msgs, None, []

    def select(self, box, readonly=False):
        self.readonly = readonly; return 'OK', [b'1']

    def search(self, charset, *crit):
        return 'OK', [b' '.join(str(i + 1).encode() for i in range(len(self.msgs)))]

    def fetch(self, n, what):
        raw = self.msgs[int(n) - 1]; self.fetched.append(what)
        assert 'PEEK' in what                      # ποτέ \Seen
        if 'HEADER.FIELDS' in what:
            head = raw.split(b'\n\n', 1)[0]
            return 'OK', [(b'1', head + b'\n\n')]
        return 'OK', [(b'1', raw)]

    def logout(self):
        pass


def sheet_xml(rows):
    from xml.sax.saxutils import escape
    out = []
    for i, r in enumerate(rows, 1):
        cells = ''.join('<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % ('ABCDEFGHIJ'[j], i, escape(str(v))) for j, v in enumerate(r) if v != '')
        out.append('<row r="%d">%s</row>' % (i, cells))
    return '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>%s</sheetData></worksheet>' % ''.join(out)


def xlsx(sheets):
    b = io.BytesIO(); z = zipfile.ZipFile(b, 'w')
    z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>%s</sheets></workbook>'
               % ''.join('<sheet name="Sheet%d" sheetId="%d" r:id="rId%d"/>' % (i, i, i) for i in range(1, len(sheets) + 1)))
    z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>'
               % ''.join('<Relationship Id="rId%d" Target="worksheets/sheet%d.xml" Type="x"/>' % (i, i) for i in range(1, len(sheets) + 1)))
    for i, rows in enumerate(sheets, 1):
        z.writestr('xl/worksheets/sheet%d.xml' % i, sheet_xml(rows))
    z.close(); return b.getvalue()


def section(name, grade, kids):
    rows = [['22ο ΔΗΜΟΤΙΚΟ ΣΧΟΛΕΙΟ'], ['', '', '', '', '', '', 'Σχολικό έτος', '', '', '2026-2027'], ['Γενικά στοιχεία μαθητών']]
    if name:
        rows.append(['Τμήμα: ', '', '', name])
    rows += [['Τάξη Εγγραφής: ', '', '', grade], ['Α/Α', 'Αριθμός μητρώου', 'Επώνυμο μαθητή', '', 'Όνομα μαθητή', 'Όνομα πατέρα']]
    rows += [[str(i + 1), str(1000 + i), s, '', n, 'Γεώργιος'] for i, (s, n) in enumerate(kids)]
    return rows


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()


class Inbox(Base):
    def test_parse_and_check_readonly(self):
        p = inbox.parse_message(mail())
        self.assertEqual((p['person'], p['code'], p['from'], p['days']), ('Παπαδοπούλου Μαρία', 'EF-1213-XASR', FIELDS['from'], '4'))
        self.assertIsNone(inbox.parse_message(mail(pdf=b'%PDF-1.4\nno data\n%%EOF')))
        with self.assertRaises(ValueError):
            inbox.check()                                       # δεν έχει ρυθμιστεί
        inbox.save_config({'on': True, 'host': 'mail.sch.gr', 'port': 993, 'user': '22dimrodi', 'password': 'μυστικό'})
        self.assertEqual(inbox.password(), 'μυστικό')
        other = mail(subject='Καλημέρα', mid='<x@test>')
        fake = FakeIMAP([other, mail(), mail(mid='<a2@test>', subject='[e-Έντυπα] Συμμετοχή σε δράση – Δήλωση')])
        r = inbox.check(connect=lambda c, pw: fake)
        self.assertEqual(r['found'], 1); self.assertTrue(fake.readonly)
        self.assertEqual(inbox.check(connect=lambda c, pw: FakeIMAP([mail()]))['found'], 0)   # ήδη γνωστό
        it = inbox.items()[0]
        self.assertTrue(inbox.item_pdf(it['id']).exists())
        core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'klados': 'ΠΕ06'})
        t = inbox.take(it['id'])
        self.assertEqual((t['form']['type'], t['inbox_id']), ('regular', it['id']))
        inbox.set_status(it['id'], 'done', 'e1')
        self.assertEqual(inbox.counts()['new'], 0)
        inbox.tidy()                                            # με απόφαση: φεύγουν στοιχεία και PDF, μένει μόνο ο κωδικός
        self.assertEqual(inbox.items(), [{'id': it['id'], 'status': 'deleted'}])
        self.assertIsNone(inbox.item_pdf(it['id'])); self.assertEqual(inbox.visible(), [])
        self.assertEqual(inbox.check(connect=lambda c, pw: FakeIMAP([mail()]))['found'], 0)   # δεν ξαναέρχεται
        inbox.check(connect=lambda c, pw: FakeIMAP([mail(mid='<a3@test>')]))
        nid = inbox.visible()[0]['id']
        inbox.forget(nid)                                       # «Διαγραφή»
        self.assertEqual(inbox.counts(), {'new': 0, 'all': 0}); self.assertIsNone(inbox.item_pdf(nid))
        self.assertNotIn('Παπαδοπούλου', inbox.path().read_text(encoding='utf-8'))
        with self.assertRaises(ValueError):
            inbox.forget('../../x')
        with self.assertRaises(ValueError):
            inbox.save_config({'on': True, 'host': 'κακό όνομα', 'user': 'x'})


class Students(Base):
    def test_whole_school_and_single_section(self):
        raw = xlsx([section('_Α ΤΑΞΗ', 'Α', [('Αλεξίου', 'Νίκος'), ('Βασιλείου', 'Άννα')]),
                    section('_ΣΤ1 ΤΑΞΗ', 'ΣΤ', [('Γεωργίου', 'Ελένη')]), section('_ΣΤ2 ΤΑΞΗ', 'ΣΤ', [])])
        r = students.import_xlsx(raw)
        self.assertEqual([(x['section'], x['count']) for x in r['report']], [('Α', 2), ('ΣΤ1', 1), ('ΣΤ2', 0)])
        self.assertEqual(r['year'], '2026-2027'); self.assertEqual(students.count(), 3)
        self.assertEqual(r['sections'], ['Α', 'ΣΤ1'])
        r = students.import_xlsx(xlsx([section('_ΣΤ1 ΤΑΞΗ', 'ΣΤ', [('Δημητρίου', 'Κώστας'), ('Ζαχαρίου', 'Μαρία')])]))
        self.assertEqual(students.count(), 4)                   # το Α έμεινε, το ΣΤ1 αντικαταστάθηκε
        self.assertEqual(r['report'][0]['grade'], 'ΣΤ')
        r = students.import_xlsx(xlsx([section('', 'Β', [('Ηλιόπουλος', 'Πέτρος')])]))   # κατάσταση ανά τάξη
        self.assertIn('Β', r['sections'])
        with self.assertRaises(ValueError):
            students.import_xlsx(b'not a zip')
        with self.assertRaises(ValueError):
            students.import_xlsx(xlsx([[['κάτι άλλο']]]))
        students.clear('Β'); self.assertNotIn('Β', students.state()['sections'])
        students.clear(); self.assertEqual(students.count(), 0)


if __name__ == '__main__':
    unittest.main()
