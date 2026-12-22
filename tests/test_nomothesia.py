"""Νομοθεσία: αναζήτηση σε συνθετική legislation.db με το σχήμα του build_search.py."""
import os, sqlite3, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import core, nomothesia, lawshare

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
        old = dict(lawshare.BUILTIN); lawshare.BUILTIN['law_share'] = ''; nomothesia._guess.update(v='', t=9e18)
        self.addCleanup(lambda: (lawshare.BUILTIN.update(old), nomothesia._guess.update(v=None, t=0)))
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


class FakeGrafis:
    """Μικρός «Nextcloud»: δημόσιο WebDAV (PROPFIND/GET) για έναν σύνδεσμο, πάνω σε έναν φάκελο."""
    def __init__(self, root, token='TOK123'):
        import threading, base64, html
        from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
        from urllib.parse import unquote, quote
        self.root, self.token, self.gets = Path(root), token, []
        me = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _path(self):
                if getattr(me, 'no_webdav', False):
                    self.send_response(401); self.end_headers(); return None
                new = '/public.php/dav/files/%s/' % me.token
                if new in self.path or self.path.endswith(new.rstrip('/')):           # νέα διεύθυνση, χωρίς Basic
                    return me.root / unquote(self.path.split(new.rstrip('/'), 1)[1]).strip('/')
                if getattr(me, 'no_legacy', False) or self.headers.get('Authorization') != 'Basic ' + base64.b64encode((me.token + ':').encode()).decode():
                    self.send_response(401); self.end_headers(); return None
                return me.root / unquote(self.path.split('/public.php/webdav/', 1)[1]).strip('/')

            def do_PROPFIND(self):
                if self.headers.get('Authorization') == 'Basic ' + base64.b64encode(b'DROP:').decode():     # «Απόθεση αρχείου»
                    self.send_response(405); self.end_headers(); return
                if getattr(me, 'noprop', False):                      # δίκτυο/proxy που κόβει το PROPFIND
                    self.send_response(405); self.end_headers(); return
                p = self._path()
                if p is None:
                    return
                if not p.exists():
                    self.send_response(404); self.end_headers(); return
                items = [p] + (sorted(p.iterdir()) if p.is_dir() and self.headers.get('Depth') != '0' else [])
                out = ['<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">']
                for x in items:
                    rel = x.relative_to(me.root).as_posix()
                    st = x.stat()
                    out.append('<d:response><d:href>' + ('/public.php/dav/files/%s/' % me.token if '/dav/files/' in self.path else '/public.php/webdav/') + '%s</d:href><d:propstat><d:prop>%s%s</d:prop></d:propstat></d:response>' % (
                        quote(rel), '<d:resourcetype><d:collection/></d:resourcetype>' if x.is_dir() else '<d:resourcetype/>',
                        '' if x.is_dir() else '<d:getetag>"%d-%d"</d:getetag><d:getcontentlength>%d</d:getcontentlength>' % (st.st_mtime_ns, st.st_size, st.st_size)))
                out.append('</d:multistatus>')
                b = ''.join(out).encode()
                self.send_response(207); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

            def do_HEAD(self):
                p = self._path()
                if p is None:
                    return
                if not p.is_file():
                    self.send_response(404); self.end_headers(); return
                st = p.stat()
                self.send_response(200); self.send_header('ETag', '"%d-%d"' % (st.st_mtime_ns, st.st_size))
                self.send_header('Content-Length', str(st.st_size)); self.end_headers()

            def do_GET(self):
                if self.path.startswith('/index.php/s/%s/download?' % me.token):         # λήψη όπως ο browser
                    from urllib.parse import urlparse, parse_qs
                    q = parse_qs(urlparse(self.path).query)
                    p = me.root / q['path'][0].strip('/') / q['files'][0]
                    if not p.is_file():
                        self.send_response(404); self.end_headers(); return
                    b = p.read_bytes(); me.gets.append(p.name)
                    if self.headers.get('Range'):
                        b = b[:16]; self.send_response(206)
                    else:
                        self.send_response(200)
                    self.send_header('ETag', '"%d"' % p.stat().st_mtime_ns); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
                    return
                p = self._path()
                if p is None:
                    return
                if not p.is_file():
                    self.send_response(404); self.end_headers(); return
                me.gets.append(p.name)
                b = p.read_bytes()
                self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = 'http://127.0.0.1:%d/index.php/s/%s' % (self.srv.server_port, token)

    def close(self):
        self.srv.shutdown()


class LawShare(unittest.TestCase):
    """0.2.43: νομοθεσία από σύνδεσμο κοινής χρήσης του grafis."""
    def setUp(self):
        Law.setUp(self)
        sub = self.lib / 'Για_εφαρμογή_γραμματείας'; sub.mkdir()
        (self.lib / 'legislation.db').rename(sub / 'legislation.db')          # όπως στο grafis: η βάση σε υποφάκελο
        self.g = FakeGrafis(self.lib)
        nomothesia._guess.update(v='', t=9e18)

    def tearDown(self):
        self.g.close(); nomothesia._guess.update(v=None, t=0); Law.tearDown(self)

    def test_share_download_update_pdf(self):
        nomothesia.set_root(self.g.url)                                       # ξεκινά λήψη στο παρασκήνιο
        lawshare.sync(self.g.url)                                             # (εδώ περιμένουμε να τελειώσει)
        import time
        for _ in range(50):
            if not lawshare.busy():
                break
            time.sleep(0.1)
        st = nomothesia.status()
        self.assertTrue(st['ok'], st); self.assertTrue(st['share']); self.assertEqual(st['kind'], 'share'); self.assertEqual(st['docs'], 4)
        self.assertEqual(self.g.gets.count('legislation.db'), 1)
        self.assertEqual([d['key'] for d in nomothesia.search('εφημεριες')['docs']], ['03', '15'])
        # ίδια βάση: δεν ξανακατεβαίνει (ούτε με έλεγχο)
        lawshare.sync(self.g.url, force=True)
        self.assertEqual(self.g.gets.count('legislation.db'), 1)
        # νέα βάση στο grafis: κατεβαίνει
        time.sleep(0.01)
        build_path = self.lib / 'Για_εφαρμογή_γραμματείας' / 'legislation.db'
        con = sqlite3.connect(build_path); con.execute("UPDATE meta SET v='19-12-2026' WHERE k='built'"); con.commit(); con.close()
        lawshare.sync(self.g.url, force=True)
        self.assertEqual(self.g.gets.count('legislation.db'), 2)
        self.assertEqual(nomothesia.status()['built'], '19-12-2026')
        # μισή βάση στο grafis (ξαναχτίζεται εκείνη τη στιγμή): κρατιέται η προηγούμενη
        raw = build_path.read_bytes(); build_path.write_bytes(raw[:len(raw) // 3])
        lawshare.sync(self.g.url, force=True)
        self.assertIn('ενημερώνεται', lawshare.state(self.g.url)['error'])
        self.assertEqual(nomothesia.status()['built'], '19-12-2026')
        build_path.write_bytes(raw)
        # PDF: κατεβαίνει όταν ανοίξει, μετά από τον υπολογιστή
        p = nomothesia.pdf_file(2)
        self.assertEqual(p.read_bytes(), b'%PDF-1.4 test')
        nomothesia.pdf_file(2)
        self.assertEqual(self.g.gets.count('03_Ν_4823.pdf'), 1)

    def test_no_propfind_falls_back_to_head(self):
        self.g.noprop = True
        lawshare.sync(self.g.url, force=True)
        self.assertEqual(lawshare.state(self.g.url)['error'], '')
        self.assertTrue(lawshare.db(self.g.url))
        self.assertEqual(lawshare._meta()['db_rel'], 'Για_εφαρμογή_γραμματείας/legislation.db')

    def test_new_dav_address(self):
        self.g.no_legacy = True
        self.addCleanup(lambda: lawshare.DAV.update(new=False))
        lawshare.sync(self.g.url, force=True)
        self.assertEqual(lawshare.state(self.g.url)['error'], '')
        self.assertTrue(lawshare.db(self.g.url)); self.assertTrue(lawshare.DAV['new'])

    def test_download_link_without_webdav(self):
        self.g.no_webdav = True
        self.addCleanup(lambda: lawshare.DAV.update(new=False, dl=False))
        lawshare.sync(self.g.url, force=True)
        self.assertEqual(lawshare.state(self.g.url)['error'], '')
        self.assertTrue(lawshare.db(self.g.url)); self.assertTrue(lawshare.DAV['dl'])
        self.assertTrue(nomothesia.status()['docs'] if nomothesia.source()[0] == self.g.url else True)

    def test_default_share_and_bad_link(self):
        old = dict(lawshare.BUILTIN); lawshare.BUILTIN['law_share'] = self.g.url
        self.addCleanup(lambda: lawshare.BUILTIN.update(old))
        self.assertEqual(nomothesia.source(), (self.g.url, 'default'))        # χωρίς ρύθμιση: η κοινή βιβλιοθήκη
        lawshare.sync(self.g.url)
        self.assertTrue(nomothesia.status()['ok'])
        bad = self.g.url.replace('TOK123', 'WRONG')
        lawshare.sync(bad)
        self.assertIn('Μόνο ανάγνωση', lawshare.state(bad)['error'])
        # «Απόθεση αρχείου» (το Nextcloud απαντά 405): καθαρό μήνυμα, όχι «κατεβαίνει…» για πάντα
        nomothesia.set_root(self.g.url.replace('TOK123', 'DROP'))
        import time
        for _ in range(50):
            if not lawshare.busy():
                break
            time.sleep(0.1)
        st = nomothesia.status()
        self.assertFalse(st['ok']); self.assertFalse(st['sync']['running']); self.assertIn('Απόθεση αρχείου', st['error'])
        for _ in range(3):                                  # κάθε έλεγχος της οθόνης δεν σβήνει το μήνυμα
            nomothesia.status(); time.sleep(0.2)
        st = nomothesia.status()
        self.assertFalse(st['sync']['running']); self.assertIn('Απόθεση αρχείου', st['error'])
        self.assertTrue(lawshare.is_share('https://grafis.sch.gr/index.php/s/3GC6R9AMQoKHN7e'))
        self.assertFalse(lawshare.is_share('https://grafis.sch.gr/index.php/apps/files/files/1?dir=/x'))
