---
name: humaniseur-scan-fr
description: Humaniser un document Word en français (mémoire, thèse, rapport) contre GPTZero, de façon autonome et économe en tokens : découpage grammatical des phrases, scan automatique, vérification complète de l'information et de la mise en page, puis document surligné des passages à réécrire soi-même.
---

# Humaniseur calibré GPTZero (français)

Pipeline **mécanique** : aucune réécriture par le modèle, aucun texte recopié dans la conversation. Le modèle ne fait qu'enchaîner des commandes. Les scripts vivent dans un dépôt public : <https://github.com/natharon75-max/humaniseur-scan-fr>.

Ce que fait le skill, sur n'importe quel .docx français dont les parties ont des styles de titre Word :
1. repère seul les parties à traiter (exclut page de garde, résumé, sommaire, tableaux, légendes, bibliographie, annexes) ;
2. découpe les phrases composées (`;`, `:`, `, mais`, `, car`, `, et + sujet`) **seulement si** les deux phrases obtenues ont un verbe principal et un sujet (analyse spaCy) ;
3. fait scanner le texte par GPTZero dans le navigateur intégré ;
4. vérifie que rien n'est perdu (chiffres, références [n], pourcentages, sigles, auteurs, mots, mise en forme, champs, tableaux, bibliographie) et met à jour les numéros de page du sommaire et des listes ;
5. rend deux fichiers : la version humanisée et une version surlignée (rouge clair ≥ 80 % IA, rosé 50-79 %) que l'auteur réécrit de sa plume.

Gains mesurés (mémoire de 100 pages) : Discussion 87 → 36 %, Méthode 87 → 47 %, texte entier ≈ 46 %. Ne jamais promettre un score : un même texte varie d'environ ±6 points d'un scan à l'autre.

## Règles d'économie (obligatoires)
- Ne jamais afficher, lire ni recopier le texte du document dans la conversation. Tout passe par les scripts et par le transfert chiffré.
- Chaque commande et chaque appel JavaScript renvoie quelques lignes au plus. Ne pas relire les fichiers produits : `rapport.md` est déjà résumé par `finalize`.
- Pas de liste de tâches, pas de narration entre les étapes : une phrase au début, le résultat à la fin.

## 1. Lancement : une seule série de questions
Si aucun .docx n'est joint, le demander. Puis **un seul** AskUserQuestion, et plus aucune question ensuite (sauf blocage : connexion GPTZero, quota) :
- **Seuil visé** : 45 % (recommandé) / 30 % / 60 %.
- **Envoi du texte à GPTZero** :
  - *Chiffré via GitHub (recommandé, 0 token)* : nécessite un dépôt GitHub **public** de l'utilisateur (n'importe lequel), attaché à la session avec droit d'écriture. Le texte y est déposé chiffré (AES-256), sur une branche `hs-transfert` supprimée à la fin ; la clé ne quitte jamais la conversation.
  - *Collage direct* : sans GitHub, mais coûte environ 1 token pour 3 à 4 caractères de texte.
  - *Sans scan* : découpage et vérifications seulement, pas de surlignage.

## 2. Installation (une commande, ≈ 10 s)
```bash
git clone -q --depth 1 https://github.com/natharon75-max/humaniseur-scan-fr /tmp/hs && sh /tmp/hs/setup.sh
```

## 3. Préparation et découpage
```bash
python3 /tmp/hs/hs.py prepare "<fichier.docx>" /tmp/hsw
python3 /tmp/hs/hs.py split /tmp/hsw
```
`prepare` affiche les parties traitées et exclues et le nombre de blocs de scan (≤ 45 000 caractères chacun). Si aucune partie n'est trouvée, le document n'utilise pas les styles de titre : le dire et s'arrêter.

## 4. Scan GPTZero (navigateur intégré)
Si l'option *Sans scan* a été choisie, passer à l'étape 5 sans `--flags`.

1. **Envoi** :
   - *GitHub* : attacher le dépôt choisi avec `add_repo` (accès push), le cloner, puis
     `python3 /tmp/hs/hs.py payload /tmp/hsw --repo <clone>` → affiche `URL` et `CLE`.
   - *Collage direct* : `python3 -c "import json;print(json.dumps(json.load(open('/tmp/hsw/state.json'))['chunks']['s'],ensure_ascii=False))"`, puis passer ce tableau à `HS.put('s', [...])`.
2. Ouvrir `https://app.gptzero.me` dans le navigateur intégré. Si la page demande une connexion, demander à l'utilisateur de se connecter (ne jamais saisir de mot de passe), puis continuer.
3. Charger l'aide, puis le texte, en un appel JavaScript :
   ```js
   if(!window.HS) eval(await (await fetch('https://raw.githubusercontent.com/natharon75-max/humaniseur-scan-fr/main/gptzero.js?'+Date.now())).text());
   await HS.load('<URL>','<CLE>')
   ```
   Après toute navigation de la page (un premier scan crée un document et change l'URL), refaire seulement la première ligne : le texte reste en mémoire de session.
4. Pour chaque bloc k (0, 1, …) : `await HS.go('s',k)` (≈ 12 s), puis `await HS.res()` jusqu'à obtenir `[lot, k, %IA, longueur]` (rappeler si `'attente'`). Un appel JavaScript est coupé à 45 s : ne jamais attendre plus de 38 s dans un même appel.
5. Score global = moyenne des %IA pondérée par la longueur des blocs.
6. `HS.flags('s')` renvoie les phrases ≥ 50 % sous forme compacte (`hash,longueur,prob,hash;…`) : l'écrire tel quel dans `/tmp/hsw/flags.txt`.

Un seul scan par bloc suffit : le découpage est déterministe, refaire un scan ne ferait que mesurer le bruit.

## 5. Finalisation (une commande, ≈ 30 s)
```bash
python3 /tmp/hs/hs.py finalize /tmp/hsw --flags /tmp/hsw/flags.txt
```
Elle vérifie l'information et la structure, met à jour les numéros de page en cache (sommaire, table des illustrations, listes de sigles, renvois) d'après un rendu LibreOffice de l'original et du final, surligne, valide les fichiers et écrit `rapport.md`. Toute ligne `ÉCART` doit être expliquée à l'utilisateur : ne jamais livrer en la passant sous silence.

Ensuite, avec l'option GitHub : `git -C <clone> push -q origin --delete hs-transfert`.

## 6. Livraison
Envoyer `/tmp/hsw/livrables/*_humanise.docx` et `*_surligne.docx`. Réponse courte :
- score par bloc et score global, seuil atteint ou non ;
- légende du surlignage : rouge clair ≥ 80 % (à réécrire en priorité), rosé 50-79 % ;
- résultat des vérifications (une ligne) et nombre de numéros de page mis à jour, à confirmer dans Word (clic droit sur le sommaire > Mettre à jour les champs) ;
- conseil : réécrire d'abord les paragraphes rouges les plus longs, en changeant la structure des phrases plutôt que les mots (voir annexe).

## 7. Interdits
- Réécrire le style du texte après le découpage, ou réécrire par le modèle : sur un texte long, cela fait remonter le score (87 → 90 %) pour un coût élevé.
- Toucher aux tableaux, légendes, titres, citations, bibliographie, annexes, page de garde.
- Réduire la police, les marges ou les interlignes pour compenser la pagination.
- Saisir un mot de passe, contourner un CAPTCHA ou une limite d'usage de GPTZero.

## Annexe A. Conseils de réécriture pour l'auteur (ce qui a fait passer des pages de 1,00 à < 0,1)
- Supprimer la phrase-maxime de fin de paragraphe (« Ce qui stabilise le dos appuie aussi sur le périnée. »).
- Casser les triades et les annonces chiffrées (« Trois raisons… D'abord… Ensuite… Enfin… »).
- Voix d'auteur : « on » pour les gestes et les mesures, « nous » pour les choix du travail.
- Une étude par phrase, chiffres secondaires entre parenthèses.
- Garder les références [n] : les retirer fait monter le score.

## Annexe B. Journal (enrichi à chaque cycle)
| Cycle | Texte | Score | Enseignement |
|---|---|---|---|
| 1-3 | Introduction (750 puis 5 800 mots) | 65 → 27 % ; 63 → 34 % | La structure compte plus que les mots ; réécrire des paragraphes entiers sur les pages > 0,8 |
| 4-5 | Méthode, Discussion | 93 → 83 % ; 87 → 88 % | La réécriture manuelle ne fait pas baisser un texte long |
| 6 | Mémoire complet, découpage | Discussion 87 → 36 %, Méthode 87 → 47 % | Découper les phrases composées est le levier n° 1 ; les deux-points sont un marqueur fort |
| 7 | Mémoire complet, découpage grammatical | ≈ 46 % sans aucun fragment | Contrôle spaCy du verbe principal et du sujet ; vérifications et sommaire automatisés |
| 8 | Pipeline autonome | — | Plus aucune réécriture par le modèle ; texte transféré chiffré via GitHub ; un scan par bloc |

Maintenance (dépôt) : `hs.py bench` prépare un extrait témoin et une variante par règle candidate (`EXTRA_RULES` dans `hs/splitter.py`) ; une règle qui fait gagner plus de 3 points sur deux scans passe dans `BASE_RULES`.
