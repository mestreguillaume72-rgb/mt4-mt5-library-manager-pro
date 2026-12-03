# DECISIONS — journal des décisions (ADR)

> Statuts : `Verrouillée (spéc.)` = imposée par la spécification § 1 ; `Proposée` = à approuver en Phase 0 ; `Acceptée` après approbation écrite ; `Remplacée par D-xxx` ; `Rejetée`.
> Référence : `docs/specification/MT4-MT5-Library-Manager-PRO_dossier-developpeur_v3.0.pdf`.

---

## Décisions verrouillées par la spécification (§ 1)

| ID | Décision | Conséquence dans l'architecture |
|---|---|---|
| V-1 | Périmètre **ALL** | Tous les fichiers inventoriés, extensions inconnues conservées (`detected_type='unknown'`) |
| V-2 | Analyse SET **maximum** | Modules `setfiles` + `matching`, preuves et incertitudes |
| V-3 | Nettoyage par **quarantaine restaurable** | Module `transfer`, manifeste, pas de purge |
| V-4 | **50 000+** fichiers | Flux, index, pagination, tests 50k/100k |
| V-5 | Sources en **lecture seule** pendant les analyses | Modules d'analyse sans écriture ; invariant testé |
| V-6 | **macOS**, `.app` + DMG, compatibilité **testée** | CI macOS + matrice avec preuves |
| V-7 | Pilotage **Android**, Mac plus tard | Tout testable sans Mac jusqu'à la phase 12 |

---

## D-001 — Pile technologique

**Statut : Acceptée — choix du propriétaire le 2026-11-10 : Python/PySide6.**

**Contexte.** La spécification (§ 5) impose de comparer au moins une solution native (Swift/SwiftUI) et une solution multiplateforme (ex. Python/PySide), selon : dépendances, performances, compatibilité macOS, signature, maintenance, facilité de build. Contexte décisif : le propriétaire est **débutant**, pilote **depuis Android**, et n'aura un Mac qu'en **phase 12** ; chaque phase doit fournir des **résultats de tests réellement exécutés** (§ 7, § 9). L'environnement de développement distant est Linux (Python 3.13 présent, PySide6 installable ; pas de Swift).

> Note : une première version de ce document (avant lecture du PDF) recommandait Swift. La lecture de la spécification — en particulier le développement sans Mac jusqu'à la phase 12 et l'obligation de résultats de tests réels à chaque phase — a inversé la recommandation.

**Options comparées.**

| Critère (poids) | A. Swift 6 / SwiftUI (+AppKit) | B. Python 3.12+ / PySide6 | C. Tauri (Rust + web) | D. Electron (TypeScript) |
|---|---|---|---|---|
| Tests réels sans Mac — moteur (20) | 3/5 : Swift sur Linux possible mais toolchain à installer ; APIs macOS (FSEvents, bookmarks) non testables | **5/5** : tout le moteur tourne et se teste ici | 4/5 | 4/5 |
| Tests réels sans Mac — interface (15) | **1/5** : SwiftUI uniquement sur macOS (CI payante) | **4/5** : Qt `offscreen` + pytest-qt ici ; rendu final à vérifier sur Mac | 3/5 : WebDriver, WebView différente selon OS | 3/5 |
| Performance 50k–100k (15) | **5/5** | 4/5 : `hashlib`/`scandir`/SQLite en C ; `QTableView` paginé | 5/5 | 3/5 |
| Compatibilité macOS / intégration (10) | **5/5** natif | 3/5 : dialogues natifs, aspect Qt | 3/5 | 3/5 |
| Signature / notarisation / build (10) | **5/5** Xcode | 3/5 : PyInstaller + signature de nombreux binaires, faisable | 4/5 | 3/5 |
| Universal2 Intel + Apple Silicon (5) | **5/5** | 4/5 : roues PySide6 universal2, à prouver par build | 4/5 | 4/5 |
| Taille / mémoire (5) | **5/5** (~10–20 Mo) | 2/5 (~150–250 Mo) | 5/5 | 1/5 |
| Maintenance par un débutant (10) | 2/5 | **5/5** | 2/5 (deux langages) | 3/5 |
| Dépendances / chaîne d'approvisionnement (5) | **5/5** (quasi aucune) | 4/5 (PySide6 + quelques libs de test) | 3/5 | 1/5 (npm) |
| Multiplateforme futur (5) | 1/5 | **5/5** | 5/5 | 5/5 |
| **Score pondéré /500** | **350** | **405** | **375** | **315** |

(Score = Σ note × poids ; ex. A = 60+15+75+50+50+25+25+20+25+5 = 350 ; B = 100+60+60+30+30+20+10+50+20+25 = 405. Les notes sont des jugements d'ingénierie argumentés ci-dessus, pas des mesures. Les poids reflètent les priorités de la spécification : « fiabilité, traçabilité et protection avant vitesse ou apparence ».)

**Recommandation : B — Python 3.12+ / PySide6.**
- Toutes les phases 1 à 11 produisent des **résultats de tests réels** dès maintenant (Linux) et sur macOS réel via GitHub Actions (`macos-15` arm64, `macos-15-intel` Intel).
- Le moteur est un paquet Python pur, testable sans interface (§ 5).
- Plus lisible et explicable au propriétaire.

**Quand préférer A (Swift)** : si le propriétaire valorise un rendu 100 % natif, une application légère et une intégration macOS maximale, et accepte que l'interface ne soit vérifiée qu'en CI macOS (minutes payantes en dépôt privé) puis sur son Mac. L'architecture (modules, modèle de données, algorithmes, tests) se transpose : `mtlm.*` → Swift Packages `LM*`, SQLite via GRDB, `hashlib` → CryptoKit, pytest → Swift Testing/XCUITest.

**Conséquences de B.** Python officiel universal2 pour le build ; PySide6 épinglé ; PyInstaller ; signature de tous les binaires embarqués ; taille plus importante assumée.

---

## D-002 — Version minimale de macOS

**Statut : Acceptée (approbation Phase 0 du 2026-11-10), à arbitrer selon le Mac du propriétaire (Q-02).**
Proposition : **macOS 12 Monterey ou plus récent** (PySide6 épinglé sur la branche 6.9, dernière compatible macOS 12 ; vérifié à chaque construction par `tools/verifier_minos.sh` — correction 1.2.1 après l'échec de la 1.2.0 sur macOS 12). Rien n'est annoncé compatible sans preuve (matrice § F13).

---

## D-003 — Persistance : SQLite (module standard `sqlite3`), WAL, FTS5

**Statut : Acceptée (approbation Phase 0 du 2026-11-10).** Conforme § F10 (« SQLite ou équivalent »). Aucune dépendance externe ; transactions, migrations versionnées maison (scripts SQL numérotés + `PRAGMA user_version`), sauvegarde par `sqlite3.Connection.backup` avant migration et avant chaque quarantaine. ORM rejeté : contrôle fin des lots et des requêtes paginées nécessaire à 100k.

---

## D-004 — Empreinte : SHA-256 en flux, protocole de stabilité

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (SHA-256 imposé § F2/F7). Blocs de 1 Mio, `fstat` avant/après, quatre états + `stale`. Collision « théorique » (§ F7) : option comparaison octet par octet avant quarantaine.

---

## D-005 — EX4/EX5 : binaires opaques

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (conforme § 2, § F4). Seuls nom, taille, dates, signature et SHA-256. Type déduit seulement du dossier ou d'une source appariée, certitude ≤ « probable ». Aucune lecture de structure interne, aucune décompilation, aucune extraction de paramètres. Toute éventuelle lecture d'en-tête future exigerait une documentation publique vérifiable et une nouvelle décision.

---

## D-006 — Archives : ZIP en lecture en flux sans extraction ; autres formats identifiés seulement

**Statut : Acceptée (approbation Phase 0 du 2026-11-10).** `zipfile` standard ; aucune écriture sur disque ; limites de profondeur, taille, ratio, nombre d'entrées (valeurs § ARCHITECTURE 8.3, à valider Q-09). RAR/7z : signature uniquement (éviter dépendances natives et outils externes = risque d'exécution). Les fichiers dans des archives ne sont jamais mis en quarantaine.

---

## D-007 — Quarantaine : destination distincte, copie vérifiée uniquement

**Statut : Acceptée — décision du propriétaire le 2026-11-10 : pas de déplacement ; la quarantaine est seulement proposée, puis exécutée après confirmation.**
- Destination choisie par l'utilisateur, **hors de toute source** (§ 6) ; vérification par chemins résolus et (device, inode).
- Protocole : simulation → confirmation (jeton lié à la simulation) → copie en flux vers fichier temporaire → `fsync` → hash → renommage atomique → `verified`.
- **Copie uniquement** : sources jamais modifiées, jamais déplacées, jamais supprimées ; la quarantaine est une mise à l'écart vérifiée et tracée, et la bibliothèque organisée (F9) exclut les fichiers en quarantaine.
- Mode « déplacement » : **rejeté** par le propriétaire. L'application ne contient donc aucune opération d'écriture dans les sources.
- Pas de corbeille macOS (non traçable), pas de purge (§ F8).

---

## D-008 — Distinction doublon exact / équivalent / similaire / version

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (§ F6, F7). Quatre classes, tables et onglets distincts ; seuls les doublons **exacts admissibles** peuvent entrer en quarantaine. Similarité : Jaccard sur shingles de 5 tokens, MinHash 128 + LSH, recalcul exact affiché, seuil par défaut 0,80 (Q-10). `engine_version` stocké avec chaque résultat.

---

## D-009 — Associations robot↔SET : score pondéré explicable, plafonné sans source

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (§ F5). Critères et poids : ARCHITECTURE § 8.6. Règles dures : pas de niveau « forte » sans preuve paramétrique ; robot sans source lisible ⇒ plafond « à vérifier » ; aucune association validée sans l'utilisateur.

---

## D-010 — Audit append-only chaîné + journaux rotatifs

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (§ 5, § F12). Table `audit_event` avec `prev_hash`/`hash`, triggers interdisant `UPDATE`/`DELETE`, export JSONL ; `logging` rotatif.

---

## D-011 — Aucune maquette, actions « non disponible » explicites

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (§ 7). Registre central d'actions ; action non implémentée = désactivée avec libellé « non disponible » ; test qui échoue si une action activée n'est pas branchée ; générateur synthétique non empaqueté (test de contenu du bundle).

---

## D-012 — Outillage qualité

**Statut : Acceptée (approbation Phase 0 du 2026-11-10).** `uv` (ou `pip-tools`) avec fichier de verrouillage ; `ruff` (lint + format) ; `mypy --strict` sur `src/mtlm` ; `pytest`, `pytest-qt`, `hypothesis` (tests de propriétés), `pytest-cov` ; `import-linter` (règles de dépendances) ; couverture ≥ 85 % moteur, 100 % des branches de `transfer`.

---

## D-013 — CI : Linux à chaque commit, macOS ciblé, charge 100k la nuit

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (coût macOS — R-12). `ci.yml` (Linux) : lint, types, tests, sécurité statique, invariant lecture seule 50k. `macos.yml` (PR + manuel) : tests sur `macos-15`/`macos-15-intel`, invariant macOS, build `.app`. `perf-nightly.yml` (manuel/planifié) : 100k, rapport de charge en artefact.

---

## D-014 — Données de test : 100 % synthétiques dans le dépôt

**Statut : Acceptée (approbation Phase 0 du 2026-11-10)** (§ 9). Générateur à graine fixe produisant robots/SET **fictifs** et vérité terrain ; les exemples fictifs fournis par le propriétaire (Annexe) sont acceptés s'ils ne contiennent aucune donnée réelle. Aucun vrai robot, SET, DLL dans Git (contrôle `.gitignore` + test qui refuse `.ex4/.ex5/.dll` hors `tests/synthetic` générés à la volée).

---

## D-015 — Nom du plan de tests

Le document « PLAN DE TESTS.md » est nommé `PLAN_DE_TESTS.md` (sans espaces) pour la robustesse des scripts et des liens. Renommage trivial si l'orthographe exacte est exigée.

## D-016 — Suppression validée par l'utilisateur : Corbeille du Mac uniquement (1.3.0)

**Contexte** : le propriétaire veut que les doublons passent en quarantaine, puis qu'il
**valide leur suppression**, et pouvoir supprimer directement depuis « Doublons » ou
« Familles et versions ». Cela modifie D-007 (« les originaux ne sont jamais supprimés »).

**Décision du propriétaire (12/11/2026)** : la quarantaine reste une **copie** ; la suppression
envoie le fichier dans la **Corbeille du Mac** (récupérable), jamais d'effacement définitif.
Les dossiers de famille et l'isolement des sources MQ4/MQ5 sont des **propositions à valider**,
exécutées par copie vérifiée.

**Garde-fous** (`mtlm.app.deletion`) : fichier inchangé depuis l'analyse (identité + SHA-256
relu) ; copie identique conservée vérifiée **octet par octet** juste avant (référence, autre
copie ou copie de quarantaine) — une copie retirée dans la même opération ne compte jamais ;
exemplaire unique refusé sauf accord explicite (écran Familles, avertissement) ; confirmation à
chaque action ; registre `deletion_record` + journal d'audit ; « Remettre en place » sans jamais
écraser. La référence d'un groupe ne peut pas être supprimée depuis « Doublons ».

**Exception technique** : `ctypes` reste interdit partout, sauf dans `transfer/trash.py` qui
charge **uniquement** `libobjc` et `Foundation` d'Apple pour appeler l'API officielle
`NSFileManager.trashItemAtURL` (Corbeille du bon disque, « Remettre » du Finder). Un test
statique vérifie ce périmètre. Aucun fichier de l'utilisateur n'est chargé ni exécuté.

## D-017 — Placement des SET et familles par contenu identique (1.3.0)

Le **placement** d'un SET (rangé avec son robot / en vrac, robot retrouvé / rangé avec un autre
robot) est affiché et filtrable ; c'est une information qui ne modifie pas le score
d'association (tous les SET sont analysés de la même façon). Un robot identique octet pour
octet enregistré sous un autre nom rejoint la même famille (`familles-v2`).

## D-018 — Indices « faits pour aller ensemble » et fichiers liés (1.3.0)

Demande du propriétaire : trouver d'autres moyens de savoir que des fichiers ont été créés
ensemble, et relier aussi les images. Retenu, du plus sûr au moins sûr : fichier **cité dans le
code** de l'outil (`#resource`, chaînes se terminant par .bmp/.png/.wav/.set…) ; **nom du robot
écrit par MetaTrader** dans l'en-tête d'un SET ; même dossier et nom proche ; **petit lot de
fichiers datés du même instant** (≤ 20 fichiers à 2 s près ; les grands lots — copie de toute
une bibliothèque — sont ignorés car ils ne prouvent rien). Ce sont des indices expliqués, jamais
une validation automatique. Écarté : date de création (non fiable après copie) et contenu des
images (aucune analyse d'image).

## D-019 — Tout ce qui va avec un outil (1.4.0)

Demande du propriétaire : « tout type de fichier qui correspond à un robot ou autre doit se
retrouver ensemble », indicateurs compris. Liens retenus, tous lus dans le texte (jamais
d'exécution) : `iCustom` (robot → indicateur, cherché parmi les fichiers de la même plateforme),
`#import` (DLL, bibliothèques .ex4/.ex5), `#resource` (.ex4/.ex5 intégrés, images, sons),
`#include` (.mqh), modèles `.tpl` (robots et indicateurs chargés). Les DLL sont seulement
copiées. Dans l'isolement MQ4/MQ5, un indicateur utilisé va avec le premier robot qui
l'utilise (un fichier n'apparaît qu'une fois par copie). Les dossiers standards de MetaTrader
(Libraries, Include, Images, Sounds, Files, Templates, Presets) sont un placement à part entière.

## D-020 — Archives, décompression choisie, fichiers à risque (1.5.0)

* **Lecture de toutes les archives** : ZIP par la bibliothèque Python ; RAR, 7z, GZ, BZ2, XZ,
  TAR par **libarchive du système** (celle de l'Utilitaire d'archive de macOS), via `ctypes`
  — deuxième et dernière exception documentée (`formats/libarchive.py`, test statique : seules
  libarchive de macOS et celle de Linux pour les tests). Mêmes limites qu'pour les ZIP.
* **Décompression** : seulement si l'utilisateur la choisit (case avec confirmation, ou bouton
  sur l'écran Archives). Écriture dans un nouveau dossier à côté de l'archive
  (`transfer/extract.py`), chaque fichier vérifié par son empreinte ; l'archive va à la
  Corbeille seulement si tout est vérifié. Archives protégées, abîmées, piégées ou incomplètes
  jamais touchées.
* **Fichiers à risque** : signes repérés en lisant seulement, sans exécution ni réseau. Ce
  n'est pas un antivirus (pas de base de signatures, qui exigerait Internet) ; c'est écrit
  dans l'écran et dans la bulle d'aide.
* **SET déjà rangés avec leur robot** : considérés comme réglés (choix du propriétaire) ; ceux
  rangés dans le dossier d'un autre robot sont signalés « peut-être mal rangés ».
* **Isolement MQ4/MQ5** : dossier propre au robot copié tel quel, fichier seul copié seul ;
  les liens hors du dossier ne sont ajoutés qu'après validation de l'utilisateur.

## D-021 — Empreintes ciblées sur un disque entier, rangement par type (1.6.0)

* **Constat** : sur le disque entier du propriétaire (454 Go, 16 645 fichiers), l'étape
  « Empreintes » lisait tout et durait plus de 15 h.
* **Décision** : par défaut, seuls les fichiers liés à MetaTrader sont lus en entier
  (extensions MetaTrader, archives, et fichiers ≤ 256 Mio d'un dossier contenant des
  fichiers MetaTrader ou jusqu'à 2 niveaux en dessous ; la racine du disque ne compte pas).
  Les autres sont seulement listés. Réglage `empreintes.tout_lire` = 1 pour tout lire.
* **Conséquence assumée** : un fichier non lu n'a pas d'empreinte, il n'apparaît donc ni
  dans les doublons ni dans les copies ; il n'est jamais touché.
* **Robots et indicateurs isolés** (demande du propriétaire : « pas mélangé avec les
  MQ4/MQ5 ») : deux écrans dédiés, fondés sur les familles de type principal `ea` ou
  `indicator` (sources et compilés). Destination « Robots isolés <date> » ou « Indicateurs
  isolés <date> » ; groupes nommés par l'utilisateur (gardés le temps de la session) ; un
  dossier par outil ou un seul grand dossier.
* **Dossier entier, sans doublon** (demande du propriétaire) : l'isolement copie le dossier
  propre de l'outil (remontée au-dessus des dossiers standard ; dossier à son nom ou ne
  contenant que lui ; ≤ 2000 fichiers). Les copies identiques ne sont plus recopiées,
  y compris dans « Sources MQ4/MQ5 » (remplace la « copie fidèle » de D-020). Les fichiers
  d'un tel dossier sont lus par l'analyse ciblée.
* **Reconnaissance** : pour un MQ4 ancien (`start()`), les fonctions utilisées priment sur
  le dossier (ordres = robot, tampons = indicateur) ; si les deux ou aucun, le dossier
  tranche. Contenu des archives reconnu en mémoire par un classificateur fourni par la
  couche application (la couche « formats » reste indépendante de MetaTrader) ; migration
  0010 ; moteur 1.6.0 (les archives et sources sont relues une fois, sans recalcul des
  empreintes).

## D-022 — Supprimer où je veux, analyse à zéro (1.7.0)

* **Suppression** (demande du propriétaire : « je dois pouvoir supprimer où je veux ») :
  Corbeille possible depuis tous les écrans qui listent des fichiers ; la référence d'un
  groupe de doublons peut partir (une autre copie identique devient la référence). Le
  garde-fou « exemplaire unique » devient un **choix** : signalé, puis deuxième confirmation.
  La Quarantaine garde son refus strict (les originaux y ont une copie vérifiée). Migration
  0011 : nouvelles origines de suppression.
* **Analyse à zéro** : seuls les résultats d'analyse sont effacés ; l'historique (quarantaine,
  Corbeille, plans, décompressions, journal) et les tâches d'inventaire sont gardés.
* **SET et robots seulement compilés** : les noms de paramètres sont empruntés aux SET rangés
  avec le robot (dossier qui ne contient que lui, ou SET à son nom) ; niveau plafonné à
  « moyenne » (probable), jamais validé automatiquement. Pas d'emprunt à une source de même
  nom ailleurs : elle reçoit déjà les SET (sinon propositions en double).
* **Doublons** : les deux recherches appliquent les mêmes filtres (sources disponibles) ;
  jamais de groupe d'un seul fichier.

## D-023 — Version Windows (1.8.0)

* Même code que la version Mac ; différences isolées : drapeaux d'ouverture binaires,
  identité des fichiers relue par ``lstat`` (l'énumération de Windows ne la donne pas),
  numéros de fichier ramenés à 64 bits signés (``stored_id``), points d'analyse (jonctions)
  jamais suivis, attributs OneDrive « non téléchargé » respectés.
* Corbeille : ``SHFileOperationW`` (``shell32.dll``) avec annulation possible ; disques
  réseau refusés (``kernel32.GetDriveTypeW``) car Windows y effacerait définitivement. Le
  fichier est retrouvé dans ``$Recycle.Bin`` (fiche ``$I``) pour « Remettre en place » ;
  sinon, restauration par l'Explorateur.
* Archives : ``archiveint.dll`` fournie par Windows 10/11 (libarchive), ouverte par nom de
  fichier (tables de descripteurs différentes) ; exception ctypes documentée et vérifiée.
* Livraison : PyInstaller + Inno Setup (gratuit, présent sur les machines GitHub),
  installation par utilisateur, application non signée (avertissement SmartScreen expliqué
  dans le guide).

## D-024 — Langues de l'interface (1.9.0)

* Le texte français sert de clé (``tr("…", valeur=…)``), catalogues ``core/locales/en.json``
  et ``es.json`` ; texte absent : le français s'affiche (jamais vide, jamais d'erreur).
* Textes définis une fois (titres, bulles, libellés, paramètres) : traduits à l'affichage.
  Les valeurs enregistrées en base (raisons, journal d'audit) restent en français ; les
  raisons de reconnaissance sont traduites à l'affichage.
* Changement de langue : la fenêtre est reconstruite avec la même base, sur le même écran.
* Garde-fou : ``tools/i18n_extract.py`` liste tous les textes ; un test exige une traduction
  par langue avec les mêmes valeurs à insérer et les mêmes balises.

## D-025 — Prix des outils et valeur du stock (2.4.0)

* Demande du propriétaire : une estimation du prix de son stock. **Aucune recherche
  automatique** sur internet : elle enverrait les noms de toute la bibliothèque à un site
  (vie privée, règle « aucune télémétrie »), le Market MQL5 n'a pas de tarif public
  interrogeable, et les noms renommés donneraient des prix faux présentés comme justes.
* À la place : « Voir le prix sur le Market MQL5 » ouvre **le navigateur de l'utilisateur**
  (``QDesktopServices``) sur la recherche du Market avec le nom de la famille, seulement
  sur son clic ; l'application elle-même n'ouvre aucune connexion. L'utilisateur saisit le
  prix lu ; il est gardé par nom logique de famille (table ``tool_price``), donc conservé
  d'une analyse à l'autre.
* Valeur du stock = somme des prix des familles encore présentes, chacune une seule fois
  (les copies ne multiplient pas la valeur), totalisée par devise sans conversion.
