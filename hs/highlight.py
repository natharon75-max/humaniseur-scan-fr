"""Surligne dans le .docx les phrases que GPTZero juge encore IA.
Les phrases arrivent sous forme compacte (hash), sans recopier leur texte."""
import copy
from lxml import etree
from .docx_io import W, XS

FILL = {2: "FFC7CE", 1: "FDE9D9"}   # rouge clair >= 80 %, rosé 50-79 %
ORDER = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline", "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing", "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath"]

def h36(s):
    x = 5381
    for c in s: x = (((x * 33) & 0xFFFFFFFF) ^ ord(c)) & 0xFFFFFFFF
    d = "0123456789abcdefghijklmnopqrstuvwxyz"; o = ""
    while True:
        x, r = divmod(x, 36); o = d[r] + o
        if x == 0: return o

def nc(c):
    if c.isspace() or c == "*": return ""
    return "'" if c in "’‘" else c.lower()

def _shd(r, lvl):
    rp = r.find(W + "rPr")
    if rp is None: rp = etree.Element(W + "rPr"); r.insert(0, rp)
    for o in rp.findall(W + "shd"): rp.remove(o)
    e = etree.Element(W + "shd"); e.set(W + "val", "clear"); e.set(W + "color", "auto"); e.set(W + "fill", FILL[lvl])
    pos = ORDER.index("shd"); ins = len(rp)
    for k, c in enumerate(rp):
        nm = etree.QName(c).localname
        if nm in ORDER and ORDER.index(nm) > pos: ins = k; break
    rp.insert(ins, e)

def apply(doc, idx, flags_text):
    """doc : Doc ; idx : paragraphes traités ; flags_text : 'h25,len,prob,h12;...'"""
    stream, where = [], []
    for i in idx:
        for t in doc.ps[i].iter(W + "t"):
            for ci, c in enumerate(t.text or ""):
                for ch in nc(c): stream.append(ch); where.append((t, ci))
    S = "".join(stream)
    index = {}
    for i in range(len(S) - 24): index.setdefault(h36(S[i:i + 25]), []).append(i)
    marks, found, miss, cur = {}, 0, 0, 0
    for item in flags_text.strip().split(";"):
        if not item: continue
        hp, L, pr, hs = item.split(","); L, pr = int(L), int(pr)
        if L >= 25: cand = [i for i in index.get(hp, []) if h36(S[i + L - 12:i + L]) == hs]
        else: cand = [i for i in range(len(S) - L + 1) if h36(S[i:i + L]) == hp] if L >= 8 else []
        if not cand: miss += 1; continue
        st = next((c for c in cand if c >= cur), cand[0]); cur = st
        found += 1; lvl = 2 if pr >= 80 else 1
        for k in range(st, st + L):
            t, ci = where[k]; d = marks.setdefault(t, {}); d[ci] = max(d.get(ci, 0), lvl)
    runs = {}
    for t in marks: runs.setdefault(t.getparent(), []).append(t)
    for r in runs:
        par = r.getparent(); pos = list(par).index(r); rp = r.find(W + "rPr")
        pieces = []
        for ch in [c for c in r if c.tag != W + "rPr"]:
            if ch.tag == W + "t" and ch in marks:
                txt = ch.text or ""; d = marks[ch]
                lv = [d.get(i, 0) for i in range(len(txt))]
                for i in range(1, len(txt) - 1):        # combler les espaces internes
                    if lv[i] == 0 and txt[i].isspace() and lv[i - 1] and any(lv[j] for j in range(i + 1, min(len(txt), i + 3))): lv[i] = lv[i - 1]
                s = 0
                for i in range(1, len(txt) + 1):
                    if i == len(txt) or lv[i] != lv[s]:
                        e = etree.Element(W + "t"); e.text = txt[s:i]; e.set(XS, "preserve"); pieces.append((e, lv[s])); s = i
            else: pieces.append((copy.deepcopy(ch), 0))
        par.remove(r)
        for k, (el, l) in enumerate(pieces):
            nr = etree.Element(W + "r")
            if rp is not None: nr.append(copy.deepcopy(rp))
            nr.append(el)
            if l: _shd(nr, l)
            par.insert(pos + k, nr)
    return found, miss
