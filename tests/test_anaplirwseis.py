"""Ενεργός ανά σχολικό έτος, εκτυπώσεις εκπαιδευτικών, αναπληρώσεις ημέρας (ψεύτικα στοιχεία)."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, suite, store, leaves, anaplirwseis, ekp_myschool
from test_inbox_students import Base

SY = core.school_year_of(core.today())
NEXT = '%d-%d' % (int(SY[:4]) + 1, int(SY[:4]) + 2)


class YearActive(Base):
    def test_year_and_legacy(self):
        a = core.save_teacher({'name': 'Πέτρου Άννα', 'gender': 'f'})
        b = core.save_teacher({'name': 'Λάμπρου Νίκος', 'gender': 'm', 'active': False})
        T = {t['name']: t for t in core.teachers()}
        self.assertTrue(T['Πέτρου Άννα']['active']); self.assertFalse(T['Λάμπρου Νίκος']['active'])
        self.assertEqual(T['Λάμπρου Νίκος']['off_years'], [SY])
        self.assertTrue({t['name']: t for t in core.teachers(NEXT)}['Λάμπρου Νίκος']['active'])   # άλλο έτος: ενεργός
        core.set_active([T['Πέτρου Άννα']['id']], NEXT, False)
        self.assertFalse({t['name']: t for t in core.teachers(NEXT)}['Πέτρου Άννα']['active'])
        self.assertTrue({t['name']: t for t in core.teachers()}['Πέτρου Άννα']['active'])
        # αποθήκευση από τη φόρμα χωρίς «active»: δεν αλλάζει τίποτα
        t = next(x for x in core.teachers() if x['name'] == 'Λάμπρου Νίκος')
        core.save_teacher({'id': t['id'], 'name': t['name'], 'notes': 'x'})
        self.assertFalse(next(x for x in core.teachers() if x['name'] == 'Λάμπρου Νίκος')['active'])
        # παλιό αρχείο με active: False
        store.update(core.data_dir() / core.TEACHERS_FILE, lambda d: d['teachers'].append({'id': 'old1', 'name': 'Παλιός Γιώργος', 'active': False}), {})
        self.assertFalse(next(x for x in core.teachers() if x['id'] == 'old1')['active'])

    def test_bulk_delete(self):
        for n in ('Α Άλφα', 'Β Βήτα', 'Γ Γάμμα'):
            core.save_teacher({'name': n, 'gender': 'f'})
        ids = [t['id'] for t in core.teachers()][:2]
        self.assertEqual(core.delete_teachers(ids), 2)
        self.assertEqual([t['name'] for t in core.teachers()], ['Γ Γάμμα'])
        with self.assertRaises(ValueError):
            core.delete_teachers([])

    def test_custom_print(self):
        core.save_teacher({'name': 'Πέτρου Άννα', 'gender': 'f', 'klados': 'ΠΕ70'})
        core.save_teacher({'name': 'Λάμπρου Νίκος', 'gender': 'm', 'relation': 'αναπληρωτής', 'klados': 'ΠΕ11'})
        h = ekp_myschool.print_html('custom', 'Παραλαβή', ['klados'], ['Υπογραφή'], 'monimoi')
        self.assertIn('Πέτρου Άννα', h); self.assertNotIn('Λάμπρου', h); self.assertIn('Υπογραφή', h); self.assertIn('ΠΕ70', h)
        h = ekp_myschool.print_html('custom', '', ['klados', 'afm', 'phone', 'email', 'hours', 'father', 'mother'])
        self.assertIn('landscape', h)
        lst = ekp_myschool.save_print({'save': 1, 'name': 'Παραλαβή βιβλίων', 'cols': ['klados', 'xx'], 'blank': ['Υπογραφή']})
        self.assertEqual(lst[0]['cols'], ['klados'])
        self.assertEqual(ekp_myschool.save_print({'delete': 1, 'name': 'Παραλαβή βιβλίων'}), [])


class CalendarYear(Base):
    def test_calendar_split(self):
        t = core.save_teacher({'name': 'Πέτρου Άννα', 'gender': 'f'})
        tid = next(x['id'] for x in core.teachers())
        store.write(leaves.book_path('2025-2026'), {'format': 'grammateia-adeies', 'year': '2025-2026', 'entries': [
            {'id': 'a', 'type': 'regular', 'teacher_id': tid, 'teacher': {'name': 'Πέτρου Άννα'}, 'from': '2026-03-02', 'to': '2026-03-03', 'days': 2},
            {'id': 'old', 'type': 'regular', 'teacher_id': tid, 'teacher': {'name': 'Πέτρου Άννα'}, 'from': '2025-11-03', 'to': '2025-11-03', 'days': 1}]})
        store.write(leaves.book_path('2026-2027'), {'format': 'grammateia-adeies', 'year': '2026-2027', 'entries': [
            {'id': 'b', 'type': 'regular', 'teacher_id': tid, 'teacher': {'name': 'Πέτρου Άννα'}, 'from': '2026-10-05', 'to': '2026-10-05', 'days': 1},
            {'id': 'c', 'type': 'sick', 'teacher_id': tid, 'teacher': {'name': 'Πέτρου Άννα'}, 'from': '2026-12-30', 'to': '2027-01-02', 'days': 4}]})
        es = {e['id']: e for e in leaves.calendar('2026')}
        self.assertEqual(sorted(es), ['a', 'b', 'c'])                        # η 'old' (2025) μένει έξω
        self.assertEqual((es['a']['sy'], es['b']['sy']), ('2025-2026', '2026-2027'))
        self.assertEqual(es['c']['days_in'], 2); self.assertTrue(es['c']['split'])   # 30–31/12 (ημερολογιακές)
        tot = leaves.totals(list(es.values()), 'days_in')[0]
        self.assertEqual((tot['by_type']['regular'], tot['by_type']['sick'], tot['total']), (3, 2, 5))
        self.assertEqual(next(e for e in leaves.calendar('2027') if e['id'] == 'c')['days_in'], 2)


class Subs(Base):
    DATE = '2026-12-22'      # Τρίτη

    def setUp(self):
        super().setUp()
        for n, g in [('Κρέτσης Αθανάσιος', 'm'), ('Ντάλλα Γιαννούλα', 'f'), ('Γαζάκη Τζίνα', 'f')]:
            core.save_teacher({'name': n, 'gender': g})
        self.T = {t['name']: t for t in core.teachers()}

    def common(self, name, data):
        f = suite.common_dir(); f.mkdir(parents=True, exist_ok=True)
        (f / name).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def snapshot(self):
        per = [{'index': 0, 'name': '0', 'start': '7:45'}] + [{'index': i, 'name': str(i), 'start': s} for i, s in
                                                                enumerate(['8:15', '9:00', '10:00', '10:45', '11:45', '12:35'], 1)]
        empty = [[] for _ in range(5)]
        kr = [list(x) for x in empty]
        kr[1] = [{'period': 1, 'classes': ['Γ Τάξη'], 'subject': 'ΓΛΩΣΣΑ', 'with': []},
                 {'period': 4, 'classes': ['Γ Τάξη'], 'subject': 'ΜΑΘΗΜΑΤΙΚΑ', 'with': ['Γαζάκη Τζίνα']}]
        self.common('orologio.json', {'format': 'orologio-snapshot', 'version': 1, 'updated': '2026-12-21 10:00:00', 'days': ['Δ', 'Τ', 'Τ', 'Π', 'Π'],
                                      'periods': per, 'main_periods': [1, 2, 3, 4, 5, 6],
                                      'teachers': [{'id': 'o1', 'name': 'Κρέτσης Αθανάσιος', 'lessons': kr, 'periods': [[], [1, 4], [], [], []]}]})

    def test_from_leave_and_orologio(self):
        self.snapshot()
        sy = core.school_year_of(self.DATE)
        store.write(leaves.book_path(sy), {'format': 'grammateia-adeies', 'year': sy, 'entries': [
            {'id': 'l1', 'type': 'regular', 'teacher_id': self.T['Κρέτσης Αθανάσιος']['id'], 'from': self.DATE, 'to': self.DATE, 'days': 1}]})
        self.common('apousies.json', {'format': 'orologio-absences', 'version': 1, 'absences': [
            {'date': self.DATE, 'teacher': 'o2', 'name': 'Ντάλλα Γιαννούλα', 'periods': [2, 3], 'reason': ''}],
            'covers': [{'date': self.DATE, 'period': 1, 'classes': ['Γ Τάξη'], 'subject': 'ΓΛΩΣΣΑ', 'absent': ['Κρέτσης Αθανάσιος'], 'cover': 'Γαζάκη Τζίνα', 'kind': 'teacher'}]})
        D = anaplirwseis.day(self.DATE)
        self.assertEqual([a['name'] for a in D['absent']], ['Κρέτσης Αθανάσιος', 'Ντάλλα Γιαννούλα'])
        k = D['absent'][0]
        self.assertEqual(len(k['rows']), 6); self.assertEqual(k['rows'][0]['label'], '1η (8:15)')
        self.assertEqual((k['rows'][0]['classes'], k['rows'][0]['cover']), ('Γ Τάξη', 'Γαζάκη Τζίνα'))
        self.assertEqual(k['rows'][3]['cover'], 'συνδιδασκαλία: Γαζάκη Τζίνα')
        self.assertFalse(k['rows'][1]['teaches'])
        self.assertEqual(D['absent'][1]['periods'], [2, 3])
        # αποθήκευση: «ΜΟΙΡΑΣΜΑ» και χειροκίνητος απών
        D = anaplirwseis.save({'date': self.DATE, 'extra': ['Γαζάκη Τζίνα'], 'rows': [
            {'name': 'Κρέτσης Αθανάσιος', 'period': 1, 'classes': 'Γ Τάξη', 'subject': 'ΓΛΩΣΣΑ', 'cover': 'ΜΟΙΡΑΣΜΑ'},
            {'name': 'Γαζάκη Τζίνα', 'period': 2, 'classes': 'Α Τάξη', 'subject': 'ΘΑ', 'cover': 'Δοκτώρη Ελένη'}]})
        k = D['absent'][1]
        self.assertEqual(k['name'], 'Κρέτσης Αθανάσιος'); self.assertEqual(k['rows'][0]['cover'], 'ΜΟΙΡΑΣΜΑ')
        g = D['absent'][0]
        self.assertTrue(g['manual']); self.assertTrue(g['rows'][1]['teaches'])
        self.assertEqual((D['need'], D['open']), (3, 0))
        h = anaplirwseis.print_html(self.DATE)
        self.assertIn('Απουσιάζουν', h); self.assertIn('ΜΟΙΡΑΣΜΑ', h); self.assertNotIn('Κανονική', h)   # το είδος άδειας δεν τυπώνεται
        # κρύψιμο απόντα
        D = anaplirwseis.save({'date': self.DATE, 'hidden': ['Ντάλλα Γιαννούλα']})
        self.assertNotIn('Ντάλλα Γιαννούλα', [a['name'] for a in D['absent']])

    def test_without_orologio(self):
        D = anaplirwseis.save({'date': self.DATE, 'extra': ['Κρέτσης Αθανάσιος']})
        self.assertFalse(D['orologio']); self.assertEqual(len(D['absent'][0]['rows']), 6)
        self.assertEqual(D['absent'][0]['rows'][0]['label'], '1η')


if __name__ == '__main__':
    unittest.main()
