import shutil, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, imerologio as C


class ImerologioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.old = core.real_data_dir
        core.real_data_dir = lambda: self.tmp

    def tearDown(self):
        core.real_data_dir = self.old; shutil.rmtree(self.tmp, ignore_errors=True)

    def test_defaults_and_shift(self):
        occ = C.occurrences('2026-11-01', '2026-11-30')
        my = [o for o in occ if o['task'] == 'myschool']
        self.assertEqual([o['date'] for o in my], ['2026-11-02', '2026-11-16'])        # 1/11 Κυριακή, 15/11 Κυριακή
        self.assertEqual(my[0]['key'], 'myschool@2026-11-01')
        jan = C.occurrences('2027-01-01', '2027-01-31')
        self.assertEqual({o['date'] for o in jan if o['task'] == 'espa'}, {'2027-01-08'})    # 1–7/1 διακοπές
        self.assertFalse([o for o in C.occurrences('2026-08-01', '2026-08-31') if o['task'] == 'myschool'])
        sep = [o for o in C.occurrences('2026-09-01', '2026-09-30') if o['task'] in ('olo_dnsi', 'espa')]
        self.assertEqual(sep, [])                                                          # ξεκινούν τον Οκτώβριο

    def test_done_pending_tasks_events(self):
        C.save_event({'title': 'αρχή', 'date': '2026-10-01'}); C._save(lambda d: d.update(since='2026-10-01'))
        P = C.pending('2026-11-03')
        self.assertIn('myschool@2026-11-01', [o['key'] for o in P['due']])
        C.set_done('myschool@2026-11-01')
        self.assertNotIn('myschool@2026-11-01', [o['key'] for o in C.pending('2026-11-03')['due']])
        C.set_done('myschool@2026-11-01', False)
        late = C.pending('2026-11-20')['due']
        self.assertEqual([o['key'] for o in late if o.get('task') == 'myschool'], ['myschool@2026-11-15'])   # μόνο η νεότερη
        self.assertEqual([o['older'] for o in late if o.get('task') == 'myschool'], [3])   # 1/10, 15/10, 2/11
        self.assertIn('myschool@2026-11-01', [o['key'] for o in C.pending('2026-11-03')['due']])
        C.save_task({'title': 'Έλεγχος πυροσβεστήρων', 'days': ['10'], 'months': [11], 'shift': 'none'})
        t = next(t for t in C.load()['tasks'] if t['title'].startswith('Έλεγχος'))
        self.assertEqual([o['date'] for o in C.occurrences('2026-11-01', '2026-11-30') if o['task'] == t['id']], ['2026-11-10'])
        C.save_event({'title': 'Σύλλογος διδασκόντων', 'date': '2026-11-05'})
        self.assertIn('Σύλλογος διδασκόντων', [o['title'] for o in C.pending('2026-11-03')['soon']])
        C.delete_task('myschool'); C.restore_defaults()
        self.assertIn('myschool', [t['id'] for t in C.load()['tasks']])
        with self.assertRaises(ValueError):
            C.save_task({'title': 'x', 'days': ['40'], 'months': [1]})
        with self.assertRaises(ValueError):
            C.set_done('../κάτι')


if __name__ == '__main__':
    unittest.main()
