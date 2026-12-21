"""Στοιχεία εκπαιδευτικών από αναφορές του myschool (ψεύτικα στοιχεία)."""
import os, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, ekp_myschool
from test_inbox_students import Base, xlsx

HEAD = ['Α/Α', 'Αριθμός μητρώου', 'Επώνυμο', 'Όνομα', 'Όνομα πατέρα', 'Όνομα μητέρας', 'Ειδικότητα εργαζομένου (κωδικός)',
        'Ειδικότητα εργαζομένου', 'Α.Φ.Μ.', 'Σταθερό τηλέφωνο', 'Κινητό τηλέφωνο', 'Πρώτο eMail', 'Δεύτερο eMail',
        'Υποχρεωτικό Διδακτικό Ωράριο']
TOP = [['', '', '', '', '', '', '', '', '', '', '', '1/2'], ['ΔΟΚΙΜΑΣΤΙΚΟ ΣΧΟΛΕΙΟ'], ['Σχολικό έτος', '2026-2027'], ['Γενικά στοιχεία εργαζόμενων']]


def rpt():
    s1 = TOP + [HEAD,
                ['1', '500001', 'ΠΑΠΑΔΟΠΟΥΛΟΥ', 'ΜΑΡΙΑ', 'ΓΕΩΡΓΙΟΣ', 'ΕΛΕΝΗ', 'ΠΕ70', 'ΔΑΣΚΑΛΟΙ', '12345678', '2231000000', '6900000000', 'm@example.gr', '', '21'],
                ['2', '', 'ΝΙΚΟΛΑΟΥ', 'ΚΩΝΣΤΑΝΤΙΝΟΣ', 'ΙΩΑΝΝΗΣ', 'ΑΝΝΑ', 'ΠΕ70.50', 'ΔΑΣΚΑΛΟΙ ΕΙΔΙΚΗΣ ΑΓΩΓΗΣ', '987654321', '', '6911111111', 'k@example.gr', '', '24']]
    s2 = TOP + [HEAD, ['3', '', 'ΝΕΟΥ', 'ΑΘΗΝΑ', 'ΠΕΤΡΟΣ', 'ΣΟΦΙΑ', 'ΠΕ86', 'ΠΛΗΡΟΦΟΡΙΚΗΣ', '111222333', '', '', '', '', '24']]
    return xlsx([s1, s2])


def ergazomenoi():
    return xlsx([[['Αριθμός Μητρώου', 'Α.Φ.Μ.', 'Επώνυμο', 'Όνομα', 'Όνομα πατέρα', 'Σχέση εργασίας', 'Σχέση τοποθέτησης', 'ετη εως 12-26', 'Υποχρεωτικό Ωράριο', "Ώρες Α' ανάθεσης", "Ώρες Β' ανάθεσης"],
                  ['500001', '012345678', 'ΠΑΠΑΔΟΠΟΥΛΟΥ', 'ΜΑΡΙΑ', 'ΓΕΩΡΓΙΟΣ', 'Μόνιμος', 'Οργανικά', '12', '21', '20', '0'],
                  ['', '987654321', 'ΝΙΚΟΛΑΟΥ', 'ΚΩΝΣΤΑΝΤΙΝΟΣ', 'ΙΩΑΝΝΗΣ', 'Αναπληρωτής Παράλληλης Στήριξης μέσω ΕΣΠΑ', 'Από Διάθεση', '3', '24', '0', '0']]])


class MySchoolTeachers(Base):
    def setUp(self):
        super().setUp()
        core.save_teacher({'name': 'Παπαδοπούλου Μαρία', 'gender': 'f', 'klados': 'ΠΕ70', 'am': '500001', 'relation': 'μόνιμος'})
        core.save_teacher({'name': 'Νικολάου Κώστας', 'gender': 'm', 'klados': 'ΠΕ70', 'relation': 'μόνιμος'})

    def test_parse_headers_and_sheets(self):
        recs = ekp_myschool.parse(rpt())
        self.assertEqual([r['surname'] for r in recs], ['ΠΑΠΑΔΟΠΟΥΛΟΥ', 'ΝΙΚΟΛΑΟΥ', 'ΝΕΟΥ'])
        self.assertEqual(recs[0]['afm'], '012345678')          # το μηδενικό μπροστά επανέρχεται
        self.assertEqual(recs[1]['klados'], 'ΠΕ70.50')
        self.assertEqual(recs[0]['hours'], '21')

    def test_preview_matches(self):
        p = ekp_myschool.preview(rpt())
        m = {r['name']: r for r in p['rows']}
        self.assertEqual(m['Παπαδοπουλου Μαρια']['how'], 'am')
        self.assertEqual(m['Νικολαου Κωνσταντινος']['match'], 'Νικολάου Κώστας')   # επώνυμο + αρχή ονόματος
        self.assertEqual(m['Νεου Αθηνα']['match'], '')
        self.assertEqual((p['matched'], p['new']), (2, 1))

    def test_apply_and_second_report(self):
        r = ekp_myschool.apply(rpt(), add=['Νεου Αθηνα'])
        self.assertEqual((r['updated'], r['added']), (2, 1))
        T = {t['name']: t for t in core.teachers()}
        self.assertEqual(T['Παπαδοπούλου Μαρία']['ms']['afm'], '012345678')
        self.assertEqual(T['Νεου Αθηνα']['source'], 'myschool')
        # 2η αναφορά: ταίριασμα με ΑΦΜ, σχέση εργασίας από το myschool
        r = ekp_myschool.apply(ergazomenoi())
        self.assertEqual((r['updated'], r['added']), (2, 0))
        T = {t['name']: t for t in core.teachers()}
        n = T['Νικολάου Κώστας']
        self.assertEqual(n['relation'], 'αναπληρωτής')
        self.assertEqual(n['ms']['placement'], 'Από Διάθεση')
        self.assertEqual(n['ms']['mobile'], '6911111111')        # κρατιούνται και τα στοιχεία της 1ης αναφοράς
        self.assertEqual(T['Παπαδοπούλου Μαρία']['ms']['hours_a'], '20')
        # η αποθήκευση από τη φόρμα δεν σβήνει τα στοιχεία του myschool
        core.save_teacher({**n, 'notes': 'x'})
        self.assertIn('ms', next(t for t in core.teachers() if t['id'] == n['id']))
        groups = [g['group'] for g in ekp_myschool.card_fields(n)]
        self.assertEqual(groups, ['Στοιχεία', 'Υπηρεσία', 'Επικοινωνία'])

    def test_skip_new_and_no_afm(self):
        r = ekp_myschool.apply(rpt(), add=[], keep_afm=False)
        self.assertEqual(r['skipped'], ['Νεου Αθηνα'])
        self.assertTrue(all('afm' not in (t.get('ms') or {}) for t in core.teachers()))

    def test_prints(self):
        ekp_myschool.apply(rpt())
        h = ekp_myschool.print_html('list')
        self.assertIn('Κατάσταση προσωπικού', h); self.assertIn('ΓΕΩΡΓΙΟΣ'.title(), h)
        h = ekp_myschool.print_html('sign', 'Ενημέρωση <σχέδιο>')
        self.assertIn('Ενημέρωση &lt;σχέδιο&gt;', h); self.assertIn('Υπογραφή', h)

    def test_not_a_report(self):
        with self.assertRaises(ValueError):
            ekp_myschool.parse(xlsx([[['α', 'β'], ['1', '2']]]))


if __name__ == '__main__':
    unittest.main()
