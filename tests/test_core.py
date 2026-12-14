"""Έλεγχοι πυρήνα: πρωτόκολλο, αποθήκευση, ελληνικά, φύλλο αντιγραφής."""
import json, os, sys, tempfile, threading, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, protocol, sheet, store, suite


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_root = core.ROOT
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        core.ROOT = Path(self.tmp.name) / 'app'
        suite_root = core.ROOT

    def tearDown(self):
        core.ROOT = self.old_root
        os.environ.pop('SCHOOLAPPS_CONFIG', None)
        self.tmp.cleanup()


class Greek(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(core.number_words(33, 'f'), 'τριάντα τρεις')
        self.assertEqual(core.number_words(1, 'f'), 'μία')
        self.assertEqual(core.number_words(21, 'n'), 'είκοσι ένα')
        self.assertEqual(core.number_words(14, 'f'), 'δεκατέσσερις')
        self.assertEqual(core.number_words(13, 'n'), 'δεκατρία')
        self.assertEqual(core.number_words(100, 'f'), 'εκατό')
        self.assertEqual(core.number_words(101, 'f'), 'εκατόν μία')
        self.assertEqual(core.number_words(250, 'f'), 'διακόσιες πενήντα')
        self.assertEqual(core.number_words(1033, 'f'), 'χίλιες τριάντα τρεις')

    def test_cases(self):
        self.assertEqual(core.name_cases('Κοκολόγος Σταμάτιος', 'm'), ('Κοκολόγου Σταματίου', 'Κοκολόγο Σταμάτιο'))
        self.assertEqual(core.name_cases('Παπαδοπούλου Μαρία', 'f'), ('Παπαδοπούλου Μαρίας', 'Παπαδοπούλου Μαρία'))
        self.assertEqual(core.name_cases('Κρέτσης Αθανάσιος', 'm'), ('Κρέτση Αθανασίου', 'Κρέτση Αθανάσιο'))
        self.assertEqual(core.name_cases('Ζαχαρίας Ηλίας', 'm'), ('Ζαχαρία Ηλία', 'Ζαχαρία Ηλία'))
        self.assertEqual(core.name_cases('Γεωργίου Ελένη', 'f')[0], 'Γεωργίου Ελένης')

    def test_dates(self):
        self.assertEqual(core.date_long('2026-08-31'), '31 Αυγούστου 2026')
        self.assertEqual(core.school_year_of('2026-09-01'), '2026-2027')
        self.assertEqual(core.school_year_of('2026-08-31'), '2025-2026')
        self.assertEqual(core.weekday('2026-09-14'), 'Δευτέρα')
        self.assertEqual(protocol.year_key('2026-12-11'), '2026')
        self.assertEqual(protocol.year_key('2026-12-11', 'school'), '2026-2027')


class Protocol(Base):
    def incoming(self, **kw):
        d = {'received': '2026-12-11', 'number': 'Φ.20/1234', 'doc_date': '2026-12-10', 'place': 'Λαμία', 'authority': 'Δ/νση Π.Ε. Φθιώτιδας',
             'summary': 'Σχολικές εκδρομές', 'given_to': 'Διευθυντής'}
        d.update(kw); return d

    def outgoing(self, **kw):
        d = {'to': 'Δ/νση Π.Ε. Φθιώτιδας', 'summary': 'Απάντηση', 'out_date': '2026-12-12'}
        d.update(kw); return d

    def test_numbering_and_reply_same_aa(self):
        k, a = protocol.add('in', self.incoming())
        _, b = protocol.add('out', self.outgoing())
        self.assertEqual((k, a['aa'], b['aa']), ('2026', 1, 2))
        self.assertIsNone(b['in'])
        e = protocol.set_side(k, a['id'], 'out', self.outgoing(summary='Απάντηση στο 1'))
        self.assertEqual(e['aa'], 1); self.assertEqual(e['out']['done_date'], '2026-12-12')   # διεκπεραίωση = ημ/νία απάντησης
        d = protocol.load(k)
        self.assertEqual(len(d['entries']), 2); self.assertEqual(protocol.next_aa(d), 3)
        self.assertEqual(protocol.gaps(d), [])

    def test_required_fields(self):
        with self.assertRaises(ValueError):
            protocol.add('in', self.incoming(authority=''))
        with self.assertRaises(ValueError):
            protocol.add('out', self.outgoing(summary=' '))
        with self.assertRaises(ValueError):
            protocol.add('in', self.incoming(received='2026-13-01'))

    def test_start_number_only_before_first_entry(self):
        protocol.set_start('2026', 140)
        _, a = protocol.add('in', self.incoming())
        self.assertEqual(a['aa'], 140)
        with self.assertRaises(ValueError):
            protocol.set_start('2026', 1)

    def test_copied_and_change_after_copy(self):
        k, a = protocol.add('in', self.incoming())
        self.assertEqual(protocol.pending_sides(a), ['in'])
        self.assertEqual(protocol.mark_copied(k, [a['id']]), 1)
        e = protocol.load(k)['entries'][0]; self.assertEqual(protocol.pending_sides(e), [])
        protocol.set_side(k, a['id'], 'out', self.outgoing())            # απάντηση αργότερα: μόνο το δεξί μισό εκκρεμεί
        e = protocol.load(k)['entries'][0]; self.assertEqual(protocol.pending_sides(e), ['out'])
        protocol.set_side(k, a['id'], 'in', self.incoming(summary='Διόρθωση'))   # διόρθωση σε αντιγραμμένο μισό
        e = protocol.load(k)['entries'][0]
        self.assertEqual(protocol.pending_sides(e), ['in', 'out']); self.assertTrue(e['changed_after_copy']['in'])
        html = sheet.copy_sheet(k, [e], core.school())
        self.assertIn('ΔΙΟΡΘΩΣΗ', html); self.assertIn('Διόρθωση', html)

    def test_cancel_keeps_number(self):
        k, a = protocol.add('in', self.incoming())
        protocol.cancel(k, a['id'], 'Διπλή καταχώριση')
        _, b = protocol.add('in', self.incoming())
        self.assertEqual(b['aa'], 2)
        e = protocol.load(k)['entries'][0]
        self.assertTrue(e['cancelled']); self.assertEqual(protocol.pending_sides(e), ['in'])
        self.assertIn('ΑΚΥΡΟ', sheet.copy_sheet(k, [e], core.school()))
        with self.assertRaises(ValueError):
            protocol.set_side(k, a['id'], 'out', self.outgoing())

    def test_search_and_summary(self):
        k, a = protocol.add('in', self.incoming(summary='Εγκύκλιος για τον σχολικό αθλητισμό'))
        protocol.add('in', self.incoming(summary='Άλλο θέμα', authority='Δήμος Λαμιέων'))
        d = protocol.load(k)
        self.assertEqual([e['aa'] for e in protocol.search(d, 'αθλητισμο')], [1])
        self.assertEqual([e['aa'] for e in protocol.search(d, 'ΔΗΜΟΣ')], [2])
        self.assertEqual(len(protocol.search(d, '', 'noreply')), 2)
        s = protocol.summary(d); self.assertEqual((s['total'], s['pending'], s['next'], s['noreply']), (2, 2, 3, 2))

    def test_two_writers_never_share_a_number(self):
        """Δύο «υπολογιστές» ταυτόχρονα (νήματα με ξεχωριστές αναγνώσεις από τον δίσκο): όλοι οι α/α μοναδικοί."""
        errors = []

        def work():
            try:
                for _ in range(15):
                    protocol.add('in', self.incoming())
            except Exception as ex:
                errors.append(ex)
        th = [threading.Thread(target=work) for _ in range(4)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(errors, [])
        aas = [e['aa'] for e in protocol.load('2026')['entries']]
        self.assertEqual(sorted(aas), list(range(1, 61)))

    def test_copy_sheet_layout(self):
        k, a = protocol.add('in', self.incoming())
        protocol.set_side(k, a['id'], 'out', self.outgoing())
        _, b = protocol.add('out', self.outgoing(to='Δήμος'))
        es = protocol.load(k)['entries']
        html = sheet.copy_sheet(k, es, {'name': '22ο Δημοτικό Σχολείο Λαμίας'}, rows=9)
        self.assertEqual(html.count('class="page"'), 2)                   # αριστερή + δεξιά σελίδα
        self.assertIn('για το οποίο εκδόθηκε', html)
        self.assertIn('<td class="c">11</td><td class="c">12</td><td class="c">2026</td>', html)
        html = sheet.copy_sheet(k, es, {}, rows=1)
        self.assertEqual(html.count('class="page"'), 4)

    def test_attach(self):
        import base64
        k, a = protocol.add('in', self.incoming())
        f = protocol.attach(k, a['id'], 'in', '../εγκύκλιος:1.pdf', base64.b64encode(b'%PDF-1.4 test').decode())
        self.assertNotIn('..', f['stored']); self.assertTrue(protocol.file_path(f['stored']).read_bytes().startswith(b'%PDF'))
        f2 = protocol.attach(k, a['id'], 'in', 'εγκύκλιος_1.pdf', base64.b64encode(b'x').decode())
        self.assertNotEqual(f['stored'], f2['stored'])
        with self.assertRaises(ValueError):
            protocol.file_path('../../sxoleio.json')


class Shared(Base):
    def test_suite_folder(self):
        root = Path(self.tmp.name) / 'Σχολικές Εφαρμογές'
        suite.save_machine({'root': str(root), 'role': 'deputy', 'confirmed': True})
        self.assertEqual(core.data_dir(), root / 'Γραμματεία')
        protocol.add('out', {'to': 'Χ', 'summary': 'Υ'})
        self.assertTrue((root / 'Γραμματεία' / 'protokollo').is_dir())


class Teachers(Base):
    def test_save_and_import(self):
        t = core.save_teacher({'name': 'Κοκολόγος Σταμάτιος', 'gender': 'm', 'klados': 'πε 70', 'am': '612345'})
        self.assertEqual((t['gen'], t['klados']), ('Κοκολόγου Σταματίου', 'ΠΕ70'))
        with self.assertRaises(ValueError):
            core.save_teacher({'name': 'κοκολογος σταματιος'})
        common = suite.common_dir(); common.mkdir(parents=True, exist_ok=True)
        store.write(common / 'orologio.json', {'format': 'orologio-snapshot', 'school': 'Σχ', 'teachers': [
            {'id': 'a', 'name': 'Κοκολόγος Σταμάτιος', 'klados': 'ΠΕ70'}, {'id': 'b', 'name': 'Νικολάου Ελένη', 'klados': 'ΠΕ11'}]})
        r = core.import_orologio()
        self.assertEqual((r['added'], len(core.teachers())), (1, 2))
        self.assertEqual(core.import_orologio()['added'], 0)
        self.assertEqual(next(x for x in core.teachers() if x['name'] == 'Νικολάου Ελένη')['gender'], 'f')
        self.assertEqual(core.guess_gender('Κρέτσης Αθανάσιος'), 'm')
        self.assertEqual(next(x for x in core.teachers() if x['name'] == 'Κοκολόγος Σταμάτιος')['am'], '612345')   # δεν σβήνεται

    def test_school_and_backup(self):
        s = core.save_school({'name': '22ο Δημοτικό Σχολείο Λαμίας', 'copy_rows': 99, 'protocol_year': 'school'})
        self.assertEqual((s['copy_rows'], core.school()['protocol_year']), (30, 'school'))
        tp = core.data_dir() / 'protypa' / 'adeies'; tp.mkdir(parents=True, exist_ok=True); (tp / 'regular.dotx').write_bytes(b'PK-test')
        (core.data_dir() / 'eggrafa').mkdir(exist_ok=True); (core.data_dir() / 'eggrafa' / 'x.docx').write_bytes(b'PK')
        p = core.daily_backup(); self.assertTrue(p and p.exists())
        import zipfile as _z
        names = _z.ZipFile(p).namelist()
        self.assertIn('protypa/adeies/regular.dotx', names); self.assertNotIn('eggrafa/x.docx', names)   # υποδείγματα ναι, έγγραφα όχι
        self.assertIsNone(core.daily_backup())
        self.assertEqual(len(core.backups()), 1)


class TestMode(Base):
    def test_isolated_and_clearable(self):
        core.save_school({'name': 'Πραγματικό'})
        core.save_teacher({'name': 'Κρέτσης Αθανάσιος'})
        protocol.add('out', {'to': 'Χ', 'summary': 'πραγματικό'})
        real = protocol.load('2026')
        core.set_test_mode(True)
        self.assertTrue(core.test_mode()); self.assertEqual(core.school()['name'], 'Πραγματικό')
        self.assertEqual(len(core.teachers()), 1)
        for _ in range(3):
            _, e = protocol.add('out', {'to': 'Χ', 'summary': 'δοκιμή'})
        self.assertEqual(e['aa'], 3)                          # το δοκιμαστικό ξεκινά από το 1
        self.assertIsNone(core.daily_backup())
        core.clear_test()
        self.assertEqual(protocol.load('2026')['entries'], []); self.assertEqual(len(core.teachers()), 1)
        core.set_test_mode(False)
        self.assertEqual(protocol.load('2026'), real)         # το πραγματικό δεν άγγιξε


if __name__ == '__main__':
    unittest.main()
