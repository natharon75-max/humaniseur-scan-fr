#!/usr/bin/env python3
"""Humaniseur calibré GPTZero — pipeline autonome.

  hs.py prepare  DOC.docx TRAVAIL/          repère les parties, prépare le texte
  hs.py split    TRAVAIL/ [--rules base]    découpage grammatical des phrases
  hs.py bench    TRAVAIL/                   prépare le banc d'essai (variantes)
  hs.py payload  TRAVAIL/ [--repo DIR]      chiffre les blocs, les publie sur GitHub
  hs.py finalize TRAVAIL/ [--flags F]       vérifie, met à jour le sommaire, surligne
  hs.py clean    TRAVAIL/ --repo DIR        vide la branche de transfert
Toutes les sorties sont courtes : seules les lignes utiles s'affichent."""
import sys, os, json, re, shutil, base64, subprocess, argparse, secrets, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hs.docx_io import Doc, unpack, pack, W
from hs import splitter, verify, toc, highlight

MAXC = 45000

def state(work, data=None):
    p = os.path.join(work, "state.json")
    if data is None: return json.load(open(p))
    json.dump(data, open(p, "w"), ensure_ascii=False, indent=1)

def chunks(doc, idx):
    out, cur, n = [], [], 0
    for i in idx:
        t = doc.text(doc.ps[i]).strip()
        if n + len(t) > MAXC and cur: out.append("\n".join(cur)); cur, n = [], 0
        cur.append(t); n += len(t) + 1
    if cur: out.append("\n".join(cur))
    return out

def cmd_prepare(a):
    os.makedirs(a.work, exist_ok=True)
    shutil.copy(a.docx, os.path.join(a.work, "orig.docx"))
    unpack(a.docx, os.path.join(a.work, "x"))
    d = Doc(os.path.join(a.work, "x"))
    secs = d.sections()
    if not any(s["traite"] for s in secs):
        sys.exit("Aucun titre de niveau 1 trouvé : le document doit utiliser les styles de titre de Word.")
    idx = d.body_paras(secs)
    ch = chunks(d, idx)
    state(a.work, {"nom": os.path.splitext(os.path.basename(a.docx))[0], "sections": secs, "idx": idx, "chunks": {"orig": ch}})
    print("Parties traitées :", " | ".join(f"{s['titre'][:30]}" for s in secs if s["traite"]))
    print("Exclues :", " | ".join(f"{s['titre'][:30]}" for s in secs if not s["traite"]) or "aucune")
    print(f"{len(idx)} paragraphes, {sum(map(len, ch))} caractères, {len(ch)} bloc(s) de scan")

def rules_from(spec):
    r = list(splitter.BASE_RULES)
    for name in (spec or "").split("+"):
        if name in splitter.EXTRA_RULES and splitter.EXTRA_RULES[name][1]:
            r.append((name, *splitter.EXTRA_RULES[name]))
    return r

def cmd_split(a):
    st = state(a.work); d = Doc(os.path.join(a.work, "x"))
    rules = rules_from(a.rules); log = []; n = 0
    for i in st["idx"]:
        p = d.ps[i]; t = d.text(p)
        new = re.sub(r"(?<=\S)  +(?=\S)", " ", splitter.S(t, rules, log))
        if d.set_text(p, new): n += 1
    d.save()
    st["chunks"]["s"] = chunks(d, st["idx"]); st["rules"] = a.rules or "base"; state(a.work, st)
    ok = sum(1 for x in log if x[1]); ko = len(log) - ok
    print(f"Découpes faites : {ok} | refusées (fragment évité) : {ko} | paragraphes modifiés : {n}")

def cmd_bench(a):
    """Extrait témoin (~30 000 caractères, le plus riche en motifs candidats) :
    variante « base » et variante « tout » (base + toutes les règles candidates).
    Scanner chaque variante deux fois ; adopter les candidates si « tout » gagne > 3 points."""
    st = state(a.work)
    unpack(os.path.join(a.work, "orig.docx"), os.path.join(a.work, "bench_src")); o = Doc(os.path.join(a.work, "bench_src"))
    texts = [o.text(o.ps[i]) for i in st["idx"]]
    cnt = lambda t: sum(len(v[0].findall(t)) for v in splitter.EXTRA_RULES.values() if v[1])
    best, start = -1, 0
    for k in range(len(texts)):
        n, j, s = 0, k, 0
        while j < len(texts) and n < 30000: s += cnt(texts[j]); n += len(texts[j]); j += 1
        if s > best: best, start = s, k
    win, n, j = [], 0, start
    while j < len(texts) and n < 30000: win.append(texts[j]); n += len(texts[j]); j += 1
    allx = "+".join(k for k, v in splitter.EXTRA_RULES.items() if v[1])
    logb, logt = [], []
    base = "\n".join(splitter.S(t, rules_from(""), logb) for t in win)
    tout = "\n".join(splitter.S(t, rules_from(allx), logt) for t in win)
    st["chunks"]["bench"] = [base, tout]; state(a.work, st)
    extra = sum(1 for x in logt if x[1] and x[0] not in dict((r[0], 1) for r in splitter.BASE_RULES))
    print(f"Extrait de {n} caractères | motifs candidats : {best} | découpes candidates faites : {extra} | bench 0 = base, 1 = tout")

def cmd_payload(a):
    """Chiffre (AES-256-GCM) les blocs et, avec --repo, les publie sur la branche hs-transfert.
    La clé n'est jamais écrite dans le dépôt."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    st = state(a.work); key = AESGCM.generate_key(256); iv = secrets.token_bytes(12)
    data = AESGCM(key).encrypt(iv, json.dumps(st["chunks"], ensure_ascii=False).encode(), None)
    payload = {"iv": base64.b64encode(iv).decode(), "data": base64.b64encode(data).decode()}
    k64 = base64.b64encode(key).decode()
    if not a.repo:
        json.dump(payload, open(os.path.join(a.work, "payload.json"), "w")); print("CLE", k64); return
    r = a.repo; run = lambda *c: subprocess.run(["git", "-C", r, *c], capture_output=True, text=True)
    remote = run("remote", "get-url", "origin").stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", remote)
    tmp = os.path.join(a.work, "transfert_git"); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    g = lambda *c: subprocess.run(["git", "-C", tmp, *c], capture_output=True, text=True)
    g("init", "-q"); g("checkout", "-q", "-b", "hs-transfert")
    json.dump(payload, open(os.path.join(tmp, "data.json"), "w"))
    g("add", "data.json"); g("-c", "user.name=hs", "-c", "user.email=hs@localhost", "commit", "-qm", "transfert chiffré")
    g("remote", "add", "origin", remote)
    p = g("push", "-qf", "origin", "hs-transfert")
    if p.returncode: sys.exit("Échec de l'envoi sur GitHub : " + p.stderr[-300:])
    sha = g("rev-parse", "HEAD").stdout.strip()
    print(f"URL https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{sha}/data.json")
    print("CLE", k64)

def cmd_clean(a):
    """Écrase la branche hs-transfert par un fichier vide (la suppression n'est pas toujours permise)."""
    r = a.repo; remote = subprocess.run(["git", "-C", r, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    tmp = os.path.join(a.work, "transfert_git"); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    g = lambda *c: subprocess.run(["git", "-C", tmp, *c], capture_output=True, text=True)
    g("init", "-q"); g("checkout", "-q", "-b", "hs-transfert"); open(os.path.join(tmp, "data.json"), "w").write("{}")
    g("add", "data.json"); g("-c", "user.name=hs", "-c", "user.email=hs@localhost", "commit", "-qm", "vide"); g("remote", "add", "origin", remote)
    p = g("push", "-qf", "origin", "hs-transfert"); print("Branche de transfert vidée" if not p.returncode else "Échec : " + p.stderr[-200:])

def cmd_finalize(a):
    st = state(a.work); nom = st["nom"]; out = os.path.join(a.work, "livrables"); os.makedirs(out, exist_ok=True)
    orig = os.path.join(a.work, "orig.docx"); propre = os.path.join(out, f"{nom}_humanise.docx")
    pack(os.path.join(a.work, "x"), propre)
    rep = ["# Rapport humaniseur", ""]
    ok1, l1 = verify.information(orig, propre, st["idx"]); rep += ["## Information"] + l1 + [""]
    d = Doc(os.path.join(a.work, "x")); ch = []
    if not a.no_toc:
        unpack(orig, os.path.join(a.work, "o"))
        first = next(s["debut"] for s in st["sections"] if s["traite"])
        ch, miss = toc.update(orig, propre, d, a.work, Doc(os.path.join(a.work, "o")), first); d.save(); pack(os.path.join(a.work, "x"), propre)
    else: miss = 0
    rep += ["## Numéros de page", f"{len(ch)} numéros de page mis à jour (sommaire, listes, renvois)" + (f" ({miss} déduits du signet voisin)" if miss else "") + (". Dans Word : clic droit sur le sommaire > Mettre à jour les champs pour confirmer." if ch else ""), ""]
    ok2, l2 = verify.structure(orig, propre, st["idx"]); rep += ["## Structure"] + l2 + [""]
    if a.flags:
        hl = os.path.join(a.work, "hl"); shutil.rmtree(hl, ignore_errors=True); shutil.copytree(os.path.join(a.work, "x"), hl)
        dh = Doc(hl); f, m = highlight.apply(dh, st["idx"], open(a.flags).read()); dh.save()
        sur = os.path.join(out, f"{nom}_surligne.docx"); pack(hl, sur)
        rep += ["## Surlignage", f"{f} phrases surlignées, {m} non retrouvées", "Rouge clair : ≥ 80 % IA (à réécrire en priorité) ; rosé : 50-79 %", ""]
    val = glob.glob("/root/.claude/skills/**/docx/scripts/office/validate.py", recursive=True) + glob.glob("/mnt/skills/**/docx/scripts/office/validate.py", recursive=True)
    for f in sorted(glob.glob(os.path.join(out, "*.docx"))):
        if val:
            r = subprocess.run(["python3", val[0], f, "--original", orig], capture_output=True, text=True)
            rep.append(f"Validation {os.path.basename(f)} : " + ("OK" if "PASSED" in r.stdout else "À VÉRIFIER"))
    open(os.path.join(out, "rapport.md"), "w").write("\n".join(rep))
    print("\n".join(l for l in rep if l.startswith(("ÉCART", "Validation", "#")) or "mis à jour" in l or "surlignées" in l))
    print("Livrables :", ", ".join(sorted(os.listdir(out))))

if __name__ == "__main__":
    P = argparse.ArgumentParser(); S = P.add_subparsers(dest="c", required=True)
    x = S.add_parser("prepare"); x.add_argument("docx"); x.add_argument("work")
    x = S.add_parser("split"); x.add_argument("work"); x.add_argument("--rules", default="")
    x = S.add_parser("bench"); x.add_argument("work")
    x = S.add_parser("payload"); x.add_argument("work"); x.add_argument("--repo")
    x = S.add_parser("clean"); x.add_argument("work"); x.add_argument("--repo", required=True)
    x = S.add_parser("finalize"); x.add_argument("work"); x.add_argument("--flags"); x.add_argument("--no-toc", action="store_true")
    a = P.parse_args(); globals()["cmd_" + a.c](a)
