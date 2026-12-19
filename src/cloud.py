"""Στοιχεία της Γραμματείας σε φάκελο συγχρονισμού (π.χ. grafis.sch.gr), για δουλειά από δύο υπολογιστές.

Ο συγχρονισμός δεν ξέρει ποιος γράφει: αν γράψουν δύο υπολογιστές μαζί, χάνεται η αλλαγή του ενός.
Γι' αυτό γράφει ένας υπολογιστής τη φορά. Όποιος ανοίγει πρώτος γράφει στον φάκελο «grammateia.lock»
(υπολογιστής, χρήστης, ώρα) και τον ανανεώνει κάθε λίγα λεπτά· οι άλλοι ανοίγουν μόνο για ανάγνωση,
μέχρι να κλείσει ή να εγκαταλειφθεί το κλείδωμα. Τα αρχεία «σε διένεξη» του συγχρονισμού εμφανίζονται ως ειδοποίηση."""
import json, os, re, shutil, socket, time
from pathlib import Path, PurePosixPath

import core, store

LOCK_NAME = 'grammateia.lock'
BEAT = 240              # ανανέωση του κλειδώματος (δευτερόλεπτα): αραιά, για να μη φορτώνει τον συγχρονισμό
STALE = 900             # χωρίς ανανέωση για 15΄ (π.χ. ο άλλος υπολογιστής έκλεισε απότομα): θεωρείται εγκαταλελειμμένο
STATE = {'ro': '', 'holder': None, 'checked': 0.0}
# Ενέργειες που γράφουν στα κοινά στοιχεία: απαγορεύονται όσο η εφαρμογή είναι «μόνο για ανάγνωση».
WRITES = {'/api/tpl/shared/source', '/api/tpl/shared/apply', '/api/leaves/save', '/api/leaves/delete', '/api/leaves/template', '/api/leaves/template/delete',
          '/api/programs/save', '/api/programs/delete', '/api/school/save', '/api/students/clear', '/api/students/import',
          '/api/teachers/assign', '/api/teachers/delete', '/api/teachers/import', '/api/teachers/save', '/api/teachers/cases',
          '/api/protocol/add', '/api/protocol/attach', '/api/protocol/cancel', '/api/protocol/clear_out', '/api/protocol/copied',
          '/api/protocol/side', '/api/protocol/start', '/api/transfer/import', '/api/leaves/open',
          '/api/espa/program', '/api/espa/teacher', '/api/espa/mark',
          '/api/olo/cfg', '/api/olo/kid', '/api/olo/quick', '/api/olo/delete', '/api/olo/students', '/api/olo/auto', '/api/olo/import',
          '/api/cal/done', '/api/cal/task', '/api/cal/task/delete', '/api/cal/event', '/api/cal/event/delete', '/api/cal/defaults',
          '/api/students/drop', '/api/reports/save', '/api/reports/delete',
          '/api/olo/update_apply', '/api/inbox/takeover', '/api/sym/delete_act', '/api/sym/delete'}
SKIP = {'antigrafa', 'antigrafa_grafis', 'dokimes', 'eiserxomena', 'updates', 'palia_ekdosi'}
SKIP_FILES = {'settings.json', 'eiserxomena.json', 'app.url', 'app.lock', 'app.log', 'diagnostics.txt', 'mail.key', LOCK_NAME}
CONFLICT = re.compile(r'conflict|διένεξ', re.I)


def me():
    try:
        import getpass
        user = getpass.getuser()
    except Exception:
        user = ''
    return {'pc': socket.gethostname(), 'user': user}


def _mine(d):
    m = me()
    return isinstance(d, dict) and d.get('pc') == m['pc'] and d.get('user') == m['user']


def active():
    return bool(core.cloud_dir()) and not core.test_mode()


def lock_info():
    c = core.cloud_dir()
    if not c:
        return None
    try:
        d = json.loads((c / LOCK_NAME).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    d['stale'] = time.time() - float(d.get('beat') or 0) > STALE
    return d


def _write_lock(since=None):
    c = core.cloud_dir()
    tmp = c / (LOCK_NAME + '.tmp')
    tmp.write_text(json.dumps({**me(), 'since': since or time.time(), 'beat': time.time()}, ensure_ascii=False), encoding='utf-8')
    tmp.replace(c / LOCK_NAME)


def _when(t):
    return time.strftime('%d/%m %H:%M', time.localtime(float(t or 0)))


def check(take=False):
    """Παίρνει ή ανανεώνει το κλείδωμα· αλλιώς η εφαρμογή γίνεται «μόνο για ανάγνωση». Επιστρέφει status()."""
    STATE['checked'] = time.time()
    if not active():
        STATE.update(ro='', holder=None)
        return status()
    c = core.cloud_dir()
    if not c.is_dir():
        STATE.update(ro='Ο φάκελος των στοιχείων (%s) δεν βρέθηκε. Ελέγξτε ότι η εφαρμογή συγχρονισμού του grafis '
                        'είναι εγκατεστημένη και συνδεδεμένη. Μέχρι τότε η Γραμματεία είναι μόνο για ανάγνωση.' % c, holder=None)
        return status()
    cur = lock_info()
    if cur and not cur['stale'] and not _mine(cur) and not take:
        STATE.update(ro='Η Γραμματεία είναι ανοιχτή για επεξεργασία στον υπολογιστή «%s» από %s. '
                        'Εδώ ανοίγει μόνο για ανάγνωση, για να μη χαθούν αλλαγές.' % (cur.get('pc', '?'), _when(cur.get('since'))),
                     holder={'pc': cur.get('pc', ''), 'user': cur.get('user', ''), 'since': _when(cur.get('since'))})
        return status()
    try:
        _write_lock(cur['since'] if cur and _mine(cur) else None)
    except OSError as e:
        STATE.update(ro='Δεν γράφεται ο φάκελος των στοιχείων (%s): %s' % (c, e), holder=None)
        return status()
    STATE.update(ro='', holder=None)
    return status()


def release():
    if active() and _mine(lock_info()):
        try:
            (core.cloud_dir() / LOCK_NAME).unlink()
        except OSError:
            pass


def conflicts():
    c = core.cloud_dir()
    if not active() or not c.is_dir():
        return []
    out = []
    for p in c.rglob('*'):
        if p.is_file() and CONFLICT.search(p.name) and not any(s in p.relative_to(c).parts for s in SKIP):
            out.append(p.relative_to(c).as_posix())
        if len(out) >= 20:
            break
    return sorted(out)


def status():
    return {'dir': str(core.cloud_dir() or ''), 'on': active(), 'ro': STATE['ro'], 'holder': STATE['holder'],
            'conflicts': conflicts() if active() else []}


def guard(path):
    """Τελευταία ασφάλεια: καμία εγγραφή στον φάκελο του cloud όσο είναι «μόνο για ανάγνωση»."""
    c = core.cloud_dir()
    if STATE['ro'] and c and not core.test_mode():
        try:
            Path(path).resolve().relative_to(c.resolve())
        except (ValueError, OSError):
            return
        raise ValueError(STATE['ro'])


def _wanted(rel):
    p = PurePosixPath(rel)
    if not p.parts or p.parts[0] in SKIP or p.name in SKIP_FILES or CONFLICT.search(p.name):
        return False
    if p.parts[0] == 'adeies' and len(p.parts) > 1 and p.parts[1] == 'aitiseis':
        return False
    if p.parts[0] == 'eggrafa' and len(p.parts) > 1 and p.parts[1] == 'adeies':   # αποφάσεις Word: προσωρινές
        return False
    return p.parts[0] in ('protypa', 'eggrafa') or p.suffix.lower() == '.json'


def _has_data(folder):
    return any((Path(folder) / n).is_file() for n in (core.SCHOOL_FILE, core.TEACHERS_FILE))


def setup(path, mode):
    """mode «move»: αντιγράφει τα στοιχεία αυτού του υπολογιστή στον φάκελο (πρώτος υπολογιστής).
    mode «use»: χρησιμοποιεί τα στοιχεία που είναι ήδη στον φάκελο (δεύτερος υπολογιστής)."""
    if core.test_mode():
        raise ValueError('Βγείτε πρώτα από τη δοκιμαστική λειτουργία.')
    folder = Path(str(path or '').strip())
    if not str(path or '').strip() or not folder.is_absolute():
        raise ValueError('Διαλέξτε φάκελο.')
    if not folder.parent.is_dir():
        raise ValueError('Ο φάκελος δεν βρέθηκε: %s' % folder.parent)
    src = core.local_data_dir()
    try:
        folder.resolve().relative_to(src.resolve()); inside = True
    except ValueError:
        inside = False
    if inside:
        raise ValueError('Διαλέξτε φάκελο έξω από τον φάκελο δεδομένων της εφαρμογής.')
    if mode == 'move':
        if _has_data(folder):
            raise ValueError('Ο φάκελος έχει ήδη στοιχεία της Γραμματείας. Αν είναι από τον άλλον υπολογιστή, '
                             'διαλέξτε «Χρήση των στοιχείων που είναι ήδη εκεί».')
        core.daily_backup(force=True)
        folder.mkdir(exist_ok=True)
        n = 0
        for p in sorted(src.rglob('*')):
            rel = p.relative_to(src).as_posix()
            if p.is_file() and _wanted(rel):
                out = folder.joinpath(*PurePosixPath(rel).parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, out); n += 1
    elif mode == 'use':
        if not folder.is_dir() or not _has_data(folder):
            raise ValueError('Ο φάκελος δεν έχει ακόμη στοιχεία της Γραμματείας. Περιμένετε να τελειώσει ο συγχρονισμός, '
                             'ή διαλέξτε «Μεταφορά των στοιχείων εκεί» στον πρώτο υπολογιστή.')
        core.daily_backup(force=True)          # αντίγραφο των τοπικών στοιχείων, πριν πάψουν να χρησιμοποιούνται
        n = 0
    else:
        raise ValueError('Άγνωστη επιλογή.')
    release()
    core.save_settings(cloud_dir=str(folder))
    check()
    return {'files': n, **status()}


def off(copy_back=True):
    """Επιστροφή στον φάκελο του υπολογιστή. Με copy_back, τα τρέχοντα στοιχεία του cloud αντιγράφονται εδώ."""
    c = core.cloud_dir()
    if not c:
        return status()
    n = 0
    if copy_back and c.is_dir() and _has_data(c):
        dst = core.local_data_dir()
        core.daily_backup(force=True)
        for p in sorted(c.rglob('*')):
            rel = p.relative_to(c).as_posix()
            if p.is_file() and _wanted(rel):
                out = dst.joinpath(*PurePosixPath(rel).parts)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, out); n += 1
    release()
    core.save_settings(cloud_dir='')
    STATE.update(ro='', holder=None)
    return {'files': n, **status()}
