"""Μεταφορά των στοιχείων σε άλλον υπολογιστή (π.χ. στο σπίτι), χωρίς τη νομοθεσία.

Εξαγωγή: ένα .zip με όσα έχει και το ημερήσιο αντίγραφο (αρχεία JSON και φάκελος «protypa»).
Δεν μπαίνουν: έγγραφα, αιτήσεις, τα Εισερχόμενα του email, ο κωδικός του email, οι ρυθμίσεις του υπολογιστή,
η βιβλιοθήκη νομοθεσίας. Οι μαθητές μπαίνουν μόνο αν ζητηθεί.
Εισαγωγή: πρώτα αντίγραφο ασφαλείας των τωρινών στοιχείων, μετά αντικατάσταση με όσα έχει το αρχείο."""
import io, json, re, shutil, time, zipfile
from pathlib import Path, PurePosixPath

import core

MANIFEST = 'grammateia_metafora.json'
SKIP_DIRS = {'antigrafa', 'dokimes', 'eggrafa', 'eiserxomena'}
SKIP_FILES = {'eiserxomena.json', 'settings.json'}          # Εισερχόμενα και ρυθμίσεις μένουν στον υπολογιστή τους
STUDENTS = 'mathites.json'
MAX_FILES, MAX_BYTES = 5000, 200_000_000


def _wanted(rel, students):
    """Ποια αρχεία του φακέλου δεδομένων ταξιδεύουν."""
    p = PurePosixPath(rel)
    if not p.parts or p.parts[0] in SKIP_DIRS or p.name in SKIP_FILES or p.name == MANIFEST:
        return False
    if p.name == STUDENTS and len(p.parts) == 1:
        return students
    if p.parts[0] in ('oloimero', 'symmetoxes'):     # παιδιά του ολοήμερου, δηλώσεις συμμετοχής: όπως οι μαθητές
        return students
    if p.parts[0] == 'protypa':
        return True
    return p.suffix.lower() == '.json'


def _counts(read):
    def j(name, key):
        try:
            return len((json.loads(read(name)) or {}).get(key) or [])
        except Exception:
            return 0
    return {'teachers': j(core.TEACHERS_FILE, 'teachers')}


def export(students=False):
    """Επιστρέφει (όνομα αρχείου, bytes)."""
    if core.test_mode():
        raise ValueError('Βγείτε πρώτα από τη δοκιμαστική λειτουργία: η εξαγωγή γίνεται από τα πραγματικά στοιχεία.')
    src = core.data_dir()
    files = sorted(p for p in src.rglob('*') if p.is_file() and _wanted(p.relative_to(src).as_posix(), students))
    school = core.school()
    man = {'app': 'grammateia', 'version': core.VERSION, 'created': core.now(), 'school': school.get('name', ''),
           'students': bool(students), 'files': len(files)}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(MANIFEST, json.dumps(man, ensure_ascii=False, indent=1))
        for p in files:
            z.write(p, p.relative_to(src).as_posix())
    name = 'Grammateia_Metafora_%s.zip' % time.strftime('%Y-%m-%d_%H%M')
    return name, buf.getvalue()


def _open(raw):
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        man = json.loads(z.read(MANIFEST))
    except Exception:
        raise ValueError('Το αρχείο δεν είναι αρχείο μεταφοράς της Γραμματείας.')
    if man.get('app') != 'grammateia':
        raise ValueError('Το αρχείο δεν είναι αρχείο μεταφοράς της Γραμματείας.')
    names = [n for n in z.namelist() if not n.endswith('/') and n != MANIFEST]
    if len(names) > MAX_FILES or sum(i.file_size for i in z.infolist()) > MAX_BYTES:
        raise ValueError('Το αρχείο είναι υπερβολικά μεγάλο.')
    for n in names:
        p = PurePosixPath(n)
        if n.startswith('/') or '\\' in n or ':' in n or '..' in p.parts or not _wanted(n, True):
            raise ValueError('Το αρχείο έχει μη αναμενόμενο περιεχόμενο (%s).' % n[:80])
    return z, man, names


def inspect(raw):
    """Τι έχει το αρχείο, για να το δει ο χρήστης πριν την εισαγωγή."""
    z, man, names = _open(raw)
    leaves = 0
    for n in names:
        if re.fullmatch(r'adeies/\d{4}-\d{4}\.json', n):
            try:
                leaves += len(json.loads(z.read(n)).get('entries') or [])
            except Exception:
                pass
    return {'school': man.get('school', ''), 'created': man.get('created', ''), 'version': man.get('version', ''),
            'students': bool(man.get('students')), 'files': len(names), 'leaves': leaves, **_counts(z.read)}


def apply(raw):
    """Αντικαθιστά τα στοιχεία αυτού του υπολογιστή με του αρχείου. Πριν, κρατά αντίγραφο ασφαλείας."""
    if core.test_mode():
        raise ValueError('Βγείτε πρώτα από τη δοκιμαστική λειτουργία.')
    z, man, names = _open(raw)
    before = core.daily_backup(force=True)
    dst = core.data_dir()
    # ό,τι ταξιδεύει αντικαθίσταται ολόκληρο (και όσα σβήστηκαν στον άλλον υπολογιστή φεύγουν)·
    # οι μαθητές μένουν όπως είναι αν το αρχείο δεν τους έχει.
    for p in sorted(dst.rglob('*'), reverse=True):
        rel = p.relative_to(dst).as_posix()
        if p.is_file() and _wanted(rel, bool(man.get('students'))):
            p.unlink()
    shutil.rmtree(dst / 'protypa', ignore_errors=True)
    for n in names:
        out = dst.joinpath(*PurePosixPath(n).parts)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + '.tmp')
        tmp.write_bytes(z.read(n)); tmp.replace(out)
    return {'ok': True, 'backup': before.name if before else '', 'files': len(names)}
