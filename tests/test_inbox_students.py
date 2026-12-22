"""Εισερχόμενα από το email (IMAP, με ψεύτικο διακομιστή) και μαθητές από την κατάσταση του myschool."""
import io, os, sys, tempfile, unittest, zipfile
from email.message import EmailMessage
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ['GRAMMATEIA_TEST_PLAIN_KEY'] = '1'
import core, inbox, students
from test_eforms import plain_pdf, payload, FIELDS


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
        cells = ''.join('<c r="%s%d" t="inlineStr"><is><t>%s</t></is></c>' % ('ABCDEFGHIJKLMNOP'[j], i, escape(str(v))) for j, v in enumerate(r) if v != '')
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


def section(name, grade, kids, am0=1000):
    rows = [['22ο ΔΗΜΟΤΙΚΟ ΣΧΟΛΕΙΟ'], ['', '', '', '', '', '', 'Σχολικό έτος', '', '', '2026-2027'], ['Γενικά στοιχεία μαθητών']]
    if name:
        rows.append(['Τμήμα: ', '', '', name])
    rows += [['Τάξη Εγγραφής: ', '', '', grade], ['Α/Α', 'Αριθμός μητρώου', 'Επώνυμο μαθητή', '', 'Όνομα μαθητή', 'Όνομα πατέρα']]
    rows += [[str(i + 1), str(am0 + i), s, '', n, 'Γεώργιος'] for i, (s, n) in enumerate(kids)]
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
        fake = FakeIMAP([other, mail(), mail(mid='<a2@test>', subject='[e-Έντυπα] Βεβαίωση φοίτησης')])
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


    def test_parent_forms(self):
        import oloimero, symmetoxes
        pdf = lambda form, f: b'%PDF-1.4\n1 0 obj\n<< /SEFData (' + payload(f, form) + b') >>\nendobj\n%%EOF\n'
        allday = {'student': 'Αλεξίου Νίκος', 'student_gender': 'Ο μαθητής', 'student_gender_label': 'Ο μαθητής', 'class': 'Β', 'section': 'Β1',
                  'leave_time': '16:00', 'zone_0': '1', 'zone_0_label': 'Πρόωρη υποδοχή 7:00–8:00', 'zone_1': '1', 'zone_1_label': '1η ζώνη',
                  'surname': 'Αλεξίου', 'name': 'Μαρία', 'tel': '6900000000', 'street': 'Οδός', 'no': '3', 'city': 'Λαμία', 'tk': '35100',
                  'adt': 'ΑΒ123456', 'notes': 'αλλεργία'}
        part = {'drasi': 'a7', 'activity': 'Μουσείο', 'activity_date': '2027-03-10', 'consent': 'yes', 'student': 'Αλεξίου Νίκος',
                'class': 'Β', 'section': 'Β1', 'surname': 'Αλεξίου', 'name': 'Μαρία', 'date': '2027-03-01'}
        p = inbox.parse_message(mail(subject='[e-Έντυπα] Εγγραφή στο Ολοήμερο – Αλεξίου', mid='<o1@t>', pdf=pdf('allday', allday)))
        self.assertEqual((p['form'], p['person'], p['klados']), ('allday', 'Αλεξίου Νίκος', 'Β Β1'))
        self.assertNotIn('adt', p['data']); self.assertNotIn('notes', p['data'])                 # ούτε ΑΔΤ ούτε υγεία
        k = oloimero.eforms_kid(p['data'])
        self.assertEqual((k['cls'], k['exit'], k['early'], k['gender'], k['address']), ('Β', '16:00', True, 'Α', 'Οδός 3, 35100 Λαμία'))
        inbox.save_config({'on': True, 'host': 'mail.sch.gr', 'port': 993, 'user': 'u', 'password': 'p'})
        msgs = [mail(subject='[e-Έντυπα] Δήλωση συμμετοχής – Μουσείο', mid='<s%d@t>' % i, pdf=pdf('participation', dict(part, consent=c)))
                for i, c in enumerate(('no', 'yes'))]
        self.assertEqual(inbox.check(connect=lambda c, pw: FakeIMAP(msgs))['found'], 2)
        self.assertEqual(inbox.counts()['new'], 0)                                                # καταχωρίστηκαν μόνες τους
        st = symmetoxes.state('2026-2027')
        self.assertEqual([(a['title'], a['yes'], a['no'], len(a['rows'])) for a in st['acts']], [('Μουσείο', 1, 0, 1)])   # η νεότερη μένει
        self.assertIn('ΝΑΙ', symmetoxes.print_html('2026-2027', 'a7'))
        oloimero.save_kid('2026-2027', {'name': 'Αλεξίου Νίκος', 'cls': 'Β', 'exit': '15:00'})
        upd = {'kids': '2', 'p_name': 'Μαρία Αλεξίου', 'c1_name': 'Νίκος Αλεξίου', 'c1_class': 'Β', 'c1_time': '16:00', 'c1_pick': 'alone',
               'c2_name': 'Ελένη Αλεξίου', 'c2_class': 'Δ', 'c2_time': '15:00'}
        rows = oloimero.update_rows('2026-2027', upd)
        self.assertTrue(rows[0]['match']); self.assertIsNone(rows[1]['match'])
        r = oloimero.apply_update('2026-2027', upd)
        self.assertEqual(sorted((x['name'], x['exit']) for x in r['kids']), [('Αλεξίου Νίκος', '16:00'), ('Ελένη Αλεξίου', '15:00')])


class Students(Base):
    def test_whole_school_and_single_section(self):
        raw = xlsx([section('_Α ΤΑΞΗ', 'Α', [('Αλεξίου', 'Νίκος'), ('Βασιλείου', 'Άννα')], 1000),
                    section('_ΣΤ1 ΤΑΞΗ', 'ΣΤ', [('Γεωργίου', 'Ελένη')], 2000), section('_ΣΤ2 ΤΑΞΗ', 'ΣΤ', [], 3000)])
        r = students.import_xlsx(raw)
        self.assertEqual(r['report']['new'], 3)
        self.assertEqual(r['year'], '2026-2027'); self.assertEqual(students.count(), 3)
        self.assertEqual(r['sections'], ['Α', 'ΣΤ1'])
        r = students.import_xlsx(xlsx([section('_ΣΤ1 ΤΑΞΗ', 'ΣΤ', [('Δημητρίου', 'Κώστας'), ('Ζαχαρίου', 'Μαρία')], 2001)]), remove_missing=True)
        self.assertEqual(students.count(), 4)                   # το Α έμεινε· στο ΣΤ1 έφυγε όποιος δεν είναι στο αρχείο
        self.assertEqual(r['report']['removed'], 1)
        self.assertEqual({x['grade'] for x in r['students'] if x['section'] == 'ΣΤ1'}, {'ΣΤ'})
        r = students.import_xlsx(xlsx([section('', 'Β', [('Ηλιόπουλος', 'Πέτρος')], 4000)]))   # κατάσταση ανά τάξη
        self.assertIn('Β', r['sections'])
        with self.assertRaises(ValueError):
            students.import_xlsx(b'not a zip')
        with self.assertRaises(ValueError):
            students.import_xlsx(xlsx([[['κάτι άλλο']]]))
        n = students.count(); one = students.load()['students'][0]['id']
        self.assertEqual(students.delete([one, 'δεν-υπάρχει']), 1); self.assertEqual(students.count(), n - 1)
        with self.assertRaises(ValueError):
            students.delete([])
        students.clear('Β'); self.assertNotIn('Β', students.state()['sections'])
        students.clear(); self.assertEqual(students.count(), 0)

    def test_headers_merge_genitive_and_reports(self):
        import anafores
        base = [['Τμήμα:', 'Α1'], ['Α/Α', 'Αριθμός μητρώου', 'Επώνυμο μαθητή', 'Όνομα μαθητή', 'Όνομα πατέρα'],
                ['1', '501', 'Αλεξίου', 'Νίκος', 'Γεώργιος'], ['2', '502', 'Βασιλείου', 'Άννα', 'Ιωάννης']]
        students.import_xlsx(xlsx([base]))
        gen = [['Τμήμα:', 'Α1'], ['Α/Α', 'Αριθμός μητρώου', 'Επώνυμο Μαθητή στη Γενική', 'Όνομα Μαθητή στη Γενική'],
               ['1', '501', 'Αλεξίου', 'Νίκου'], ['2', '502', 'Βασιλείου', 'Άννας']]
        r = students.import_xlsx(xlsx([gen]))
        s = {x['am']: x for x in r['students']}
        self.assertEqual((s['501']['name'], s['501']['name_gen']), ('Νίκος', 'Νίκου'))      # η γενική δεν γράφει πάνω στην ονομαστική
        tel = [['Επώνυμο μαθητή', 'Όνομα μαθητή', 'Κινητό 1ου Κηδεμόνα', 'eMail 2ου κηδεμόνα', 'ΑΜΚΑ'],
               ['ΑΛΕΞΙΟΥ', 'ΝΙΚΟΣ', '6900000001', 'a@b.gr', '123'], ['Άγνωστος', 'Χ', '690', '', '']]
        pv = students.preview(xlsx([tel]))
        self.assertFalse(pv['has_am']); self.assertEqual(pv['match'], {'am': 0, 'name': 1, 'new': 0, 'skip': 1})
        self.assertEqual([e['label'] for e in pv['extras']], ['ΑΜΚΑ'])
        r = students.import_xlsx(xlsx([tel]), fields=['g1_mobile'])                           # χωρίς email και ΑΜΚΑ
        s = {x['am']: x for x in r['students']}
        self.assertEqual(s['501']['g1_mobile'], '6900000001'); self.assertNotIn('g2_email', s['501']); self.assertFalse(s['501'].get('extra'))
        self.assertEqual(r['report']['skipped'], ['Άγνωστος Χ']); self.assertEqual(students.count(), 2)
        rep = anafores.save({'name': 'Εκδρομή', 'cols': [{'key': 'surname', 'label': 'Επώνυμο'}, {'key': 'g1_full', 'label': 'Κηδεμόνας'},
                                                          {'key': 'g1_mobile', 'label': 'Τηλ.'}, {'key': '', 'label': ''}]})['saved']
        h = anafores.print_html(rep['id'])
        self.assertIn('Τμήμα Α1', h); self.assertIn('6900000001', h); self.assertIn('<th></th>', h)
        name, raw = anafores.xlsx('p3')
        import zipfile, io
        z = zipfile.ZipFile(io.BytesIO(raw)); self.assertIn('xl/worksheets/sheet1.xml', z.namelist())
        self.assertIn('ΑΛΕΞΙΟΥ'.title()[:3], z.read('xl/worksheets/sheet1.xml').decode())
        import anafores as A
        st = {'g1_surname': 'Πατέρας', 'g1_name': 'Ονομα', 'g1_phone1': '2231012345', 'g1_mobile': '6900000001',
              'g2_surname': 'Μητέρα', 'g2_phone1': '2231012345', 'g2_mobile': '6900000002', 'g2_phone2': '6911111111', 'phone1': '6900000001'}
        self.assertEqual([A.value(st, k) for k in ('g1_tel', 'g2_tel', 'tel_other1', 'tel_other2')],
                         ['2231012345 - 6900000001', '2231012345 - 6900000002', '6911111111', ''])
        h = anafores.print_html('p3')
        self.assertIn('Τηλ. πατέρα/κηδεμόνα (σταθερό - κινητό)', h); self.assertIn('Άλλο τηλ. 1', h)
        self.assertNotIn('κηδεμόνας</th>', h)                                                 # χωρίς ονόματα γονέων
        core.save_school({'name': 'Σχολείο Χ', 'director': 'Ιωάννου Μαρία', 'directorate_head': 'Δ/ΝΣΗ Π.Ε. Χ', 'phone': '2231099999'})
        r2 = anafores.save({'name': 'Με κεφαλίδα', 'cols': [{'key': 'surname', 'label': 'Επώνυμο'}], 'header': True, 'sign': True})['saved']
        self.assertTrue(r2['header'] and r2['sign'])
        h = anafores.print_html(r2['id'])
        self.assertIn('ΕΛΛΗΝΙΚΗ ΔΗΜΟΚΡΑΤΙΑ', h); self.assertIn('Δ/ΝΣΗ Π.Ε. Χ', h); self.assertIn('data:image/png;base64,', h)
        self.assertIn('Η Διευθύντρια', h); self.assertIn('Ιωάννου Μαρία', h); self.assertNotIn('2231099999', h)   # χωρίς τηλέφωνο σχολείου
        self.assertIn('v={h:true,s:true}', h); self.assertIn('v={h:false,s:false}', anafores.print_html('p1'))
        S = students.state()['students']; one = S[0]
        r3 = anafores.save({'name': 'Κολύμβηση', 'cols': [{'key': 'surname', 'label': 'Επώνυμο'}, {'key': 'birth_year', 'label': 'Έτος'}],
                            'who': 'pick', 'pick': [one['id']], 'note': '* Σημείωση πρώτη\n** δεύτερη'})['saved']
        g = anafores.groups(r3)
        self.assertEqual([[x['id'] for x in rows] for _, rows in g], [[one['id']]])           # μόνο ο επιλεγμένος, μόνο το τμήμα του
        h = anafores.print_html(r3['id']); self.assertIn('* Σημείωση πρώτη', h); self.assertIn('class="nt"', h)
        anafores.xlsx(r3['id'])
        self.assertEqual(anafores.value({'birth': '05/03/2018'}, 'birth_year'), '2018')
        import symmetoxes
        symmetoxes.register({'id': 'i1', 'code': '', 'form': 'participation', 'data': {'drasi': 'k1', 'activity': 'Κολύμβηση', 'activity_date': '2027-01-10',
                             'student': one['surname'] + ' ' + one['name'], 'consent': 'yes', 'section': one.get('section', '')}})
        r4 = anafores.save({'name': 'Από δηλώσεις', 'cols': [{'key': 'surname', 'label': 'Επώνυμο'}], 'who': 'act', 'act': {'sy': '2026-2027', 'key': 'k1'}})['saved']
        self.assertEqual(sum(len(rows) for _, rows in anafores.groups(r4)), 1)
        self.assertEqual(anafores.get('p8')['header'], True)
        students.drop_field('g1_mobile'); self.assertNotIn('g1_mobile', students.load()['students'][0])
        with self.assertRaises(ValueError):
            students.drop_field('am')

if __name__ == '__main__':
    unittest.main()
