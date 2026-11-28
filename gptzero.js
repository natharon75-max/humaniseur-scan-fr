// Aide injectée dans app.gptzero.me (navigateur intégré, compte GPTZero connecté).
// Chargement : if(!window.HS) eval(await (await fetch(URL_RAW+'?'+Date.now())).text())
// Chaque fonction renvoie une valeur courte pour économiser les tokens.
window.HS = (() => {
  const SS = sessionStorage, sleep = ms => new Promise(r => setTimeout(r, ms));
  const ed = () => document.querySelector('.tiptap.ProseMirror');
  const docId = () => (location.pathname.match(/documents\/([\w-]+)/) || [])[1];
  const N = s => s.replace(/\s+/g, '').replace(/\*/g, '').replace(/[’‘]/g, "'").toLowerCase();
  const h = s => { let x = 5381; for (const c of s) x = ((x * 33) ^ c.codePointAt(0)) >>> 0; return x.toString(36); };
  const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const get = k => JSON.parse(SS.getItem('hs_' + k) || 'null');
  const set = (k, v) => SS.setItem('hs_' + k, JSON.stringify(v));

  // Récupère le texte chiffré (AES-GCM) publié sur GitHub et le garde dans la session.
  async function load(url, key) {
    const p = await (await fetch(url)).json();
    const k = await crypto.subtle.importKey('raw', b64(key), 'AES-GCM', false, ['decrypt']);
    const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64(p.iv) }, k, b64(p.data));
    const d = JSON.parse(new TextDecoder().decode(plain));
    set('data', d);
    return Object.fromEntries(Object.entries(d).map(([n, v]) => [n, v.length]));
  }
  // Repli sans GitHub : le texte est passé directement (coûte des tokens).
  function put(name, chunks) { const d = get('data') || {}; d[name] = chunks; set('data', d); return chunks.length; }

  async function paste(T) {
    const e = ed(); if (!e) throw 'éditeur GPTZero introuvable : cliquer sur New Scan';
    const sel = () => { e.focus(); const s = getSelection(), r = document.createRange(); r.selectNodeContents(e); s.removeAllRanges(); s.addRange(r); };
    sel(); await sleep(150); document.execCommand('delete'); await sleep(300);
    sel(); await sleep(150);
    const dt = new DataTransfer(); dt.setData('text/plain', T);
    e.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
  }
  // Colle le bloc k du lot `name` puis lance le scan (≈ 12 s).
  // Crédits restants affichés par GPTZero (ex. « 12K/300K »), ou null s'ils ne sont pas affichés.
  function credits() { const m = document.body.innerText.match(/([\d.,]+K?)\s*\/\s*([\d.,]+K?)\s*credits left/i); return m ? m[1] + '/' + m[2] : null; }
  async function go(name, k) {
    const T = get('data')[name][k];
    if (!ed()) { const n = [...document.querySelectorAll('button,a,div')].find(b => b.innerText && b.innerText.trim() === 'New Scan'); if (n) { n.click(); await sleep(3000); } }
    const c = credits(); if (c && /^0\b/.test(c)) return 'quota GPTZero épuisé (' + c + ')';
    await paste(T); await sleep(10000);
    const len = (ed().innerText || '').length;
    if (Math.abs(len - T.length) > T.length * 0.03 + 50) return 'collage incorrect : ' + len + ' caractères au lieu de ' + T.length;
    const b = [...document.querySelectorAll('button')].find(b => ['Scan', 'Re-scan', 'Analyser', 'Analyser à nouveau'].includes(b.innerText.trim()));
    if (!b) return 'bouton Scan introuvable';
    set('exp', { p: N(T.slice(0, 200)).slice(0, 60), t: Date.now(), name, k });
    b.click();
    return [T.length, len];
  }
  async function history() {
    const id = docId(); if (!id) return null;
    const j = await (await fetch('https://api.gptzero.me/v2/scan-history/' + id, { credentials: 'include' })).json();
    return j.data.document;
  }
  // Attend le résultat du dernier scan (≤ 38 s par appel ; rappeler si 'attente').
  async function res() {
    const exp = get('exp');
    for (let i = 0; i < 9; i++) {
      const H = await history();
      if (H) {
        const L = x => (x.inputText || '').length;
        const tm = Math.max(...H.map(x => Date.parse(x.createdAt))); const cur = H.filter(x => tm - Date.parse(x.createdAt) < 20000);
        const full = cur.filter(x => x.outputJson && x.outputJson.class_probabilities).sort((a, b) => L(b) - L(a))[0];
        if (full && N(full.inputText.slice(0, 200)).slice(0, 60) === exp.p) {
          const pages = cur.filter(x => x !== full && x.outputJson && x.outputJson.sentences).sort((a, b) => a.createdAt < b.createdAt ? -1 : 1);
          const S = []; for (const x of pages) for (const s of x.outputJson.sentences) S.push([Math.round(s.generated_prob * 100), s.sentence.trim()]);
          const r = get('res') || {}; r[exp.name + ':' + exp.k] = { ai: full.outputJson.class_probabilities.ai, len: L(full), S }; set('res', r);
          return [exp.name, exp.k, Math.round(full.outputJson.class_probabilities.ai * 1000) / 10, L(full)];
        }
      }
      await sleep(4000);
    }
    return 'attente';
  }
  // Scores de tous les blocs scannés : {lot:k -> % IA}
  const scores = () => Object.fromEntries(Object.entries(get('res') || {}).map(([k, v]) => [k, Math.round(v.ai * 1000) / 10]));
  // Phrases >= 50 % des blocs d'un lot, sous forme compacte : h25,longueur,prob,h12;...
  function flags(name) {
    const r = get('res') || {}, out = [];
    Object.keys(r).filter(k => k.startsWith(name + ':')).sort((a, b) => +a.split(':')[1] - +b.split(':')[1])
      .forEach(k => r[k].S.forEach(([p, s]) => { if (p >= 50) { const n = N(s); out.push([h(n.slice(0, 25)), n.length, p, h(n.slice(-12))].join(',')); } }));
    return out.join(';');
  }
  const reset = () => { ['res', 'exp'].forEach(k => SS.removeItem('hs_' + k)); return 'ok'; };
  return { load, put, go, res, scores, flags, reset, credits, ready: () => !!ed() };
})();
'HS prêt';
