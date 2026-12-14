"""Μαθητές ανά τμήμα, από την «Κατάσταση μαθητών» του myschool (.xlsx).

Δέχεται την κατάσταση όλου του σχολείου (ένα φύλλο ανά τμήμα), ανά τμήμα ή ανά τάξη. Κάθε φύλλο γράφει
«Τμήμα:» και «Τάξη Εγγραφής:» και από κάτω τον πίνακα Α/Α, Αριθμός μητρώου, Επώνυμο, Όνομα, Όνομα πατέρα.
Τα στοιχεία μένουν μόνο στον υπολογιστή του σχολείου. Χωρίς εξωτερικές βιβλιοθήκες: το .xlsx διαβάζεται ως zip.
"""
import io
import re
import time
import zipfile
import xml.etree.ElementTree as ET

import core, store

FILE = 'mathites.json'
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RNS = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
PNS = '{http://schemas.openxmlformats.org/package/2006/relationships}'


def path():
    return core.data_dir() / FILE


def load():
    return store.read(path(), {'students': [], 'imported': '', 'year': ''})


def count():
    return len(load()['students'])


def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _sheets(raw):
    """→ [(όνομα φύλλου, [[τιμές γραμμής]])] με τιμές ως κείμενο."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise ValueError('Το αρχείο δεν είναι Excel (.xlsx). Από το myschool κατεβάστε την κατάσταση σε μορφή Excel.')
    names = set(z.namelist())
    shared = []
    if 'xl/sharedStrings.xml' in names:
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall(NS + 'si'):
            shared.append(''.join(t.text or '' for t in si.iter(NS + 't')))
    rels = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')).findall(PNS + 'Relationship')}
    out = []
    for sh in ET.fromstring(z.read('xl/workbook.xml')).iter(NS + 'sheet'):
        target = rels.get(sh.get(RNS + 'id'), '')
        target = target.lstrip('/')
        p = target if target.startswith('xl/') else 'xl/' + target
        if p not in names:
            continue
        rows = []
        for row in ET.fromstring(z.read(p)).iter(NS + 'row'):
            vals = {}
            for c in row.findall(NS + 'c'):
                t, v = c.get('t'), c.find(NS + 'v')
                if t == 's' and v is not None:
                    val = shared[int(v.text)] if (v.text or '').isdigit() and int(v.text) < len(shared) else ''
                elif t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(NS + 't'))
                else:
                    val = v.text if v is not None and v.text else ''
                    if re.fullmatch(r'-?\d+\.0', val):
                        val = val[:-2]
                vals[_col(c.get('r') or 'A1')] = ' '.join(str(val).split())
            rows.append([vals.get(i, '') for i in range(max(vals) + 1)] if vals else [])
        out.append((sh.get('name') or '', rows))
    return out


def _clean_section(v):
    v = re.sub(r'\bΤΑΞΗ\b', '', str(v or ''), flags=re.I).replace('_', ' ')
    return ' '.join(v.split()).upper()[:20]


def parse(raw):
    """→ (λίστα τμημάτων [{section, grade, rows:[...]}], σχολικό έτος)."""
    sections, year = [], ''
    for _, rows in _sheets(raw):
        sec = grade = ''
        head = None
        studs = []
        for r in rows:
            cells = [c for c in r if c]
            if not cells:
                continue
            first = r[0] if r else ''
            if 'Σχολικό έτος' in cells and not year:
                i = cells.index('Σχολικό έτος')
                year = next((c for c in cells[i + 1:] if re.fullmatch(r'\d{4}-\d{4}', c)), '')
            if first.startswith('Τμήμα'):
                sec = _clean_section(next((c for c in r[1:] if c), ''))
                continue
            if first.startswith('Τάξη Εγγραφής'):
                grade = next((c for c in r[1:] if c), '')[:6]
                continue
            if first == 'Α/Α':
                head = {h: i for i, h in enumerate(r) if h}
                continue
            if head and re.fullmatch(r'\d+', first):
                g = lambda key: r[head[key]] if key in head and head[key] < len(r) else ''
                surname, name = g('Επώνυμο μαθητή'), g('Όνομα μαθητή')
                if surname or name:
                    studs.append({'am': g('Αριθμός μητρώου')[:20], 'surname': surname[:60], 'name': name[:60], 'father': g('Όνομα πατέρα')[:60]})
        if head and (sec or grade):
            sections.append({'section': sec or grade, 'grade': grade or (sec[:2] if sec.startswith('ΣΤ') else sec[:1]), 'rows': studs})
    if not sections:
        raise ValueError('Δεν βρέθηκε κατάσταση μαθητών του myschool στο αρχείο (λείπουν οι γραμμές «Τμήμα:» ή «Α/Α»).')
    return sections, year


def import_xlsx(raw):
    """Αντικαθιστά τους μαθητές των τμημάτων που περιέχει το αρχείο· τα άλλα τμήματα μένουν όπως είναι."""
    sections, year = parse(raw)
    names = {s['section'] for s in sections}

    def fn(d):
        keep = [x for x in d['students'] if x['section'] not in names]
        new = []
        for s in sections:
            for r in s['rows']:
                new.append({'id': core.uid(), **r,
                            'section': s['section'], 'grade': s['grade']})
        d['students'] = keep + new
        d['imported'] = time.strftime('%Y-%m-%d %H:%M')
        if year:
            d['year'] = year
        return [{'section': s['section'], 'grade': s['grade'], 'count': len(s['rows'])} for s in sections]
    d, report = store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})
    return {**state(), 'report': report}


def clear(section=''):
    def fn(d):
        d['students'] = [x for x in d['students'] if section and x['section'] != section]
    store.update(path(), fn, {'students': [], 'imported': '', 'year': ''})


ORDER = ['Α', 'Β', 'Γ', 'Δ', 'Ε', 'ΣΤ']


def state():
    d = load()
    secs = sorted({x['section'] for x in d['students']} | set(), key=lambda s: (ORDER.index(s.rstrip('0123456789 ')) if s.rstrip('0123456789 ') in ORDER else 9, s))
    return {'students': sorted(d['students'], key=lambda x: (x['section'], x['surname'], x['name'])), 'sections': secs,
            'imported': d.get('imported', ''), 'year': d.get('year', '')}
