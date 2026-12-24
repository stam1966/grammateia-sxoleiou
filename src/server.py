"""Τοπική υπηρεσία της «Γραμματεία Σχολείου»: API και παράθυρο εφαρμογής (Edge σε λειτουργία εφαρμογής)."""
import base64, json, os, re, secrets, shutil, socket, subprocess, sys, threading, time, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import urllib.parse
import html as htmlmod
import core, compose, eforms, docgen, inbox, leaves, preview, students, metafora, cloud, parousiologio, protocol, sheet, store, suite, updater, nomothesia, oloimero, imerologio, anafores, symmetoxes, analipsi, koinotypa, lawshare, ekp_myschool, anaplirwseis, diavivastika, access, draseis

ROOT = core.ROOT
LOG = ROOT / 'data' / 'app.log'
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.RLock()
STATE = {'update': None}
LAST_SEEN = [time.time()]
SEEN_ANY = [False]
STARTED = time.time()
BYE = [0.0]


def log(*a):
    try:
        LOG.parent.mkdir(exist_ok=True)
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')
    except OSError:
        pass
    try:
        print(*a)
    except Exception:
        pass


def role():
    return 'deputy' if access.PREVIEW[0] else suite.effective_role()


def is_deputy():
    """Ο δεύτερος υπολογιστής (ή η προεπισκόπησή του). Στις δοκιμές όλα επιτρέπονται: γράφονται σε χωριστό φάκελο."""
    return access.PREVIEW[0] or (suite.shared() and role() != 'director' and not core.test_mode())


def director_only(what):
    if is_deputy():
        raise ValueError(what + ': γίνεται από τον υπολογιστή της Διεύθυνσης.')


def leaves_allowed():
    """Οι άδειες (και τα στοιχεία υγείας τους) φαίνονται μόνο όπου το επέτρεψε η Διεύθυνση."""
    return access.level('leaves', is_deputy()) != 'off'


def inbox_allowed():
    return access.level('inbox', is_deputy()) == 'edit'


def program_name(pid):
    return next((p['name'] for p in compose.programs() if p['id'] == pid), 'πρόγραμμα')


def inbox_state():
    c = inbox.config()
    return {'items': inbox.visible(), 'config': {'on': c['mail_on'], 'host': c['mail_host'], 'port': c['mail_port'], 'user': c['mail_user'],
            'has_password': inbox.has_password()}, 'status': dict(inbox.STATUS), 'windows': os.name == 'nt' or bool(os.environ.get('GRAMMATEIA_TEST_PLAIN_KEY'))}


def _local_holidays():
    return [x for x in str(core.school().get('local_holidays') or '').splitlines() if x.strip()]


def leaves_entries(year):
    """(εγγραφές, κλειδί ημερών, mtime): σχολικό έτος «2026-2027» ή ημερολογιακό «2026»."""
    if leaves.is_calendar(year):
        es = leaves.calendar(year, _local_holidays())
        mt = max([store.mtime(leaves.book_path(sy)) or 0 for sy in {e['sy'] for e in es}] or [0])
        return es, 'days_in', mt
    data = leaves.load(year)
    return [dict(e, sy=year) for e in data['entries']], 'days', store.mtime(leaves.book_path(year))


def leaves_listing(req):
    sy = str(req.get('year') or core.school_year_of(core.today()))
    allx, key, mt = leaves_entries(sy)
    es = sorted(allx, key=lambda e: (e['from'], e.get('created', '')), reverse=True)
    if req.get('teacher_id'):
        es = [e for e in es if e['teacher_id'] == req['teacher_id']]
    for e in es:
        e['has_file'] = bool(e.get('file')) and (core.data_dir() / e['file']).exists()
    return {'year': sy, 'calendar': key == 'days_in', 'entries': es, 'totals': leaves.totals(allx, key), 'mtime': mt}


def leaves_print(sy, entries, school):
    e = htmlmod.escape
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td style="text-align:center">%d</td><td>%s</td><td>%s</td></tr>' % (
        e(x['teacher']['name']), e(leaves.BY_ID[x['type']]['label']), docgen.range_text(x), int(x.get('days_in', x['days'])),
        e(' / '.join(filter(None, [x['req_no'], core.date_gr(x['req_date'])]))), e(' / '.join(filter(None, [x['dec_no'], core.date_gr(x['dec_date'])]))))
        for x in sorted(entries, key=lambda x: (core.fold(x['teacher']['name']), x['from'])))
    tot = ''.join('<tr><td>%s</td><td>%s</td><td style="text-align:center"><b>%d</b></td></tr>' % (
        e(t['name']), e(', '.join('%s: %d' % (leaves.BY_ID[k]['label'], v) for k, v in t['by_type'].items())), t['total'])
        for t in leaves.totals(entries, 'days_in' if leaves.is_calendar(sy) else 'days'))
    label = ('Ημερολογιακό έτος ' if leaves.is_calendar(sy) else 'Σχολικό έτος ') + sy
    css = ('@page{size:A4;margin:12mm}body{font:10pt "Segoe UI",Arial,sans-serif}h1{font-size:14pt;margin:0 0 4mm}h2{font-size:12pt;margin:6mm 0 2mm}'
           'table{width:100%;border-collapse:collapse}th,td{border:1px solid #555;padding:1.5mm 2mm;vertical-align:top}th{background:#eee;font-size:9pt}'
           '.t{border:2px solid #000;padding:0 2mm;margin-right:2mm}')
    return ('<!doctype html><html lang="el"><meta charset="utf-8"><title>Βιβλίο αδειών %s</title><style>%s</style><body><h1>%sΒιβλίο αδειών · %s — %s</h1>'
            '<table><thead><tr><th>Εκπαιδευτικός</th><th>Είδος</th><th>Διάστημα</th><th>Ημέρες</th><th>Αίτηση</th><th>Απόφαση (αρ. πρωτ. / ημ/νία)</th></tr></thead><tbody>%s</tbody></table>'
            '<h2>Σύνολα ημερών ανά εκπαιδευτικό</h2><table><thead><tr><th>Εκπαιδευτικός</th><th>Ανά είδος</th><th>Σύνολο</th></tr></thead><tbody>%s</tbody></table>'
            '<p style="font-size:8.5pt;color:#444">Εκτύπωση %s</p></body></html>') % (
        e(sy), css, '<span class="t">ΔΟΚΙΜΗ</span>' if core.test_mode() else '', e(label), e(school.get('name') or ''), rows, tot, core.date_gr(core.today()))


def tidy_documents(now=None):
    """Η εφαρμογή δεν κρατά αιτήσεις ούτε αποφάσεις: τυπώνονται και μπαίνουν στο έντυπο αρχείο του σχολείου.
    Σβήνει τις αιτήσεις PDF (και των παλιότερων εκδόσεων) και τις αποφάσεις Word μετά από μία ημέρα·
    η απόφαση ξαναφτιάχνεται από την καταγραφή όποτε ζητηθεί. Ένα αρχείο ανοιχτό στο Word μένει για την επόμενη φορά."""
    now = now or time.time()
    n = 0
    root = core.data_dir() / 'eggrafa' / 'adeies'
    if root.is_dir() and not cloud.STATE['ro']:          # στο cloud «μόνο για ανάγνωση»: δεν σβήνουμε τίποτα εκεί
        for f in root.rglob('*'):
            if not f.is_file():
                continue
            if f.suffix.lower() == '.pdf' or (f.suffix.lower() == '.docx' and now - f.stat().st_mtime > 86400):
                try:
                    f.unlink(); n += 1
                except OSError:
                    pass
    tmp = core.machine_dir() / 'adeies' / 'aitiseis'
    if tmp.is_dir():
        for f in tmp.glob('*.pdf'):
            if now - f.stat().st_mtime > 2 * 86400:
                try:
                    f.unlink(); n += 1
                except OSError:
                    pass
    inbox.tidy()
    return n


def make_decision(sy, entry, school):
    tpl, fallback = leaves.pick_template(entry['type'], entry['teacher'], entry.get('program', ''))
    if not tpl:
        raise ValueError('Λείπει το υπόδειγμα για «' + leaves.BY_ID[entry['type']]['label'] + '». Φορτώστε το στα «Υποδείγματα».')
    logo = compose.program_logo(entry.get('program')) if leaves.variant_of(entry['teacher']) else (None, None)
    data, warnings = docgen.build(tpl, entry, school, leaves.base_template(), logo)
    if fallback:
        warnings.insert(0, 'Δεν υπάρχει υπόδειγμα αναπληρωτή για «%s»· χρησιμοποιήθηκε του μόνιμου. Ελέγξτε τα σχετικά.' % leaves.BY_ID[entry['type']]['label'])
    if leaves.variant_of(entry['teacher']) and entry.get('program') and not logo[0]:
        warnings.append('Το πρόγραμμα του εκπαιδευτικού δεν έχει λογότυπο· το υποσέλιδο έμεινε κενό.')
    folder = leaves.out_dir(sy); folder.mkdir(parents=True, exist_ok=True)
    if entry.get('file') and (core.data_dir() / entry['file']).exists():
        dst = core.data_dir() / entry['file']                 # διόρθωση: ίδιο αρχείο
    else:
        dst = folder / docgen.file_name(entry); base, k = dst, 2
        while dst.exists():
            dst = base.with_name('%s (%d)%s' % (base.stem, k, base.suffix)); k += 1
    try:
        dst.write_bytes(data)
    except PermissionError:
        raise ValueError('Το αρχείο της απόφασης είναι ανοιχτό στο Word. Κλείστε το και ξαναπατήστε.')
    rel = dst.relative_to(core.data_dir()).as_posix()
    leaves.set_file(sy, entry['id'], rel)
    return rel, warnings


FONTS = {'/fonts/literata.ttf': 'Literata.ttf', '/fonts/manrope.ttf': 'Manrope.ttf'}
GAP = '……'


def leave_preview(req):
    """Η απόφαση όπως θα βγει, ως HTML, χωρίς να αποθηκευτεί τίποτα. Τα κενά πεδία φαίνονται ως «……»."""
    s = core.school(); r = dict(req); r['extra'] = dict(req.get('extra') or {}); missing = []
    t = leaves.BY_ID.get(r.get('type'))
    if not t or not r.get('teacher_id') or not r.get('from'):
        return {'html': '', 'missing': [x for x, ok in (('εκπαιδευτικό', r.get('teacher_id')), ('είδος άδειας', t), ('ημερομηνίες', r.get('from'))) if not ok]}
    if not str(r.get('req_no') or '').strip() and not r.get('req_date'):
        missing.append('αρ. πρωτ. ή ημερομηνία αίτησης'); r['req_no'] = GAP
    for k, label, kind, required in t.get('extras', []):
        if required and not str(r['extra'].get(k) or '').strip():
            missing.append(label[:1].lower() + label[1:])
            r['extra'][k] = (r.get('dec_date') or core.today()) if kind == 'date' else (kind[0] if isinstance(kind, list) else GAP)
    if not str(r.get('dec_no') or '').strip():
        missing.append('αρ. πρωτ. απόφασης')
    try:
        e = leaves.clean(r, s)
    except ValueError as ex:
        return {'html': '', 'missing': missing, 'error': str(ex)}
    tpl, fallback = leaves.pick_template(e['type'], e['teacher'], e.get('program', ''))
    if not tpl:
        return {'html': '', 'missing': missing, 'error': 'Λείπει το υπόδειγμα για «' + t['label'] + '». Φορτώστε το στα «Υποδείγματα».'}
    logo = compose.program_logo(e.get('program')) if leaves.variant_of(e['teacher']) else (None, None)
    data, warnings = docgen.build(tpl, e, s, leaves.base_template(), logo)
    tc, x = e['teacher'], e.get('extra') or {}
    marks = [tc.get('name'), tc.get('gen'), tc.get('acc'), e['req_no'], e['dec_no'], docgen.days_text(e['days'], t['count'])]
    for d in (e['from'], e['to'], e['req_date'], e['dec_date']):
        if d:
            marks += [docgen.fmt(d), docgen.fmt_dash(d)]
    for k, label, kind, required in t.get('extras', []):
        v = x.get(k)
        if v:
            marks += [docgen.fmt(v), docgen.fmt_dash(v)] if kind == 'date' else [v]
    if fallback:
        warnings.insert(0, 'Δεν υπάρχει υπόδειγμα αναπληρωτή· χρησιμοποιείται του μόνιμου.')
    return {'html': preview.to_html(data, marks, logo), 'missing': missing, 'warnings': warnings}


def subs_day(date):
    """Οι απουσίες της ημέρας. Χωρίς πρόσβαση στις Άδειες δεν φαίνεται το είδος της άδειας, μόνο «άδεια»."""
    return anaplirwseis.day(date, hide_type=not leaves_allowed())


def _subs_today():
    try:
        if access.level('subs', is_deputy()) == 'off':
            return {'subs_open': 0, 'subs_absent': 0}
        D = subs_day(core.today())
        return {'subs_open': D['open'], 'subs_absent': len(D['absent'])}
    except Exception:
        return {'subs_open': 0, 'subs_absent': 0}


def _dr_brief():
    """Προσεχείς δράσεις και εκκρεμότητές τους, για την Αρχική. Ένα πρόβλημα εκεί δεν σταματά την υπόλοιπη εφαρμογή."""
    may = access.draseis_may(is_deputy())
    if may['draseis'] == 'off' and may['zoi'] == 'off':
        return {}
    try:
        return draseis.brief(may)
    except Exception as ex:
        log('draseis brief', repr(ex)); return {}


def current_year(s=None):
    return protocol.year_key(core.today(), (s or core.school())['protocol_year'])


def suite_info():
    m = suite.machine()
    return {'shared': bool(m['root']) or access.PREVIEW[0], 'root': m['root'], 'role': role(), 'role_label': suite.ROLES[role()], 'theme': suite.theme(),
            'scale': suite.scale(), 'siblings': suite.siblings(), 'pc': socket.gethostname(), 'folder': str(core.data_dir()),
            'cloud': suite.cloud_folder(m['root']) if m['root'] else '', 'has_pin': suite.has_pin() if m['root'] else False}


def _suite_here():
    """Ο κοινός φάκελος ορίζεται από εδώ μόνο όταν δεν υπάρχει Ωρολόγιο ή Εφημερίες στον υπολογιστή· αλλιώς εκείνα
    θα άνοιγαν ξαφνικά με άδειο φάκελο (μεταφέρουν μόνα τους τα δεδομένα τους όταν γίνει από το Ωρολόγιο)."""
    s = suite.siblings()
    if s['orologio'] or s['efimeries']:
        raise ValueError('Σε αυτόν τον υπολογιστή υπάρχει και το Ωρολόγιο ή οι Εφημερίες. Ο κοινός φάκελος ορίζεται από το Ωρολόγιο '
                         '(Ρυθμίσεις εφαρμογής → Κοινή χρήση), ώστε να μεταφερθούν και τα δικά τους στοιχεία.')
    if core.cloud_dir():
        raise ValueError('Τα στοιχεία είναι στον φάκελο του grafis. Επιστρέψτε τα πρώτα στον υπολογιστή (Ρυθμίσεις → Για προχωρημένους).')
    if core.test_mode():
        raise ValueError('Τελειώστε πρώτα τη δοκιμαστική λειτουργία.')


def _copy_data(src, dst):
    """Αντιγράφει τα στοιχεία της Γραμματείας (όχι ό,τι αφορά μόνο αυτόν τον υπολογιστή). Δεν σβήνει τίποτα από την πηγή."""
    n = 0                                      # τα Εισερχόμενα πηγαίνουν μαζί: σε κοινή χρήση διαβάζονται από τον κοινό φάκελο
    dirs, names = cloud.SKIP - {'eiserxomena'} | {'backups', 'window'}, cloud.SKIP_FILES - {'eiserxomena.json'}
    for f in Path(src).rglob('*'):
        rel = f.relative_to(src)
        if f.is_file() and rel.parts[0] not in dirs and rel.name not in names and f.suffix not in ('.lock', '.tmp'):
            (Path(dst) / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, Path(dst) / rel); n += 1
    return n


def suite_connect(req):
    """1ος υπολογιστής: νέος κοινός φάκελος, με αντιγραφή των στοιχείων. 2ος: σύνδεση στον υπάρχοντα."""
    _suite_here()
    if suite.shared():
        raise ValueError('Υπάρχει ήδη κοινός φάκελος.')
    raw = suite.to_unc(str(req.get('root') or '').strip().strip('"')); root = Path(raw)
    if not raw or not root.is_dir():
        raise ValueError('Ο φάκελος δεν βρέθηκε. ' + ('Ανοίξτε τον πρώτα από την Εξερεύνηση αρχείων και βεβαιωθείτε ότι ο πρώτος υπολογιστής είναι ανοιχτός.' if raw.startswith('\\\\') else 'Διαλέξτε έναν που υπάρχει.'))
    if not (root / suite.COMMON).exists() and (root / 'Σχολικές Εφαρμογές' / suite.COMMON).exists():
        root = root / 'Σχολικές Εφαρμογές'
    exists = (root / suite.COMMON / 'suite.json').exists()
    second = req.get('role') == 'deputy'
    if second and not exists:
        raise ValueError('Ο φάκελος δεν έχει στοιχεία της εφαρμογής. Ορίστε τον πρώτα από τον υπολογιστή της Διεύθυνσης.')
    if not exists:
        root = root if root.name == 'Σχολικές Εφαρμογές' else root / 'Σχολικές Εφαρμογές'
    local = suite.data_dir(ROOT); target = root / suite.APP_DIR
    if not second:
        core.daily_backup(force=True)
    for d in (target, root / suite.COMMON):
        d.mkdir(parents=True, exist_ok=True)
    try:
        t = target / '.dokimi'; t.write_text('ok', encoding='utf-8'); t.unlink()
    except OSError:
        raise ValueError('Δεν επιτρέπεται εγγραφή στον φάκελο ' + str(root))
    prev = suite.machine()
    suite.save_machine({'root': str(root), 'role': 'deputy' if second else 'director', 'confirmed': second})
    try:
        if not second:
            if suite.has_pin():
                if not suite.check_pin(req.get('pin')):
                    raise ValueError('Λάθος PIN της Διεύθυνσης.')
            else:
                suite.set_pin(req.get('pin'))
            if not (target / core.SCHOOL_FILE).exists() and not (target / core.TEACHERS_FILE).exists():
                _copy_data(local, target)
            suite.save_machine({'confirmed': True})
            if not (target / access.FILE).exists():          # νέος κοινός φάκελος: ξεκινά με τα προτεινόμενα δικαιώματα
                access.save(deputy={m[0]: m[4] for m in access.MODULES})
    except Exception:
        suite.save_machine(prev); raise
    return suite_info()


def suite_disconnect(req):
    """Επιστροφή σε έναν υπολογιστή. Η Διεύθυνση παίρνει αντίγραφο των στοιχείων· ο δεύτερος όχι."""
    _suite_here()
    if not suite.shared():
        return
    director = suite.effective_role() == 'director'
    if suite.has_pin() and not suite.check_pin(req.get('pin')):
        raise ValueError('Χρειάζεται το PIN της Διεύθυνσης.')
    src = suite.data_dir(ROOT); core.daily_backup(force=True) if director else None
    suite.save_machine({'root': '', 'role': 'director', 'confirmed': True})
    if director:
        _copy_data(src, suite.data_dir(ROOT))


def state():
    s = core.school(); y = current_year(s)
    if koinotypa.source():                       # έλεγχος κοινού φακέλου υποδειγμάτων στο παρασκήνιο (το πολύ κάθε 6 ώρες)
        threading.Thread(target=koinotypa.refresh_if_old, daemon=True).start()
    years = protocol.years()
    if y not in years:
        years = [y] + years
    data = protocol.load(y)
    lv = access.levels(is_deputy())
    return {'version': core.VERSION, 'credit': core.CREDIT, 'school': s, 'fields': core.SCHOOL_FIELDS, 'levels': core.LEVELS, 'olo_on': lv['oloimero'] != 'off', 'may': lv, 'access': access.info(), 'fresh': not s.get('name') and not core.teachers(), 'tpl_shared': koinotypa.cached_summary(), 'year': y, 'years': years,
            'summary': protocol.summary(data, s['copy_alert_days']), 'start': data.get('start', 1), 'teachers': core.teachers(),
            'relations': core.RELATIONS, 'suite': suite_info(), 'settings': core.settings(), 'update': STATE['update'],
            'backups': core.backups()[:5], 'today': core.today(), 'snapshot': bool(core.orologio_snapshot()), 'test': core.test_mode() and not access.PREVIEW[0],
            'leaves_ok': leaves_allowed(), 'leave_types': leaves.templates_info() if leaves_allowed() else [],
            'leave_base': leaves.base_info() if leaves_allowed() else {}, 'programs': compose.programs(), 'header_fields': core.HEADER_FIELDS, 'sy': core.school_year_of(core.today()), **_subs_today(), 'dr': _dr_brief(),
            'leave_years': leaves.years() if leaves_allowed() else [],
            'inbox_new': inbox.counts()['new'] if inbox_allowed() else 0, 'students_count': students.count() if lv['students'] != 'off' else 0,
            'cal_due': len(imerologio.pending()['due']) if lv['cal'] != 'off' else 0,
            'leave_count': len(leaves.load(core.school_year_of(core.today()))['entries']) if leaves_allowed() else 0,
            'cloud': cloud.status()}


def poll(year):
    """Χρόνοι τροποποίησης των κοινών αρχείων: η σελίδα ανανεώνεται όταν άλλαξε κάτι από άλλον υπολογιστή."""
    d = core.data_dir()
    return {'protocol': store.mtime(protocol.path(year)) if year else 0, 'teachers': store.mtime(d / core.TEACHERS_FILE),
            'school': store.mtime(d / core.SCHOOL_FILE), 'access': store.mtime(core.real_data_dir() / access.FILE), 'leaves': store.mtime(leaves.book_path(core.school_year_of(core.today()))),
            'draseis': [store.mtime(d / draseis.FILE), store.mtime(d / draseis.ZOI)]}


def listing(req):
    y = str(req.get('year') or current_year())
    data = protocol.load(y); s = core.school()
    return {'year': y, 'start': data.get('start', 1), 'entries': protocol.search(data, req.get('q', ''), req.get('only', '')),
            'summary': protocol.summary(data, s['copy_alert_days']), 'gaps': protocol.gaps(data), 'mtime': store.mtime(protocol.path(y))}


def launch(app):
    if app == 'orologio':
        cmd = suite.orologio_cmd()
        if not cmd:
            raise ValueError('Το «Ωρολόγιο Σχολείου» δεν είναι εγκατεστημένο σε αυτόν τον υπολογιστή.')
        subprocess.Popen(cmd[0], cwd=str(cmd[1]), close_fds=True)
    elif app == 'efimeries':
        exe = suite.efimeries_exe()
        if not exe:
            raise ValueError('Οι «Εφημερίες Εκπαιδευτικών» δεν είναι εγκατεστημένες σε αυτόν τον υπολογιστή.')
        subprocess.Popen([str(exe)], cwd=str(exe.parent), close_fds=True)
    else:
        raise ValueError('Άγνωστη εφαρμογή.')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, status, data, ctype='application/json; charset=utf-8', download=None):
        if not isinstance(data, (str, bytes)):
            data = json.dumps(data, ensure_ascii=False)
        b = data.encode('utf-8') if isinstance(data, str) else data
        self.send_response(status); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store'); self.send_header('X-Content-Type-Options', 'nosniff'); self.send_header('X-Frame-Options', 'SAMEORIGIN')
        if download:
            if download.isascii():
                self.send_header('Content-Disposition', 'attachment; filename="' + download + '"')
            else:                                                   # ελληνικό όνομα αρχείου (RFC 5987)
                ext = download.rsplit('.', 1)[-1] if '.' in download else 'bin'
                self.send_header('Content-Disposition', "attachment; filename=\"file.%s\"; filename*=UTF-8''%s" % (ext, urllib.parse.quote(download)))
        self.end_headers(); self.wfile.write(b)

    def valid_host(self):
        return self.headers.get('Host') == '127.0.0.1:' + str(self.server.server_port)

    def seen(self):
        LAST_SEEN[0] = time.time(); BYE[0] = 0.0; SEEN_ANY[0] = True

    def do_GET(self):
        if not self.valid_host():
            return self.send(403, '{}')
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == '/':
            self.seen()
            page = (ROOT / 'src' / 'index.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN).replace('__VERSION__', core.VERSION)
            return self.send(200, page, 'text/html; charset=utf-8')
        if u.path in FONTS:                         # γραμματοσειρές της εφαρμογής (OFL), χωρίς κλειδί
            return self.send(200, (Path(__file__).resolve().parent / 'assets' / 'fonts' / FONTS[u.path]).read_bytes(), 'font/ttf')
        if u.path == '/draseis':                    # η σελίδα των Δράσεων (μέσα στο παράθυρο της Γραμματείας)
            page = (Path(__file__).resolve().parent / 'draseis' / 'page.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN)
            return self.send(200, page, 'text/html; charset=utf-8')
        if u.path == '/manual':                     # οδηγός χρήσης (μόνο εικόνες με ψεύτικα στοιχεία)
            return self.send(200, (Path(__file__).resolve().parent / 'manual.html').read_bytes(), 'text/html; charset=utf-8')
        if re.fullmatch(r'/manual/[a-z0-9_]+\.jpg', u.path):
            f = Path(__file__).resolve().parent / 'assets' / 'manual' / u.path.rsplit('/', 1)[1]
            return self.send(200, f.read_bytes(), 'image/jpeg') if f.is_file() else self.send(404, b'', 'text/plain')
        if q.get('t', [''])[0] != TOKEN:          # εκτυπώσεις σε νέο παράθυρο: το κλειδί στη διεύθυνση
            return self.send(403, '{}')
        self.seen()
        try:
            access.check(u.path, is_deputy())
            with LOCK:
                if u.path == '/api/leaves/print':
                    sy = q.get('year', [core.school_year_of(core.today())])[0]
                    es, _key, _mt = leaves_entries(sy)
                    if q.get('teacher', [''])[0]:
                        es = [x for x in es if x['teacher_id'] == q['teacher'][0]]
                    return self.send(200, leaves_print(sy, es, core.school()), 'text/html; charset=utf-8')
                if u.path == '/api/teachers/print':                 # κατάσταση προσωπικού / πίνακας υπογραφών
                    g = lambda k, d='': q.get(k, [d])[0]
                    return self.send(200, ekp_myschool.print_html(g('kind', 'list'), g('title'), [c for c in g('cols').split(',') if c],
                                                                  [b for b in g('blank').split('|') if b.strip()], g('rel', 'all'), g('year'),
                                                                  g('land') == '1'), 'text/html; charset=utf-8')
                if u.path == '/api/subs/print':                     # αναπληρώσεις ημέρας
                    return self.send(200, anaplirwseis.print_html(q.get('date', [core.today()])[0]), 'text/html; charset=utf-8')
                if u.path == '/api/transfer/export':               # μεταφορά σε άλλον υπολογιστή (χωρίς νομοθεσία)
                    with LOCK:
                        name, raw = metafora.export(q.get('students', ['0'])[0] == '1')
                    log('transfer export', len(raw))
                    return self.send(200, raw, 'application/zip', download=name)
                if u.path == '/api/leaves/reqpdf':                  # η αίτηση που φορτώθηκε, για εκτύπωση πριν την αποθήκευση
                    f = eforms.pdf_path(q.get('h', [''])[0])
                    if not f:
                        return self.send(404, b'', 'text/plain')
                    return self.send(200, f.read_bytes(), 'application/pdf')
                if u.path == '/api/inbox/pdf':
                    f = inbox.item_pdf(q.get('id', [''])[0])
                    if not f:
                        return self.send(404, b'', 'text/plain')
                    return self.send(200, f.read_bytes(), 'application/pdf')
                if u.path == '/print/espa':                     # παρουσιολόγια ΕΣΠΑ για εκτύπωση / PDF
                    html = parousiologio.print_html(q.get('ym', [''])[0], q.get('tid', [''])[0], TOKEN)
                    return self.send(200, html.encode('utf-8'), 'text/html; charset=utf-8')
                if u.path in ('/print/oloimero', '/print/oloimero/month'):    # ολοήμερο: λίστες / παρουσιολόγια
                    g = lambda k, dflt='': q.get(k, [dflt])[0]
                    html = (oloimero.print_list(g('sy'), g('kind', 'all'), g('on') or None) if u.path == '/print/oloimero'
                            else oloimero.print_month(g('sy'), g('ym'), g('group', 'all')))
                    return self.send(200, html.encode('utf-8'), 'text/html; charset=utf-8')
                if u.path == '/print/symmetoxes':
                    return self.send(200, symmetoxes.print_html(q.get('sy', [''])[0], q.get('key', [''])[0]).encode('utf-8'), 'text/html; charset=utf-8')
                if u.path in ('/print/students', '/export/students'):  # αναφορές μαθητών: εκτύπωση / Excel
                    rid, sec = q.get('rid', [''])[0], q.get('sec', [''])[0]
                    if u.path == '/print/students':
                        return self.send(200, anafores.print_html(rid, sec).encode('utf-8'), 'text/html; charset=utf-8')
                    name, raw = anafores.xlsx(rid, sec)
                    return self.send(200, raw, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', download=name)
                if u.path == '/api/programs/logo':
                    raw, kind = compose.program_logo(q.get('id', [''])[0])
                    if not raw:
                        return self.send(404, b'', 'text/plain')
                    return self.send(200, raw, 'image/' + kind)
                if u.path == '/api/law/pdf':                  # PDF της βιβλιοθήκης (ο προβολέας του Edge ανοίγει στο #page=N)
                    f = nomothesia.pdf_file(q.get('doc', ['0'])[0])
                    return self.send(200, f.read_bytes(), 'application/pdf')
                if u.path in ('/api/protocol/sheet', '/api/protocol/register'):
                    y = q.get('year', [current_year()])[0]; data = protocol.load(y); s = core.school()
                    if u.path == '/api/protocol/register':
                        return self.send(200, sheet.register(y, data['entries'], s, test=core.test_mode()), 'text/html; charset=utf-8')
                    ids = set(filter(None, q.get('ids', [''])[0].split(',')))
                    es = [e for e in data['entries'] if (e['id'] in ids if ids else protocol.pending_sides(e))]
                    return self.send(200, sheet.copy_sheet(y, es, s, s['copy_rows'], test=core.test_mode()), 'text/html; charset=utf-8')
        except Exception as ex:
            log('get error', self.path, repr(ex))
            return self.send(400, '<meta charset="utf-8"><p>' + str(ex), 'text/html; charset=utf-8')
        self.send(404, '{}')

    def do_POST(self):
        if not self.valid_host():
            return self.send(403, '{}')
        u = urlparse(self.path)
        if u.path == '/api/bye':                   # κλείσιμο παραθύρου (sendBeacon χωρίς κεφαλίδες)
            if parse_qs(u.query).get('t', [''])[0] == TOKEN:
                BYE[0] = time.time()
            return self.send(200, '{}')
        if self.headers.get('X-App-Token') != TOKEN:
            return self.send(403, '{}')
        self.seen()
        try:
            n = int(self.headers.get('Content-Length', 0))
            if not 0 < n <= 25_000_000:
                raise ValueError('Μη αποδεκτό μέγεθος αιτήματος.')
            req = json.loads(self.rfile.read(n)); a = u.path
            access.check(a, is_deputy())
            if cloud.STATE['ro'] and a in cloud.WRITES:        # στοιχεία στο cloud, ανοιχτά για επεξεργασία σε άλλον υπολογιστή
                raise ValueError(cloud.STATE['ro'])
            if a == '/api/cloud/pick':
                out = {'path': pick_folder('Φάκελος για τα στοιχεία της Γραμματείας (μέσα στον φάκελο του grafis)', req.get('start', ''))}
            elif a == '/api/suite/pick':
                out = {'path': pick_folder('Φάκελος για κοινή χρήση των δύο υπολογιστών', req.get('start', ''))}
            elif a == '/api/law/pick':                  # παράθυρο που περιμένει τον χρήστη: εκτός κλειδώματος
                out = {'path': pick_folder('Φάκελος βιβλιοθήκης νομοθεσίας (εκεί που είναι το legislation.db)', req.get('start', ''))}
            elif a in ('/api/inbox/check', '/api/inbox/config') and (a == '/api/inbox/check' or req.get('test')):   # σύνδεση στο δίκτυο: εκτός κλειδώματος
                if a == '/api/inbox/config':
                    with LOCK:
                        inbox.save_config(req)
                r = inbox.check()
                with LOCK:
                    out = {**inbox_state(), 'checked': r}
            elif a.startswith('/api/dr/'):              # δράσεις: έχουν δικό τους κλείδωμα· η σύνδεση με την ιστοσελίδα δεν μπλοκάρει τα υπόλοιπα
                try:
                    out = draseis.handle(a[8:], req, access.draseis_may(is_deputy()))
                except PermissionError as ex:
                    if ex.errno:                        # σφάλμα των Windows, όχι κλειδωμένο Ημερολόγιο
                        raise
                    return self.send(423, {'error': str(ex), 'locked': True})
            else:
                with LOCK:
                    out = self.action(a, req)
            if out is None:
                return
            self.send(200, out)
        except store.Busy as ex:
            self.send(409, {'error': str(ex)})
        except Exception as ex:
            log('request error', self.path, repr(ex))
            self.send(400, {'error': str(ex)})

    def action(self, a, req):
        pc = socket.gethostname()
        if a == '/api/state':
            return state()
        if a == '/api/poll':
            if cloud.active() and time.time() - cloud.STATE['checked'] > (60 if cloud.STATE['ro'] else cloud.BEAT):
                cloud.check()                           # ελεύθερο πια; ανανέωση του κλειδώματος
            return {**poll(req.get('year')), 'cloud_ro': bool(cloud.STATE['ro'])}
        # ---- στοιχεία σε φάκελο συγχρονισμού (grafis): μόνο στη Διεύθυνση
        if a == '/api/cloud/status':
            return cloud.check()
        if a == '/api/cloud/setup':
            r = cloud.setup(req.get('path'), req.get('mode')); log('cloud setup', req.get('mode'), r['files']); return r
        if a == '/api/cloud/take':
            r = cloud.check(take=True); log('cloud lock taken over'); return r
        if a == '/api/cloud/off':
            r = cloud.off(bool(req.get('copy_back', True))); log('cloud off', r['files']); return r
        # ---- πρωτόκολλο
        if a == '/api/protocol/list':
            return listing(req)
        if a == '/api/protocol/add':
            y, e = protocol.add(req.get('kind'), req.get('fields') or {}, core.school()['protocol_year'], by=pc)
            log('protocol add', y, e['aa'], e['kind'])
            return {'year': y, 'entry': e}
        if a == '/api/protocol/side':
            e = protocol.set_side(req['year'], req['id'], req.get('side'), req.get('fields') or {})
            log('protocol side', req['year'], e['aa'], req.get('side'))
            return {'entry': e}
        if a == '/api/protocol/clear_out':
            return {'entry': protocol.clear_side(req['year'], req['id'], 'out')}
        if a == '/api/protocol/cancel':
            e = protocol.cancel(req['year'], req['id'], req.get('reason', ''), bool(req.get('undo')))
            log('protocol cancel', req['year'], e['aa'], 'undo' if req.get('undo') else '')
            return {'entry': e}
        if a == '/api/protocol/copied':
            return {'changed': protocol.mark_copied(req['year'], req.get('ids') or [], req.get('side', 'both'), req.get('value', True) is not False)}
        if a == '/api/protocol/start':
            director_only('Ο αρχικός αριθμός')
            return {'start': protocol.set_start(req['year'], req['n'])}
        if a == '/api/protocol/attach':
            return {'file': protocol.attach(req['year'], req['id'], req.get('side', 'in'), req.get('name', ''), req['data'])}
        if a == '/api/protocol/open':
            protocol.open_file(protocol.file_path(req['stored']))
            return {'ok': True}
        # ---- παρουσιολόγια ΕΣΠΑ: μόνο στη Διεύθυνση
        if a == '/api/espa/month':
            return parousiologio.month_state(req.get('ym'))
        if a == '/api/espa/program':
            parousiologio.save_program(req); return parousiologio.month_state(req.get('ym'))
        if a == '/api/espa/teacher':
            parousiologio.save_teacher(req); return parousiologio.month_state(req.get('ym'))
        if a == '/api/espa/notes':
            parousiologio.save_notes(req); return parousiologio.month_state(req.get('ym'))
        if a == '/api/espa/bulk':
            parousiologio.bulk_note(req.get('ym'), req.get('from'), req.get('to'), req.get('note'), bool(req.get('no_hours')), req.get('tids') or None)
            return parousiologio.month_state(req.get('ym'))
        if a == '/api/espa/mark':
            parousiologio.set_mark(req.get('ym'), req.get('tid'), req.get('day'), req.get('reason'), req.get('hours'), req.get('note'))
            return parousiologio.month_state(req.get('ym'))
        # ---- μεταφορά σε άλλον υπολογιστή: μόνο στη Διεύθυνση
        if a == '/api/transfer/inspect':
            return metafora.inspect(base64.b64decode(req.get('data') or ''))
        if a == '/api/transfer/import':
            r = metafora.apply(base64.b64decode(req.get('data') or '')); log('transfer import', r['files']); return r
        # ---- εισερχόμενα (αιτήσεις αδειών από το email): μόνο στη Διεύθυνση
        if a.startswith('/api/inbox/'):
            if a == '/api/inbox/list':
                return inbox_state()
            if a == '/api/inbox/config':
                inbox.save_config(req)
                return inbox_state()
            if a == '/api/inbox/takeover_prepare':
                return analipsi.prepare(req['id'])
            if a == '/api/inbox/takeover':
                r = analipsi.apply(req); log('takeover', r['kind'], 'new' if r['new'] else 'existing'); return r
            if a == '/api/inbox/take':
                return inbox.take(req['id'])
            if a == '/api/inbox/status':
                inbox.set_status(req['id'], req['status'], req.get('entry_id', '')); return inbox_state()
            if a == '/api/inbox/delete':
                inbox.forget(req['id']); log('inbox item deleted'); return inbox_state()
        # ---- μαθητές
        if a == '/api/students/list':
            return students.state()
        if a.startswith('/api/cal/'):                               # ημερολόγιο και υπενθυμίσεις
            ym = req.get('ym') or core.today()[:7]
            if a == '/api/cal/pending':
                return imerologio.pending(ahead=max(1, min(31, int(req.get('ahead') or 7))))
            if a == '/api/cal/done':
                imerologio.set_done(req.get('key'), bool(req.get('value', True)))
            elif a == '/api/cal/task':
                imerologio.save_task(req)
            elif a == '/api/cal/task/delete':
                imerologio.delete_task(str(req.get('id') or ''))
            elif a == '/api/cal/event':
                imerologio.save_event(req)
            elif a == '/api/cal/event/delete':
                imerologio.delete_event(str(req.get('id') or ''))
            elif a == '/api/cal/defaults':
                imerologio.restore_defaults()
            elif a != '/api/cal/month':
                raise ValueError('Άγνωστη ενέργεια.')
            return imerologio.month(ym)
        if a.startswith('/api/olo/'):                               # ολοήμερο πρόγραμμα
            sy = req.get('sy') or core.school_year_of(core.today())
            if a == '/api/olo/state':
                return oloimero.state(sy)
            if a == '/api/olo/cfg':
                return oloimero.save_cfg(sy, req)
            if a == '/api/olo/kid':
                r = oloimero.save_kid(sy, req)
                if req.get('inbox_id'):
                    inbox.set_status(str(req['inbox_id']), 'done')
                return r
            if a in ('/api/olo/from_inbox', '/api/olo/update_apply'):     # αιτήσεις γονέων από το e-Forms
                it = next((x for x in inbox.items() if x['id'] == str(req.get('id') or '') and x.get('data')), None)
                if not it:
                    raise ValueError('Δεν βρέθηκε η αίτηση στα Εισερχόμενα.')
                if a == '/api/olo/update_apply':
                    r = oloimero.apply_update(sy, it['data']); inbox.set_status(it['id'], 'done'); return r
                return {'form': it.get('form'), 'kid': oloimero.eforms_kid(it['data']) if it.get('form') == 'allday' else None,
                        'rows': oloimero.update_rows(sy, it['data']) if it.get('form') == 'allday_update' else [], 'state': oloimero.state(sy)}
            if a == '/api/olo/delete':
                return oloimero.delete_kid(sy, str(req.get('id') or ''))
            if a == '/api/olo/students':
                return oloimero.add_students(sy, req.get('ids'), req.get('exit'), req.get('early'))
            if a == '/api/olo/quick':
                return oloimero.quick(sy, req)
            if a == '/api/olo/auto':
                return oloimero.auto_sections(sy, req.get('n'))
            if a == '/api/olo/import':
                raw = base64.b64decode(str(req.get('data') or ''))
                if len(raw) > 10_000_000:
                    raise ValueError('Το αρχείο είναι πολύ μεγάλο.')
                return oloimero.import_xlsx(sy, raw)
        if a == '/api/students/import':
            raw = base64.b64decode(str(req.get('data') or ''))
            if len(raw) > 10_000_000:
                raise ValueError('Το αρχείο είναι πολύ μεγάλο.')
            if req.get('preview'):
                return students.preview(raw)
            f = req.get('fields')
            return students.import_xlsx(raw, [str(x) for x in f] if isinstance(f, list) else None, bool(req.get('remove_missing')))
        if a.startswith('/api/sym/'):                               # δηλώσεις συμμετοχής σε δράσεις
            sy = str(req.get('sy') or '')
            if a == '/api/sym/list':
                return symmetoxes.state(sy)
            if a == '/api/sym/delete_act':
                return symmetoxes.delete_act(sy, str(req.get('key') or ''))
            if a == '/api/sym/delete':
                return symmetoxes.delete_decl(sy, str(req.get('id') or ''))
        if a == '/api/students/drop':
            return students.drop_field(str(req.get('key') or ''))
        if a == '/api/reports/list':
            return anafores.listing()
        if a == '/api/reports/save':
            return anafores.save(req.get('report') or {})
        if a == '/api/reports/delete':
            return anafores.delete(str(req.get('id') or ''))
        if a == '/api/reports/preview':
            return anafores.preview(req.get('report') or {})
        if a == '/api/students/delete':
            director_only('Οι μαθητές')
            n = students.delete(req.get('ids')); log('students deleted', n)
            return {'deleted': n, **students.state()}
        if a == '/api/students/clear':
            students.clear(req.get('section') or ''); return students.state()
        # ---- άδειες εκπαιδευτικών
        if a == '/api/leaves/list':
            return leaves_listing(req)
        if a == '/api/leaves/count':
            t = leaves.BY_ID.get(req.get('type')) or leaves.BY_ID['regular']
            start = core.check_date(req.get('from'), 'Έναρξη'); end = start if t.get('single') else core.check_date(req.get('to') or start, 'Λήξη')
            local = [x for x in str(core.school().get('local_holidays') or '').splitlines() if x.strip()]
            n, skipped = leaves.count_days(start, end, t['count'], local)
            return {'days': n, 'kind': t['count'], 'skipped': skipped[:40]}
        if a == '/api/leaves/preview':
            return leave_preview(req)
        if a == '/api/leaves/save':
            s = core.school()
            entry = leaves.clean(req, s)
            sy, e = leaves.save(entry, req.get('id'), by=pc)
            rel, warnings = make_decision(sy, e, s)
            e['file'] = rel
            src = eforms.pdf_path(req.get('req_pdf'))
            if src:                                              # η αίτηση έχει τυπωθεί· δεν κρατάμε αντίγραφο
                try:
                    src.unlink()
                except OSError:
                    pass
            if req.get('inbox_id') and not req.get('id'):
                try:
                    inbox.forget(req['inbox_id'])
                except ValueError:
                    pass
            log('leave saved', sy, e['type'], e['from'], 'edit' if req.get('id') else 'new')
            return {'year': sy, 'entry': e, 'file': rel, 'warnings': warnings}
        if a == '/api/leaves/eforms':
            raw = base64.b64decode(str(req.get('data') or ''))
            if len(raw) > 25_000_000:
                raise ValueError('Το αρχείο είναι πολύ μεγάλο.')
            return eforms.prepare(raw, req.get('name', ''))
        if a == '/api/leaves/open':
            e = next((x for x in leaves.load(req['year'])['entries'] if x['id'] == req['id']), None)
            if not e:
                raise ValueError('Η άδεια δεν βρέθηκε.')
            if not e.get('file') or not (core.data_dir() / e['file']).exists():   # η απόφαση ξαναφτιάχνεται από την καταγραφή
                rel, _w = make_decision(req['year'], e, core.school())
                e['file'] = rel
            protocol.open_file(core.data_dir() / e['file']); return {'ok': True}
        if a == '/api/leaves/folder':
            d = leaves.out_dir(req.get('year') or core.school_year_of(core.today())); d.mkdir(parents=True, exist_ok=True)
            protocol.open_file(d); return {'ok': True}
        if a == '/api/leaves/delete':
            e = next((x for x in leaves.load(req['year'])['entries'] if x['id'] == req['id']), None)
            leaves.delete(req['year'], req['id'])
            for k in ('file', 'req_file'):
                if e and e.get(k):
                    try:
                        (core.data_dir() / e[k]).unlink()
                    except OSError:
                        pass
            log('leave deleted', req['year']); return {'ok': True}
        if a == '/api/leaves/template':
            files = req.get('files') or []
            done = []
            for f in files:
                tid = f.get('type') or leaves.guess_type(f.get('name', ''))
                if not tid:
                    done.append({'name': f.get('name'), 'error': 'Δεν αναγνωρίστηκε το είδος από το όνομα του αρχείου· ανεβάστε το από τη γραμμή του είδους.'}); continue
                try:
                    rep = leaves.save_template(tid, f.get('name', ''), f['data'], f.get('variant'))
                    if tid == leaves.BASE:                  # η κεφαλίδα της βάσης γεμίζει τα κενά πεδία των Στοιχείων σχολείου
                        sc = core.school()
                        fill = {k: v for k, v in (rep.get('header') or {}).items() if v and not sc.get(k)}
                        if fill:
                            core.save_school(fill)
                    label = 'Βάση (κεφαλίδα και υπογραφή)' if tid == leaves.BASE else leaves.BY_ID[tid]['label'] + (' — αναπληρωτές' if rep.get('variant') == 'a' else ' — ' + program_name(rep['variant'][2:]) if str(rep.get('variant')).startswith('p:') else '')
                    done.append({'name': f.get('name'), 'type': tid, 'label': label, 'report': rep})
                except ValueError as ex:
                    done.append({'name': f.get('name'), 'type': tid, 'error': str(ex)})
            return {'results': done, 'types': leaves.templates_info(), 'base': leaves.base_info()}
        if a == '/api/tpl/shared/source':
            director_only('Τα υποδείγματα')
            return {'source': koinotypa.set_source(req.get('source')), 'shared': koinotypa.cached_summary()}
        if a == '/api/tpl/shared/check':
            return koinotypa.check()
        if a == '/api/tpl/shared/apply':
            director_only('Τα υποδείγματα')
            r = koinotypa.apply(req.get('rels')); log('shared templates', len(r['results']))
            return {**r, 'types': leaves.templates_info(), 'base': leaves.base_info(), 'shared': koinotypa.cached_summary()}
        if a == '/api/leaves/template/delete':
            leaves.delete_template(req['type'], req.get('variant', ''))
            return {'types': leaves.templates_info(), 'base': leaves.base_info()}
        if a == '/api/programs/save':
            director_only('Τα προγράμματα')
            p = compose.save_program(req); return {'program': p, 'programs': compose.programs()}
        if a == '/api/programs/delete':
            director_only('Τα προγράμματα')
            leaves.delete_program_templates(req['id']); compose.delete_program(req['id']); return {'programs': compose.programs()}
        # ---- σχολείο και εκπαιδευτικοί
        if a == '/api/school/save':
            director_only('Τα στοιχεία του σχολείου')
            return {'school': core.save_school(req)}
        if a == '/api/teachers/save':
            director_only('Οι εκπαιδευτικοί')
            return {'teacher': core.save_teacher(req), 'teachers': core.teachers()}
        if a == '/api/teachers/assign':                     # πρόγραμμα σε πολλούς αναπληρωτές μαζί
            director_only('Οι εκπαιδευτικοί')
            ids = set(req.get('ids') or []); prog = str(req.get('program') or '')
            if prog and prog not in {p['id'] for p in compose.programs()}:
                raise ValueError('Το πρόγραμμα δεν βρέθηκε.')
            for t in core.teachers():
                if t['id'] in ids:
                    core.save_teacher({**t, 'program': prog})
            return {'teachers': core.teachers()}
        if a == '/api/teachers/delete':
            director_only('Οι εκπαιδευτικοί')
            if req.get('ids'):
                n = core.delete_teachers(req['ids']); log('teachers deleted', n)
                return {'deleted': n, 'teachers': core.teachers()}
            core.delete_teacher(req['id']); return {'teachers': core.teachers()}
        if a == '/api/teachers/import':
            director_only('Οι εκπαιδευτικοί')
            r = core.import_orologio(); return {**r, 'teachers': core.teachers()}
        if a == '/api/teachers/myschool':                    # στοιχεία εκπαιδευτικών από αναφορά του myschool (.xlsx)
            director_only('Οι εκπαιδευτικοί')
            raw = base64.b64decode(str(req.get('data') or ''))
            if req.get('preview'):
                return ekp_myschool.preview(raw)
            r = ekp_myschool.apply(raw, req.get('add'), req.get('keep_afm', True) is not False)
            log('teachers myschool', r['updated'], r['added']); return {**r, 'teachers': core.teachers()}
        if a == '/api/teachers/year':                        # ενεργός/ανενεργός σε σχολικό έτος
            director_only('Οι εκπαιδευτικοί')
            n = core.set_active(req.get('ids'), req.get('year'), req.get('active') is not False)
            return {'changed': n, 'teachers': core.teachers(req.get('year')), 'year': req.get('year')}
        if a == '/api/teachers/list':
            return {'teachers': core.teachers(req.get('year')), 'year': req.get('year')}
        if a == '/api/teachers/prints':
            return {'prints': ekp_myschool.save_print(req) if req.get('save') or req.get('delete') else ekp_myschool.prints(),
                    'cols': [{'key': k, 'label': l} for k, l in ekp_myschool.PRINT_COLS]}
        if a == '/api/dv/state':                             # διαβιβαστικά
            return {**diavivastika.state(), 'tpl': diavivastika.template_info()}
        if a == '/api/dv/ready':
            return diavivastika.delete_ready(req['id']) if req.get('delete') else diavivastika.save_ready(req)
        if a == '/api/dv/recipients':
            return diavivastika.save_recipients(req.get('list'))
        if a == '/api/dv/template':
            return diavivastika.save_template(base64.b64decode(str(req.get('data') or '')))
        if a == '/api/dv/make':
            rec = diavivastika.make(req); log('diavivastiko', rec['date'], rec.get('prot', ''))
            if req.get('open', True):
                try:
                    protocol.open_file(core.data_dir() / rec['file'])
                except ValueError:
                    pass
            return {'rec': rec, **diavivastika.state()}
        if a == '/api/dv/open':
            h = next((x for x in diavivastika.load()['history'] if x['id'] == req.get('id')), None)
            if not h:
                raise ValueError('Δεν βρέθηκε.')
            f = core.data_dir() / h['file']
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(diavivastika.build(h))
            protocol.open_file(f); return {'ok': True}
        if a == '/api/dv/folder':
            f = core.data_dir() / 'eggrafa' / 'diavivastika' / core.school_year_of(core.today()); f.mkdir(parents=True, exist_ok=True)
            protocol.open_file(f); return {'ok': True}
        if a == '/api/subs/day':
            return subs_day(req.get('date') or core.today())
        if a == '/api/subs/save':
            anaplirwseis.save(req); return subs_day(req.get('date'))
        if a == '/api/teachers/card':                        # καρτέλα: στοιχεία myschool + άδειες του έτους
            t = next((x for x in core.teachers() if x['id'] == req.get('id')), None)
            if not t:
                raise ValueError('Ο εκπαιδευτικός δεν βρέθηκε.')
            return {'teacher': t, 'ms': ekp_myschool.card_fields(t)}
        if a == '/api/teachers/cases':
            gender = req.get('gender') if req.get('gender') in ('m', 'f') else core.guess_gender(req.get('name', ''))
            g, c = core.name_cases(req.get('name', ''), gender)
            return {'gen': g, 'acc': c, 'gender': gender}
        # ---- ρυθμίσεις, εμφάνιση, σουίτα
        if a == '/api/settings/save':
            return {'settings': core.save_settings(**{k: bool(req[k]) for k in ('check_updates',) if k in req})}
        # ---- νομοθεσία (μόνο ανάγνωση· χωρίς περιορισμό ρόλου, χωρίς προσωπικά δεδομένα)
        if a == '/api/law/status':
            return nomothesia.status()
        if a == '/api/law/sync':
            src, kind = nomothesia.source()
            if lawshare.is_share(src):
                lawshare.ensure(src, force=True)
            return nomothesia.status()
        if a == '/api/defaults':
            return lawshare.defaults()
        if a == '/api/law/search':
            return nomothesia.search(str(req.get('q', ''))[:300], req.get('mode', 'all'), req.get('category', ''), req.get('order', 'date'))
        if a == '/api/law/catalog':
            return {'docs': nomothesia.catalog()}
        if a == '/api/law/guess':
            return {'found': nomothesia.guess()}
        if a == '/api/law/root':
            r = nomothesia.set_root(req.get('path', '')); log('law root', r['root']); return r
        if a == '/api/law/openfile':
            protocol.open_file(nomothesia.pdf_file(req.get('doc', 0))); return {'ok': True}
        if a == '/api/test/mode':
            on = core.set_test_mode(bool(req.get('on')))
            log('test mode', on)
            return {'test': on}
        if a == '/api/test/clear':
            if not core.test_mode():
                raise ValueError('Η δοκιμαστική λειτουργία δεν είναι ενεργή.')
            core.clear_test(); log('test cleared')
            return {'ok': True}
        if a == '/api/backup/now':
            p = core.daily_backup(force=True)
            if not p:
                raise ValueError('Δεν υπάρχουν ακόμη δεδομένα για αντίγραφο.')
            return {'written': str(p), 'backups': core.backups()[:5]}
        if a == '/api/backup/folder':
            core.backup_dir().mkdir(parents=True, exist_ok=True)
            protocol.open_file(core.backup_dir()); return {'ok': True}
        if a == '/api/suite/theme':
            return {'theme': suite.set_theme(req.get('theme'))}
        if a == '/api/suite/scale':
            return {'scale': suite.set_scale(req.get('scale'))}
        # ---- λειτουργίες και δεύτερος υπολογιστής
        if a == '/api/access/save':
            director_only('Οι λειτουργίες')
            changes = isinstance(req.get('deputy'), dict) and req['deputy'] != access.load()['deputy']
            if suite.shared() and changes and suite.has_pin() and not suite.check_pin(req.get('pin')):
                raise ValueError('Λάθος PIN της Διεύθυνσης.')
            r = access.save(req.get('on'), req.get('deputy')); log('access saved', [k for k, v in r['on'].items() if not v]); return access.info()
        if a == '/api/access/preview':
            if req.get('on') and suite.effective_role() != 'director':
                raise ValueError('Διαθέσιμο μόνο στον υπολογιστή της Διεύθυνσης.')
            access.PREVIEW[0] = bool(req.get('on')); return {'preview': access.PREVIEW[0]}
        if a == '/api/suite/connect':
            r = suite_connect(req); log('suite connect', r['root'], r['role']); return r
        if a == '/api/suite/disconnect':
            suite_disconnect(req); log('suite disconnect'); return {'ok': True}
        if a == '/api/suite/role':
            suite.set_role(req.get('role'), req.get('pin')); return suite_info()
        if a == '/api/suite/pin':
            director_only('Το PIN'); suite.set_pin(req.get('new'), req.get('old')); return {'ok': True}
        if a == '/api/suite/netinfo':
            return suite.network_info()
        if a == '/api/suite/netshare':
            director_only('Η κοινή χρήση στο δίκτυο')
            r = suite.make_network_share(ROOT); log('netshare', r.get('unc')); return r
        if a == '/api/suite/launch':
            launch(req.get('app')); return {'ok': True}
        # ---- ενημερώσεις
        if a == '/api/update/online':
            info = updater.check_online()
            newer = bool(info) and updater.vtuple(info['version']) > updater.vtuple(core.VERSION)
            STATE['update'] = info if newer else None
            core.save_settings(last_update_check=core.today())
            return {'current': core.VERSION, 'latest': info, 'newer': newer}
        if a == '/api/update/check':
            man, files = updater.read(base64.b64decode(req['data']))
            return {'current': core.VERSION, 'version': man['version'], 'notes': man.get('notes', ''),
                    'newer': updater.vtuple(man['version']) > updater.vtuple(core.VERSION)}
        if a == '/api/update/backups':
            return {'current': core.VERSION, 'backups': updater.list_backups(ROOT)}
        if a in ('/api/update/apply', '/api/update/rollback'):
            if a == '/api/update/apply' and req.get('online'):
                if not STATE['update']:
                    raise ValueError('Δεν βρέθηκε νέα έκδοση· πατήστε πρώτα «Έλεγχος τώρα».')
                raw = updater.download_info(STATE['update'])
            elif a == '/api/update/apply':
                raw = base64.b64decode(req['data'])
            else:
                if not any(b['name'] == req.get('name') for b in updater.list_backups(ROOT)):
                    raise ValueError('Άγνωστο αντίγραφο έκδοσης.')
                raw = (ROOT / 'data' / 'backups' / req['name']).read_bytes()
            man, files = updater.read(raw)
            updater.verify(files)
            saved = updater.backup(ROOT, core.VERSION)
            updater.install(ROOT, files)
            log('updated', core.VERSION, '->', man['version'], 'backup', saved.name)
            self.send(200, {'ok': True, 'version': man['version']})

            def later(srv=self.server):
                time.sleep(0.6); updater.restart(ROOT, srv.server_port); srv.shutdown()
            threading.Thread(target=later, daemon=True).start()
            return None
        if a == '/api/shutdown':
            self.send(200, '{}'); threading.Thread(target=self.server.shutdown, daemon=True).start()
            return None
        raise ValueError('Άγνωστη ενέργεια.')


# ---------------------------------------------------------------- παράθυρο εφαρμογής
def pick_folder(title, start=''):
    """Παράθυρο επιλογής φακέλου των Windows (PowerShell, χωρίς βιβλιοθήκες)."""
    if os.name != 'nt':
        raise ValueError('Η επιλογή φακέλου γίνεται μόνο στα Windows· γράψτε τη διαδρομή.')
    # Το παράθυρο έχει «ιδιοκτήτη» μια αόρατη φόρμα που εμφανίζεται πάνω από όλα και ενεργοποιείται·
    # αλλιώς τα Windows το ανοίγουν πίσω από το παράθυρο της εφαρμογής και φαίνεται σαν να μη δουλεύει.
    # Τα Windows δεν αφήνουν μια διεργασία του παρασκηνίου να έρθει μπροστά· ένα «πάτημα» του Alt το επιτρέπει
    # (keybd_event), και μετά SetForegroundWindow. Η φόρμα-ιδιοκτήτης είναι διάφανη, στο κέντρο της οθόνης, πάνω από όλα.
    ps = ("Add-Type -AssemblyName System.Windows.Forms;Add-Type -AssemblyName System.Drawing;"
          "Add-Type -Namespace GR -Name W -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool SetForegroundWindow(IntPtr h);"
          "[DllImport(\"user32.dll\")] public static extern void keybd_event(byte k,byte s,uint f,UIntPtr e);';"
          "[Console]::OutputEncoding=[Text.Encoding]::UTF8;[System.Windows.Forms.Application]::EnableVisualStyles();"
          "$o=New-Object System.Windows.Forms.Form;$o.TopMost=$true;$o.ShowInTaskbar=$true;$o.Text=$env:GR_TITLE;$o.FormBorderStyle='None';"
          "$o.Opacity=0;$o.StartPosition='CenterScreen';$o.Size=New-Object System.Drawing.Size(1,1);"
          "$o.Show();[GR.W]::keybd_event(0x12,0,0,[UIntPtr]::Zero);[GR.W]::keybd_event(0x12,0,2,[UIntPtr]::Zero);"
          "[void][GR.W]::SetForegroundWindow($o.Handle);$o.Activate();"
          "$d=New-Object System.Windows.Forms.FolderBrowserDialog;$d.Description=$env:GR_TITLE;$d.ShowNewFolderButton=$false;"
          "if($env:GR_START -and (Test-Path -LiteralPath $env:GR_START)){$d.SelectedPath=$env:GR_START};"
          "$r=$d.ShowDialog($o);$o.Close();if($r -eq 'OK'){$d.SelectedPath}")
    enc = base64.b64encode(ps.encode('utf-16-le')).decode()          # χωρίς προβλήματα με τα εισαγωγικά της γραμμής εντολών
    r = subprocess.run(['powershell', '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', enc], capture_output=True, timeout=600,
                       env={**os.environ, 'GR_TITLE': title, 'GR_START': str(start or '')}, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if r.returncode != 0 and not r.stdout.strip():
        log('folder picker failed', r.returncode, r.stderr.decode('utf-8', 'replace')[:300])
        raise ValueError('Δεν άνοιξε το παράθυρο επιλογής φακέλου. Γράψτε τη διαδρομή του φακέλου και πατήστε «Αποθήκευση».')
    return r.stdout.decode('utf-8', 'replace').strip()


def find_browser():
    if sys.platform != 'win32':
        return None
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        if base:
            for c in (Path(base) / 'Microsoft/Edge/Application/msedge.exe', Path(base) / 'Google/Chrome/Application/chrome.exe'):
                if c.exists():
                    return str(c)
    return shutil.which('msedge') or shutil.which('chrome')


def open_window(url):
    if '--no-browser' in sys.argv:
        return
    exe = find_browser()
    if exe:
        profile = Path(os.environ.get('LOCALAPPDATA', str(ROOT / 'data'))) / 'GrammateiaSxoleiou' / 'window'
        try:
            profile.mkdir(parents=True, exist_ok=True)
            subprocess.Popen([exe, '--app=' + url, '--user-data-dir=' + str(profile), '--no-first-run', '--no-default-browser-check',
                              '--window-size=1400,880', '--disable-features=Translate'], close_fds=True)
            return
        except OSError as ex:
            log('app window failed', repr(ex))
    webbrowser.open(url)


def watchdog(server):
    while True:
        time.sleep(2)
        if BYE[0] and time.time() - BYE[0] > 25 and LAST_SEEN[0] < BYE[0]:
            log('window closed: exiting'); server.shutdown(); return
        # Ο Edge «παγώνει» ένα ελαχιστοποιημένο ή κρυμμένο παράθυρο (εξοικονόμηση ενέργειας) και σταματούν τα μηνύματά του:
        # δεν είναι κλείσιμο. Κλείνουμε μόνο αν δεν άνοιξε ποτέ παράθυρο ή αν δεν φάνηκε τίποτα για 12 ώρες.
        if not SEEN_ANY[0] and time.time() - STARTED > 600:
            log('no window for 10 minutes: exiting'); server.shutdown(); return
        if time.time() - LAST_SEEN[0] > 12 * 3600:
            log('no window for 12 hours: exiting'); server.shutdown(); return


def message_box(text):
    log(text)
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, text, core.APP_NAME, 0x10)
            return
        except Exception:
            pass


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else default


def main():
    urlfile = ROOT / 'data' / 'app.url'
    restarted = '--restarted' in sys.argv
    (ROOT / 'data').mkdir(exist_ok=True)
    handle = open(ROOT / 'data' / 'app.lock', 'a+b'); handle.seek(0); handle.write(b'0'); handle.flush(); handle.seek(0)
    deadline = time.time() + (30 if restarted else 0)
    while True:
        try:
            if sys.platform == 'win32':
                import msvcrt; msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl; fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.time() < deadline:
                time.sleep(0.3); continue
            try:                                   # ήδη ανοικτή: ξαναδείχνουμε το παράθυρό της
                open_window(urlfile.read_text(encoding='utf-8').strip())
            except OSError:
                message_box('Η εφαρμογή είναι ήδη ανοικτή.')
            return
    try:
        core.data_dir()
    except Exception as ex:
        handle.close(); message_box('Ο φάκελος δεδομένων δεν είναι προσβάσιμος:\n' + str(ex)); return
    port = int(arg('--port', 0) or 0)
    for attempt in range(60):
        try:
            server = ThreadingHTTPServer(('127.0.0.1', port), Handler); break
        except OSError:
            if not port or attempt == 59:
                port = 0
                if attempt == 59:
                    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler); break
            time.sleep(0.5)
    url = 'http://127.0.0.1:' + str(server.server_port) + '/'
    try:
        urlfile.write_text(url, encoding='utf-8')
    except OSError:
        pass
    log(core.APP_NAME + ' ' + core.VERSION + ' ' + url + (' (μετά από ενημέρωση)' if restarted else ''))
    if not restarted or server.server_port != int(arg('--port', 0) or 0):
        open_window(url)
    LAST_SEEN[0] = time.time()

    lawshare.LOG = log

    def law_start():
        """Στην εκκίνηση: προεπιλογές από το GitHub και, αν η νομοθεσία έρχεται από σύνδεσμο του grafis, έλεγχος/λήψη της βάσης."""
        try:
            lawshare.refresh_defaults()
            src, kind = nomothesia.source()
            if lawshare.is_share(src):
                lawshare.sync(src)
        except Exception as ex:
            log('law start', repr(ex))

    def housekeeping():
        while True:
            try:
                n = tidy_documents()
                if n:
                    log('documents tidied', n)
            except Exception as ex:
                log('tidy error', repr(ex)[:200])
            try:
                s = core.settings()
                if s['check_updates'] and s['last_update_check'] != core.today():
                    info = updater.check_online()
                    STATE['update'] = info if info and updater.vtuple(info['version']) > updater.vtuple(core.VERSION) else None
                    core.save_settings(last_update_check=core.today())
            except Exception as ex:
                log('update check failed', repr(ex)[:200])
            try:
                p = core.daily_backup()
                if p:
                    log('daily backup', p)
            except Exception as ex:
                log('daily backup error', repr(ex)[:200])
            time.sleep(3600)
    store.GUARD = cloud.guard
    try:
        cloud.check()
    except Exception as ex:
        log('cloud check error', repr(ex)[:200])

    def cloud_beat():                               # ανανέωση του κλειδώματος, ώστε ο άλλος υπολογιστής να ξέρει ότι είμαστε εδώ
        while True:
            time.sleep(cloud.BEAT)
            try:
                if cloud.active() and not cloud.STATE['ro']:
                    cloud.check()
            except Exception as ex:
                log('cloud beat error', repr(ex)[:200])
    threading.Thread(target=cloud_beat, daemon=True).start()
    threading.Thread(target=housekeeping, daemon=True).start()
    threading.Thread(target=law_start, daemon=True).start()
    threading.Thread(target=inbox.poller, kwargs={'allowed': inbox_allowed}, daemon=True).start()   # email του σχολείου, κάθε 10 λεπτά
    if '--stay' not in sys.argv and '--no-browser' not in sys.argv:
        threading.Thread(target=watchdog, args=(server,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        cloud.release()
        try:
            urlfile.unlink()
        except OSError:
            pass
        handle.close()


if __name__ == '__main__':
    main()
