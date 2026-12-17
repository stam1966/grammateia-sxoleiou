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
        self.assertTrue(r['2026-10-28']['off']); self.assertIn('28', r['2026-10-28']['note'])   # αργία
        self.assertEqual((r['2026-10-15']['reason'], r['2026-10-15']['hours']), ('ΑΝΑΡΡΩΤΙΚΗ ΑΔΕΙΑ', ''))   # από το Βιβλίο αδειών
        self.assertEqual((r['2026-10-21']['reason'], r['2026-10-21']['hours']), ('ΑΠΕΡΓΙΑ', ''))
        self.assertIn('ΣΧΟΛΕΙΟ', P.print_html('2026-10', '', 'tok')); self.assertEqual(s['missing'], [])
        with self.assertRaises(ValueError):
            P.save_teacher({'id': t['id'], 'afm': '12'})


if __name__ == '__main__':
    unittest.main()
