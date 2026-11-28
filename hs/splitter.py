"""Transformation S grammaticale : découpe les phrases composées françaises
sans jamais créer de fragment sans verbe principal."""
import re

_nlp = None
def nlp():
    global _nlp
    if _nlp is None:
        import spacy
        for name in ("fr_core_news_md", "fr_core_news_lg"):
            try:
                _nlp = spacy.load(name, disable=["ner"]); break
            except OSError:
                continue
        if _nlp is None:
            raise SystemExit("Modèle spaCy français absent : lancer setup.sh")
    return _nlp

DET = "le|la|les|l'|l’|un|une|des|il|elle|ils|elles|on|nous|ce|cette|ces|aucun|aucune|chaque|leur|leurs|sa|son|ses"
def _cap(s): return s[0].upper() + s[1:]

# Règles de base (validées, cycle 6). Chaque règle : (nom, motif, remplacement)
BASE_RULES = [
    ("pv",   re.compile(r" ; ([a-zà-ÿ])"),         lambda m: ". " + m.group(1).upper()),
    ("dp",   re.compile(r" : ([a-zà-ÿ])"),         lambda m: ". " + m.group(1).upper()),
    ("mais", re.compile(r", mais "),                lambda m: ". Mais "),
    ("car",  re.compile(r", (?:car|puisque) "),     lambda m: ". En effet, "),
    ("et",   re.compile(r", et (" + DET + r")(?=[\s'’]|\w)"), lambda m: ". " + _cap(m.group(1))),
]
# Règles candidates (banc d'essai). Ajoutées à RULES quand le journal les valide.
EXTRA_RULES = {
    "cequi":   (re.compile(r", ce qui "),                    lambda m: ". Cela "),
    "donc":    (re.compile(r", (?:et )?donc "),               lambda m: ". Donc, "),
    "tandis":  (re.compile(r", tandis qu(?:e |')"),           lambda m: ". En revanche, " + ("" if m.group(0).endswith("e ") else "")),
    "or":      (re.compile(r", or "),                         lambda m: ". Or, "),
    "cad":     (re.compile(r", c'est-à-dire qu(?:e |')"),     lambda m: ". Autrement dit, "),
    "desorte": (re.compile(r", (?:de sorte|si bien|de telle sorte) qu(?:e |')"), lambda m: ". De ce fait, "),
    "puis":    (re.compile(r", puis (?=(?:" + DET + r")\b)"), lambda m: ". Ensuite, "),
    "alors":   (re.compile(r", alors qu(?:e |')"),            None),  # interdit : change le sens
}
ABBR = r"(?<!\bal)(?<!\bp)(?<!\bcf)(?<!\bex)(?<!\bvs)(?<!\bfig)(?<!\bréf)"
SENT_END = re.compile(ABBR + r"[.!?»](?=\s+[A-ZÀ-ÝÉ«*(\[]|\s*$)")

def _left(t, i):
    b = 0
    for m in SENT_END.finditer(t, 0, i): b = m.end()
    return t[b:i]
def _right(t, j):
    m = SENT_END.search(t, j)
    return t[j:(m.end() if m else len(t))]

_cache = {}
BAD_START = {"et", "ou", "avec", "sans", "plus", "pour", "puis", "aussi", "ni"}
SUB = ("acl", "advcl", "parataxis", "appos", "ccomp", "xcomp", "dislocated", "vocative", "list", "nmod", "obl", "obj", "iobj", "amod")
def _in_main(t):
    while True:
        if t.dep_.startswith(SUB): return False
        if t.dep_ == "ROOT" or t.head is t: return True
        t = t.head
def main_clause(s):
    """Vrai si le segment est une phrase autonome : un verbe conjugué de
    proposition principale (hors relative, incise, circonstancielle) et un sujet
    rattaché à la principale."""
    s = s.replace("*", "").strip()
    if not s: return False
    if s in _cache: return _cache[s]
    first = s.split()[0].lower().strip(",")
    ok = False
    if first not in BAD_START:
        d = nlp()(s[0].upper() + s[1:])
        fin = lambda t: t.pos_ in ("VERB", "AUX") and "Fin" in t.morph.get("VerbForm")
        verb = any(fin(t) and _in_main(t) for t in d)
        subj = any((t.dep_.startswith(("nsubj", "csubj")) or t.dep_ == "expl:subj") and _in_main(t.head) for t in d)
        ok = verb and subj
    _cache[s] = ok
    return ok

def left_ok(s):
    """Côté gauche : il commençait déjà une phrase dans l'original ; il suffit
    qu'il contienne un verbe conjugué hors relative."""
    s = s.replace("*", "").strip()
    if not s: return False
    if main_clause(s): return True
    d = nlp()(s[0].upper() + s[1:])
    return any(t.pos_ in ("VERB", "AUX") and "Fin" in t.morph.get("VerbForm") and not t.dep_.startswith("acl") for t in d)

def S(text, rules=None, log=None):
    """Applique les règles dans l'ordre ; une découpe n'est faite que si les
    deux phrases obtenues sont autonomes."""
    rules = rules or [(n, p, r) for n, p, r in BASE_RULES]
    for name, pat, rep in rules:
        if rep is None: continue
        out, pos = [], 0
        for m in pat.finditer(text):
            L = _left(text, m.start())
            k = m.end() - (len(m.group(1)) if m.lastindex else 0)
            R = _right(text, k)
            Rv = R if m.lastindex else rep(m)[2:] + R      # la phrase de droite telle qu'elle sera écrite
            ok = left_ok(L) and main_clause(Rv)
            out.append(text[pos:m.start()]); out.append(rep(m) if ok else m.group(0)); pos = m.end()
            if log is not None: log.append((name, ok, L[-40:], R[:60]))
        out.append(text[pos:]); text = "".join(out)
    return text
