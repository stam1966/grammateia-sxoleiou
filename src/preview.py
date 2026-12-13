"""Προεπισκόπηση απόφασης: το .docx που θα βγει, ως απλή HTML σελίδα.

Δείχνει το κείμενο, τη στοίχιση, τα έντονα και τους πίνακες της κεφαλίδας.
Η ακριβής μορφή (γραμματοσειρές, έμβλημα, αποστάσεις) είναι του Word.
Τα «marks» (όνομα, ημερομηνίες, αριθμοί) σημαίνονται με <mark>, για να φαίνεται τι συμπλήρωσε η εφαρμογή.
"""
import base64
import html
import io
import re
import zipfile
import xml.etree.ElementTree as ET

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
CONTAINERS = {W + x for x in ('hyperlink', 'ins', 'smartTag', 'fldSimple', 'customXml', 'sdt', 'sdtContent')}


def _on(el, tag):
    x = el.find(W + tag) if el is not None else None
    return x is not None and x.get(W + 'val') not in ('0', 'false', 'none')


def _runs(el, out, fmt=None):
    """Χαρακτήρες της παραγράφου με τη μορφή τους: [(κείμενο, (έντονα, πλάγια, υπογράμμιση, μέγεθος))]."""
    for c in el:
        if c.tag == W + 'r':
            rp = c.find(W + 'rPr')
            sz = rp.find(W + 'sz') if rp is not None else None
            f = (_on(rp, 'b'), _on(rp, 'i'), _on(rp, 'u'), int(sz.get(W + 'val')) if sz is not None and (sz.get(W + 'val') or '').isdigit() else 0)
            if rp is not None and (_on(rp, 'vanish')):
                continue
            for x in c:
                if x.tag == W + 't':
                    out.append((x.text or '', f))
                elif x.tag == W + 'tab':
                    out.append(('\t', f))
                elif x.tag in (W + 'br', W + 'cr'):
                    out.append(('\n', f))
        elif c.tag in CONTAINERS or c.tag == W + 'sdtContent':
            _runs(c, out)


def _marked(text, marks):
    """Πίνακας True/False ανά χαρακτήρα: ανήκει σε κάποιο από τα marks."""
    hit = [False] * len(text)
    low = text.lower()
    for m in marks:
        m = m.strip().lower()
        if len(m) < 2:
            continue
        i = low.find(m)
        while i >= 0:
            if not any(hit[i:i + len(m)]):
                for k in range(i, i + len(m)):
                    hit[k] = True
            i = low.find(m, i + len(m))
    return hit


def _para(p, marks, nums):
    pp = p.find(W + 'pPr')
    jc = pp.find(W + 'jc') if pp is not None else None
    align = {'center': 'center', 'right': 'right', 'end': 'right', 'both': 'justify', 'distribute': 'justify'}.get(jc.get(W + 'val') if jc is not None else '', '')
    ind = pp.find(W + 'ind') if pp is not None else None
    left = 0
    if ind is not None:
        v = ind.get(W + 'left') or ind.get(W + 'start') or '0'
        left = int(v) if v.lstrip('-').isdigit() else 0
    chars = []
    _runs(p, chars)
    text = ''.join(t for t, _ in chars)
    num = pp.find(W + 'numPr') if pp is not None else None
    prefix = ''
    if num is not None and text.strip():
        nid = num.find(W + 'numId'); lvl = num.find(W + 'ilvl')
        key = (nid.get(W + 'val') if nid is not None else '0', lvl.get(W + 'val') if lvl is not None else '0')
        if key[0] != '0':
            nums[key] = nums.get(key, 0) + 1
            prefix = '%d. ' % nums[key]
            left = max(left, 360)
    style = []
    if align:
        style.append('text-align:' + align)
    if left > 0:
        style.append('padding-left:%.2fem' % (left / 240))
    if not text.strip():
        return '<p class="pv-e"></p>'
    flags = []
    for t, f in chars:
        flags.extend([f] * len(t))
    hit = _marked(text, marks)
    parts, cur, buf = [], None, ''

    def flush():
        if not buf:
            return
        (b, i, u, sz), m = cur
        s = html.escape(buf).replace('\t', '<span class="pv-tab"></span>').replace('\n', '<br>')
        css = ('font-size:%.2fem;' % (sz / 22)) if sz and abs(sz - 22) > 1 else ''
        if b:
            s = '<b>' + s + '</b>'
        if i:
            s = '<i>' + s + '</i>'
        if u:
            s = '<u>' + s + '</u>'
        if css:
            s = '<span style="' + css + '">' + s + '</span>'
        if m:
            s = '<mark>' + s + '</mark>'
        parts.append(s)
    for ch, f, m in zip(text, flags, hit):
        if (f, m) != cur:
            flush(); cur, buf = (f, m), ''
        buf += ch
    flush()
    return '<p%s>%s%s</p>' % (' style="%s"' % ';'.join(style) if style else '', html.escape(prefix), ''.join(parts))


def _kids(el, tag):
    """Τα παιδιά <tag>, και όσα είναι τυλιγμένα σε στοιχεία ελέγχου περιεχομένου (sdt), π.χ. το κελί της ημερομηνίας."""
    for c in el:
        if c.tag == W + tag:
            yield c
        elif c.tag in (W + 'sdt', W + 'sdtContent', W + 'customXml'):
            yield from _kids(c, tag)


def _blocks(el, marks, nums):
    out = []
    for c in el:
        if c.tag == W + 'p':
            out.append(_para(c, marks, nums))
        elif c.tag == W + 'tbl':
            rows = []
            for tr in _kids(c, 'tr'):
                cells = []
                for tc in _kids(tr, 'tc'):
                    pr = tc.find(W + 'tcPr'); span = pr.find(W + 'gridSpan') if pr is not None else None
                    w = pr.find(W + 'tcW') if pr is not None else None
                    attrs = ''
                    if span is not None and (span.get(W + 'val') or '').isdigit():
                        attrs += ' colspan="%s"' % span.get(W + 'val')
                    if w is not None and w.get(W + 'type') == 'dxa' and (w.get(W + 'w') or '').isdigit():
                        attrs += ' style="width:%d%%"' % min(100, round(int(w.get(W + 'w')) / 96))
                    cells.append('<td%s>%s</td>' % (attrs, ''.join(_blocks(tc, marks, nums))))
                rows.append('<tr>' + ''.join(cells) + '</tr>')
            out.append('<table class="pv-t">' + ''.join(rows) + '</table>')
        elif c.tag in (W + 'sdt', W + 'sdtContent', W + 'customXml'):
            out.extend(_blocks(c, marks, nums))
    return out


def to_html(docx, marks=(), logo=None):
    """docx: bytes. Επιστρέφει το HTML του σώματος (χωρίς <html>)."""
    z = zipfile.ZipFile(io.BytesIO(docx))
    root = ET.fromstring(z.read('word/document.xml'))
    body = root.find(W + 'body')
    marks = sorted({m for m in marks if m and len(m.strip()) > 1}, key=len, reverse=True)
    h = ''.join(_blocks(body, marks, {}))
    if logo and logo[0]:
        mime = 'image/png' if logo[1] == 'png' else 'image/jpeg'
        h += '<div class="pv-logo"><img alt="Λογότυπο προγράμματος" src="data:%s;base64,%s"></div>' % (mime, base64.b64encode(logo[0]).decode('ascii'))
    return re.sub(r'(<p class="pv-e"></p>){3,}', '<p class="pv-e"></p><p class="pv-e"></p>', h)
