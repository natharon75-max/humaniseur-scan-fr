# humaniseur-scan-fr

Skill Claude qui humanise un document Word en français contre GPTZero, de façon autonome :
découpage grammatical des phrases composées, scan automatique dans le navigateur intégré
de l'app Claude, vérification complète (chiffres, références, sigles, auteurs, mise en forme,
sommaire, bibliographie) et document surligné des passages à réécrire soi-même.

- `SKILL.md` : le lanceur du skill (à ajouter dans Claude) ; il relit `INSTRUCTIONS.md` à chaque lancement.
- `INSTRUCTIONS.md` : les instructions complètes, mises à jour pour tous dès qu'elles sont poussées.
- `hs.py` : le pipeline (`prepare`, `split`, `payload`, `finalize`, `bench`).
- `gptzero.js` : l'aide chargée dans la page GPTZero.

Prérequis côté utilisateur : l'app Claude pour ordinateur (navigateur intégré) et un compte
GPTZero connecté dans ce navigateur. Le texte envoyé à GPTZero transite chiffré (AES-256-GCM),
la clé ne quitte jamais la conversation.
