import json, shutil, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, cloud, store


class CloudTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = (core.local_data_dir, core.settings_path, cloud.me)
        self.pcs = {'school': self.tmp / 'school', 'home': self.tmp / 'home'}
        for d in self.pcs.values():
            (d / 'data').mkdir(parents=True)
        self.grafis = self.tmp / 'Nextcloud'; self.grafis.mkdir()
        store.GUARD = cloud.guard
        self.use('school')

    def tearDown(self):
        core.local_data_dir, core.settings_path, cloud.me = self.old
        store.GUARD = None
        cloud.STATE.update(ro='', holder=None, checked=0.0)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def use(self, pc):
        d = self.pcs[pc] / 'data'
        core.local_data_dir = lambda: d
        core.settings_path = lambda: d / 'settings.json'
        cloud.me = lambda: {'pc': pc.upper(), 'user': 'User'}
        cloud.STATE.update(ro='', holder=None)

    def test_two_computers(self):
        core.save_school({'name': 'Δημοτικό Σχολείο Παραδείγματος'})
        core.save_teacher({'name': 'Αθανασίου Ελένη', 'klados': 'ΠΕ70'})
        (core.data_dir() / 'antigrafa').mkdir(exist_ok=True)
        folder = self.grafis / 'Γραμματεία'
        with self.assertRaises(ValueError):                      # ο δεύτερος δεν βρίσκει ακόμη στοιχεία
            cloud.setup(folder, 'use')
        r = cloud.setup(folder, 'move')
        self.assertGreater(r['files'], 1); self.assertFalse(r['ro'])
        self.assertEqual(core.data_dir(), folder)
        self.assertTrue((folder / cloud.LOCK_NAME).exists())
        self.assertFalse((folder / 'antigrafa').exists())
        with self.assertRaises(ValueError):                      # δεύτερη μεταφορά πάνω σε υπάρχοντα στοιχεία
            cloud.setup(self.grafis / 'Γραμματεία', 'move')

        self.use('home')                                          # ο υπολογιστής του σπιτιού, ενώ το σχολείο είναι ανοιχτό
        r = cloud.setup(folder, 'use')
        self.assertIn('SCHOOL', r['ro']); self.assertEqual(r['holder']['pc'], 'SCHOOL')
        self.assertEqual([t['name'] for t in core.teachers()], ['Αθανασίου Ελένη'])   # διαβάζει
        with self.assertRaises(ValueError):                      # δεν γράφει
            core.save_teacher({'name': 'Νέος'})

        self.use('school'); cloud.release()                      # το σχολείο κλείνει
        self.use('home')
        self.assertEqual(cloud.check()['ro'], '')               # τώρα γράφει το σπίτι
        core.save_teacher({'name': 'Βασιλείου Γιώργος'})
        self.use('school')
        self.assertTrue(cloud.check()['ro'])                     # και το σχολείο είναι μόνο για ανάγνωση
        self.assertEqual(len(core.teachers()), 2)
        self.assertEqual(cloud.check(take=True)['ro'], '')     # «Ανάληψη» (π.χ. το σπίτι έμεινε ανοιχτό)

        (folder / 'teachers (conflicted copy 2026-12-17 101500).json').write_text('{}', encoding='utf-8')
        self.assertEqual(len(cloud.status()['conflicts']), 1)

        r = cloud.off(copy_back=True)                            # πίσω στον φάκελο του υπολογιστή, με τα τρέχοντα στοιχεία
        self.assertFalse(r['on']); self.assertEqual(core.data_dir(), self.pcs['school'] / 'data')
        self.assertEqual(len(core.teachers()), 2)

    def test_stale_lock(self):
        core.save_school({'name': 'Σχολείο'})
        folder = self.grafis / 'Γ'
        cloud.setup(folder, 'move')
        d = json.loads((folder / cloud.LOCK_NAME).read_text(encoding='utf-8'))
        d['beat'] = time.time() - cloud.STALE - 5
        (folder / cloud.LOCK_NAME).write_text(json.dumps(d), encoding='utf-8')
        self.use('home'); core.save_settings(cloud_dir=str(folder))
        self.assertEqual(cloud.check()['ro'], '')              # εγκαταλελειμμένο κλείδωμα: το παίρνει

    def test_missing_folder(self):
        core.save_settings(cloud_dir=str(self.tmp / 'δεν υπάρχει' / 'Γ'))
        self.assertIn('δεν βρέθηκε', cloud.check()['ro'])


if __name__ == '__main__':
    unittest.main()
