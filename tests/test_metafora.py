import io, json, os, shutil, sys, tempfile, unittest, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, metafora


class MetaforaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = core.real_data_dir
        self.dirs = {'a': self.tmp / 'school', 'b': self.tmp / 'home'}
        for d in self.dirs.values():
            d.mkdir()
        self.use('a')

    def tearDown(self):
        core.real_data_dir = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def use(self, k):
        core.real_data_dir = lambda: self.dirs[k]

    def test_roundtrip(self):
        core.save_school({'name': 'Δημοτικό Σχολείο Παραδείγματος'})
        core.save_teacher({'name': 'Αθανασίου Ελένη', 'klados': 'ΠΕ70', 'am': '123456'})
        sub = core.save_teacher({'name': 'Βασιλείου Γιώργος', 'klados': 'ΠΕ70', 'am': '999', 'relation': 'αναπληρωτής'})
        self.assertEqual(sub['am'], '')                                   # οι αναπληρωτές δεν έχουν Α.Μ.
        d = core.data_dir()
        (d / 'adeies').mkdir(); (d / 'adeies' / '2026-2027.json').write_text(json.dumps({'entries': [{'id': 'x'}]}), encoding='utf-8')
        (d / 'protypa' / 'adeies').mkdir(parents=True); (d / 'protypa' / 'adeies' / 'regular.dotx').write_bytes(b'PK')
        (d / 'mathites.json').write_text('{"sections": {}}', encoding='utf-8')
        for sub_ in ('oloimero', 'symmetoxes'):
            (d / sub_).mkdir(); (d / sub_ / '2026-2027.json').write_text('{}', encoding='utf-8')
        (d / 'eiserxomena.json').write_text('{"items": [{"id": "secret"}]}', encoding='utf-8')
        (d / 'settings.json').write_text('{"mail_on": true}', encoding='utf-8')
        (d / 'eggrafa').mkdir(); (d / 'eggrafa' / 'a.json').write_text('{}', encoding='utf-8')
        name, raw = metafora.export()
        self.assertTrue(name.startswith('Grammateia_Metafora_'))
        names = zipfile.ZipFile(io.BytesIO(raw)).namelist()
        self.assertIn('protypa/adeies/regular.dotx', names)
        for bad in ('mathites.json', 'oloimero/2026-2027.json', 'symmetoxes/2026-2027.json', 'eiserxomena.json', 'settings.json', 'eggrafa/a.json'):
            self.assertNotIn(bad, names)
        withs = zipfile.ZipFile(io.BytesIO(metafora.export(students=True)[1])).namelist()
        for good in ('mathites.json', 'oloimero/2026-2027.json', 'symmetoxes/2026-2027.json'):
            self.assertIn(good, withs)

        self.use('b')                                                      # ο άλλος υπολογιστής
        hd = core.data_dir()
        (hd / 'mathites.json').write_text('{"keep": 1}', encoding='utf-8')
        core.save_teacher({'name': 'Παλιός Εκπαιδευτικός'})
        info = metafora.inspect(raw)
        self.assertEqual((info['school'], info['teachers'], info['leaves']), ('Δημοτικό Σχολείο Παραδείγματος', 2, 1))
        r = metafora.apply(raw)
        self.assertTrue(r['backup'])
        self.assertEqual(sorted(t['name'] for t in core.teachers()), ['Αθανασίου Ελένη', 'Βασιλείου Γιώργος'])
        self.assertEqual((hd / 'protypa' / 'adeies' / 'regular.dotx').read_bytes(), b'PK')
        self.assertEqual(json.loads((hd / 'mathites.json').read_text(encoding='utf-8')), {'keep': 1})   # χωρίς μαθητές στο αρχείο: μένουν

    def test_rejects_bad_files(self):
        with self.assertRaises(ValueError):
            metafora.inspect(b'not a zip')
        for bad in ('../x.json', 'eggrafa/x.json', 'run.cmd'):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as z:
                z.writestr(metafora.MANIFEST, json.dumps({'app': 'grammateia'}))
                z.writestr(bad, '{}')
            with self.assertRaises(ValueError, msg=bad):
                metafora.apply(buf.getvalue())


if __name__ == '__main__':
    unittest.main()
