"""Lecture et modification d'un .docx sans toucher à la mise en forme."""
import re, zipfile, shutil, os, copy, difflib
from lxml import etree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
XS = "{http://www.w3.org/XML/1998/namespace}space"
EXCLU = re.compile(r"r[ée]sum[ée]|abstract|sommaire|table des|remerciement|glossaire|abr[ée]viation|sigles|liste des|bibliograph|r[ée]f[ée]rences|annexe|webographie|index|d[ée]dicace|avant-propos|pr[ée]ambule|charte", re.I)
FIN = re.compile(r"bibliograph|r[ée]f[ée]rences|annexe|webographie", re.I)

def unpack(docx, folder):
    shutil.rmtree(folder, ignore_errors=True)
    zipfile.ZipFile(docx).extractall(folder)

def pack(folder, out):
    if os.path.exists(out): os.remove(out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, folder))

class Doc:
    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "word", "document.xml")
        self.tree = etree.parse(self.path)
        self.body = self.tree.getroot().find(W + "body")
        self.ps = list(self.body.iter(W + "p"))
        self._levels = self._style_levels()

    def save(self):
        self.tree.write(self.path, xml_declaration=True, encoding="UTF-8", standalone=True)

    def _style_levels(self):
        lv, based = {}, {}
        sp = os.path.join(self.folder, "word", "styles.xml")
        if not os.path.exists(sp): return lv
        for s in etree.parse(sp).getroot().iter(W + "style"):
            sid = s.get(W + "styleId"); o = s.find(W + "pPr/" + W + "outlineLvl")
            if o is not None: lv[sid] = int(o.get(W + "val"))
            b = s.find(W + "basedOn")
            if b is not None: based[sid] = b.get(W + "val")
        for sid in list(based):
            cur, seen = sid, set()
            while cur not in lv and cur in based and cur not in seen:
                seen.add(cur); cur = based[cur]
            if cur in lv and sid not in lv: lv[sid] = lv[cur]
        return lv

    def style(self, p):
        s = p.find(W + "pPr/" + W + "pStyle")
        return s.get(W + "val") if s is not None else ""

    def level(self, p):
        o = p.find(W + "pPr/" + W + "outlineLvl")
        if o is not None: return int(o.get(W + "val"))
        return self._levels.get(self.style(p))

    @staticmethod
    def text(p):
        return "".join(t.text or "" for t in p.iter(W + "t"))

    @staticmethod
    def in_table(p):
        return any(a.tag == W + "tbl" for a in p.iterancestors())

    def is_caption(self, p):
        st = self.style(p).lower()
        return "gende" in st or "caption" in st or bool(re.match(r"^(Tableau|Figure|Table|Fig\.)\s+[IVX\d]+\s*[:.–-]", self.text(p)))

    def sections(self):
        """Titres de niveau 1 (hors sommaire) -> [(titre, début, fin, traité ?)]"""
        heads = [i for i, p in enumerate(self.ps) if self.level(p) == 0 and not self.in_table(p) and self.text(p).strip()]
        # titre de bibliographie ou d'annexes sans style de titre : il ferme la dernière partie
        stops = [i for i, p in enumerate(self.ps) if heads and i > heads[0] and not self.in_table(p)
                 and len(self.text(p).strip()) < 60 and re.match(r"^\s*(\d+[.)]?\s*)?(bibliograph|r[ée]f[ée]rences|annexe|webographie)", self.text(p), re.I)
                 and not self.style(p).upper().startswith(("TOC", "TM"))]
        if stops and stops[0] not in heads: heads = sorted(set(heads + [stops[0]]))
        secs, fin = [], False
        for k, i in enumerate(heads):
            j = heads[k + 1] if k + 1 < len(heads) else len(self.ps)
            t = self.text(self.ps[i]).strip()
            if FIN.search(t): fin = True
            secs.append({"titre": t, "debut": i, "fin": j, "traite": not fin and not EXCLU.search(t)})
        return secs

    def body_paras(self, secs=None):
        """Indices des paragraphes de texte courant des parties traitées."""
        out = []
        for s in (secs or self.sections()):
            if not s["traite"]: continue
            for i in range(s["debut"], s["fin"]):
                p = self.ps[i]
                if self.level(p) is not None or self.in_table(p) or self.is_caption(p): continue
                if len(self.text(p).strip()) < 2: continue
                out.append(i)
        return out

    def set_text(self, p, new):
        """Remplace le texte du paragraphe par `new` en ne modifiant que les
        caractères qui changent : chaque run garde sa mise en forme."""
        nodes = list(p.iter(W + "t"))
        old = "".join(t.text or "" for t in nodes)
        if old == new: return False
        owner = []
        for k, t in enumerate(nodes): owner += [k] * len(t.text or "")
        buf = [list(t.text or "") for t in nodes]
        pos = [None] * len(old)
        c = [0] * len(nodes)
        for i, k in enumerate(owner): pos[i] = (k, c[k]); c[k] += 1
        ops = difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
        for tag, i1, i2, j1, j2 in reversed(ops):
            if tag == "equal": continue
            if i1 < len(old): k, off = pos[i1]
            else: k, off = pos[-1][0], len(buf[pos[-1][0]])
            # supprime i1..i2 (peut couvrir plusieurs noeuds)
            for i in range(i2 - 1, i1 - 1, -1):
                kk, oo = pos[i]; buf[kk][oo] = ""
            buf[k].insert(off, new[j1:j2])
        for t, b in zip(nodes, buf):
            t.text = "".join(b); t.set(XS, "preserve")
        return True
