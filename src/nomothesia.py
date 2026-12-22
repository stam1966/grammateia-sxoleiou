"""Νομοθεσία: αναζήτηση στη βιβλιοθήκη ΦΕΚ και εγκυκλίων του σχολείου (legislation.db).

Η βάση φτιάχνεται εβδομαδιαία από το build_search.py της βιβλιοθήκης και εδώ διαβάζεται ΜΟΝΟ
(mode=ro). Η σύνδεση ανοίγει και κλείνει σε κάθε κλήση, ώστε η επανακατασκευή να μπορεί να
αντικαταστήσει το αρχείο (στα Windows ένα ανοιχτό αρχείο δεν αντικαθίσταται).
Ανεξάρτητη από τα δεδομένα της Γραμματείας· χωρίς προσωπικά δεδομένα.
"""
import os, re, sqlite3, time
from pathlib import Path, PureWindowsPath
from urllib.parse import quote

import core, lawshare

DB_NAME = 'legislation.db'
MAP = str.maketrans('άέήίόύώϊϋΐΰς', 'αεηιουωιυιυσ')      # ίδιο με το build_search.py (ίδιο μήκος)
WORD = re.compile(r'[0-9a-zα-ω]+')
MODES = ('all', 'phrase', 'any')
MAX_PAGES = 3000
# Η κεφαλίδα κάθε σελίδας ΦΕΚ («ΕΦΗΜΕΡΙΣ ΤΗΣ ΚΥΒΕΡΝΗΣΕΩΣ») δεν είναι εύρημα: αλλιώς το «εφημερ» βρίσκει όλα τα ΦΕΚ.
NOISE = re.compile(r'εφημερ(?:ισ(?![α-ω])|ι[δ∆]\S{0,3})')   # «εφημερίς/εφημερίδα» (και με ∆ από την εξαγωγή κειμένου) = το ΦΕΚ, όχι η εφημερία
SNIPS_PER_DOC = 12


def norm(s):
    return str(s or '').lower().translate(MAP)


def _has_pdfs(d):
    try:
        return (d / 'ΦΕΚ_PDF').is_dir() or any(x.is_dir() for x in d.glob('Εγκύκλιοι_*'))
    except OSError:
        return False


def locate(r):
    """Ο φάκελος που διάλεξε ο χρήστης → (ρίζα της βιβλιοθήκης με τα PDF, legislation.db ή None).
    Δέχεται και τη ρίζα (με τη βάση μέσα της ή σε υποφάκελο, π.χ. «Για_εφαρμογή_γραμματείας»)
    και τον υποφάκελο της βάσης (τότε τα PDF είναι στον γονικό φάκελο)."""
    r = Path(r)
    if (r / DB_NAME).is_file():
        return (r.parent if not _has_pdfs(r) and _has_pdfs(r.parent) else r), r / DB_NAME
    try:
        subs = sorted(x / DB_NAME for x in r.iterdir() if x.is_dir() and (x / DB_NAME).is_file())
    except OSError:
        subs = []
    return r, (subs[0] if subs else None)


def guess(home=None):
    """Φάκελοι βιβλιοθήκης που βρίσκονται μόνοι τους: στην Επιφάνεια εργασίας, στα Έγγραφα, στο OneDrive
    και στον φάκελο συγχρονισμού του grafis.sch.gr (εφαρμογή Nextcloud: «Nextcloud», «Nextcloud2», …)."""
    home = Path(home or os.environ.get('USERPROFILE') or Path.home())
    cloud, onedrive = [], []
    try:
        for x in sorted(home.iterdir()):
            if not x.is_dir():
                continue
            low = x.name.lower()
            if low.startswith('nextcloud') or low.startswith('grafis'):          # πρώτα το grafis: εκεί είναι η κοινή βιβλιοθήκη
                cloud += [x, x / 'Shared', x / 'Κοινόχρηστα']
            elif x.name.startswith('OneDrive'):
                onedrive += [x / y for y in ('Desktop', 'Επιφάνεια εργασίας', 'Documents', 'Έγγραφα')]
    except OSError:
        pass
    bases = cloud + [home / 'Desktop', home / 'Documents', home] + onedrive
    found = []
    for b in bases:
        try:
            kids = [x for x in sorted(b.iterdir())[:400] if x.is_dir()]
        except OSError:
            continue
        for k in kids:
            r, db = locate(k)
            if db and str(r) not in found:
                found.append(str(r))
            if len(found) >= 5:
                return found
    return found


_guess = {'t': 0, 'v': None}


def _guessed():
    """Βιβλιοθήκη που βρέθηκε μόνη της στον υπολογιστή (κρατιέται 10 λεπτά, για να μη ψάχνει σε κάθε κλήση)."""
    if _guess['v'] is None or time.time() - _guess['t'] > 600:
        try:
            _guess['v'] = (guess() or [''])[0]
        except OSError:
            _guess['v'] = ''
        _guess['t'] = time.time()
    return _guess['v']


def source():
    """(πηγή, είδος): ό,τι όρισε ο χρήστης (φάκελος ή σύνδεσμος) → βιβλιοθήκη σε φάκελο του υπολογιστή →
    ο κοινός σύνδεσμος του grafis (προεπιλογή από το defaults.json)."""
    r = str(core.settings().get('law_root') or '').strip()
    if r:
        return r, ('share' if lawshare.is_share(r) else 'folder')
    g = _guessed()
    if g:
        return g, 'auto'
    d = lawshare.defaults().get('law_share') or ''
    return d, ('default' if d else '')


def _is_share():
    src, kind = source()
    return lawshare.is_share(src), src


def root():
    share, src = _is_share()
    if share:
        return lawshare.lib_dir()
    return locate(src)[0] if src else None


def db_path():
    share, src = _is_share()
    if share:
        return lawshare.db(src)
    return locate(src)[1] if src else None


def connect():
    share, src = _is_share()
    if not src:
        raise ValueError('Δεν έχει οριστεί η βιβλιοθήκη νομοθεσίας (Ρυθμίσεις → Νομοθεσία).')
    p = db_path()
    if not p:
        if share:
            lawshare.ensure(src)
            st = lawshare.state(src)
            if st['error']:
                raise ValueError(st['error'])
            pc = (' (%d%%)' % (100 * st['done'] // st['total'])) if st['total'] else ''
            raise ValueError('Η βιβλιοθήκη νομοθεσίας κατεβαίνει από το grafis%s. Μόνο την πρώτη φορά· δοκιμάστε σε λίγο.' % pc)
        raise ValueError('Δεν βρέθηκε το %s στον φάκελο «%s» ούτε στους υποφακέλους του.' % (DB_NAME, root()))
    if share:
        lawshare.ensure(src)                   # έλεγχος για νεότερη βάση στο παρασκήνιο (το πολύ ανά 6 ώρες)
    con = sqlite3.connect('file:' + quote(p.resolve().as_posix(), safe='/:') + '?mode=ro', uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con


def status():
    src, kind = source()
    share = lawshare.is_share(src)
    r = root()
    out = {'root': src if share else (str(r) if r else ''), 'ok': False, 'error': '', 'built': '', 'docs': 0, 'scanned': 0,
           'categories': [], 'fts': True, 'kind': kind, 'share': share, 'sync': lawshare.state(src) if share else None,
           'default_share': lawshare.defaults().get('law_share', '')}
    if not src:
        out['error'] = 'Δεν έχει οριστεί η βιβλιοθήκη νομοθεσίας.'
        return out
    try:
        con = connect()
    except (ValueError, sqlite3.Error) as ex:
        out['error'] = str(ex)
        if share:
            out['sync'] = lawshare.state(src)
            if not out['sync']['have'] and not out['sync']['error'] and not out['sync']['running']:
                lawshare.ensure(src)                   # δεν τρέχει λήψη: ξεκινά τώρα
                out['sync'] = lawshare.state(src)
            if out['sync']['error']:
                out['error'] = out['sync']['error']
        return out
    try:
        m = con.execute("SELECT v FROM meta WHERE k='built'").fetchone()
        out['built'] = m[0] if m else ''
        out['docs'] = con.execute('SELECT COUNT(*) FROM documents').fetchone()[0]
        out['scanned'] = con.execute('SELECT COUNT(*) FROM documents WHERE scanned=1').fetchone()[0]
        out['categories'] = [x[0] for x in con.execute("SELECT DISTINCT category FROM documents WHERE category<>'' ORDER BY category")]
        try:
            con.execute("SELECT rowid FROM pages_fts WHERE pages_fts MATCH 'α' LIMIT 1").fetchall()
        except sqlite3.OperationalError:
            out['fts'] = False                 # η Python χωρίς FTS5: γίνεται απλή αναζήτηση
        out['ok'] = True
    except sqlite3.Error as ex:
        out['error'] = 'Η βάση δεν διαβάζεται (%s). Ίσως ξαναχτίζεται αυτή τη στιγμή· δοκιμάστε σε λίγο.' % ex
    finally:
        con.close()
    return out


def _doc(r):
    return {'id': r['id'], 'key': r['doc_key'], 'category': r['category'] or '', 'kind': r['kind'] or '', 'act': r['act_number'] or '',
            'fek': r['fek'] or '', 'title': r['title'] or '', 'date': r['pub_date'] or '', 'pages': r['page_count'] or 0,
            'scanned': bool(r['scanned']), 'file': r['file_path'] or ''}


def _relations(con, docs):
    keys = {d['key']: d for d in docs}
    allk = {r['doc_key']: r for r in con.execute('SELECT id, doc_key, kind, act_number, fek, title, pub_date FROM documents')}
    brief = lambda k: ({'key': k, 'id': allk[k]['id'], 'label': label(allk[k])} if k in allk else {'key': k, 'id': None, 'label': k})
    for d in docs:
        d['amended_by'], d['amends'] = [], []
    for r in con.execute('SELECT doc_key, amended_by_key, note FROM relations'):
        if r['doc_key'] in keys:
            keys[r['doc_key']]['amended_by'].append({**brief(r['amended_by_key']), 'note': r['note'] or ''})
        if r['amended_by_key'] in keys:
            keys[r['amended_by_key']]['amends'].append({**brief(r['doc_key']), 'note': r['note'] or ''})


def label(r):
    kind, act = (r['kind'] or '').strip(), (r['act_number'] or '').strip()
    s = ' '.join(x for x in (kind, act) if x) or (r['title'] or '')
    return s + (' (%s)' % r['fek'] if r['fek'] and r['fek'] not in s else '')


def parse(q, mode):
    """Όροι αναζήτησης (κανονικοποιημένοι) και έκφραση FTS5."""
    q = norm(q)
    if mode not in MODES:
        mode = 'all'
    if mode == 'phrase' or (q.count('"') >= 2):
        mode = 'phrase'
    words = WORD.findall(q)[:12]
    if not words:
        return None
    if mode == 'phrase':
        expr = '"' + ' '.join(words) + '" *'
        pats = [re.compile(r'\s+'.join(map(re.escape, words)))]
    else:
        toks = ['"%s"*' % w for w in words]
        expr = (' OR ' if mode == 'any' else ' AND ').join(toks)
        pats = [re.compile(re.escape(w)) for w in words]
    news = any(w.startswith('εφημεριδ') or w == 'εφημερισ' for w in words)      # ζητά ρητά την «Εφημερίδα»
    return {'mode': mode, 'words': words, 'expr': expr, 'pats': pats, 'news': news}


def _article(con, page_id, pos, start):
    r = con.execute('SELECT article FROM article_marks WHERE page_id=? AND char_offset<=? ORDER BY char_offset DESC LIMIT 1', (page_id, pos)).fetchone()
    return r[0] if r else (start or '')


def _snip(text, ntext, pos, pats):
    a, b = max(0, pos - 110), min(len(text), pos + 190)
    seg, nseg = text[a:b], ntext[a:b]
    hits = sorted((m.start(), m.end()) for p in pats for m in p.finditer(nseg))
    parts, i = [], 0
    for s, e in hits:
        if s < i:
            continue
        parts.append([seg[i:s], 0]); parts.append([seg[s:e], 1]); i = e
    parts.append([seg[i:], 0])
    parts = [[t.replace('\n', ' '), h] for t, h in parts if t]
    if a > 0:
        parts.insert(0, ['… ', 0])
    if b < len(text):
        parts.append([' …', 0])
    return parts


def search(q, mode='all', category='', order='date'):
    P = parse(q, mode)
    if not P:
        return {'docs': [], 'total': 0, 'pages': 0, 'mode': mode, 'truncated': False}
    con = connect()
    try:
        cat = str(category or '')
        try:
            rows = con.execute('''SELECT p.id, p.document_id, p.page_no, p.article_at_start, p.text, p.text_norm
                FROM pages_fts JOIN pages p ON p.id = pages_fts.rowid JOIN documents d ON d.id = p.document_id
                WHERE pages_fts MATCH ? AND (? = '' OR d.category = ?) AND d.scanned = 0
                ORDER BY d.pub_date DESC, bm25(pages_fts) LIMIT ?''', (P['expr'], cat, cat, MAX_PAGES + 1)).fetchall()
        except sqlite3.OperationalError as ex:
            if 'fts5' not in str(ex).lower() and 'no such' not in str(ex).lower():
                raise ValueError('Μη έγκυρη αναζήτηση.')
            like = ' AND '.join(['p.text_norm LIKE ?'] * len(P['words'])) if P['mode'] != 'any' else '(' + ' OR '.join(['p.text_norm LIKE ?'] * len(P['words'])) + ')'
            rows = con.execute('''SELECT p.id, p.document_id, p.page_no, p.article_at_start, p.text, p.text_norm FROM pages p JOIN documents d ON d.id = p.document_id
                WHERE ''' + like + ''' AND (? = '' OR d.category = ?) AND d.scanned = 0 ORDER BY d.pub_date DESC LIMIT ?''',
                [*('%' + w + '%' for w in P['words']), cat, cat, MAX_PAGES + 1]).fetchall()
        truncated = len(rows) > MAX_PAGES
        rows = rows[:MAX_PAGES]
        by = {}
        total = 0
        for r in rows:
            nt, t = r['text_norm'] or '', r['text'] or ''
            if len(nt) != len(t):                  # ασφάλεια: αν δεν έχουν ίδιο μήκος, ξανακανονικοποίηση
                nt = norm(t)
            noise = [] if P['news'] else [(m.start(), m.end()) for m in NOISE.finditer(nt)]
            real = lambda m: not any(a <= m.start() < b for a, b in noise)
            found = [[m.start() for m in p.finditer(nt) if real(m)] for p in P['pats']]
            pos = sorted(x for f in found for x in f)
            if not pos:
                continue
            if P['mode'] == 'all' and not all(found):
                continue
            total += len(pos)
            e = by.setdefault(r['document_id'], {'count': 0, 'hits': []})
            e['count'] += len(pos)
            seen = set()
            for x in pos:
                art = _article(con, r['id'], x, r['article_at_start'])
                if art in seen or len(e['hits']) >= SNIPS_PER_DOC:
                    continue
                seen.add(art)
                e['hits'].append({'page': r['page_no'], 'article': art, 'snip': _snip(t, nt, x, P['pats'])})
        if not by:
            return {'docs': [], 'total': 0, 'pages': 0, 'mode': P['mode'], 'words': P['words'], 'truncated': False}
        ids = list(by)
        docs = [_doc(r) for r in con.execute('SELECT * FROM documents WHERE id IN (%s)' % ','.join('?' * len(ids)), ids)]
        _relations(con, docs)
        for d in docs:
            d.update(by[d['id']])
            d['hits'].sort(key=lambda h: h['page'])
            d['more'] = d['count'] > len(d['hits'])
        if order == 'count':
            docs.sort(key=lambda d: (d['count'], d['date']), reverse=True)
        else:
            docs.sort(key=lambda d: (d['date'], d['count']), reverse=True)
        return {'docs': docs, 'total': total, 'pages': len(by), 'mode': P['mode'], 'words': P['words'], 'truncated': truncated}
    finally:
        con.close()


def catalog():
    con = connect()
    try:
        docs = [_doc(r) for r in con.execute("SELECT * FROM documents ORDER BY category = '', category, pub_date DESC")]
        _relations(con, docs)
        return docs
    finally:
        con.close()


def pdf_file(doc_id):
    """Η πλήρης διαδρομή του PDF, μόνο μέσα στον φάκελο της βιβλιοθήκης."""
    con = connect()
    try:
        r = con.execute('SELECT file_path FROM documents WHERE id=?', (int(doc_id),)).fetchone()
    finally:
        con.close()
    if not r or not r[0]:
        raise ValueError('Το έγγραφο δεν βρέθηκε στη βάση.')
    share, src = _is_share()
    if share:
        return lawshare.pdf(src, r[0])
    base = root().resolve()
    rel = PureWindowsPath(r[0]).as_posix() if '\\' in r[0] else r[0]
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        raise ValueError('Μη έγκυρη διαδρομή εγγράφου.')
    if not p.exists():
        raise ValueError('Δεν βρέθηκε το αρχείο «%s» στον φάκελο της νομοθεσίας.' % rel)
    return p


def set_root(path):
    path = str(path or '').strip().strip('"')
    if lawshare.is_share(path):
        path = '%s/index.php/s/%s' % lawshare.parts(path)
        lawshare.ensure(path, force=True)
    elif path and not Path(path).is_dir():
        raise ValueError('Ο φάκελος «%s» δεν υπάρχει.' % path)
    core.save_settings(law_root=path)
    _guess['v'] = None
    if not path:                               # κενό = αυτόματα (φάκελος του υπολογιστή ή ο κοινός σύνδεσμος)
        src, kind = source()
        if lawshare.is_share(src):
            lawshare.ensure(src, force=True)
    return status()
