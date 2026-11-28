"""Vérifications original / final : information, texte, structure."""
import re, zipfile
from collections import Counter
from lxml import etree
from .docx_io import W

def _ps(docx):
    root = etree.fromstring(zipfile.ZipFile(docx).read("word/document.xml"))
    return root, list(root.find(W + "body").iter(W + "p"))
T = lambda p: "".join(x.text or "" for x in p.iter(W + "t"))
num = lambda t: Counter(re.findall(r"\d+(?:[,.]\d+)?", re.sub(r"(\d)[   ](\d{3})\b", r"\1\2", t)))
refs = lambda t: Counter(re.findall(r"\[[\d,\-–\s]+\]", t))
pct = lambda t: Counter(re.findall(r"\d+(?:,\d+)?\s?%", t))
sig = lambda t: set(re.findall(r"\b[A-Z][A-Z0-9\-]{1,}\b", t))
aut = lambda t: Counter(re.findall(r"\b([A-ZÀ-Ý][\w\-]+)\s+et al\.", t))
DROP = {"et", "car", "puisque", "en", "effet", "mais", "cela", "ce", "qui", "donc"}
tok = lambda t: re.findall(r"[\wÀ-ÿœ'’\-]+", t.lower().replace("’", "'"))

def information(orig, new, idx):
    """idx : indices des paragraphes traités. Retourne (ok, lignes)."""
    _, po = _ps(orig); _, pn = _ps(new)
    if len(po) != len(pn): return False, ["Nombre de paragraphes différent : vérification impossible"]
    a = "\n".join(T(po[i]) for i in idx); b = "\n".join(T(pn[i]) for i in idx)
    out, ok = [], True
    for nom, f in [("chiffres", num), ("références [n]", refs), ("pourcentages", pct), ("auteurs « et al. »", aut)]:
        m, j = f(a) - f(b), f(b) - f(a)
        if m or j: ok = False; out.append(f"ÉCART {nom} : manquants {dict(m)} | ajoutés {dict(j)}")
        else: out.append(f"OK {nom}")
    if sig(a) - sig(b): ok = False; out.append(f"ÉCART sigles disparus : {sig(a) - sig(b)}")
    else: out.append("OK sigles")
    s_only = rew = 0; lost = []
    for i in idx:
        x, y = T(po[i]), T(pn[i])
        if x == y: continue
        if [w for w in tok(x) if w not in DROP] == [w for w in tok(y) if w not in DROP]: s_only += 1
        else:
            rew += 1; lost += [w for w in set(tok(x)) - set(tok(y)) if len(w) > 3]
    out.append(f"OK texte : {s_only} paragraphes découpés, mots identiques" if not rew else
               f"ÉCART texte : {rew} paragraphes ont des mots changés ({', '.join(sorted(set(lost))[:30])})")
    if rew: ok = False
    return ok, out

def structure(orig, new, idx):
    ro, po = _ps(orig); rn, pn = _ps(new)
    zo, zn = zipfile.ZipFile(orig), zipfile.ZipFile(new)
    out = []
    def ck(nom, a, b): out.append(("OK " if a == b else "ÉCART ") + nom)
    ck("nombre de paragraphes", len(po), len(pn))
    sty = lambda ps: [etree.tostring(p.find(W + "pPr")) if p.find(W + "pPr") is not None else b"" for p in ps]
    ck("mise en forme des paragraphes", sty(po), sty(pn))
    rpr = lambda ps: [sorted(set(etree.tostring(r.find(W + "rPr")) if r.find(W + "rPr") is not None else b"" for r in p.iter(W + "r") if r.find(W + "t") is not None)) for p in ps]
    ck("mise en forme des caractères", rpr(po), rpr(pn))
    ck("sections et mise en page", [etree.tostring(s) for s in ro.iter(W + "sectPr")], [etree.tostring(s) for s in rn.iter(W + "sectPr")])
    ins = lambda r: [(x.text or "").strip() for x in r.iter(W + "instrText")]
    ck("champs (sommaire, renvois, numéros de page)", ins(ro), ins(rn))
    ck("signets", sorted(b.get(W + "name") for b in ro.iter(W + "bookmarkStart")), sorted(b.get(W + "name") for b in rn.iter(W + "bookmarkStart")))
    ck("sauts de page", sum(b.get(W + "type") == "page" for b in ro.iter(W + "br")), sum(b.get(W + "type") == "page" for b in rn.iter(W + "br")))
    def T2(p):                                     # le numéro d'un renvoi de page peut changer
        isref = any("PAGEREF" in (x.text or "") for x in p.iter(W + "instrText"))
        return re.sub(r"\d+$", "", T(p)) if isref else T(p)
    tb = lambda r: [T2(p) for t in r.iter(W + "tbl") for p in t.iter(W + "p")]
    ck("tableaux", tb(ro), tb(rn))
    ck("images", len(list(ro.iter(W + "drawing"))), len(list(rn.iter(W + "drawing"))))
    autres = [f for f in zo.namelist() if f.startswith("word/") and f.endswith(".xml") and f != "word/document.xml"]
    ck("en-têtes, pieds de page, styles, notes", [zo.read(f) for f in autres], [zn.read(f) if f in zn.namelist() else b"" for f in autres])
    s = set(idx)
    hors = [i for i in range(len(po)) if i not in s]
    def strip(p):
        isref = any("PAGEREF" in (x.text or "") for x in p.iter(W + "instrText"))
        return re.sub(r"\d+$", "", T(p)) if isref else T(p)
    ck("tout le texte hors parties traitées (page de garde, résumé, titres, bibliographie, annexes)", [strip(po[i]) for i in hors], [strip(pn[i]) for i in hors])
    return all(l.startswith("OK") for l in out), out
