import base64, json, os, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core, inbox, parousiologio, analipsi
from test_inbox_students import Base, mail, FakeIMAP


def pdf(form, fields, base=None):
    d = {'app': 'school-eforms', 'v': 1, 'form': form, 'fields': fields}
    if base:
        d['base'] = base
    p = b'SEFDATA1:' + base64.b64encode(json.dumps(d, ensure_ascii=False).encode()) + b':SEFEND'
    return b'%PDF-1.4\n1 0 obj\n<< /SEFData (' + p + b') >>\nendobj\n%%EOF\n'


SUB = {'fullname': 'Δοκιμαστική Ελένη', 'role': 'Αναπληρωτή/τριας Εκπαιδευτικού', 'role_label': 'Αναπληρωτή/τριας Εκπαιδευτικού',
       'branch': 'ΠΕ70 – Δασκάλων', 'act': '45/12-09-2026', 'ada': '9λζγ46 μτλη-ιθπ', 'date': '2026-09-14', 'adt': 'ΑΒ123456',
       'street': 'Οδός 1', 'mobile': '6900000000'}
PERM = {'surname': 'Παραδείγματος', 'name': 'Γιώργος', 'father': 'Νικόλαος', 'branch': 'ΠΕ11', 'registry': '612345',
        'organic': 'Σχολείο Β', 'date': '2026-09-01', 'adt': 'ΧΧ000000'}


class Takeover(Base):
    def setUp(self):
        super().setUp()
        os.environ['GRAMMATEIA_TEST_PLAIN_KEY'] = '1'
        inbox.save_config({'on': True, 'host': 'mail.sch.gr', 'port': 993, 'user': 'u', 'password': 'p'})

    def fetch(self, *msgs):
        return inbox.check(connect=lambda c, pw: FakeIMAP(list(msgs)))

    def test_helpers(self):
        self.assertEqual(inbox.klados_of('ΠΕ70 – Δασκάλων'), 'ΠΕ70')
        self.assertEqual(inbox.klados_of('pe 06 αγγλικής'), 'ΠΕ06')
        self.assertEqual(parousiologio.split_act('45/12-09-2026'), ('45', '2026-09-12'))
        self.assertEqual(parousiologio.split_act('45', '2026-09-10'), ('45', '2026-09-10'))
        self.assertEqual(parousiologio.split_act('Φ.12/3456'), ('Φ.12/3456', ''))
        self.assertEqual(parousiologio.clean_ada(' 9λζγ46μτλη - ιθπ '.upper()), '9ΛΖΓ46ΜΤΛΗ-ΙΘΠ')
        with self.assertRaises(ValueError):
            parousiologio.clean_ada('ΑΔΑ;;')

    def test_substitute_from_clone_and_apply(self):
        m = mail(subject='[e-Έντυπα] Πράξη ανάληψης υπηρεσίας – Δοκιμαστική Ελένη', mid='<t1@t>',
                 pdf=pdf('takeover_sub_plain', SUB, base='takeover_sub'))
        self.assertEqual(self.fetch(m)['found'], 1)
        x = inbox.items()[0]
        self.assertEqual((x['form'], x['person'], x['klados'], x['from']), ('takeover_sub', 'Δοκιμαστική Ελένη', 'ΠΕ70', '2026-09-14'))
        for k in ('adt', 'street', 'mobile'):
            self.assertNotIn(k, x['data'])                                          # ούτε ΑΔΤ, διεύθυνση, τηλέφωνο
        r = analipsi.prepare(x['id'])
        self.assertEqual((r['kind'], r['tid'], r['decision'], r['decision_date'], r['ada'], r['start']),
                         ('sub', '', '45', '2026-09-12', '9ΛΖΓ46ΜΤΛΗ-ΙΘΠ', '2026-09-14'))
        out = analipsi.apply({**r, 'name': r['name'], 'klados': r['klados']})
        self.assertTrue(out['new'])
        t = out['teacher']
        self.assertEqual((t['relation'], t['klados'], t['am']), ('αναπληρωτής', 'ΠΕ70', ''))
        rec = parousiologio.data()['teachers'][t['id']]
        self.assertEqual((rec['start'], rec['decision'], rec['decision_date'], rec['ada']), ('2026-09-14', '45', '2026-09-12', '9ΛΖΓ46ΜΤΛΗ-ΙΘΠ'))
        self.assertEqual(inbox.items()[0]['status'], 'done')
        # η Γραμματεία συμπληρώνει αργότερα: οι ώρες και ο ΑΦΜ μένουν
        parousiologio.save_teacher({'id': t['id'], 'afm': '123456789', 'hours': [5, 5, 5, 5, 5], 'start': '2026-09-14',
                                    'decision': '45', 'decision_date': '2026-09-12', 'ada': rec['ada']})
        m2 = mail(subject='[e-Έντυπα] Πράξη ανάληψης υπηρεσίας – Δοκιμαστική Ελένη', mid='<t2@t>',
                  pdf=pdf('takeover_sub', dict(SUB, act='46', act_date='2026-09-20', ada='', date='2026-09-21')))
        self.fetch(m2)
        x2 = next(i for i in inbox.items() if i['status'] == 'new')
        r2 = analipsi.prepare(x2['id'])
        self.assertEqual((r2['tid'], r2['decision'], r2['ada']), (t['id'], '46', '9ΛΖΓ46ΜΤΛΗ-ΙΘΠ'))       # ό,τι λείπει, από τα υπάρχοντα
        self.assertFalse(analipsi.apply(r2)['new'])
        rec = parousiologio.data()['teachers'][t['id']]
        self.assertEqual((rec['afm'], rec['hours'], rec['start'], rec['decision_date']), ('123456789', [5, 5, 5, 5, 5], '2026-09-21', '2026-09-20'))
        self.assertEqual(len(core.teachers()), 1)

    def test_bad_ada_writes_nothing(self):
        self.fetch(mail(subject='[e-Έντυπα] Πράξη ανάληψης – Χ', mid='<t3@t>', pdf=pdf('takeover_sub', SUB)))
        r = analipsi.prepare(inbox.items()[0]['id'])
        with self.assertRaises(ValueError):
            analipsi.apply({**r, 'ada': 'ΑΔΑ;;'})
        self.assertEqual(core.teachers(), [])

    def test_permanent_matches_existing(self):
        core.save_teacher({'name': 'Παραδείγματος Γιώργος', 'klados': 'ΠΕ11'})
        self.fetch(mail(subject='[e-Έντυπα] Ανάληψη υπηρεσίας – Παραδείγματος Γιώργος', mid='<p1@t>', pdf=pdf('takeover_perm', PERM)))
        x = inbox.items()[0]
        self.assertEqual((x['form'], x['person']), ('takeover_perm', 'Παραδείγματος Γιώργος'))
        self.assertNotIn('adt', x['data']); self.assertNotIn('father', x['data'])
        r = analipsi.prepare(x['id'])
        self.assertTrue(r['tid']); self.assertEqual((r['am'], r['start']), ('612345', '2026-09-01'))
        out = analipsi.apply(r)
        self.assertFalse(out['new'])
        t = core.teachers()[0]
        self.assertEqual((t['am'], t['start'], t['relation']), ('612345', '2026-09-01', 'μόνιμος'))
        self.assertNotIn(t['id'], parousiologio.data()['teachers'])


if __name__ == '__main__':
    unittest.main()
