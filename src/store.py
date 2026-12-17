"""Αποθήκευση σε αρχεία JSON, ασφαλής για κοινό φάκελο που τον χρησιμοποιούν δύο υπολογιστές.

Κάθε αλλαγή γίνεται με «ανάγνωση → αλλαγή → εγγραφή» κάτω από σύντομο κλείδωμα αρχείου (<όνομα>.lock),
ώστε δύο υπολογιστές να μη γράψουν ταυτόχρονα ή να μη δώσουν τον ίδιο αριθμό πρωτοκόλλου.
Η εγγραφή είναι ατομική (προσωρινό αρχείο + μετονομασία): ένα αρχείο δεν μένει ποτέ μισογραμμένο.
Δεν χρησιμοποιείται SQLite, γιατί δεν είναι αξιόπιστη σε κοινόχρηστο φάκελο δικτύου."""
import json, os, socket, tempfile, time
from pathlib import Path

LOCK_STALE = 20      # δευτερόλεπτα: κλείδωμα που ξεχάστηκε (π.χ. διακοπή ρεύματος) θεωρείται εγκαταλελειμμένο
LOCK_WAIT = 10       # δευτερόλεπτα αναμονής για το κλείδωμα


class Busy(ValueError):
    pass


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return default
    except ValueError:
        raise ValueError('Το αρχείο «' + Path(path).name + '» είναι κατεστραμμένο. Επαναφέρετε το τελευταίο αντίγραφο ασφαλείας.')


GUARD = None        # έλεγχος πριν από κάθε εγγραφή (π.χ. στοιχεία στο cloud, «μόνο για ανάγνωση»)


def write(path, data):
    if GUARD:
        GUARD(path)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.' + path.stem + '_', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
        for attempt in range(20):            # στα Windows η μετονομασία αποτυγχάνει όσο κάποιος διαβάζει το αρχείο
            try:
                os.replace(tmp, path); break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.1)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Lock:
    """Κλείδωμα αρχείου μεταξύ υπολογιστών (δημιουργία αρχείου με O_EXCL)."""

    def __init__(self, path):
        self.path = Path(str(path) + '.lock')

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        end = time.time() + LOCK_WAIT
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    f.write(socket.gethostname() + ' ' + str(os.getpid()))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > LOCK_STALE:
                        self.path.unlink(); continue
                except OSError:
                    pass
                if time.time() > end:
                    raise Busy('Ο άλλος υπολογιστής αποθηκεύει αυτή τη στιγμή. Δοκιμάστε ξανά σε λίγα δευτερόλεπτα.')
                time.sleep(0.1)

    def __exit__(self, *a):
        try:
            self.path.unlink()
        except OSError:
            pass


def update(path, fn, default):
    """Διαβάζει το τρέχον περιεχόμενο (από τον δίσκο, όχι από μνήμη), εφαρμόζει fn(data) → αποτέλεσμα και γράφει.
    Επιστρέφει (data, αποτέλεσμα του fn)."""
    with Lock(path):
        data = read(path, None)
        if data is None:
            data = default() if callable(default) else json.loads(json.dumps(default))
        result = fn(data)
        write(path, data)
        return data, result


def mtime(path):
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return 0.0
