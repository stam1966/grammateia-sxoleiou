"""Αποφάσεις αδειών: «βάση» του σχολείου + μεσαίο κομμάτι από το υπόδειγμα του είδους.

  • Πάνω (κεφαλίδα) και κάτω (υπογραφή) έρχονται πάντα από τη βάση (το υπόδειγμα του σχολείου).
  • Από το υπόδειγμα του είδους (της Διεύθυνσης ή δικό σας) παίρνεται μόνο το κείμενο από το
    «ΑΠΟΦΑΣΗ» μέχρι πριν από την υπογραφή, και γράφεται με τη μορφοποίηση της βάσης.
  • Υπουργείο / Περιφερειακή Δ/νση / Δ/νση Εκπαίδευσης της κεφαλίδας από τα Στοιχεία σχολείου.
  • Λογότυπο προγράμματος (ΕΣΠΑ κ.λπ.) στο υποσέλιδο, για αναπληρωτές.
Χωρίς βιβλιοθήκες τρίτων: regex πάνω στο word/document.xml, όπως το docgen.
"""
import html, io, os, re, struct, subprocess, tempfile, zipfile
from pathlib import Path

import core, store
from docgen import P_RE, T_RE, text_of, rewrite, _first_rpr, _plain, DOC, PLACEHOLDER_DATE

TITLE = re.compile(r'^\s*[AΑ]\s*Π\s*Ο\s*Φ\s*Α\s*Σ\s*Η\s*:?\s*$')
DECIDE = re.compile(r'^\s*Α\s*Π\s*Ο\s*Φ\s*Α\s*Σ\s*Ι\s*Ζ\s*Ο\s*Υ\s*Μ\s*Ε\s*:?\s*$')
SUBJECT = re.compile(r'^\s*(?:ΘΕΜΑ|Θέμα)\s*:', re.I)
INTRO_ANY = re.compile(r'[Έέ]χοντας\s+υπόψη', re.I)
END = re.compile(r'^\s*(?:ΚΟΙΝ\b|(?:Ο/Η|Η/Ο)\s*ΔΙΕΥΘΥΝΤ|Ο\s+ΔΙΕΥΘΥΝΤΗΣ|Η\s+ΔΙΕΥΘΥΝΤΡΙΑ|Ο\s+Διευθυντής\s+του\s+Σχολείου|Η\s+Διευθύντρια\s+του\s+Σχολείου|\{\{director_title\}\}\s+του\s+Σχολείου)', re.I)
KOIN = re.compile(r'^\s*ΚΟΙΝ\.?\s*:?\s*$', re.I)
NUMPR = re.compile(r'<w:numPr>.*?</w:numPr>', re.S)
HEAD_GROUPS = [('ministry', re.compile(r'^\s*ΥΠΟΥΡΓΕΙΟ', re.I)),
               ('region', re.compile(r'^\s*ΠΕΡΙΦ[EΕ]ΡΕΙΑΚΗ', re.I)),
               ('directorate_head', re.compile(r'^\s*(?:Δ/ΝΣΗ|ΔΙΕΥΘΥΝΣΗ)\s', re.I))]
HEAD_STOP = re.compile(r'^\s*(?:-{3,}|\(?ΟΝΟΜΑ|\d+\s*[οΟoO]\b|Ταχ|Διεύθυνση:|Λαμία|Αρ)', re.I)
OLE = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'


def _paras(xml):
    return [(m.start(), m.end(), m.group(0)) for m in P_RE.finditer(xml)]


def _strip_num(t):
    return re.sub(r'^\s*\d+\s*[.)]\s*', '', t)


# ---------------------------------------------------------------- ανάλυση του μεσαίου κομματιού
def middle_of(xml):
    """Δείκτες (στη λίστα παραγράφων) του μεσαίου κομματιού: τίτλος … πριν από υπογραφή/ΚΟΙΝ."""
    ps = _paras(xml)
    start = next((i for i, (_, _, p) in enumerate(ps) if TITLE.match(text_of(p))), None)
    if start is None:
        return ps, None, None
    end = next((i for i in range(start + 1, len(ps)) if END.match(text_of(ps[i][2])) and not INTRO_ANY.search(text_of(ps[i][2]))), len(ps))
    return ps, start, end


def sections(texts):
    """Από τα κείμενα του μεσαίου κομματιού (χωρίς τον τίτλο): θέμα, εισαγωγή, σχετικά, «ΑΠΟΦΑΣΙΖΟΥΜΕ», σώμα."""
    out = {'subject': [], 'intro': '', 'list': [], 'decide': '', 'body': []}
    stage = 'subject'
    for t in texts:
        st = t.strip()
        if not st:
            continue
        if stage == 'subject':
            if INTRO_ANY.search(st):
                out['intro'] = st; stage = 'list'; continue
            if DECIDE.match(st):
                out['decide'] = st; stage = 'body'; continue
            out['subject'].append(st); continue
        if stage == 'list':
            if DECIDE.match(st):
                out['decide'] = st; stage = 'body'; continue
            out['list'].append(_strip_num(st)); continue
        out['body'].append(st)
    return out


def koin_items(xml):
    ps = _paras(xml)
    i = next((k for k, (_, _, p) in enumerate(ps) if KOIN.match(text_of(p))), None)
    if i is None:
        return None, []
    items = []
    for k in range(i + 1, len(ps)):
        t = text_of(ps[k][2]).strip()
        if not t:
            if items:
                break
            continue
        if END.match(t) or len(t) > 90:
            break
        items.append(k)
        if len(items) >= 8:
            break
    return i, items


def is_directorate(xml):
    """Υπόδειγμα «όπως έρχεται από τη Διεύθυνση» (κενή κεφαλίδα με σημεία συμπλήρωσης);"""
    ts = [text_of(p).strip() for _, _, p in _paras(xml)]
    return any(re.search(r'ΟΝΟΜΑ\s+ΣΧΟΛΕΙΟΥ|^Ο/Η\s+Διευθυντ|^ΔΣ\s*/\s*ΝΓ\s*[.…]', t) for t in ts)


def related(raw):
    """Τα «σχετικά» (μετά το «έχοντας υπόψη») ενός υποδείγματος, για σύγκριση με το προηγούμενο."""
    xml = zipfile.ZipFile(io.BytesIO(raw)).read(DOC).decode('utf-8')
    ps, s, e = middle_of(xml)
    if s is None:
        return []
    sec = sections([text_of(p) for _, _, p in ps[s + 1:e]])
    norm = lambda x: re.sub(r'\s+', ' ', x.replace(PLACEHOLDER_DATE, '…')).strip(' .')
    return [norm(x) for x in sec['list'] if not re.search(r'αίτηση|γνωμάτευση|βεβαίωση του τμήματος', x)]


# ---------------------------------------------------------------- σύνθεση
def _clone(donor, text, keep_num=True):
    p = donor if keep_num else NUMPR.sub('', donor)
    return rewrite(p, text)


def compose(base_xml, type_xml):
    """Νέο document.xml: η βάση με το μεσαίο κομμάτι (θέμα … «Χορηγούμε») του υποδείγματος."""
    bps, bs, be = middle_of(base_xml)
    tps, ts, te = middle_of(type_xml)
    if bs is None:
        raise ValueError('Στη βάση δεν βρέθηκε ο τίτλος «ΑΠΟΦΑΣΗ».')
    if ts is None:
        raise ValueError('Στο υπόδειγμα δεν βρέθηκε ο τίτλος «ΑΠΟΦΑΣΗ».')
    T = sections([text_of(p) for _, _, p in tps[ts + 1:te]])
    # ρόλοι των παραγράφων της βάσης
    roles, stage = [], 'subject'
    for _, _, p in bps[bs + 1:be]:
        st = text_of(p).strip()
        if not st:
            roles.append('empty'); continue
        if stage == 'subject':
            if INTRO_ANY.search(st):
                roles.append('intro'); stage = 'list'; continue
            if DECIDE.match(st):
                roles.append('decide'); stage = 'body'; continue
            roles.append('subject'); continue
        if stage == 'list':
            if DECIDE.match(st):
                roles.append('decide'); stage = 'body'; continue
            roles.append('list'); continue
        roles.append('body')
    idx = list(range(bs + 1, be))
    if 'body' not in roles:
        raise ValueError('Στη βάση δεν βρέθηκε η παράγραφος μετά το «ΑΠΟΦΑΣΙΖΟΥΜΕ».')
    edits = []                                  # (αρχή, τέλος, νέο xml), από το τέλος προς την αρχή
    # 1) θέμα: στη θέση της (μπορεί να είναι μέσα στον πίνακα της κεφαλίδας)
    subj = [i for i, r in zip(idx, roles) if r == 'subject']
    if subj and T['subject']:
        a, b, p = bps[subj[0]]
        edits.append((a, b, rewrite(p, ' '.join(T['subject']))))
        for k in subj[1:]:
            a2, b2, p2 = bps[k]
            if '</w:tc>' not in base_xml[bps[subj[0]][1]:a2]:
                edits.append((a2, b2, ''))
    # 2) από την εισαγωγή ως το σώμα: συνεχές κομμάτι χωρίς πίνακα
    core_i = [i for i, r in zip(idx, roles) if r in ('intro', 'list', 'decide', 'body')]
    first, last = core_i[0], core_i[-1]
    a, b = bps[first][0], bps[last][1]
    if '<w:tbl' in base_xml[a:b] or '</w:tc>' in base_xml[a:b]:
        raise ValueError('Το κείμενο της βάσης μετά το θέμα είναι μέσα σε πίνακα· δεν μπορεί να αντικατασταθεί.')
    donor = {}
    for i, r in zip(idx, roles):
        if first <= i <= last:
            donor.setdefault(r, bps[i][2])
    out, done = [], set()
    for i, r in zip(idx, roles):
        if not first <= i <= last:
            continue
        p = bps[i][2]
        if r == 'empty':
            out.append(p); continue
        if r in done:
            continue
        done.add(r)
        if r == 'intro':
            out.append(rewrite(p, T['intro'] or text_of(p)))
        elif r == 'list':
            out.extend(rewrite(p, t) for t in T['list'])
        elif r == 'decide':
            out.append(p)
        elif r == 'body':
            out.extend(rewrite(p, t) for t in T['body'])
    if 'list' not in done and T['list'] and 'intro' in done:          # βάση χωρίς σχετικά: μορφή της εισαγωγής
        k = out.index(next(o for o in out if INTRO_ANY.search(text_of(o))))
        out[k + 1:k + 1] = [rewrite(donor['intro'], t) for t in T['list']]
    edits.append((a, b, ''.join(out)))
    for a, b, new in sorted(edits, reverse=True):
        base_xml = base_xml[:a] + new + base_xml[b:]
    return base_xml


def compose_koin(xml, type_xml):
    """Το ΚΟΙΝ του υποδείγματος (αν έχει δικό του, όχι της Διεύθυνσης) στη θέση του ΚΟΙΝ της βάσης."""
    if is_directorate(type_xml):
        return xml
    ti, titems = koin_items(type_xml)
    bi, bitems = koin_items(xml)
    if ti is None or bi is None or not titems or not bitems:
        return xml
    tps, bps = _paras(type_xml), _paras(xml)
    texts = [text_of(tps[k][2]).strip() for k in titems]
    if texts == [text_of(bps[k][2]).strip() for k in bitems]:
        return xml
    a, b = bps[bitems[0]][0], bps[bitems[-1]][1]
    if '<w:tbl' in xml[a:b] or ('</w:tc>' in xml[a:b]):
        return xml
    donor = bps[bitems[0]][2]
    return xml[:a] + ''.join(rewrite(donor, _strip_num(t)) for t in texts) + xml[b:]


# ---------------------------------------------------------------- προεπιλεγμένη βάση με πεδία {{…}}
DEFAULT_BASE = Path(__file__).resolve().parent / 'assets' / 'vasi_apofasis.dotx'
TOKEN = re.compile(r'\{\{(\w+)\}\}')


def token_values(e, school):
    import docgen
    v = {k: str(school.get(k) or '').strip() for k in ('name', 'name_gen', 'address', 'tk_city', 'phone', 'email', 'ministry', 'region', 'directorate_head', 'directorate')}
    v['name_gen'] = v['name_gen'] or v['name']
    v['place'] = str(school.get('place') or '').strip() or 'Λαμία'
    v['director'] = str(school.get('director_formal') or school.get('director') or '').strip()
    v['info'] = str(school.get('info') or '').strip() or v['director']
    v['director_title'] = docgen.director_title(school)
    v['date'] = docgen.fmt(e['dec_date']) if e.get('dec_date') else ''
    return v


def fill_tokens(xml, e, school):
    """Τα πεδία {{…}} της προεπιλεγμένης βάσης από τα Στοιχεία σχολείου. Επιστρέφει (xml, πεδία που λείπουν)."""
    if '{{' not in xml:
        return xml, []
    v = token_values(e, school); missing = []
    out, last = [], 0
    for m in P_RE.finditer(xml):
        p = m.group(0); t = text_of(p)
        if '{{' not in t:
            continue
        for k in TOKEN.findall(t):
            if not v.get(k):
                missing.append(k)
        if t.strip() == '{{directorate}}' or ('({{directorate}})' in t and not v.get('directorate')):
            t = t.replace(' ({{directorate}})', '').replace('({{directorate}})', '')
        one = TOKEN.fullmatch(t.strip())
        if one and '\n' in v.get(one.group(1), ''):              # πολλές γραμμές → μία παράγραφος ανά γραμμή
            new = ''.join(rewrite(p, line) for line in v[one.group(1)].splitlines() if line.strip())
        else:
            new = rewrite(p, TOKEN.sub(lambda mm: v.get(mm.group(1), ''), t))
        out.append(xml[last:m.start()] + new); last = m.end()
    out.append(xml[last:])
    return ''.join(out), sorted(set(missing) - {'directorate'})


# ---------------------------------------------------------------- κεφαλίδα: Υπουργείο / Περιφέρεια / Διεύθυνση
def header_groups(xml):
    """{ομάδα: [δείκτες παραγράφων]} στην κεφαλίδα, πριν από το «ΑΠΟΦΑΣΗ»."""
    ps, s, _ = middle_of(xml)
    lim = s if s is not None else min(len(ps), 40)
    groups, cur = {}, None
    for i in range(lim):
        t = text_of(ps[i][2]).strip()
        if not t:
            continue
        g = next((k for k, rx in HEAD_GROUPS if rx.match(t)), None)
        if g and g not in groups:
            cur = g; groups[g] = [i]; continue
        if cur and not HEAD_STOP.match(t) and t.isupper() and len(groups[cur]) < 4 and not re.search(r'ΔΗΜΟΚΡΑΤΙΑ', t):
            groups[cur].append(i); continue
        cur = None
    return groups


def header_values(raw):
    xml = zipfile.ZipFile(io.BytesIO(raw)).read(DOC).decode('utf-8')
    ps = _paras(xml)
    return {k: '\n'.join(text_of(ps[i][2]).strip() for i in idx) for k, idx in header_groups(xml).items()}


def apply_header(xml, school):
    ps = _paras(xml)
    rep = {}
    for k, idx in header_groups(xml).items():
        lines = [x.strip() for x in str(school.get(k) or '').splitlines() if x.strip()]
        if not lines:
            continue
        cur = [text_of(ps[i][2]).strip() for i in idx]
        if cur == lines:
            continue
        if any(i2 != i1 + 1 for i1, i2 in zip(idx, idx[1:])):
            continue                                            # όχι συνεχόμενες παράγραφοι: δεν αγγίζουμε
        donor = ps[idx[-1]][2]
        new = ''.join(rewrite(ps[idx[min(j, len(idx) - 1)]][2] if j < len(idx) else donor, t) for j, t in enumerate(lines))
        rep[idx[0]] = (ps[idx[0]][0], ps[idx[-1]][1], new)
    for _, (a, b, new) in sorted(rep.items(), reverse=True):
        xml = xml[:a] + new + xml[b:]
    return xml


# ---------------------------------------------------------------- λογότυπο στο υποσέλιδο
def image_size(raw):
    if raw[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', raw[16:24])
    if raw[:2] == b'\xff\xd8':
        i = 2
        while i < len(raw) - 9:
            if raw[i] != 0xFF:
                i += 1; continue
            m = raw[i + 1]
            if m in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack('>HH', raw[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack('>H', raw[i + 2:i + 4])[0]
    raise ValueError('Το λογότυπο πρέπει να είναι εικόνα PNG ή JPG.')


FTR_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
          'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"')


def _logo_para(rid, cx, cy):
    return ('<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            '<wp:extent cx="%d" cy="%d"/><wp:docPr id="9901" name="Λογότυπο προγράμματος"/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="0" name="logo"/><pic:cNvPicPr/></pic:nvPicPr>'
            '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>') % (cx, cy, rid, cx, cy)


def add_logo(files, logo_raw, logo_ext):
    """files: {όνομα: bytes} του .docx. Βάζει το λογότυπο στο (προεπιλεγμένο) υποσέλιδο."""
    xml = files[DOC].decode('utf-8')
    w, h = image_size(logo_raw)
    sect = re.findall(r'<w:sectPr\b.*?</w:sectPr>', xml, re.S)
    pg = re.search(r'<w:pgSz w:w="(\d+)"', sect[-1]) if sect else None
    mar = re.search(r'<w:pgMar [^>]*w:right="(\d+)"[^>]*w:left="(\d+)"', sect[-1]) if sect else None
    text_w = (int(pg.group(1)) - int(mar.group(1)) - int(mar.group(2))) * 635 if pg and mar else 6120000
    cx = min(text_w, 6400000); cy = int(cx * h / max(w, 1))
    rels_name = 'word/_rels/document.xml.rels'
    rels = files[rels_name].decode('utf-8')
    media = 'media/logo_programmatos.' + logo_ext
    files['word/' + media] = logo_raw
    ct = files['[Content_Types].xml'].decode('utf-8')
    mime = 'image/png' if logo_ext == 'png' else 'image/jpeg'
    if 'Extension="%s"' % logo_ext not in ct:
        ct = re.sub(r'(<Types[^>]*>)', r'\1<Default Extension="%s" ContentType="%s"/>' % (logo_ext, mime), ct, count=1)
    m = re.search(r'<w:footerReference w:type="default" r:id="([^"]+)"/>', sect[-1]) if sect else None
    target = re.search(r'Id="%s"[^>]*Target="([^"]+)"' % re.escape(m.group(1)), rels) if m else None
    if target:                                                  # υπάρχει υποσέλιδο: προσθήκη στο τέλος του
        fname = 'word/' + target.group(1)
        fx = files[fname].decode('utf-8')
        frels_name = 'word/_rels/' + Path(fname).name + '.rels'
        frels = files.get(frels_name, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>').decode('utf-8')
        rid = 'rIdLogoP'
        frels = frels.replace('</Relationships>', '<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="%s"/></Relationships>' % (rid, media))
        for ns in ('wp', 'a', 'pic', 'r'):
            if 'xmlns:%s=' % ns not in fx[:fx.find('>', fx.find('<w:ftr'))]:
                uri = re.search(r'xmlns:%s="([^"]+)"' % ns, FTR_NS).group(1)
                fx = fx.replace('<w:ftr ', '<w:ftr xmlns:%s="%s" ' % (ns, uri), 1)
        fx = fx.replace('</w:ftr>', _logo_para(rid, cx, cy) + '</w:ftr>')
        files[fname] = fx.encode('utf-8'); files[frels_name] = frels.encode('utf-8')
    else:                                                       # νέο υποσέλιδο
        fname = 'word/footer_logo.xml'
        files[fname] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr %s>%s</w:ftr>' % (FTR_NS, _logo_para('rIdLogoP', cx, cy))).encode('utf-8')
        files['word/_rels/footer_logo.xml.rels'] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                                     '<Relationship Id="rIdLogoP" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="%s"/></Relationships>' % media).encode('utf-8')
        rels = rels.replace('</Relationships>', '<Relationship Id="rIdFtrLogo" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer_logo.xml"/></Relationships>')
        files[rels_name] = rels.encode('utf-8')
        ct = ct.replace('</Types>', '<Override PartName="/word/footer_logo.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
        if sect:
            s0 = sect[-1]
            s1 = re.sub(r'<w:footerReference w:type="default"[^>]*/>', '', s0)
            s1 = re.sub(r'(<w:sectPr\b[^>]*>)', r'\1<w:footerReference w:type="default" r:id="rIdFtrLogo"/>', s1, count=1)
            i = xml.rfind(s0); xml = xml[:i] + s1 + xml[i + len(s0):]
            files[DOC] = xml.encode('utf-8')
    files['[Content_Types].xml'] = ct.encode('utf-8')
    return files


# ---------------------------------------------------------------- .doc → .docx (Word του υπολογιστή)
def doc_to_docx(raw, name='υπόδειγμα.doc'):
    if not raw.startswith(OLE):
        raise ValueError('Το αρχείο δεν είναι έγγραφο Word.')
    if os.name != 'nt':
        raise ValueError('Το «%s» είναι παλιό αρχείο Word (.doc). Ανοίξτε το στο Word, «Αποθήκευση ως» → Έγγραφο Word (.docx), και ανεβάστε το .docx.' % name)
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / 'in.doc', Path(d) / 'out.docx'
        src.write_bytes(raw)
        ps = ("$ErrorActionPreference='Stop';$w=New-Object -ComObject Word.Application;$w.Visible=$false;$w.DisplayAlerts=0;"
              "try{$doc=$w.Documents.Open($env:GR_SRC,$false,$true);$doc.SaveAs2([ref]$env:GR_DST,[ref]16);$doc.Close([ref]0)}finally{$w.Quit()}")
        try:
            subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=120,
                           env={**os.environ, 'GR_SRC': str(src), 'GR_DST': str(dst)}, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired):
            pass
        if not dst.exists():
            raise ValueError('Δεν έγινε αυτόματη μετατροπή του «%s» (χρειάζεται Microsoft Word). Ανοίξτε το στο Word, «Αποθήκευση ως» → .docx, και ανεβάστε το .docx.' % name)
        return dst.read_bytes()


# ---------------------------------------------------------------- προγράμματα χρηματοδότησης (λογότυπα)
def prog_dir():
    return core.data_dir() / 'protypa' / 'programmata'


def programs():
    return (store.read(prog_dir() / 'programmata.json', None) or {}).get('programs', [])


def save_program(req):
    name = ' '.join(str(req.get('name') or '').split())[:120]
    if not name:
        raise ValueError('Γράψτε το όνομα του προγράμματος.')
    logo = None
    if req.get('logo'):
        import base64
        raw = base64.b64decode(req['logo'])
        w, h = image_size(raw)
        logo = (raw, 'png' if raw[:4] == b'\x89PNG' else 'jpeg')
    d = prog_dir(); d.mkdir(parents=True, exist_ok=True)

    def fn(data):
        lst = data.setdefault('programs', [])
        cur = next((p for p in lst if p['id'] == req.get('id')), None) if req.get('id') else None
        if not cur:
            cur = {'id': core.uid(), 'added': core.now()}; lst.append(cur)
        cur['name'] = name
        cur['year'] = str(req.get('year') or cur.get('year') or '')[:9]
        cur['active'] = req.get('active', cur.get('active', True)) is not False
        if logo:
            fn_ = '%s.%s' % (cur['id'], 'png' if logo[1] == 'png' else 'jpg')
            (d / fn_).write_bytes(logo[0]); cur['logo'] = fn_
        elif req.get('remove_logo'):
            cur['logo'] = ''
        return cur
    return store.update(d / 'programmata.json', fn, {'programs': []})[1]


def delete_program(pid):
    def fn(data):
        data['programs'] = [p for p in data.get('programs', []) if p['id'] != pid]
    store.update(prog_dir() / 'programmata.json', fn, {'programs': []})


def program_logo(pid):
    p = next((x for x in programs() if x['id'] == pid), None)
    if not p or not p.get('logo') or not (prog_dir() / p['logo']).exists():
        return None, None
    f = prog_dir() / p['logo']
    return f.read_bytes(), ('png' if f.suffix == '.png' else 'jpeg')
