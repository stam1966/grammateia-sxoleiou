"""Πρόγραμμα Δράσεων, Οδηγός Ημερών, Ημερολόγιο Σχολικής Ζωής και δημοσίευση στην ιστοσελίδα.

Ήταν χωριστή εφαρμογή (Πρόγραμμα Δράσεων Σχολείου)· από την 0.5.0 είναι λειτουργία της Γραμματείας.

Αποθήκευση: δύο αρχεία JSON στον φάκελο δεδομένων, draseis.json (δράσεις, κατηγορίες, οδηγός, σύνδεση με την
ιστοσελίδα) και imerologio_zois.json (καταγραφές). Η λογική των πινάκων δουλεύει σε SQLite στη μνήμη: φορτώνεται
από τα αρχεία, και κάθε αλλαγή γίνεται με «κλείδωμα → φόρτωση αν άλλαξαν → αλλαγή → εγγραφή», ώστε δύο υπολογιστές
στον κοινό φάκελο να μη χάνουν ο ένας τις αλλαγές του άλλου. Αρχείο SQLite δεν μπαίνει ποτέ σε κοινό φάκελο."""
import base64, json, os, re, shutil, sqlite3, sys, tempfile, threading, time
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
import core as app
import store
from . import base, exports, reports, website

HERE = Path(__file__).resolve().parent
FILE, ZOI = 'draseis.json', 'imerologio_zois.json'
KEEP = 40                                   # αντίγραφα πριν από διαγραφές, εισαγωγές και μεταφορές
NETWORK = ('site/connect', 'site/preview', 'site/publish')
NET_LOCK = threading.Lock()
APP_FEATURES = ('check_updates_on_startup',)   # ρυθμίσεις της παλιάς εφαρμογής που δεν έχουν θέση εδώ


# ------------------------------------------------------------------ αποθήκευση
class _Session:
    """Το κλείδωμα της βάσης. Η εξωτερική είσοδος κλειδώνει το αρχείο και φορτώνει ό,τι έγραψε ο άλλος υπολογιστής·
    η έξοδος γράφει αν άλλαξε κάτι. Σε σφάλμα, οι μισές αλλαγές πετιούνται."""

    def __init__(self, db):
        self.db, self.r, self.depth, self.file = db, threading.RLock(), 0, None

    def __enter__(self):
        self.r.acquire()
        if self.depth == 0:
            try:
                if not self.db.reading:
                    self.file = store.Lock(self.db.folder / FILE); self.file.__enter__()
                self.db.sync()
            except BaseException:
                self._unlock(); self.r.release(); raise
        self.depth += 1
        return self

    def __exit__(self, kind, *a):
        self.depth -= 1
        try:
            if self.depth == 0:
                try:
                    if kind is not None or self.db.reading:
                        self.db.forget_changes()
                    else:
                        self.db.flush()
                finally:
                    self._unlock()
        finally:
            self.r.release()

    def _unlock(self):
        if self.file:
            self.file.__exit__(); self.file = None


class JsonDatabase(base.Database):
    def __init__(self, folder):
        self.folder, self.path = Path(folder), str(Path(folder) / FILE)
        self.reading, self.stamp, self.conn, self.mark, self.content = False, None, None, 0, None
        self.lock = _Session(self)
        with self.read():
            pass

    @contextmanager
    def read(self):
        """Μόνο ανάγνωση: χωρίς κλείδωμα αρχείου (δουλεύει και σε φάκελο «μόνο για ανάγνωση»)."""
        with self.lock.r:
            if self.lock.depth:                      # μέσα σε εγγραφή: ισχύει το κλείδωμά της
                yield self; return
            self.reading = True
            try:
                with self.lock:
                    yield self
            finally:
                self.reading = False

    def _stamp(self):
        out = []
        for n in (FILE, ZOI):
            try:
                st = (self.folder / n).stat(); out.append((st.st_mtime_ns, st.st_size))
            except OSError:
                out.append(None)
        return tuple(out)

    def _read(self, name):
        for attempt in range(10):                    # στα Windows αποτυγχάνει τη στιγμή που ο άλλος αντικαθιστά το αρχείο
            try:
                return store.read(self.folder / name, None)
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.1)

    def sync(self):
        st = self._stamp()
        if self.conn is None or st != self.stamp:
            self.load(self._read(FILE), self._read(ZOI)); self.stamp = st

    def load(self, main, zoi):
        conn = sqlite3.connect(':memory:', check_same_thread=False); conn.row_factory = sqlite3.Row
        old, self.conn = self.conn, conn
        try:
            self.init_db()
            if main or zoi:
                main, zoi = main or {}, zoi or {}
                if main:
                    conn.execute('DELETE FROM settings')
                    conn.executemany('INSERT INTO settings(key, value) VALUES(?, ?)', list((main.get('settings') or {}).items()))
                for table, d in (('actions', main), ('life_log', zoi)):
                    cols = [r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)]
                    for r in d.get(table) or []:
                        keys = [k for k in cols if k in r]
                        conn.execute('INSERT INTO %s(%s) VALUES(%s)' % (table, ','.join(keys), ','.join('?' * len(keys))), [r[k] for k in keys])
                    top = conn.execute('SELECT COALESCE(MAX(id), 0) FROM ' + table).fetchone()[0]
                    conn.execute('DELETE FROM sqlite_sequence WHERE name=?', (table,))    # ένας αριθμός δράσης δεν ξαναδίνεται ποτέ
                    conn.execute('INSERT INTO sqlite_sequence(name, seq) VALUES(?, ?)', (table, max(top, int(d.get('seq') or 0))))
                conn.commit(); self.init_db()
        except Exception:
            self.conn = old; conn.close(); raise
        if old:
            old.close()
        self.mark, self.content = conn.total_changes, self.dump()

    def dump(self):
        q = self.conn.execute
        seq = {r[0]: r[1] for r in q('SELECT name, seq FROM sqlite_sequence')}
        rows = lambda t: [dict(r) for r in q('SELECT * FROM %s ORDER BY id' % t)]
        return ({'v': 1, 'seq': seq.get('actions', 0), 'settings': {r[0]: r[1] for r in q('SELECT key, value FROM settings ORDER BY key')}, 'actions': rows('actions')},
                {'v': 1, 'seq': seq.get('life_log', 0), 'life_log': rows('life_log')})

    def flush(self):
        if self.conn.total_changes == self.mark:
            return
        self.conn.commit(); new = self.dump()
        try:
            for i, n in ((1, ZOI), (0, FILE)):
                if new[i] != self.content[i]:
                    store.write(self.folder / n, new[i])
        except Exception:
            self.stamp = None; raise                 # δεν γράφτηκε: η μνήμη ξαναφορτώνεται από τον δίσκο
        self.mark, self.content, self.stamp = self.conn.total_changes, new, self._stamp()

    def forget_changes(self):
        if self.conn is not None and self.conn.total_changes != self.mark:
            self.conn.rollback(); self.stamp = None

    def replace(self, main, zoi):
        """Ολόκληρο νέο περιεχόμενο (μεταφορά από την παλιά εφαρμογή, επαναφορά αντιγράφου)."""
        with self.lock:
            keep = self.content
            self.load(main, zoi); self.mark, self.content = -1, keep

    def school_name(self):
        return ' '.join(str(app.school().get('name') or '').split()) or 'Σχολική μονάδα'

    def features(self):
        return {**super().features(), **{k: False for k in APP_FEATURES}}

    def close(self):
        if self.conn:
            self.conn.close(); self.conn = None


_open = {'db': None, 'unlocked': False}
_guard = threading.Lock()


def db():
    folder = app.data_dir()
    with _guard:
        d = _open['db']
        if d is None or d.folder != folder:
            d = JsonDatabase(folder); _open.update(db=d, unlocked=False)
        return d


# ------------------------------------------------------------------ αντίγραφα πριν από μεγάλες αλλαγές
REASONS = {'delete': 'πριν από διαγραφή', 'import': 'πριν από εισαγωγή από αρχείο', 'metafora': 'πριν από μεταφορά', 'epanafora': 'πριν από επαναφορά', 'diatyposi': 'πριν από νέα διατύπωση'}


def _snapdir():
    return app.backup_dir() / 'draseis'


def snapshot(d, reason):
    if app.test_mode():
        return ''
    main, zoi = d.dump()
    if not main['actions'] and not zoi['life_log']:
        return ''
    folder = _snapdir(); folder.mkdir(parents=True, exist_ok=True)
    p = folder / ('draseis_%s_%s.json' % (time.strftime('%Y%m%d_%H%M%S'), reason)); n = 1
    while p.exists():
        n += 1; p = folder / ('draseis_%s_%s_%d.json' % (time.strftime('%Y%m%d_%H%M%S'), reason, n))
    store.write(p, {'main': main, 'zoi': zoi})
    for old in sorted(folder.glob('draseis_*.json'))[:-KEEP]:
        try:
            old.unlink()
        except OSError:
            pass
    return p.name


def a_backup_list(r, c):
    out = []
    for p in sorted(_snapdir().glob('draseis_*.json'), reverse=True) if _snapdir().exists() else []:
        m = re.match(r'draseis_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)\d\d_([a-z]+)', p.name)
        if m:
            out.append({'name': p.name, 'when': '%s/%s/%s %s:%s' % (m[3], m[2], m[1], m[4], m[5]), 'kind': REASONS.get(m[6], m[6])})
    return {'backups': out}


def a_backup_restore(r, c):
    name = str(r.get('name') or '')
    if not re.fullmatch(r'draseis_[0-9_]+[a-z]+(_\d+)?\.json', name) or not (_snapdir() / name).is_file():
        raise ValueError('Το αντίγραφο δεν βρέθηκε.')
    b = store.read(_snapdir() / name)
    with c.db.lock:
        snapshot(c.db, 'epanafora'); c.db.replace(b['main'], b['zoi'])
        return _counts(c.db)


def _counts(d):
    main, zoi = d.dump()
    return {'actions': len(main['actions']), 'zoi': len(zoi['life_log'])}


# ------------------------------------------------------------------ μεταφορά από την παλιά εφαρμογή (μόνο ανάγνωση εκεί)
def _documents():
    if sys.platform == 'win32':
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / 'Documents'


def old_database():
    """Η βάση του «Πρόγραμμα Δράσεων Σχολείου» σε αυτόν τον υπολογιστή, ή None."""
    roots = [os.environ.get('PDS_DATA_DIR')]
    local = os.environ.get('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')
    mdir = Path(os.environ.get('PDS_MACHINE_DIR') or Path(local) / 'ProgrammaDraseon')
    try:
        roots.append(json.loads((mdir / 'config.json').read_text(encoding='utf-8')).get('data_dir'))
    except (OSError, ValueError, AttributeError):
        pass
    roots.append(_documents() / 'Πρόγραμμα Δράσεων Σχολείου')
    for r in roots:
        try:
            if r and (Path(r) / 'data' / base.DB_NAME).is_file():
                return Path(r) / 'data' / base.DB_NAME
        except OSError:
            continue
    return None


PENDING = {}


def _read_old(raw=None, path=None):
    """Διαβάζει ένα αντίγραφο της παλιάς βάσης. Το αρχικό αρχείο δεν ανοίγει καν για εγγραφή."""
    tmp = Path(tempfile.mkdtemp(prefix='draseis_')); f = tmp / base.DB_NAME
    try:
        if raw is not None:
            f.write_bytes(raw)
        else:
            shutil.copy2(path, f)
            j = Path(str(path) + '-journal')          # η παλιά εφαρμογή ήταν ανοιχτή ή έκλεισε απότομα
            if j.is_file():
                shutil.copy2(j, str(f) + '-journal')
        if not base.is_valid_database(f):
            raise ValueError('Το αρχείο δεν είναι βάση του «Πρόγραμμα Δράσεων Σχολείου» (school_actions.db ή αντίγραφό της).')
        con = sqlite3.connect(str(f)); before = [con.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0] if con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone() else 0 for t in ('actions', 'life_log')]; con.close()
        old = base.Database(f)
        try:
            main, zoi = JsonDatabase.dump(old)
        finally:
            old.close()
        if [len(main['actions']), len(zoi['life_log'])] != before:
            raise ValueError('Η ανάγνωση δεν ήταν πλήρης. Κλείστε την παλιά εφαρμογή και δοκιμάστε ξανά.')
        return main, zoi
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def a_old_find(r, c):
    p = old_database()
    return {'path': str(p) if p else '', **_counts(c.db)}


def a_old_preview(r, c):
    if r.get('data'):
        main, zoi = _read_old(raw=base64.b64decode(r['data'])); src = str(r.get('name') or 'αρχείο')
    else:
        p = old_database()
        if not p:
            raise ValueError('Δεν βρέθηκε το Πρόγραμμα Δράσεων σε αυτόν τον υπολογιστή. Διαλέξτε το αρχείο του.')
        main, zoi = _read_old(path=p); src = str(p)
    PENDING.clear(); PENDING.update(id=str(time.time_ns()), main=main, zoi=zoi)
    years = {}
    for a in main['actions']:
        years[a['school_year']] = years.get(a['school_year'], 0) + 1
    last = max([a['updated_at'] for a in main['actions']] + [z['updated_at'] for z in zoi['life_log']] + [''])
    s = main['settings']
    return {'id': PENDING['id'], 'source': src, 'actions': len(main['actions']), 'zoi': len(zoi['life_log']), 'last': last[:16].replace('T', ' '),
            'years': [{'year': y, 'n': n} for y, n in sorted(years.items())], 'site': bool(s.get('site_url') and s.get('site_key')),
            'password': bool(s.get('life_log_password_hash')), 'school': s.get('school_name') or '', 'here': _counts(c.db)}


def a_old_import(r, c):
    if not PENDING or r.get('id') != PENDING['id']:
        raise ValueError('Κάντε πρώτα την προεπισκόπηση της μεταφοράς.')
    main, zoi = PENDING['main'], PENDING['zoi']
    want = [len(main['actions']), len(zoi['life_log'])]
    with c.db.lock:
        snapshot(c.db, 'metafora')
        c.db.replace(main, zoi)
        c.db.set_setting('metafora', time.strftime('%Y-%m-%d %H:%M'))
    with c.db.read():                                # έλεγχος: ό,τι γράφτηκε στον δίσκο είναι ίδιο με ό,τι διαβάστηκε
        c.db.stamp = None; c.db.sync(); got = c.db.dump()
        same = lambda t, a, b: [{k: x[k] for k in x if k != 'updated_at'} for x in a[t]] == [{k: x[k] for k in x if k != 'updated_at'} for x in b[t]]
        if [len(got[0]['actions']), len(got[1]['life_log'])] != want or not same('actions', got[0], main) or not same('life_log', got[1], zoi):
            raise ValueError('Η μεταφορά δεν επιβεβαιώθηκε. Επαναφέρετε το προηγούμενο αντίγραφο και δοκιμάστε ξανά. Τα στοιχεία της παλιάς εφαρμογής δεν άλλαξαν.')
    PENDING.clear(); _open['unlocked'] = False
    return {'actions': want[0], 'zoi': want[1]}


# ------------------------------------------------------------------ κατάσταση
class Ctx:
    def __init__(self, may):
        self.may, self.db = may, db()


def lifelog_status(d):
    return {'protected': d.lifelog_protected(), 'has_password': d.lifelog_has_password(), 'unlocked': _open['unlocked']}


def _guarded(c):
    s = lifelog_status(c.db)
    if s['protected'] and not s['unlocked']:
        raise PermissionError('Το Ημερολόγιο Σχολικής Ζωής είναι κλειδωμένο.')


def site_state(c):
    """Χωρίς τη λειτουργία «Ιστοσελίδα» δεν φαίνεται τίποτα σχετικό· το κλειδί της σύνδεσης δεν φεύγει ποτέ προς την οθόνη."""
    return website.status(c.db) if c.may.get('site_on') else {'connected': False, 'pending': 0, 'items': {}}


def a_state(r, c):
    d = c.db; f = d.features()
    if not c.may.get('site_on'):
        f['enable_website_export'] = False
    return {'version': base.VERSION, 'today': date.today().isoformat(), 'school_name': d.school_name(), 'school_years': d.school_years(),
            'current_school_year': d.current_school_year(), 'categories': d.categories(), 'category_config': d.category_config(),
            'icon_choices': base.CATEGORY_ICON_CHOICES, 'palette': base.CATEGORY_COLORS, 'statuses': base.STATUSES, 'flags': base.CALENDAR_FLAGS,
            'lifelog_flags': base.LIFELOG_FLAGS, 'features': f, 'report_types': reports.REPORT_TYPES, 'default_category': base.DEFAULT_ACTION_CATEGORY,
            'lifelog': lifelog_status(d), 'site': site_state(c), 'may': c.may, 'moved': d.get_setting('metafora')}


def brief(may):
    """Για την Αρχική και το μενού της Γραμματείας."""
    c = Ctx(may)
    with c.db.read():
        D = c.db.dashboard(); today = date.today().isoformat(); end = (date.today() + timedelta(days=14)).isoformat()
        soon = [r for r in c.db.list_actions({'upcoming': True, 'date_to': end})]
        keep = ('id', 'action_date', 'title', 'start_time', 'class_group', 'location', 'category')
        return {'total': D['total'], 'overdue': D['overdue'], 'zoi_pending': D['lifelog_pending'] if may.get('zoi') == 'edit' else 0,
                'site_pending': site_state(c)['pending'] if may.get('site') == 'edit' else 0, 'today': today,
                'soon': [{k: r[k] for k in keep} for r in soon] if may.get('draseis') != 'off' else []}


def a_brief(r, c):
    return brief(c.may)


# ------------------------------------------------------------------ δράσεις, οδηγός, αρχεία
def _b64(data):
    return base64.b64encode(data).decode('ascii')


def _safe(c, reason, feature=None):
    return snapshot(c.db, reason) if not feature or c.db.get_bool(feature, True) else ''


def a_actions_list(r, c):
    return {'rows': c.db.list_actions(r.get('filters') or {}), 'total': len(c.db.list_actions())}


def a_actions_save(r, c):
    aid = c.db.save_action(r.get('action') or {})
    return {'id': aid, 'action': c.db.get_action(aid)}


def a_actions_delete(r, c):
    ids = [int(i) for i in r.get('ids') or []]
    if not ids:
        raise ValueError('Δεν επιλέχθηκαν δράσεις.')
    rows = c.db.list_actions({'ids': ids}); _safe(c, 'delete', 'auto_backup_before_delete')
    return {'deleted': c.db.delete_actions(ids), 'rows': rows}


def a_actions_undelete(r, c):
    return {'restored': c.db.restore_actions(r.get('rows') or [])}


def a_actions_bulk(r, c):
    return c.db.bulk_update(r.get('ids') or [], r.get('status'), r.get('calendar_flag'), r.get('lifelog_flag'), r.get('web_flag'))


def a_guide_list(r, c):
    d = c.db; sy = r.get('school_year') or d.current_school_year(); cat = r.get('category') or 'Όλες'; cfg = d.category_config(); out = []
    for it in d.guide_items():
        if cat != 'Όλες' and it['category'] != cat:
            continue
        iso = base.guide_item_iso_date(it, sy)
        out.append({**it, 'date': iso, 'exists': d.action_exists(iso, it['title']), 'internal': base.is_internal(it['category'], cfg),
                    'milestone': base.is_academic_milestone(it['category'], it['title']), 'icon': base.category_icon(it['category'], cfg)})
    return {'items': out, 'school_year': sy}


def a_guide_save(r, c):
    c.db.save_guide_item(r.get('item') or {}, r.get('original')); return {}


def a_guide_delete(r, c):
    c.db.delete_guide_item(r['item']); return {}


def a_guide_reset(r, c):
    c.db.reset_guide(); return {}


def a_guide_create(r, c):
    """Δημιουργία δράσεων από επιλεγμένες ημέρες του Οδηγού (παραλείπει όσες υπάρχουν ήδη)."""
    d = c.db; sy = r.get('school_year') or d.current_school_year(); created = skipped = 0
    for it in r.get('items') or []:
        it = base.clean_guide_item(it); iso = base.guide_item_iso_date(it, sy)
        if d.action_exists(iso, it['title']):
            skipped += 1; continue
        d.ensure_category(it['category'])
        d.save_action({'action_date': iso, 'title': it['title'], 'category': it['category'], 'description': it['description'], 'status': 'Προγραμματισμένη'})
        created += 1
    return {'created': created, 'skipped': skipped}


def _plan(r, c):
    raw = base64.b64decode(r.get('data') or '')
    rows = exports.read_import(r.get('name') or '', raw) if raw else []
    if not rows:
        raise ValueError('Το αρχείο δεν περιέχει εγγραφές.')
    return exports.plan_import(c.db, rows)


def a_import_preview(r, c):
    p = _plan(r, c)
    return {'count': len(p['records']), 'records': p['records'][:300], 'errors': p['errors'], 'duplicates': p['duplicates'], 'warnings': p['warnings']}


def a_import_apply(r, c):
    p = _plan(r, c)
    if not p['records']:
        raise ValueError('Δεν υπάρχουν νέες έγκυρες εγγραφές για εισαγωγή.')
    _safe(c, 'import', 'auto_backup_before_import')
    return {'imported': c.db.insert_many(p['records']), 'duplicates': len(p['duplicates']), 'errors': p['errors']}


def a_template(r, c):
    n = 'ypodeigma_eisagogis_draseon.xlsx'
    return {'data': _b64((HERE / n).read_bytes()), 'filename': n, 'mime': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}


def a_export(r, c):
    if r.get('kind') == 'website' and not c.may.get('site_on'):
        raise ValueError('Η δημοσίευση στην ιστοσελίδα είναι κλειστή (Ρυθμίσεις → Λειτουργίες).')
    res = exports.export(c.db, r.get('kind'), c.db.list_actions(r.get('filters') or {}), only_new=bool(r.get('only_new')))
    res['data'] = _b64(res['data']); return res


def a_report(r, c):
    return reports.actions_report(c.db, r.get('options') or {}, toolbar=bool(r.get('toolbar')))


def a_settings_save(r, c):
    if r.get('current_school_year'):
        c.db.set_current_school_year(r['current_school_year'])
    if isinstance(r.get('features'), dict):
        c.db.set_features({k: v for k, v in r['features'].items() if k not in APP_FEATURES})
    return a_state(r, c)


def a_years_add(r, c):
    c.db.add_school_year(r.get('year', ''))
    if r.get('make_current'):
        c.db.set_current_school_year(r['year'])
    return a_state(r, c)


def a_categories_save(r, c):
    cats = [x for x in (r.get('categories') or []) if (x or '').strip()]
    if len({x.strip() for x in cats}) != len(cats):
        raise ValueError('Υπάρχουν δύο κατηγορίες με το ίδιο όνομα.')
    c.db.save_categories(cats, r.get('config') or {}, r.get('renames') or {})
    return a_state(r, c)


# ------------------------------------------------------------------ Ημερολόγιο Σχολικής Ζωής
FAILS = {'n': 0, 'until': 0.0}


def a_ll_status(r, c):
    return lifelog_status(c.db)


def a_ll_setup(r, c):
    if c.db.lifelog_has_password() and not _open['unlocked']:
        raise PermissionError('Έχει ήδη οριστεί κωδικός.')
    if (r.get('password') or '') != (r.get('confirm') or ''):
        raise ValueError('Οι δύο κωδικοί δεν συμφωνούν.')
    c.db.lifelog_set_password(r.get('password') or ''); _open['unlocked'] = True
    return lifelog_status(c.db)


def a_ll_unlock(r, c):
    if time.time() < FAILS['until']:
        raise PermissionError('Πολλές λανθασμένες προσπάθειες. Δοκιμάστε ξανά σε λίγα δευτερόλεπτα.')
    if not c.db.lifelog_check(r.get('password') or ''):
        FAILS['n'] += 1
        if FAILS['n'] >= 5:
            FAILS.update(n=0, until=time.time() + 30)
        raise PermissionError('Λανθασμένος κωδικός πρόσβασης.')
    FAILS['n'] = 0; _open['unlocked'] = True
    return lifelog_status(c.db)


def a_ll_lock(r, c):
    _open['unlocked'] = False
    return lifelog_status(c.db)


def _range(r):
    """Περίοδος από τα πεδία από/έως ή, αν λείπουν, από το σχολικό έτος."""
    f, t, sy = r.get('date_from') or '', r.get('date_to') or '', r.get('school_year') or ''
    if not f and not t and base.valid_school_year_label(sy):
        a, b = base.school_year_bounds(sy); f, t = a.isoformat(), (b - timedelta(days=1)).isoformat()
    return f, t


def a_ll_list(r, c):
    f, t = _range(r)
    return {'rows': c.db.lifelog_list(r.get('search') or '', f, t), 'years': c.db.lifelog_years()}


def a_ll_import_preview(r, c):
    p = exports.plan_lifelog_import(c.db, r.get('name') or '', base64.b64decode(r.get('data') or '')); p['records'] = p['records'][:400]
    return p


def a_ll_import_apply(r, c):
    p = exports.plan_lifelog_import(c.db, r.get('name') or '', base64.b64decode(r.get('data') or ''))
    if not p['records']:
        raise ValueError('Δεν υπάρχουν νέες καταγραφές για εισαγωγή.')
    _safe(c, 'import', 'auto_backup_before_import')
    return {'imported': c.db.lifelog_insert_many(p['records']), 'duplicates': p['duplicates'], 'years': p['years']}


def a_ll_delete(r, c):
    ids = {int(i) for i in r.get('ids') or []}; rows = [x for x in c.db.lifelog_list() if x['id'] in ids]
    c.db.lifelog_delete(ids); return {'rows': rows}


def a_ll_draft(r, c):
    a = c.db.get_action(int(r.get('id') or 0))
    if not a:
        raise ValueError('Η δράση δεν βρέθηκε.')
    return {'text': c.db.lifelog_text(a), 'date': a['action_date']}


def a_ll_reword(r, c):
    if r.get('ids') is None:
        return {'items': c.db.lifelog_reword()}
    _safe(c, 'diatyposi')
    return {'count': len(c.db.lifelog_reword(r['ids']))}


def a_ll_report(r, c):
    f, t = _range(r); rows = c.db.lifelog_list(r.get('search') or '', f, t); sub = []
    if not r.get('date_from') and not r.get('date_to') and base.valid_school_year_label(r.get('school_year') or ''):
        sub.append('Σχολικό έτος: ' + r['school_year'])
    elif f or t:
        sub.append('Περίοδος: ' + (base.iso_to_display(f) or '…') + ' έως ' + (base.iso_to_display(t) or '…'))
    if r.get('search'):
        sub.append('Αναζήτηση: «%s»' % r['search'])
    return reports.lifelog_report(c.db, rows, ' • '.join(sub), toolbar=bool(r.get('toolbar')))


def a_ll_settings(r, c):
    protect, new = bool(r.get('protected', True)), r.get('new_password') or ''
    if new:
        if new != (r.get('confirm') or ''):
            raise ValueError('Οι δύο κωδικοί δεν συμφωνούν.')
        c.db.lifelog_set_password(new)
    if protect and not c.db.lifelog_has_password():
        raise ValueError('Ορίστε κωδικό πρόσβασης για να ενεργοποιηθεί η προστασία.')
    c.db.set_bool('life_log_protection_enabled', protect)
    return lifelog_status(c.db)


# ------------------------------------------------------------------ ιστοσελίδα
def a_site_connect(r, c):
    website.connect(c.db, r.get('code', '')); return a_state(r, c)


def a_site_disconnect(r, c):
    website.disconnect(c.db); return a_state(r, c)


# ------------------------------------------------------------------ ενέργειες (True: μόνο ανάγνωση)
ACTIONS = {
    'state': (a_state, 1), 'brief': (a_brief, 1),
    'actions/list': (a_actions_list, 1), 'actions/save': (a_actions_save, 0), 'actions/delete': (a_actions_delete, 0), 'actions/undelete': (a_actions_undelete, 0), 'actions/bulk': (a_actions_bulk, 0),
    'guide/list': (a_guide_list, 1), 'guide/save': (a_guide_save, 0), 'guide/delete': (a_guide_delete, 0), 'guide/reset': (a_guide_reset, 0), 'guide/create': (a_guide_create, 0),
    'import/preview': (a_import_preview, 1), 'import/apply': (a_import_apply, 0), 'template': (a_template, 1), 'export': (a_export, 1), 'report': (a_report, 1),
    'settings/save': (a_settings_save, 0), 'years/add': (a_years_add, 0), 'categories/save': (a_categories_save, 0),
    'backup/list': (a_backup_list, 1), 'backup/restore': (a_backup_restore, 0),
    'old/find': (a_old_find, 1), 'old/preview': (a_old_preview, 1), 'old/import': (a_old_import, None),
    'site/status': (lambda r, c: site_state(c), 1), 'site/connect': (a_site_connect, None), 'site/disconnect': (a_site_disconnect, 0),
    'site/preview': (lambda r, c: website.preview(c.db), None), 'site/publish': (lambda r, c: website.publish(c.db, r.get('digest', ''), r.get('skip') or []), None),
    'lifelog/status': (a_ll_status, 1), 'lifelog/setup': (a_ll_setup, 0), 'lifelog/unlock': (a_ll_unlock, 1), 'lifelog/lock': (a_ll_lock, 1),
    'lifelog/list': (a_ll_list, 1), 'lifelog/save': (lambda r, c: {'id': c.db.lifelog_save(r.get('entry') or {})}, 0), 'lifelog/delete': (a_ll_delete, 0),
    'lifelog/undelete': (lambda r, c: {'restored': c.db.lifelog_restore(r.get('rows') or [])}, 0),
    'lifelog/import/preview': (a_ll_import_preview, 1), 'lifelog/import/apply': (a_ll_import_apply, 0),
    'lifelog/suggest': (lambda r, c: c.db.lifelog_suggest(r.get('date') or '', r.get('search') or ''), 1),
    'lifelog/phrases': (lambda r, c: c.db.lifelog_phrases(), 1), 'lifelog/phrases/save': (lambda r, c: c.db.set_lifelog_phrases(r.get('items') or []), 0),
    'lifelog/phrases/reset': (lambda r, c: c.db.reset_lifelog_phrases(), 0),
    'lifelog/transfer': (lambda r, c: c.db.lifelog_transfer(r.get('ids') if r.get('ids') is not None else None), 0),
    'lifelog/draft': (a_ll_draft, 1), 'lifelog/reword': (a_ll_reword, 0), 'lifelog/report': (a_ll_report, 1), 'lifelog/settings': (a_ll_settings, 0),
}
OPEN_LL = ('lifelog/status', 'lifelog/setup', 'lifelog/unlock', 'lifelog/lock', 'lifelog/phrases')      # δουλεύουν και κλειδωμένο


def handle(name, req, may):
    """Μία ενέργεια της σελίδας. may: δικαιώματα ανά λειτουργία· ο έλεγχος πρόσβασης έγινε ήδη στο access.py."""
    if name not in ACTIONS:
        raise ValueError('Άγνωστη ενέργεια.')
    fn, ro = ACTIONS[name]; c = Ctx(may)
    if ro is None:                                   # κλειδώνει μόνο του, όσο χρειάζεται (π.χ. σύνδεση με την ιστοσελίδα)
        with NET_LOCK:
            return fn(req, c)
    with (c.db.read() if ro else c.db.lock):
        if name.startswith('lifelog/') and name not in OPEN_LL:
            _guarded(c)
        return fn(req, c)
