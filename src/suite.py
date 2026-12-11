"""Σουίτα «Σχολικές Εφαρμογές» από την πλευρά της «Γραμματεία Σχολείου».

Ίδιες ρυθμίσεις υπολογιστή με Ωρολόγιο και Εφημερίες: %APPDATA%\\SchoolApps\\suite.json
  {"root": "<φάκελος σουίτας ή κενό>", "role": "director"|"deputy", "confirmed": true|false, "theme", "scale"}
Φάκελος σουίτας (π.χ. κοινόχρηστος):
  Γραμματεία\\                  τα δεδομένα της Γραμματείας (πρωτόκολλο, σχολείο, εκπαιδευτικοί, έγγραφα)
  Κοινά\\suite.json             PIN της Διεύθυνσης (hash)
  Κοινά\\orologio.json          εκπαιδευτικοί από το Ωρολόγιο (μόνο ανάγνωση εδώ)
Χωρίς φάκελο σουίτας τα δεδομένα μένουν στο data\\ της εφαρμογής."""
import json, os, socket, time, hashlib, secrets, tempfile, getpass
from pathlib import Path

APP_DIR, EF_DIR, COMMON = 'Γραμματεία', 'Εφημερίες', 'Κοινά'
ORO_DIR = 'Ωρολόγιο'
ROLES = {'director': 'Διεύθυνση', 'deputy': 'Υποδιευθυντής'}
STALE = 150          # δευτερόλεπτα χωρίς «σήμα ζωής» → το κλείδωμα θεωρείται εγκαταλελειμμένο


def config_path():
    if os.environ.get('SCHOOLAPPS_CONFIG'):
        return Path(os.environ['SCHOOLAPPS_CONFIG'])
    base = os.environ.get('APPDATA') or str(Path.home() / '.config')
    return Path(base) / 'SchoolApps' / 'suite.json'


def _read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except Exception:
        return default


def _write(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def machine():
    c = _read(config_path(), {})
    if not isinstance(c, dict):
        c = {}
    role = c.get('role') if c.get('role') in ROLES else 'director'
    return {'root': str(c.get('root') or ''), 'role': role, 'confirmed': bool(c.get('confirmed', role == 'deputy'))}


THEMES = ('light', 'dark', 'auto')


def theme():
    """Εμφάνιση (φωτεινή/σκοτεινή/αυτόματη), κοινή για Ωρολόγιο και Εφημερίες σε αυτόν τον υπολογιστή."""
    v = _read(config_path(), {})
    v = v.get('theme') if isinstance(v, dict) else ''
    return v if v in THEMES else 'light'


SCALES = ('normal', 'large')


def scale():
    """Μέγεθος γραμμάτων (κανονικό/μεγάλο), κοινό για Ωρολόγιο και Εφημερίες."""
    v = _read(config_path(), {})
    v = v.get('scale') if isinstance(v, dict) else ''
    return v if v in SCALES else 'normal'


def set_scale(value):
    if value not in SCALES:
        raise ValueError('Άγνωστο μέγεθος γραμμάτων.')
    cur = _read(config_path(), {})
    cur = cur if isinstance(cur, dict) else {}
    cur['scale'] = value
    _write(config_path(), cur)
    return value


def set_theme(value):
    if value not in THEMES:
        raise ValueError('Άγνωστη εμφάνιση.')
    cur = _read(config_path(), {})
    cur = cur if isinstance(cur, dict) else {}
    cur['theme'] = value
    _write(config_path(), cur)
    return value


def save_machine(c):
    cur = _read(config_path(), {})
    cur = cur if isinstance(cur, dict) else {}
    cur.update({k: c[k] for k in ('root', 'role', 'confirmed') if k in c})
    _write(config_path(), cur)
    return machine()


def shared():
    return bool(machine()['root'])


def data_dir(app_root):
    """Φάκελος δεδομένων της Γραμματείας."""
    r = machine()['root']
    return Path(r) / APP_DIR if r else Path(app_root) / 'data'


def common_dir():
    r = machine()['root']
    return Path(r) / COMMON if r else config_path().parent / COMMON


def effective_role():
    """Ρόλος που ισχύει: σε κοινή χρήση, «Διεύθυνση» μόνο αφού επιβεβαιωθεί με το PIN· αλλιώς πάντα Διεύθυνση."""
    m = machine()
    if not m['root']:
        return 'director'
    return 'director' if m['role'] == 'director' and m['confirmed'] else 'deputy'


# ---------- PIN της Διεύθυνσης (στο Κοινά\suite.json, ώστε να ισχύει σε όλους τους υπολογιστές) ----------
def _school_file():
    return common_dir() / 'suite.json'


def has_pin():
    return bool(_read(_school_file(), {}).get('pin'))


def _hash(pin, salt):
    return hashlib.pbkdf2_hmac('sha256', str(pin).encode('utf-8'), bytes.fromhex(salt), 120000).hex()


def set_pin(new, old=None):
    new = str(new or '').strip()
    if not (4 <= len(new) <= 12 and new.isdigit()):
        raise ValueError('Το PIN πρέπει να έχει 4 έως 12 ψηφία.')
    if has_pin() and not check_pin(old):
        raise ValueError('Λάθος τρέχον PIN.')
    d = _read(_school_file(), {}); salt = secrets.token_hex(16)
    d.update(pin={'salt': salt, 'hash': _hash(new, salt)}, pin_changed=time.strftime('%Y-%m-%d %H:%M'))
    _write(_school_file(), d)


def check_pin(pin):
    d = _read(_school_file(), {}).get('pin') or {}
    if not d.get('salt'):
        return False
    return secrets.compare_digest(_hash(str(pin or '').strip(), d['salt']), d.get('hash', ''))


def set_role(role, pin=None):
    """Αλλαγή ρόλου του υπολογιστή. Για «Διεύθυνση» χρειάζεται το PIN (ή ορισμός PIN αν δεν υπάρχει)."""
    if role not in ROLES:
        raise ValueError('Άγνωστος ρόλος.')
    if role == 'director':
        if not has_pin():
            set_pin(pin)
        elif not check_pin(pin):
            raise ValueError('Λάθος PIN.')
    elif machine()['role'] == 'director' and has_pin() and not check_pin(pin):
        raise ValueError('Για αλλαγή ρόλου χρειάζεται το PIN της Διεύθυνσης.')
    return save_machine({'role': role, 'confirmed': True})


# ---------- Κλείδωμα του βασικού προγράμματος (ένας υπολογιστής αλλάζει το πρόγραμμα τη φορά) ----------
def me():
    try:
        user = getpass.getuser()
    except Exception:
        user = ''
    return {'pc': socket.gethostname(), 'user': user, 'pid': os.getpid()}


def _same(a, b):
    return a.get('pc') == b.get('pc') and a.get('pid') == b.get('pid')


def lock_info(folder):
    d = _read(Path(folder) / 'editor.lock', None)
    if not isinstance(d, dict):
        return None
    d['stale'] = time.time() - float(d.get('beat') or 0) > STALE
    return d


def acquire(folder, force=False):
    """Παίρνει (ή ανανεώνει) το κλείδωμα. Επιστρέφει (True, None) ή (False, πληροφορίες κατόχου)."""
    cur = lock_info(folder); mine = me()
    if cur and not cur['stale'] and not _same(cur, mine) and not force:
        return False, cur
    since = cur['since'] if cur and _same(cur, mine) else time.time()
    _write(Path(folder) / 'editor.lock', {**mine, 'since': since, 'beat': time.time()})
    again = lock_info(folder)   # δύο υπολογιστές ταυτόχρονα: κερδίζει όποιος γράφτηκε τελευταίος
    return (True, None) if again and _same(again, mine) else (False, again)


def release(folder):
    cur = lock_info(folder)
    if cur and _same(cur, me()):
        try:
            (Path(folder) / 'editor.lock').unlink()
        except OSError:
            pass


def mtime(path):
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return 0.0


def cloud_folder(path):
    """Φάκελος που συγχρονίζεται από OneDrive / Google Drive / Dropbox (προειδοποίηση)."""
    s = str(path).lower()
    for k in ('onedrive', 'google drive', 'googledrive', 'dropbox', 'icloud'):
        if k in s:
            return k
    for env in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        v = os.environ.get(env)
        if v and s.startswith(v.lower()):
            return 'onedrive'
    return ''


def efimeries_exe():
    """Το «Εφημερίες Εκπαιδευτικών» αν είναι εγκατεστημένο σε αυτόν τον υπολογιστή (για μετάβαση από τη μία εφαρμογή στην άλλη)."""
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local')) / 'Programs' / 'EfimeriesEkpaideftikon'
    for n in ('EfimeriesPortable_x64.exe', 'EfimeriesPortable_x86.exe'):
        if (base / n).exists():
            return base / n
    return None


def _programs():
    return Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local')) / 'Programs'


def orologio_cmd():
    """Εντολή εκκίνησης του «Ωρολόγιο Σχολείου», αν είναι εγκατεστημένο σε αυτόν τον υπολογιστή."""
    base = _programs() / 'OrologioDimotikou'
    exe, srv = base / 'runtime' / 'pythonw.exe', base / 'src' / 'server.py'
    return ([str(exe), '-X', 'utf8', str(srv)], base) if exe.exists() and srv.exists() else None


def siblings():
    """Ποιες άλλες εφαρμογές της σουίτας υπάρχουν σε αυτόν τον υπολογιστή."""
    return {'orologio': bool(orologio_cmd()), 'efimeries': bool(efimeries_exe())}


def refresh_launcher(app_root, programs=None):
    """Ενημερώνει το παράθυρο επιλογής «Σχολικές Εφαρμογές» (αν είναι εγκατεστημένο) με το launcher.ps1
    της τρέχουσας έκδοσης, ώστε να ενημερώνεται και με την ενημέρωση μέσα από την εφαρμογή. → True αν άλλαξε."""
    try:
        src = Path(app_root) / 'src' / 'launcher.ps1'
        base = Path(programs) if programs else Path(os.environ.get('LOCALAPPDATA') or (Path.home() / 'AppData' / 'Local')) / 'Programs'
        dst = base / 'SchoolApps' / 'launcher.ps1'
        if not src.exists() or not dst.parent.is_dir():
            return False
        new = src.read_bytes()
        if dst.exists() and dst.read_bytes() == new:
            return False
        tmp = dst.with_name('launcher.ps1.tmp')
        tmp.write_bytes(new)
        os.replace(tmp, dst)
        return True
    except OSError:
        return False


# ---------- Κοινή χρήση στο δίκτυο (διαδρομή για τον 2ο υπολογιστή) ----------
SHARE_NAME = 'SxolikesEfarmoges'
_NO_WINDOW = 0x08000000


def to_unc(path):
    """Γράμμα δίσκου δικτύου (π.χ. Z:\\...) → διαδρομή δικτύου \\\\ΥΠΟΛΟΓΙΣΤΗΣ\\φάκελος\\...· αλλιώς ως έχει.
    Οι αντιστοιχισμένοι δίσκοι δεν υπάρχουν πάντα (άλλος χρήστης, πριν συνδεθεί το δίκτυο), η διαδρομή δικτύου ναι."""
    s = str(path).strip()
    if os.name != 'nt' or len(s) < 2 or s[1] != ':':
        return s
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(1024); n = wintypes.DWORD(1024)
        if ctypes.windll.mpr.WNetGetConnectionW(s[:2], buf, ctypes.byref(n)) == 0 and buf.value:
            return buf.value.rstrip('\\') + '\\' + s[2:].lstrip('\\/') if s[2:].strip('\\/') else buf.value
    except (OSError, AttributeError):
        pass
    return s


def _powershell(args, timeout=30):
    import subprocess
    exe = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    r = subprocess.run([str(exe), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass'] + args, capture_output=True,
                       timeout=timeout, creationflags=_NO_WINDOW if os.name == 'nt' else 0)
    return r.stdout.decode('utf-8', 'replace')


def local_shares():
    """[(όνομα, φάκελος)] των κοινόχρηστων φακέλων αυτού του υπολογιστή (χωρίς τους διαχειριστικούς C$ κ.λπ.)."""
    if os.name != 'nt':
        return []
    try:
        out = _powershell(['-Command', '[Console]::OutputEncoding=[Text.Encoding]::UTF8; '
                           'Get-CimInstance Win32_Share -Filter "Type=0" | ForEach-Object { $_.Name + [char]9 + $_.Path }'], 20)
    except Exception:
        return []
    return [tuple(l.split('\t', 1)) for l in out.splitlines() if '\t' in l and l.split('\t', 1)[1].strip()]


def network_info(root=None):
    """Πώς φτάνει ο άλλος υπολογιστής στον φάκελο της σουίτας:
    {'unc': διαδρομή δικτύου ή '', 'remote': ο φάκελος είναι ήδη σε άλλο υπολογιστή/NAS, 'local': είναι σε αυτόν τον υπολογιστή}."""
    r = str(root if root is not None else machine()['root'])
    if not r:
        return {'unc': '', 'remote': False, 'local': False}
    u = to_unc(r)
    if u.startswith('\\\\'):
        return {'unc': u, 'remote': True, 'local': False}
    full = os.path.normcase(os.path.abspath(r)).rstrip('\\/')
    best = None
    for name, p in local_shares():
        sp = os.path.normcase(os.path.abspath(p)).rstrip('\\/')
        if (full == sp or full.startswith(sp + os.sep)) and (best is None or len(sp) > len(best[1])):
            best = (name, sp)
    if best:
        rest = r.rstrip('\\/')[len(best[1]):].lstrip('\\/')
        unc = '\\\\' + socket.gethostname() + '\\' + best[0] + ('\\' + rest if rest else '')
        return {'unc': unc, 'remote': False, 'local': True}
    return {'unc': '', 'remote': False, 'local': True}


def make_network_share(app_root, root=None, wait=180):
    """Κοινή χρήση του φακέλου της σουίτας στο δίκτυο με έγκριση διαχειριστή (UAC). → dict του netshare.ps1."""
    if os.name != 'nt':
        raise ValueError('Διαθέσιμο μόνο σε Windows.')
    import ctypes
    from ctypes import wintypes
    r = str(root if root is not None else machine()['root'])
    if not r or not Path(r).is_dir():
        raise ValueError('Ο κοινός φάκελος δεν βρέθηκε σε αυτόν τον υπολογιστή.')
    script = Path(app_root) / 'src' / 'netshare.ps1'
    out = Path(tempfile.gettempdir()) / ('schoolapps_share_%s.json' % secrets.token_hex(4))

    class SEI(ctypes.Structure):
        _fields_ = [('cbSize', wintypes.DWORD), ('fMask', ctypes.c_ulong), ('hwnd', wintypes.HWND), ('lpVerb', wintypes.LPCWSTR),
                    ('lpFile', wintypes.LPCWSTR), ('lpParameters', wintypes.LPCWSTR), ('lpDirectory', wintypes.LPCWSTR),
                    ('nShow', ctypes.c_int), ('hInstApp', wintypes.HINSTANCE), ('lpIDList', ctypes.c_void_p),
                    ('lpClass', wintypes.LPCWSTR), ('hkeyClass', wintypes.HKEY), ('dwHotKey', wintypes.DWORD),
                    ('hIcon', wintypes.HANDLE), ('hProcess', wintypes.HANDLE)]
    q = lambda s: '"' + str(s).replace('"', '') + '"'
    sei = SEI(cbSize=ctypes.sizeof(SEI), fMask=0x40, lpVerb='runas',
              lpFile=str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'),
              lpParameters='-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File %s -Path %s -Name %s -Out %s'
                           % (q(script), q(r.rstrip('\\')), SHARE_NAME, q(out)), nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        raise ValueError('Η κοινή χρήση χρειάζεται έγκριση διαχειριστή, που δεν δόθηκε.')
    ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, int(wait * 1000))
    ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    try:
        res = json.loads(out.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise ValueError('Η κοινή χρήση δεν ολοκληρώθηκε.')
    finally:
        try:
            out.unlink()
        except OSError:
            pass
    if not res.get('ok'):
        raise ValueError('Η κοινή χρήση απέτυχε: ' + str(res.get('error') or '?'))
    return res
