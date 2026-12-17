"""Νομοθεσία: αναζήτηση σε συνθετική legislation.db με το σχήμα του build_search.py."""
import os, sqlite3, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, nomothesia

DOCS = [  # id, key, path, category, kind, act, fek, title, date, pages, scanned
    (1, '01', 'ΦΕΚ_PDF/01_Ν_1566.pdf', '1. Βασικό πλαίσιο', 'Ν.', '1566/1985', 'Α΄ 167/1985', 'Δομή και λειτουργία', '1985-09-30', 40, 1),
    (2, '03', 'ΦΕΚ_PDF/03_Ν_4823.pdf', '1. Βασικό πλαίσιο', 'Ν.', '4823/2021', 'Α΄ 136/2021', 'Αναβάθμιση του σχολείου', '2021-08-03', 3, 0),
    (3, '15', 'ΦΕΚ_PDF/15_ΥΑ_Εφημερίες.pdf', '2. Διοίκηση & καθήκοντα', 'ΥΑ', '79942/ΓΔ4/2019', 'Β΄ 2005/2019', 'Καθήκοντα και εφημερίες', '2019-05-31', 2, 0),
    (4, 'E3', 'Εγκύκλιοι_2026-27/E3_Δράσεις.pdf', '6. Δράσεις εκτός σχολείου', 'Εγκύκλιος', '132076/ΓΔ4/5-10-2026', 'ΑΔΑ: Χ', 'Διευκρινίσεις για δράσεις', '2026-10-05', 1, 0),
]
PAGES = [  # id, doc, page, article_at_start, text
    (1, 2, 1, 'Άρθρο 1', 'Άρθρο 1 Σκοπός. Ο Σύλλογος Διδασκόντων συνεδριάζει τακτικά.'),
    (2, 2, 2, 'Άρθρο 1', 'συνέχεια. Άρθρο 2 Εφημερίες εκπαιδευτικών: οι ΕΦΗΜΕΡΙΕΣ ορίζονται από τον Διευθυντή.'),
    (3, 3, 1, '', 'Άρθρο 13 Εφημερίες. Ο εσωτερικός κανονισμός λειτουργίας του σχολείου ορίζει τις εφημερίες.'),
    (4, 4, 1, '', 'Εκπαιδευτικές δράσεις εκτός σχολικής μονάδας και ο Εσωτερικός Κανονισμός.'),
    (5, 2, 3, 'Άρθρο 2', 'ΕΦΗΜΕΡΙΣ ΤΗΣ ΚΥΒΕΡΝΗΣΕΩΣ Τεύχος Α΄ 136 — συνέχεια του σχολικού κανονισμού.'),
]


def build(path):
    con = sqlite3.connect(path); c = con.cursor()
    c.executescript('''CREATE TABLE documents(id INTEGER PRIMARY KEY, doc_key TEXT UNIQUE, file_path TEXT, category TEXT, kind TEXT,
        act_number TEXT, fek TEXT, title TEXT, pub_date TEXT, page_count INTEGER, scanned INTEGER);
    CREATE TABLE pages(id INTEGER PRIMARY KEY, document_id INTEGER, page_no INTEGER, article_at_start TEXT, text TEXT, text_norm TEXT);
    CREATE TABLE article_marks(page_id INTEGER, char_offset INTEGER, article TEXT);
    CREATE TABLE relations(doc_key TEXT, amended_by_key TEXT, note TEXT);
    CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);''')
    try:
        c.execute("CREATE VIRTUAL TABLE pages_fts USING fts5(text_norm, content='pages', content_rowid='id', tokenize='unicode61 remove_diacritics 2')")
        fts = True
    except sqlite3.OperationalError:
        fts = False
    c.executemany('INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?)', DOCS)
    for pid, d, n, a0, t in PAGES:
        c.execute('INSERT INTO pages VALUES (?,?,?,?,?,?)', (pid, d, n, a0, t, nomothesia.norm(t)))
        i = t.find('Άρθρο')
        while i >= 0:
            c.execute('INSERT INTO article_marks VALUES (?,?,?)', (pid, i, t[i:].split('.')[0].split(' ')[0] + ' ' + t[i:].split(' ')[1]))
            i = t.find('Άρθρο', i + 1)
    if fts:
        c.execute("INSERT INTO pages_fts(pages_fts) VALUES('rebuild')")
    c.executemany('INSERT INTO relations VALUES (?,?,?)', [('15', '03', 'αρ. 13 τροποποιήθηκε'), ('01', '03', 'αρ. 51 αντικαταστάθηκε')])
    c.execute("INSERT INTO meta VALUES ('built', '12-12-2026')")
    con.commit(); con.close()
    return fts


class Law(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ['SCHOOLAPPS_CONFIG'] = str(Path(self.tmp.name) / 'cfg' / 'suite.json')
        self.old = core.ROOT; core.ROOT = Path(self.tmp.name) / 'app'
        self.lib = Path(self.tmp.name) / 'Nomoi kai Fek'
        (self.lib / 'ΦΕΚ_PDF').mkdir(parents=True)
        self.fts = build(self.lib / 'legislation.db')
        (self.lib / 'ΦΕΚ_PDF' / '03_Ν_4823.pdf').write_bytes(b'%PDF-1.4 test')

    def tearDown(self):
        core.ROOT = self.old; os.environ.pop('SCHOOLAPPS_CONFIG', None); self.tmp.cleanup()

    def test_not_configured(self):
        st = nomothesia.status()
        self.assertFalse(st['ok']); self.assertIn('Δεν έχει οριστεί', st['error'])
        with self.assertRaises(ValueError):
            nomothesia.set_root(str(self.lib / 'δεν-υπάρχει'))

    def test_search(self):
        st = nomothesia.set_root(str(self.lib))
        self.assertTrue(st['ok']); self.assertEqual((st['docs'], st['scanned'], st['built']), (4, 1, '12-12-2026'))
        self.assertEqual(core.settings()['law_root'], str(self.lib))
        r = nomothesia.search('ΕΦΗΜΈΡΙΕΣ')                 # χωρίς τόνους και κεφαλαία
        self.assertEqual([d['key'] for d in r['docs']], ['03', '15'])   # νεότερη ρύθμιση πρώτη
        d = r['docs'][0]
        self.assertEqual(d['count'], 2); self.assertEqual(d['hits'][0]['page'], 2); self.assertEqual(d['hits'][0]['article'], 'Άρθρο 2')
        self.assertTrue(any(h == 1 and t.lower() == 'εφημερίες' for t, h in d['hits'][0]['snip']))   # επισήμανση με τόνους
        self.assertEqual([a['key'] for a in d['amends']], ['15', '01'])
        old = next(x for x in r['docs'] if x['key'] == '15')
        self.assertEqual(old['amended_by'][0]['key'], '03'); self.assertIn('Ν. 4823/2021', old['amended_by'][0]['label'])
        self.assertEqual(old['hits'][0]['article'], 'Άρθρο 13')
        self.assertEqual([d['key'] for d in nomothesia.search('εφημερ', order='count')['docs']], ['03', '15'])
        # ακριβής φράση / όλες / οποιαδήποτε
        self.assertEqual([d['key'] for d in nomothesia.search('εσωτερικός κανονισμός', 'phrase')['docs']], ['E3', '15'])
        self.assertEqual([d['key'] for d in nomothesia.search('"κανονισμός λειτουργίας"')['docs']], ['15'])
        self.assertEqual([d['key'] for d in nomothesia.search('σύλλογος εφημερίες', 'all')['docs']], [])
        self.assertEqual(sorted(d['key'] for d in nomothesia.search('σύλλογος δράσεις', 'any')['docs']), ['03', 'E3'])
        self.assertEqual([d['key'] for d in nomothesia.search('εφημερ', category='2. Διοίκηση & καθήκοντα')['docs']], ['15'])
        self.assertEqual(nomothesia.search('δομή')['docs'], [])        # σαρωμένο: εκτός αναζήτησης
        self.assertEqual(nomothesia.search('εφημερ', category='1. Βασικό πλαίσιο')['docs'][0]['count'], 2)   # κεφαλίδα ΦΕΚ: όχι εύρημα
        self.assertEqual(nomothesia.search('εφημερίς της κυβερνήσεως', 'phrase')['docs'][0]['hits'][0]['page'], 3)   # εκτός αν ζητηθεί ρητά
        self.assertEqual(nomothesia.search('  ;; ')['docs'], [])
        self.assertEqual(len(nomothesia.catalog()), 4)

    def test_pdf_and_readonly(self):
        nomothesia.set_root(str(self.lib))
        self.assertEqual(nomothesia.pdf_file(2).name, '03_Ν_4823.pdf')
        with self.assertRaises(ValueError):
            nomothesia.pdf_file(3)                                      # λείπει το αρχείο
        con = nomothesia.connect()
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("INSERT INTO meta VALUES ('x','y')")
        con.close()
        db = self.lib / 'legislation.db'                                 # η βάση αντικαθίσταται μετά την αναζήτηση
        nomothesia.search('εφημερίες'); db.replace(db.with_name('old.db')); build(db)
        self.assertEqual(nomothesia.status()['docs'], 4)


    def test_guess_finds_grafis_first(self):
        import tempfile
        home = Path(tempfile.mkdtemp())
        for d in ('Nextcloud/Νομοθεσία', 'Desktop/Nomoi', 'Documents/άλλο'):
            (home / d).mkdir(parents=True)
        (home / 'Nextcloud' / 'Νομοθεσία' / nomothesia.DB_NAME).write_bytes(b'')
        (home / 'Desktop' / 'Nomoi' / nomothesia.DB_NAME).write_bytes(b'')
        g = nomothesia.guess(home)
        self.assertEqual(g[:2], [str(home / 'Nextcloud' / 'Νομοθεσία'), str(home / 'Desktop' / 'Nomoi')])   # το grafis πρώτο


if __name__ == '__main__':
    unittest.main()
