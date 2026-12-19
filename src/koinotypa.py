"""Κοινά υποδείγματα αδειών από το grafis (0.2.36).

Ένας φάκελος στο grafis.sch.gr (Nextcloud του ΠΣΔ) κρατά τα υποδείγματα της Διεύθυνσης για όλα τα σχολεία.
Τον στήνει ένα σχολείο ή η Διεύθυνση· όποιος έχει δικαίωμα επεξεργασίας (π.χ. η υπεύθυνη αδειών) αλλάζει τα αρχεία.
Κάθε σχολείο δίνει στις Ρυθμίσεις → Υποδείγματα:
  - τον σύνδεσμο κοινής χρήσης του φακέλου (https://…/s/<κωδικός>), οπότε η εφαρμογή κατεβάζει το zip του φακέλου, ή
  - τον τοπικό φάκελο που συγχρονίζει η εφαρμογή Nextcloud.
Τα αρχεία αναγνωρίζονται από το όνομά τους (όπως στο «Ανέβασμα πολλών»), και με λατινικά γράμματα μέσα (0.2.39).
Υποφάκελος = πρόγραμμα πρόσληψης αναπληρωτών (0.2.39): π.χ. «01 - ΕΣΠΑ Παράλληλη», «02 - Εθνικό Πρόγραμμα Ανάπτυξης».
Τα υποδείγματά του πάνε στη θέση του προγράμματος· αν το πρόγραμμα δεν υπάρχει, δημιουργείται με το όνομα του φακέλου
και, αν τα περισσότερα αρχεία του έχουν την ίδια εικόνα στο υποσέλιδο, με αυτήν ως λογότυπο.
Υποφάκελος «Αναπληρωτές» ή όνομα αρχείου με «αναπληρ» / «ΕΣΠΑ» στον κύριο φάκελο → κοινό υπόδειγμα αναπληρωτών.
Τίποτα δεν αλλάζει χωρίς έγκριση: ο έλεγχος δείχνει τι είναι νέο ή άλλαξε, και ο χρήστης επιλέγει τι θα περάσει.
Η βάση (κεφαλίδα και υπογραφή του σχολείου) δεν έρχεται ποτέ από τον κοινό φάκελο.
"""
import base64, hashlib, io, re, threading, urllib.request, zipfile
from pathlib import Path
import core, leaves, store

MAX_BYTES = 40_000_000
MAX_FILES = 200
EXTS = ('.docx', '.dotx', '.doc')
CACHE_HOURS = 6
_LOCK = threading.Lock()


def source():
    return str(core.settings().get('shared_tpl') or '').strip()


def set_source(value):
    v = str(value or '').strip()
    if v and not (v.startswith('https://') or Path(v).is_absolute()):
        raise ValueError('Δώστε τον σύνδεσμο κοινής χρήσης (https://…) ή τον πλήρη φάκελο στον υπολογιστή.')
    if v.startswith('https://') and not re.search(r'/s/[A-Za-z0-9]+', v):
        raise ValueError('Ο σύνδεσμος πρέπει να είναι σύνδεσμος κοινής χρήσης φακέλου του grafis (…/s/κωδικός).')
    if v and not v.startswith('https://') and not Path(v).is_dir():
        raise ValueError('Ο φάκελος δεν βρέθηκε.')
    core.save_settings(shared_tpl=v, shared_tpl_check={})
    return v


def download_url(link):
    """Σύνδεσμος κοινής χρήσης Nextcloud → λήψη ολόκληρου του φακέλου ως zip."""
    m = re.match(r'(https://[^?#]+?/s/[A-Za-z0-9]+)', link)
    if not m:
        raise ValueError('Μη έγκυρος σύνδεσμος κοινής χρήσης.')
    return m.group(1) + '/download'


def _files_from_zip(raw):
    out = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for info in z.infolist():
            if info.is_dir() or Path(info.filename).suffix.lower() not in EXTS or Path(info.filename).name.startswith(('~$', '.')):
                continue
            if info.file_size > 15_000_000 or len(out) >= MAX_FILES:
                continue
            out.append((info.filename, z.read(info)))
    return out


def fetch(src=None):
    """[(σχετική διαδρομή, bytes)] από τον σύνδεσμο ή τον φάκελο."""
    src = src if src is not None else source()
    if not src:
        return []
    if src.startswith('https://'):
        req = urllib.request.Request(download_url(src), headers={'User-Agent': 'GrammateiaSxoleiou/' + core.VERSION})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read(MAX_BYTES + 1)
                cd = r.headers.get('Content-Disposition', '')
        except Exception as ex:
            raise ValueError('Δεν έγινε σύνδεση με τον κοινό φάκελο (%s). Ελέγξτε τον σύνδεσμο και το διαδίκτυο.' % type(ex).__name__)
        if len(raw) > MAX_BYTES:
            raise ValueError('Ο κοινός φάκελος είναι πολύ μεγάλος.')
        if raw.startswith(b'PK') and not re.search(r'\.(docx|dotx)', cd, re.I):
            try:
                files = _files_from_zip(raw)
                if files or not re.search(r'\.(docx|dotx)', cd, re.I):
                    return files
            except zipfile.BadZipFile:
                pass
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', cd)       # κοινή χρήση ενός μόνο αρχείου
        name = urllib.request.unquote(m.group(1)) if m else 'ypodeigma.docx'
        if Path(name).suffix.lower() in EXTS:
            return [(name, raw)]
        raise ValueError('Ο σύνδεσμος δεν έδωσε αρχεία Word. Ίσως ο φάκελος έχει κωδικό ή ο σύνδεσμος έληξε.')
    root = Path(src)
    if not root.is_dir():
        raise ValueError('Ο κοινός φάκελος δεν βρέθηκε στον υπολογιστή.')
    out = []
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix.lower() in EXTS and not p.name.startswith(('~$', '.')) and len(out) < MAX_FILES:
            if p.stat().st_size <= 15_000_000:
                out.append((str(p.relative_to(root)).replace('\\', '/'), p.read_bytes()))
    return out


def _norm(files):
    """[(φάκελος, όνομα, bytes)]: χωρίς τον κοινό πρώτο φάκελο (το zip του Nextcloud έχει μέσα τον κοινόχρηστο φάκελο)."""
    parts = [rel.replace('\\', '/').split('/') for rel, _ in files]
    strip = 1 if parts and all(len(p) > 1 for p in parts) and len({p[0] for p in parts}) == 1 else 0
    return [('/'.join(p[strip:-1]), p[-1], raw) for p, (_, raw) in zip(parts, files)]


def _generic(folder):
    """Υποφάκελος χωρίς πρόγραμμα: «Αναπληρωτές», «Αναπληρωτές ΕΣΠΑ» κ.λπ. (κοινό υπόδειγμα αναπληρωτών)."""
    return bool(re.fullmatch(r'(αναπληρωτ\w*|ωρομισθ\w*)(\s+(και|-|–)?\s*\w+)?', core.fold(folder).strip()))


def program_name(folder):
    """«01 - ΕΣΠΑ -Παράλληλη – Αγγλικά» → «ΕΣΠΑ -Παράλληλη – Αγγλικά»."""
    top = folder.split('/')[0]
    return ' '.join(re.sub(r'^\s*\d+[\s.)_-]*-?\s*', '', top).split())[:120] or ' '.join(top.split())


def _key(name):
    """Όνομα προγράμματος για σύγκριση: χωρίς τόνους, κενά, παύλες και σημεία στίξης (0.2.40)."""
    return re.sub(r'[\W_]+', '', core.fold(core.greek_fix(name)))


def programs_for(folder):
    """Τα υπάρχοντα προγράμματα που ταιριάζουν στον υποφάκελο: πρώτα όσα δημιουργήθηκαν από αυτόν, μετά με το ίδιο όνομα."""
    import compose
    top = folder.split('/')[0]
    progs = compose.programs()
    by_folder = [p for p in progs if p.get('shared_folder') and _key(p['shared_folder']) == _key(top)]
    by_name = [p for p in progs if _key(p.get('name')) == _key(program_name(folder)) and p not in by_folder]
    return by_folder + by_name


def find_program(folder):
    """Το πρόγραμμα του υποφακέλου. Με δύο ίδια, προτιμάται αυτό που έχει αναπληρωτές."""
    found = programs_for(folder)
    if len(found) > 1:
        used = {t.get('program') for t in core.teachers()}
        found.sort(key=lambda p: p['id'] not in used)
    return found[0] if found else None


def _variant(folder, name, raw):
    """'' μόνιμοι, 'a' κοινό αναπληρωτών, 'p:<id>' πρόγραμμα που υπάρχει, 'p?' πρόγραμμα που θα δημιουργηθεί."""
    if folder and not _generic(folder):
        p = find_program(folder)
        return 'p:' + p['id'] if p else 'p?'
    if folder:
        return 'a'
    return leaves.guess_variant(name, raw)


def footer_image(raw):
    """Η εικόνα στο υποσέλιδο ενός .docx (λογότυπο προγράμματος) → (bytes, 'png'|'jpeg') ή None."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for n in sorted(z.namelist()):
                if re.fullmatch(r'word/_rels/footer\d*\.xml\.rels', n):
                    for t in re.findall(r'Target="(media/[^"]+\.(?:png|jpe?g))"', z.read(n).decode('utf-8', 'ignore'), re.I):
                        img = z.read('word/' + t)
                        if len(img) > 2000:
                            return img, 'png' if img[:4] == b'\x89PNG' else 'jpeg'
    except Exception:
        pass
    return None


def _program_logo(items):
    """Λογότυπο του φακέλου: η εικόνα υποσέλιδου που έχουν πάνω από τα μισά υποδείγματά του."""
    imgs = [footer_image(raw) for raw in items]
    counts = {}
    for im in imgs:
        if im:
            h = hashlib.sha256(im[0]).hexdigest(); counts[h] = (counts.get(h, (0, im))[0] + 1, im)
    best = max(counts.values(), key=lambda x: x[0], default=None)
    return best[1] if best and best[0] * 2 > len(imgs) else None


def ensure_program(folder, raws):
    """Το πρόγραμμα του υποφακέλου· δημιουργείται αν δεν υπάρχει (όνομα από τον φάκελο, λογότυπο από το υποσέλιδο)."""
    import compose
    p = find_program(folder)
    if p:
        return p, False
    req = {'name': program_name(folder), 'year': core.school_year_of(core.today())}
    logo = _program_logo(raws)
    if logo:
        req['logo'] = base64.b64encode(logo[0]).decode()
    p = compose.save_program(req)
    top = folder.split('/')[0]
    store.update(compose.prog_dir() / 'programmata.json',
                 lambda d: [x.update(shared_folder=top) for x in d.get('programs', []) if x['id'] == p['id']], {'programs': []})
    return dict(p, shared_folder=top), True


def _label(tid, variant, folder):
    lab = leaves.BY_ID[tid]['label']
    if variant == 'a':
        return lab + ' — αναπληρωτές'
    if variant.startswith('p'):
        return lab + ' — ' + program_name(folder)
    return lab


def _local(tid, variant):
    if variant == 'p?':
        return False, {}
    m = store.read(leaves.tpl_dir() / (leaves.slot(tid, variant) + '.json'), {}) or {}
    return bool(leaves.template(tid, variant)), m


def check(src=None):
    """Σύγκριση κοινού φακέλου με τα υποδείγματα του σχολείου."""
    items = []
    files = fetch(src)
    for (folder, name, raw), (rel, _) in zip(_norm(files), files):
        tid = leaves.guess_type(name)
        sha = hashlib.sha256(raw).hexdigest()
        if not tid or tid == leaves.BASE:
            items.append({'rel': rel, 'name': name, 'status': 'unknown', 'label': ''})
            continue
        variant = _variant(folder, name, raw)
        has, meta = _local(tid, variant)
        if not has:
            status = 'new'
        elif meta.get('shared_sha') == sha:
            status = 'same'
        elif meta.get('source') == 'shared':
            status = 'changed'
        else:
            status = 'own'                                # δικό του υπόδειγμα του σχολείου: δεν προτείνεται αυτόματα
        items.append({'rel': rel, 'name': name, 'type': tid, 'variant': variant, 'status': status, 'sha': sha,
                      'program': program_name(folder) if variant.startswith('p') else '',
                      'same_name': len(programs_for(folder)) if variant.startswith('p') and len(programs_for(folder)) > 1 else 0,
                      'label': _label(tid, variant, folder), 'local': meta.get('original', '') if has else ''})
    # δύο αρχεία για την ίδια θέση (π.χ. δύο «κανονικές» στον ίδιο φάκελο): προειδοποίηση
    seen = {}
    for x in items:
        if x.get('type'):
            k = (x['type'], x['variant'], x.get('program'))
            if k in seen:
                x['dup'] = seen[k]
            else:
                seen[k] = x['rel']
    order = {'new': 0, 'changed': 1, 'own': 2, 'same': 3, 'unknown': 4}
    items.sort(key=lambda x: (order[x['status']], x.get('label') or x['name']))
    summary = {'at': core.now(), 'new': sum(x['status'] == 'new' for x in items), 'changed': sum(x['status'] == 'changed' for x in items)}
    core.save_settings(shared_tpl_check=summary)
    return {'source': src if src is not None else source(), 'items': items, **summary}


def cached_summary():
    """Για την Αρχική: ο τελευταίος έλεγχος, χωρίς σύνδεση (ο νέος γίνεται στο παρασκήνιο κάθε 6 ώρες)."""
    s = core.settings().get('shared_tpl_check') or {}
    return {'on': bool(source()), 'new': int(s.get('new') or 0), 'changed': int(s.get('changed') or 0), 'at': s.get('at', '')}


def refresh_if_old():
    if not source() or not _LOCK.acquire(blocking=False):
        return
    try:
        at = (core.settings().get('shared_tpl_check') or {}).get('at', '')
        import datetime as dt
        try:
            old = (dt.datetime.now() - dt.datetime.fromisoformat(at)).total_seconds() > CACHE_HOURS * 3600
        except Exception:
            old = True
        if old:
            try:
                check()
            except Exception:
                pass
    finally:
        _LOCK.release()


def apply(rels):
    """Περνά τα επιλεγμένα αρχεία στα υποδείγματα του σχολείου (τα παλιά μένουν στο «palia»)."""
    want = set(rels or [])
    if not want:
        raise ValueError('Δεν επιλέξατε υπόδειγμα.')
    done = []
    files = fetch()
    norm = _norm(files)
    by_folder = {}
    for folder, name, raw in norm:
        by_folder.setdefault(folder, []).append(raw)
    for (folder, name, raw), (rel, _) in zip(norm, files):
        if rel not in want:
            continue
        tid = leaves.guess_type(name)
        if not tid or tid == leaves.BASE:
            continue
        variant = _variant(folder, name, raw)
        try:
            if variant == 'p?':
                prog, made = ensure_program(folder, by_folder.get(folder, [raw]))
                variant = 'p:' + prog['id']
                if made:
                    done.append({'name': program_name(folder), 'label': 'Νέο πρόγραμμα: ' + prog['name'] +
                                 (' (με λογότυπο από το υποσέλιδο)' if prog.get('logo') else ' (χωρίς λογότυπο)'), 'program_new': True})
            rep = leaves.save_template(tid, name, base64.b64encode(raw).decode(), variant)
            p = leaves.tpl_dir() / (leaves.slot(tid, variant) + '.json')
            store.update(p, lambda m: m.update(source='shared', shared_sha=hashlib.sha256(raw).hexdigest(), shared_rel=rel), {})
            done.append({'name': name, 'label': _label(tid, variant, folder), 'changes': rep.get('changes')})
        except ValueError as ex:
            done.append({'name': name, 'error': str(ex)})
    check()
    return {'results': done}
