"""Met à jour tous les numéros de page en cache (sommaire, table des
illustrations, listes de sigles, renvois PAGEREF) après réécriture.
Principe : rendre l'original et le final avec LibreOffice ; pour chaque champ,
retrouver la page du signet visé dans les deux rendus ;
nouveau numéro = numéro Word d'origine + (page finale - page d'origine)."""
import re, subprocess, os, glob
from .docx_io import W

N = lambda s: re.sub(r"[^a-zà-ÿœ0-9]", "", s.lower())

def to_pdf(docx, outdir):
    os.makedirs(outdir, exist_ok=True)
    wrap = glob.glob("/root/.claude/skills/**/docx/scripts/office/soffice.py", recursive=True) + glob.glob("/mnt/skills/**/docx/scripts/office/soffice.py", recursive=True)
    cmd = (["python3", wrap[0]] if wrap else ["soffice"]) + ["--headless", "--convert-to", "pdf", "--outdir", outdir, docx]
    subprocess.run(cmd, capture_output=True, timeout=900)
    return os.path.join(outdir, os.path.splitext(os.path.basename(docx))[0] + ".pdf")

def pdf_stream(pdf):
    """Texte normalisé de tout le PDF + début de chaque page dans ce texte."""
    out = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True).stdout
    starts, buf = [], []
    for pg in out.split("\f"):
        starts.append(sum(map(len, buf))); buf.append(N(pg))
    return "".join(buf), starts

def page_of(starts, pos):
    k = 0
    for i, s in enumerate(starts):
        if s <= pos: k = i
    return k

def fields(doc):
    """Champs PAGEREF dont le résultat est un nombre : (signet, noeuds du résultat)."""
    out = []
    for p in doc.ps:
        state, name, res = 0, None, []
        for el in p.iter(W + "fldChar", W + "instrText", W + "t"):
            if el.tag == W + "instrText":
                m = re.search(r"PAGEREF\s+(\S+)", el.text or "")
                if m: state, name, res = 1, m.group(1), []
            elif el.tag == W + "fldChar":
                ty = el.get(W + "fldCharType")
                if ty == "separate" and state == 1: state = 2
                elif ty == "end" and state == 2:
                    if re.fullmatch(r"\d+", "".join(x.text or "" for x in res).strip()): out.append((name, res))
                    state = 0
            elif state == 2: res.append(el)
    return out

def doc_stream(doc, first):
    """Texte normalisé du document à partir du paragraphe `first`, avec la
    position de chaque signet dans ce texte."""
    buf, marks, n, ends = [], {}, 0, []
    started = False
    for k, p in enumerate(doc.ps):
        if k == first: started = True
        if not started: continue
        for el in p.iter(W + "t", W + "bookmarkStart"):
            if el.tag == W + "bookmarkStart": marks.setdefault(el.get(W + "name"), n)
            else:
                s = N(el.text or ""); buf.append(s); n += len(s)
        ends.append(n)
    return ("".join(buf), ends), marks

def locate(doc_text, pos, pdf_text, body_from):
    text, ends = doc_text
    end = next((e for e in ends if e > pos), len(text))
    if end - pos < 6:                              # paragraphe vide : prendre le suivant
        end = next((e for e in ends if e > pos + 6), len(text))
    for L in (40, 24, 16):
        snip = text[pos:min(end, pos + L)]
        if len(snip) < 16: return None             # trop court : ambigu, on déduira du voisin
        occ = text.count(snip, 0, pos)             # même occurrence que dans le document
        i, k = body_from - 1, -1
        while k < occ:
            i = pdf_text.find(snip, i + 1)
            if i < 0: break
            k += 1
        if i >= 0: return i
    return None

def update(orig_docx, new_docx, doc_new, workdir, doc_orig=None, first=None):
    """doc_new : Doc du dossier final, modifié en place. doc_orig : Doc de l'original
    (même structure). first : premier paragraphe du corps (titre de la 1re partie)."""
    to, so = pdf_stream(to_pdf(orig_docx, os.path.join(workdir, "pdf_o")))
    tn, sn = pdf_stream(to_pdf(new_docx, os.path.join(workdir, "pdf_n")))
    xo, mo = doc_stream(doc_orig, first); xn, mn = doc_stream(doc_new, first)
    def start(x, t):
        x = x[0]                               # début du corps dans le PDF (après le sommaire)
        for off in (120, 300, 600, 1000):
            i = t.find(x[off:off + 40])
            if i >= 0: return max(0, i - off - 100)
        return -1
    bo, bn = start(xo, to), start(xn, tn)
    if bo < 0 or bn < 0: return [], -1
    F = fields(doc_new); cache = {}
    for name, _ in F:
        if name in cache: continue
        d = None
        if name in mo and name in mn:
            a = locate(xo, mo[name], to, bo); b = locate(xn, mn[name], tn, bn)
            if a is not None and b is not None: d = page_of(sn, b) - page_of(so, a)
        cache[name] = d
    miss = [n for n, d in cache.items() if d is None]
    known = sorted((mo[n], d) for n, d in cache.items() if d is not None and n in mo)
    for n in miss:                                  # signet introuvable : décalage du signet le plus proche qui suit
        if n in mo and known:
            nxt = [d for p, d in known if p >= mo[n]]
            cache[n] = nxt[0] if nxt else known[-1][1]
    changes = []
    for name, res in F:
        d = cache[name]
        if d:
            old = int("".join(x.text or "" for x in res)); res[0].text = str(old + d)
            for x in res[1:]: x.text = ""
            changes.append((name, old, old + d))
    return changes, len(miss)
