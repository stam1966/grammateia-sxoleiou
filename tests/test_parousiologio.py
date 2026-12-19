import shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, compose, leaves, parousiologio as P


class ParousiologioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.old = core.real_data_dir
        core.real_data_dir = lambda: self.tmp

    def tearDown(self):
        core.real_data_dir = self.old; shutil.rmtree(self.tmp, ignore_errors=True)

    def test_month(self):
        core.save_school({'name': 'Σχολείο', 'code': '9999999', 'directorate': 'Δ.Π.Ε. Παραδείγματος'})
        prog = compose.save_program({'name': 'ΕΣΠΑ Παράλληλη', 'year': '2026-2027'})
        t = core.save_teacher({'name': 'Αθανασίου Ελένη', 'klados': 'ΠΕ70', 'relation': 'αναπληρωτής', 'program': prog['id']})
        self.assertEqual(P.people(), [])                                  # χωρίς ρυθμισμένο είδος: κανένα παρουσιολόγιο
        P.save_program({'id': prog['id'], 'kind': 'parallili'})
        P.save_teacher({'id': t['id'], 'afm': '123456789', 'hours': [5, 5, 0, 5, '4,5'], 'start': '2026-10-05'})
        leaves.save({'type': 'sick', 'teacher_id': t['id'], 'teacher': {'name': t['name']}, 'from': '2026-10-15', 'to': '2026-10-16', 'days': 2})
        P.set_mark('2026-10', t['id'], '2026-10-21', 'απεργία')
        s = P.sheet('2026-10', P.people()[0])
        r = {x['date']: x for x in s['rows']}
        self.assertEqual(len(s['rows']), 31)
        self.assertEqual(r['2026-10-01']['hours'], '')                   # πριν την ανάληψη
        self.assertEqual(r['2026-10-05']['hours'], '5')                  # Δευτέρα
        self.assertEqual(r['2026-10-07']['hours'], '')                   # Τετάρτη: 0 ώρες
        self.assertEqual(r['2026-10-09']['hours'], '4.5')
        self.assertTrue(r['2026-10-10']['off'])                          # Σάββατο
        self.assertFalse(r['2026-10-28']['off']); self.assertEqual(r['2026-10-28']['note'], '')  # αργία Τετάρτη: 0 ώρες → κενό, όχι γκρι
        self.assertEqual((r['2026-10-15']['reason'], r['2026-10-15']['hours']), ('ΑΝΑΡΡΩΤΙΚΗ ΑΔΕΙΑ', ''))   # από το Βιβλίο αδειών
        self.assertEqual((r['2026-10-21']['reason'], r['2026-10-21']['hours']), ('ΑΠΕΡΓΙΑ', ''))
        self.assertIn('ΣΧΟΛΕΙΟ', P.print_html('2026-10', '', 'tok')); self.assertEqual(s['missing'], [])
        with self.assertRaises(ValueError):
            P.save_teacher({'id': t['id'], 'afm': '12'})

    def test_holiday_notes_espa(self):
        """Οδηγίες ΕΣΠΑ: αργίες/διακοπές χωρίς ώρες, κείμενο μόνο στις ημέρες με δηλωμένες ώρες, χωρίς γκρι."""
        core.save_school({'name': 'Σχολείο', 'code': '9999999', 'local_holidays': '8/12 Αγίου Νικολάου'})
        prog = compose.save_program({'name': 'ΕΣΠΑ', 'year': '2026-2027'})
        t = core.save_teacher({'name': 'Β Γ', 'klados': 'ΠΕ70', 'relation': 'αναπληρωτής', 'program': prog['id']})
        P.save_program({'id': prog['id'], 'kind': 'parallili'})
        P.save_teacher({'id': t['id'], 'afm': '123456789', 'hours': [5, 5, 0, 5, 5], 'start': '2026-09-14'})
        r = {x['date']: x for x in P.sheet('2026-12', P.people()[0])['rows']}
        self.assertEqual((r['2026-12-24']['note'], r['2026-12-24']['hours'], r['2026-12-24']['off']), ('ΔΙΑΚΟΠΕΣ ΧΡΙΣΤΟΥΓΕΝΝΩΝ', '', False))
        self.assertEqual(r['2026-12-25']['note'], 'ΔΙΑΚΟΠΕΣ ΧΡΙΣΤΟΥΓΕΝΝΩΝ')     # Παρασκευή
        self.assertEqual(r['2026-12-30']['note'], '')                            # Τετάρτη χωρίς ώρες
        self.assertTrue(r['2026-12-26']['off'])                                  # Σάββατο: γκρι
        self.assertEqual(r['2026-12-08']['note'], 'ΤΟΠΙΚΗ ΕΟΡΤΗ')                # τοπική αργία, Τρίτη
        self.assertNotIn('class="off"><td>Πεμ', P.print_html('2026-12', '', 'tok'))
        # δικά μας κείμενα
        P.save_notes({'notes': {'Χριστούγεννα': 'Διακοπές Χριστουγέννων 2026'}})
        r = {x['date']: x for x in P.sheet('2026-12', P.people()[0])['rows']}
        self.assertEqual(r['2026-12-24']['note'], 'Διακοπές Χριστουγέννων 2026')
        # μαζική διευκρίνιση: μόνο ημέρες με ώρες, προαιρετικά χωρίς ώρες
        n = P.bulk_note('2026-12', '2026-12-09', '2026-12-11', 'ΕΝΑΡΞΗ ΑΠΟ 9:00 ΜΕ ΑΠΟΦΑΣΗ ΔΗΜΟΥ')
        self.assertEqual(n, 2)                                                   # Τετ 9/12 χωρίς ώρες δεν μετράει
        P.bulk_note('2026-12', '2026-12-14', '2026-12-14', 'ΚΛΕΙΣΤΟ ΛΟΓΩ ΔΙΑΚΟΠΗΣ ΡΕΥΜΑΤΟΣ', no_hours=True)
        r = {x['date']: x for x in P.sheet('2026-12', P.people()[0])['rows']}
        self.assertEqual((r['2026-12-10']['note'], r['2026-12-10']['hours']), ('ΕΝΑΡΞΗ ΑΠΟ 9:00 ΜΕ ΑΠΟΦΑΣΗ ΔΗΜΟΥ', '5'))
        self.assertEqual(r['2026-12-09']['note'], '')
        self.assertEqual((r['2026-12-14']['note'], r['2026-12-14']['hours']), ('ΚΛΕΙΣΤΟ ΛΟΓΩ ΔΙΑΚΟΠΗΣ ΡΕΥΜΑΤΟΣ', ''))
        self.assertIn('<title>Β Γ.- ΑΠΟΥΣΙΟΛΟΓΙΟ ΔΕΚΕΜΒΡΙΟΥ</title>', P.print_html('2026-12', t['id'], 'tok'))
        self.assertEqual(P.pdf_name('Παπαδόπουλος Δημήτρης', 'ΟΚΤΩΒΡΙΟΣ'), 'ΠΑΠΑΔΟΠΟΥΛΟΣ Δ.- ΑΠΟΥΣΙΟΛΟΓΙΟ ΟΚΤΩΒΡΙΟΥ')
        P.bulk_note('2026-12', '2026-12-14', '2026-12-14', '')                   # κενό: σβήνει
        r = {x['date']: x for x in P.sheet('2026-12', P.people()[0])['rows']}
        self.assertEqual((r['2026-12-14']['note'], r['2026-12-14']['hours']), ('', '5'))


if __name__ == '__main__':
    unittest.main()
