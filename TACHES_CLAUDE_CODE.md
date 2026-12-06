# EduClé — Tâches pour Claude Code (mise à jour du 20 oct. 2026)

Objectif : terminer la phase 1 sans rien casser et sans recréer ce qui existe déjà.

Stack : backend FastAPI + PostgreSQL (SQLAlchemy) déployé sur Vercel ; frontend Vue 3 + Vite + Pinia déployé sur Netlify.
Migrations : fichiers SQL numérotés dans `scripts/migrations/` (dernier existant : `019_securite_parties_tentatives.sql`).
Langue de l'interface : français uniquement. Les fichiers du dépôt sont en CRLF : ne jamais reformater un fichier entier.

---

## Règles obligatoires (valables pour TOUTES les tâches)

### A. Vérifier avant de toucher à quoi que ce soit
Avant chaque tâche, faire l'« Étape 0 — Vérification » et **écrire le résultat à Ronaldy avant de coder** :
1. Lire les fichiers cités dans la tâche en entier, pas seulement les lignes indiquées (les numéros de ligne sont approximatifs et peuvent avoir bougé).
2. Chercher avec `grep` si la fonctionnalité, la route, la table, le composant, la dépendance ou la variable d'environnement existe déjà, sous ce nom ou un autre. **Ne rien recréer qui existe** : réutiliser et compléter.
3. Lancer `git status` et `git log --oneline -15` : repérer ce qui est déjà modifié, non commité ou en cours. Ne jamais écraser un travail non commité sans le signaler.
4. Lister clairement : (a) ce qui existe déjà, (b) ce qui manque, (c) ce qui va être modifié, (d) les risques de régression.
5. Si ce que dit la tâche ne correspond pas à ce que tu trouves (fichier absent, code différent, déjà fait), **arrêter et demander** au lieu d'improviser.

### B. Ne pas casser l'existant
- Une branche par tâche (`git switch -c tache-N-nom-court`), jamais de travail direct sur `master`.
- Modifications minimales et ciblées : pas de refactorisation, pas de renommage, pas de reformatage hors du sujet de la tâche.
- Avant et après chaque tâche : `cd frontend && npm run build` doit réussir ; `python -m py_compile` sur chaque fichier Python modifié ; démarrer l'API et vérifier que les routes existantes répondent toujours (`/docs` si activé, `/health`).
- Parcours à retester à la main après chaque tâche touchant l'interface : connexion, accueil, choix du mode, un quiz complet (Révision), résultat, profil.
- Toute migration SQL doit être **additive** (nouvelle table ou nouvelle colonne avec valeur par défaut), idempotente (`IF NOT EXISTS`) et **ne jamais être exécutée sur la base de production** sans l'accord explicite de Ronaldy. Aucun `DROP`, `TRUNCATE`, ni `DELETE` sans accord.
- Ne jamais afficher, copier ou commiter `backend/.env` ni aucune clé (Brevo, VAPID, secrets). Les secrets vont dans les variables d'environnement ; seul `.env.example` (sans valeurs réelles) est versionné.
- Ne pas pousser (`git push`), ne pas fusionner, ne pas déployer sans accord de Ronaldy. Un commit par tâche, message `type(portée): résumé` en français.
- Ne pas supprimer de fichier ni de route sans l'avoir listé dans l'Étape 0 et obtenu l'accord.

### C. Rendre compte
À la fin de chaque tâche : liste des fichiers modifiés, ce qui a été testé et le résultat, ce qui n'a pas pu être testé, et les points à surveiller. Pas de « terminé » sans avoir lancé le build et les vérifications de la section « Terminé quand ».

---

## Ordre d'exécution
**7 → 1 → 2 → 3 → 9 → 4 → 5 → 6.** (Tâche 8 : hors code, en cours côté Contenu.)
Une tâche à la fois : attendre l'accord de Ronaldy avant de passer à la suivante.

---

## Tâche 7 — Hygiène du dépôt (en premier)

**Étape 0 — Vérification**
- `git status --short` et `git diff --stat` : environ 30 fichiers apparaissent modifiés avec 5 311 lignes ajoutées et 5 311 supprimées, ce qui ressemble à un simple changement de fins de ligne. Le **prouver** : `git diff --ignore-space-at-eol --stat` (ou `-w`) doit montrer très peu ou aucun changement réel. Sinon, lister les vrais changements et s'arrêter.
- Ne pas confondre : des changements réels non commités existent peut-être aussi (par exemple `routers/matieres.py`, `LoginView.vue`, `client.js`, `HomeView.vue`, nouveau `utils/modes.js` = tâche 3, déjà codée). Les distinguer.
- `git log origin/master..HEAD --oneline` : lister les commits locaux non poussés (au moins 10, dont les correctifs de sécurité : migration 019, parties de quiz côté serveur, OAuth durci). Vérifier que `origin` est bien configuré (`git remote -v`).
- Vérifier si `.gitattributes` existe déjà.
- `git ls-files | grep -E "__pycache__|\.pyc|\.env$"` : y a-t-il des fichiers qui ne devraient pas être suivis ?
- Lire `.github/workflows/db-migration.yml` pour comprendre comment les migrations SQL sont appliquées et sur quelle base.

**À faire (chacun après accord de Ronaldy)**
1. Si l'écart de 5 311 lignes est bien un changement de fins de ligne : proposer un `.gitattributes` (`* text=auto eol=lf`) et une renormalisation (`git add --renormalize .`) **dans un commit séparé**. Attention : cela peut provoquer des conflits pour les autres personnes qui travaillent sur des branches. Demander l'accord avant.
2. Si des `__pycache__` ou `.pyc` sont suivis par git : les retirer de l'index (`git rm -r --cached`), sans supprimer les fichiers du disque.
3. Présenter la liste des commits non poussés et **demander l'accord** avant tout `git push`.
4. Confirmer par écrit si la migration 019 est déjà appliquée en production. Ne rien exécuter sur la base de production.

**Terminé quand :** `git status` ne montre plus que les vrais changements ; rien n'a été poussé sans accord ; le build passe toujours.

---

## Tâche 1 — Connexion obligatoire (plus de mode invité)
**Décision :** le mode invité est abandonné.

**Étape 0 — Vérification**
- Lire `frontend/src/router/index.js` : le garde `beforeEach` exige déjà un token (`ec_token`) pour toutes les routes non `public`. Ne pas le modifier.
- `grep -rni -E "invit|guest|sans compte|sans progression|anonym" frontend/src backend --include=*.vue --include=*.js --include=*.py` : lister **chaque** occurrence avant de supprimer quoi que ce soit. À la dernière vérification, il n'y en avait aucune dans `PrivacyView.vue` ni `TermsView.vue` ; confirmer.
- Lister les routes publiques du backend (sans `get_current_user`) et les routes du frontend marquées `meta: { public: true }`.

**À faire**
- Supprimer seulement les vestiges d'invité réellement trouvés (textes, options, conditions). S'il n'y en a aucun, ne rien modifier et le dire.
- Vérifier que les seules données publiques sont `/matieres/themes` et `/matieres/apercu` (et les routes d'authentification).

**Ne pas faire :** ne pas toucher au routeur, ne pas créer de nouveau mécanisme.

**Terminé quand :** aucune mention d'invité dans le code ; ouvrir `/` sans token renvoie vers `/login` ; build OK.

---

## Tâche 2 — Documentation alignée sur les 5 modes
**Décision :** 5 modes (source de vérité : `frontend/src/utils/modes.js`) :
- Révision : 30 s par question, correction immédiate, XP ×1.0.
- Rush : 20 s par question, correction à la fin, XP ×1.5.
- Génie : 10 s par question, correction à la fin, XP ×1.5.
- Bombardement : 60 s au total, 30 questions fixes, XP ×1.5, pas de séries.
- Cartes mentales : à son rythme, visible pour un chapitre précis ou une matière de moins de 31 questions.

**Étape 0 — Vérification**
- Lire `README.md` en entier (section « Flux principal » et toute mention des modes Rush, Révision, Bombardement).
- Vérifier dans le code que les valeurs ci-dessus sont bien celles appliquées : `QuizView.vue` (`tempsMax`, `seuilCritique`, `tempsGlobal`), `stores/quiz.js`, `backend/services/niveau.py` (facteur XP), `backend/routers/quiz.py` (nombre de questions de Bombardement).
- Vérifier que `frontend/src/utils/modes.js` existe (tâche 3) ; sinon, le signaler.

**À faire**
- Mettre à jour uniquement le texte du `README.md` concerné par les modes.
- **Signaler sans corriger** tout écart entre la documentation et le code (par exemple si Bombardement n'applique pas 30 questions côté serveur).

**Ne pas faire :** ne pas modifier le brief de design (`EduCle_Brief_Design_v3.docx`), géré par Ronaldy ; ne pas changer le comportement du code.

**Terminé quand :** le README décrit les 5 modes ; la liste des écarts code/documentation est remise à Ronaldy.

---

## Tâche 3 — Chiffres de la page de connexion (DÉJÀ CODÉ : relire et tester)
Les pastilles « 12 matières / 500+ questions / 8 modes » étaient écrites en dur ; elles viennent maintenant de l'application.

**Étape 0 — Vérification (ne rien recréer)**
- Confirmer que ces éléments existent déjà et les relire : `GET /matieres/apercu` dans `backend/routers/matieres.py` (déclaré **avant** `/{matiere_id}`), `getApercu` dans `frontend/src/api/client.js`, `frontend/src/utils/modes.js` (`MODES`, `NB_MODES`), et l'import `MODES` dans `HomeView.vue` (la constante locale `MODES` a été retirée de ce fichier).
- Vérifier avec `git diff` que ces changements sont les seuls de cette tâche et qu'ils ne contiennent aucune modification involontaire.

**À faire**
- Lancer `npm run build` ; vérifier l'accueil (les modales « Choisis ton mode de jeu » s'ouvrent, les 5 modes s'affichent, Cartes mentales apparaît selon la règle) et la page `/login`.
- Tester `/matieres/apercu` : réponse JSON `{matieres, questions}`, rapide, en-tête `Cache-Control: public, max-age=300` ; le chiffre de matières compte les noms distincts des matières ayant au moins un chapitre de 10 questions ou plus.
- Vérifier qu'aucune erreur CSP n'apparaît (`connect-src` du `netlify.toml` autorise déjà l'API).
- Vérifier le cas d'échec : API coupée → la page de connexion s'affiche quand même, avec seulement les pastilles « modes » et « récompenses ».

**Ne pas faire :** ne pas coder en dur « 16 matières » ; le chiffre vient de la base.

**Terminé quand :** build OK, login et accueil s'affichent normalement, endpoint testé.

---

## Tâche 9 — Écarts entre le code et les décisions

### 9.1 Nombre de questions : 10 ou 20 uniquement (hors Bombardement : 30 fixes)
**Étape 0 — Vérification**
- `grep -rn "\[5, 10, 15, 20\]" frontend/src` : trois occurrences attendues pour le choix du nombre de questions (`HomeView.vue` deux fois, `ReglagesView.vue` une fois) **et** une qui ne doit PAS être modifiée (`_PALIERS` dans `QuizView.vue` : paliers de séries).
- Lire comment `nbQuestions` circule : `HomeView.vue` (valeur par défaut 10), `stores/quiz.js`, `ReglagesView.vue` (clé `localStorage` `educle_nb_questions`), `educle_dernier_jeu` (champ `nbQuestions`), `api/client.js` (`demarrerQuiz`), `backend/schemas/quiz.py` (actuellement 1 à 50) et `backend/routers/quiz.py` (`selectionner(... nb_voulu=...)`).
- Vérifier ce que fait le serveur pour Bombardement (30 questions).

**À faire**
- Remplacer les trois sélecteurs `[5, 10, 15, 20]` par `[10, 20]`.
- Normaliser au chargement les valeurs déjà enregistrées : 5 → 10, 15 → 20, toute autre valeur → 10.
- Côté serveur : n'accepter que 10 ou 20 pour Révision, Rush et Génie, et 30 pour Bombardement ; sinon renvoyer 422. Vérifier d'abord qu'aucun autre appel (synchronisation mobile `/sync/*`) n'envoie d'autres valeurs.

### 9.2 Couleur du rang Grand Maître
**Étape 0 :** lire `frontend/src/utils/niveau.js` et `backend/services/niveau.py` ; confirmer que Grand Maître et Avancé ont tous deux `#F59E0B`. Chercher les autres endroits qui utilisent cette couleur (profil, overlays).
**À faire :** donner à Grand Maître la couleur `#F0A000` (celle du brief) dans les deux fichiers, sans toucher aux autres rangs.

**Terminé quand :** seuls 10 et 20 sont proposés ; une requête avec 15 est refusée ; Grand Maître a une couleur distincte ; build OK ; un quiz complet fonctionne dans chaque mode.

---

## Tâche 4 — Séparer Défis et Réalisations, supprimer « Tâches »

**Étape 0 — Vérification**
- Lire `frontend/src/router/index.js` : `/defis` et `/realisations` pointent tous deux vers `DefisView.vue` ; `/taches` est un placeholder « À venir… ».
- Lire en entier `DefisView.vue`, `DefiCard.vue`, `RealisationCard.vue`, et `App.vue` (menu latéral : entrées « Tâches » et « Défis & Réalisations », et la logique `active`).
- Lire `backend/routers/defis.py` et `backend/routers/realisations.py` : lister les endpoints existants (`/defis/quotidiens`, `/hebdo`, `/mensuels`, `/speciaux`, `/realisations/`). **Ne pas créer de nouvel endpoint si un existe déjà.**
- Vérifier si une page ou un composant de réalisations existe déjà (`RealisationCard.vue` existe).
- Compter les défis réellement en base ou dans `004b_seed_defis_realisations.sql` (par type) : le brief vise 100 défis ou plus ; le code en tire 40 quotidiens, 25 hebdomadaires et 22 mensuels, plus les spéciaux.

**À faire**
- Créer `RealisationsView.vue` en réutilisant `RealisationCard.vue` et l'endpoint existant ; garder dans `DefisView.vue` uniquement les défis.
- Router : `/defis` → `DefisView`, `/realisations` → `RealisationsView` ; retirer `/taches`.
- Menu : deux entrées « Défis » et « Réalisations » ; retirer « Tâches ».
- Si un lien interne ou une notification pointait vers `/taches`, le rediriger vers `/defis`.

**Ne pas faire :** ne pas fusionner les logiques serveur des défis et des réalisations ; ne pas modifier les formules de progression ; aucune animation pendant un quiz, sauf aux séries de 5, 10 et 15 (les animations de réalisations et de fins de défis restent hors quiz).

**Terminé quand :** deux pages distinctes fonctionnelles ; plus aucune route `/taches` ; l'entrée active du menu est correcte sur chaque page ; le décompte réel des défis est remis à Ronaldy.

---

## Tâche 5 — Mot de passe oublié par code envoyé par e-mail (Brevo)

**Étape 0 — Vérification**
- Lire `LoginView.vue` (états `initial`, `email`, `forgot`, `forgot-sent`, fonction `doForgot`, aujourd'hui factice avec un `setTimeout` de 800 ms), `stores/auth.js`, `api/client.js`.
- Lire `backend/routers/auth.py`, `services/auth.py`, `services/limiteur.py`, `models/user.py`, `models/securite.py`, `config.py`, `.env.example`.
- `grep -rni -E "reset|oubli|forgot|brevo|sendinblue|smtp|email_api" backend frontend/src` : vérifier qu'aucun mécanisme de réinitialisation ou d'envoi d'e-mail n'existe déjà. S'il en existe un, le réutiliser.
- Vérifier le dernier numéro de migration dans `scripts/migrations/` et comment elles sont appliquées (`db-migration.yml`).
- Vérifier si `httpx` ou `requests` est déjà dans `requirements.txt` pour appeler l'API Brevo ; sinon, choisir la dépendance la plus légère et la signaler.

**Décision : Brevo** (API HTTP transactionnelle, plan gratuit d'environ 300 e-mails par jour). Utiliser `POST https://api.brevo.com/v3/smtp/email` avec l'en-tête `api-key`, pas SMTP (le backend tourne sur Vercel). Ronaldy doit créer le compte Brevo et vérifier une adresse expéditrice.

**À faire**
- `config.py` : ajouter `email_api_key: str = ""`, `email_expediteur: str = ""`, `email_expediteur_nom: str = "EduClé"` ; documenter les trois dans `.env.example` sans valeur réelle. Sans clé, écrire le code dans les logs en développement seulement, jamais en production.
- Migration `scripts/migrations/020_reinitialisation_mot_de_passe.sql` (additive, `IF NOT EXISTS`) + modèle dans `models/securite.py` : table `codes_reinitialisation` (`id`, `user_id` FK `users` ON DELETE CASCADE, `code_hash`, `expire_le`, `tentatives` entier défaut 0, `utilise` booléen défaut faux, `created_at`). **Ne pas l'appliquer en production** sans accord.
- `POST /auth/mot-de-passe-oublie` `{email}` : répond toujours 200 avec le même message (ne révèle pas si l'adresse existe). Si le compte existe : code à 6 chiffres (`secrets.randbelow`), stocké haché (HMAC avec `secret_key`), valable 15 min, invalide les codes précédents. Limiter par e-mail et par IP avec `services/limiteur.py`, comme `register`.
- `POST /auth/reinitialiser` `{email, code, nouveau_mot_de_passe}` : mot de passe d'au moins 8 caractères ; 5 tentatives maximum par code puis invalidation ; usage unique ; comparaison à temps constant. En cas de succès : changer le mot de passe et incrémenter `token_version` (révoque les sessions existantes).
- Comptes Google (`hashed_password` nul) : autoriser la définition d'un mot de passe par ce flux.
- E-mail en français, court : le code, sa durée de validité, « si tu n'as rien demandé, ignore ce message ».
- Frontend : états `forgot` → `forgot-code` (code à 6 chiffres + nouveau mot de passe) → connexion ; bouton « Renvoyer le code » après 60 s ; supprimer le `setTimeout` factice.

**Ne pas faire :** ne pas modifier `/auth/login`, `/auth/register` ni le flux Google ; ne jamais renvoyer le code ou le hash dans une réponse API ; ne jamais le journaliser en production.

**Terminé quand :** parcours testé (bon code, mauvais code cinq fois, code expiré, réutilisation, adresse inconnue → réponse identique à une adresse connue) ; connexion et inscription existantes inchangées ; build OK.

---

## Tâche 6 — Notifications de début et de fin de journée (Web Push)
**Décision :** notifications poussées. Début de journée : défis du jour prêts. Fin de journée : défis du jour non terminés.

**Étape 0 — Vérification**
- `grep -rni -E "serviceWorker|manifest|push|notification|vapid|webpush|cron" frontend backend .github vercel.json backend/vercel.json` : rien ne devrait exister (à la dernière vérification, seuls les toasts internes de `animations/toast.js` existaient, sans rapport). Si quelque chose existe, le réutiliser.
- Lire `frontend/index.html`, `netlify.toml` (CSP), `backend/vercel.json`, `ReglagesView.vue`, `routers/defis.py` (pour savoir comment déterminer les défis du jour et leur état d'achèvement).
- Vérifier l'offre Vercel utilisée : les tâches planifiées (cron) du plan gratuit ont des limites ; sinon prévoir GitHub Actions planifié. Documenter le choix.

**À faire**
- PWA : `frontend/public/manifest.webmanifest` (nom EduClé, icônes depuis le logo, `display: standalone`, couleur `#2F6FED`), lien dans `index.html`, service worker `frontend/public/sw.js` (réception `push`, affichage, clic → ouvre `/defis`). Adapter la CSP (`worker-src 'self'`, `manifest-src 'self'`) seulement si nécessaire.
- Clés VAPID : générer une paire ; clé publique en `VITE_VAPID_PUBLIC_KEY` (frontend) ; clé privée et sujet en variables d'environnement backend (`VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`) ; ne jamais commiter la clé privée ; dépendance `pywebpush`.
- Base : migration `scripts/migrations/021_abonnements_push.sql` (additive) : table `abonnements_push` (`id`, `user_id` FK ON DELETE CASCADE, `endpoint` unique, `cle_p256dh`, `cle_auth`, `created_at`, `derniere_erreur`) et préférences `rappel_debut` / `rappel_fin`. Supprimer l'abonnement quand le service répond 404 ou 410. **Ne pas l'appliquer en production** sans accord.
- Endpoints authentifiés : `POST /notifications/abonner`, `POST /notifications/desabonner`, `GET` et `PATCH /notifications/preferences`.
- Envoi planifié : deux déclencheurs par jour protégés par un secret (`CRON_SECRET`, en-tête `Authorization: Bearer`) : environ 7 h (défis du jour prêts) et 18 h (uniquement si des défis du jour restent à faire), heure `America/Port-au-Prince` calculée avec `zoneinfo` (pas de décalage UTC fixe). Aucune notification pour un joueur sans défi à faire.
- Réglages : section « Rappels de défis », bouton « Activer les notifications » (permission demandée seulement après un clic, jamais au chargement), deux interrupteurs début/fin, message clair en cas de refus.
- iPhone : le Web Push n'y fonctionne que si l'application est ajoutée à l'écran d'accueil (iOS 16.4 et plus) ; afficher l'aide correspondante et garder en repli la pastille de défis dans l'application.
- Textes en français, courts (ex. « Tes défis du jour sont prêts. » ; « Il te reste N défi(s) aujourd'hui. »).

**Ne pas faire :** ne pas envoyer de notification à un utilisateur non abonné ; ne pas demander la permission au chargement de la page ; ne pas modifier la logique de calcul des défis.

**Terminé quand :** abonnement, désabonnement et refus de permission testés sur Chrome Android et un navigateur de bureau ; déclencheur de début et de fin testés manuellement ; abonnement expiré supprimé automatiquement ; rien d'autre n'a changé dans le comportement des défis ; build OK.

Plan de repli (si le Web Push pose problème) : rappels dans l'application seulement (pastille + message à l'ouverture), e-mail facultatif via Brevo.

---

## Tâche 8 — Contenu (hors code : en cours par le groupe Contenu)
Rien à faire pour Claude Code. À titre d'information, l'export `assets/data/questions.json` du 12 octobre montre des matières sans chapitre ni question (Géographie, Français, Littérature haïtienne, Créole haïtien, Arts et musiques, et d'autres). Une matière n'apparaît dans l'application qu'avec au moins un chapitre de 10 questions (`_MIN_QUESTIONS = 10`).
