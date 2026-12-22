# Changelog

## 2.7.6

- Doublons : un doublon reste uniquement un fichier identique octet pour octet (même empreinte SHA-256) ; des noms qui se ressemblent (« GoldFX » / « GoldFX fix ») ne sont jamais comparés par leur nom.
- Nouvelle case « Prudent » (cochée par défaut) : « Tout nettoyer » et « copies en trop des groupes choisis » ne mettent à la Corbeille que les copies au nom IDENTIQUE au fichier gardé ; une copie renommée reste en place. Nouvelle colonne « Nom » (même nom / nom différent) dans les fichiers du groupe.
- « Dossiers en trop » : un dossier n'est proposé que si chacun de ses fichiers existe ailleurs avec le même contenu ET le même nom.
- Nouveau filtre « Types de fichiers » (EX4, EX5, MQ4, MQ5, MQH, DLL, SET, TPL, CSV, JPG, PNG, ZIP, RAR, 7Z… et tous les types présents) dans Doublons, Archives (les deux onglets), Familles, Fichiers à risque et Explorateur : les autres types sont cachés et ne sont jamais pris par « Tout sélectionner », « Tout nettoyer » ni la Corbeille.
- Analyse plus rapide : reconnaissance MetaTrader écrite par lots, preuves des associations groupées par SET, recherche des fonctions à risque en une passe (mesuré sur 50 000 fichiers : 23,9 s → 20,6 s).

## 2.7.5

- Windows : la mise à la Corbeille d'un dossier entier (nouveauté 2.7.4) refusait tous les dossiers à cause des séparateurs « / » et « \\ » mélangés ; chemins désormais normalisés.

## 2.7.4

- Corbeille beaucoup plus rapide, surtout sur disque dur externe :
  - une seule écriture forcée de la base par opération au lieu de plus de 4 par fichier (mesuré : 1 276 → 37 pour 300 fichiers) ;
  - chaque fichier est relu une seule fois : la même lecture revérifie son empreinte et le compare octet par octet à la copie gardée ;
  - un dossier en double ou en trop part en un seul appel à la Corbeille (au lieu d'un appel par fichier), après vérification de chacun de ses fichiers ; s'il en manque une seule copie, le dossier entier reste en place.
- Remettre un fichier d'un dossier mis à la Corbeille recrée son dossier d'origine si besoin (rien n'est écrasé).

## 2.7.3

- Écran Archives : nouvel onglet « Archives en double », cherché tout seul à l'ouverture. Trois cas distincts : identiques (même empreinte SHA-256), même contenu (archive refaite ou renommée, mêmes fichiers dedans) et contenue dans une archive plus grande.
- Une archive est gardée dans chaque groupe ; Corbeille des autres seulement après relecture de l'archive gardée (identiques : comparaison octet par octet). Tout sélectionner / désélectionner, filtre par cas.

## 2.7.2

- « Robots isolés » et « Indicateurs isolés » vides : si l'analyse s'est arrêtée avant l'étape « Familles », l'écran l'explique et propose « Calculer les robots / indicateurs maintenant » (reconnaissance + familles, sans tout relancer).
- EX4/EX5 rangés à la main (« Mes Robots », « EA Forex », « Indicateurs », « Expert Advisors », nom « Super_EA »…) désormais reconnus comme robot ou indicateur (indice faible, certitude « possible ») ; moteur 1.7.0 : la prochaine analyse les reclasse.
- Le nombre d'EX4/EX5 restés de type inconnu est indiqué sur ces écrans.

## 2.7.1

- **Dossiers vides plus faciles à trouver** : bouton « 🧹 Dossiers vides et dossiers en trop »
  sur le tableau de bord ; les onglets « Dossiers vides » et « Dossiers en trop » (écran
  Doublons) se cherchent tout seuls à la première ouverture (lecture seule).
- **Tout sélectionner / Tout désélectionner** ajoutés dans « Dossiers en double » et
  « Similaires » (sélection multiple dans Similaires).
- Modèles .tpl : test ajouté (doublons détectés, reliés au robot et aux indicateurs qu'ils
  chargent, .mq4 comme .ex4).

## 2.7.0

- **Fichiers à risque** : recherchés automatiquement à la fin de « Tout analyser » (nouvelle
  étape 9) et **gardés** : l'écran les affiche dès son ouverture (avant : seulement après un
  clic sur « Rechercher », et perdus en quittant l'écran).
- **Doublons → « Dossiers en trop »** : dossiers dont chaque fichier existe déjà ailleurs,
  identique octet pour octet (même s'ils ne sont pas la copie exacte d'un autre dossier). C'est
  le dossier du dessus qui est proposé, pas des fichiers isolés. Deux dossiers copies l'un de
  l'autre ne sont jamais proposés tous les deux ; chaque fichier est revérifié avant la
  Corbeille.
- **Doublons → « Dossiers vides »** : dossiers sans rien dedans (ou seulement .DS_Store…),
  sous-dossiers vides compris ; relus juste avant la Corbeille.
- **Doublons : toujours un exemplaire gardé** : la Corbeille depuis l'écran Doublons refuse
  désormais de retirer le dernier exemplaire d'un contenu, même si tous sont sélectionnés.

## 2.6.2

- **Changer de langue ne touche que la langue** : l'écran Analyse affiche le résumé de la
  dernière analyse (avant : écran vide, comme si rien n'avait été analysé) ; les lectures en
  cours finissent avant la reconstruction de la fenêtre. Le changement de langue est refusé
  pendant une tâche (avant : il arrêtait l'analyse en cours, qui n'allait donc jamais jusqu'aux
  doublons).
- **Analyse inachevée signalée** : si l'analyse a été arrêtée avant la fin (fermeture,
  annulation), le tableau de bord le dit clairement au lieu d'afficher des cases à zéro, et
  « Tout analyser » reprend où elle en était.
- **Doublons** : nouveau bouton « Calculer les doublons maintenant » (seulement cette étape,
  avec les empreintes déjà lues) et explication quand ils ne sont pas encore calculés.
- **Fermer pendant une tâche** : l'application demande d'abord confirmation.

## [2.6.1] — Contrôle complet de chaque bouton : corrections

Un « robot testeur » a ouvert chaque écran et appuyé sur **chacun des 136 boutons**, dans
les trois langues, en répondant « Non » puis « Oui » à chaque question, sur des
bibliothèques fictives de 3 000, 20 000 et 100 000 fichiers ; toutes les commandes de
`mtlm` ont aussi été lancées. Aucun plantage ; en répondant « Non », aucun fichier original
n'est modifié. Corrigé :

### Corrigé
- **« Isoler toutes les sources MQ4/MQ5 » très lent** sur une grande bibliothèque : pour
  chaque source, toute la liste des fichiers était relue (60 s pour 20 000 fichiers,
  bien plus pour 1 000 000). Un index sur les chemins rend la recherche « fichiers de ce
  dossier » immédiate (0,3 s pour 20 000 fichiers) ; même gain pour « Rassembler dans un
  nouveau dossier », les dossiers en double et le filtre par dossier de l'Explorateur.
  Résultats vérifiés identiques. La base est mise à jour une fois au premier lancement.
- **« Isoler toutes les sources » échouait au-delà d'environ 16 000 sources MQ4/MQ5**
  (« too many SQL variables ») : les listes de fichiers passent désormais sans limite de
  taille. Et au-delà de 20 000 sources, seules les 20 000 affichées étaient isolées :
  « toutes » prend maintenant vraiment toutes les sources. La préparation se fait en
  arrière-plan : la fenêtre reste utilisable (au plus 1,5 s d'attente sur 100 000
  fichiers, au moment d'enregistrer le plan).
- **Annulation enregistrée comme « échec »** en anglais et en espagnol (quarantaine et
  organisation) : elle est bien « annulée ».
- Message « Le lot 2 est déjà completed » : remplacé par « Le lot 2 a déjà été exécuté »
  (ou « a été annulé »), traduit ; titre « Quarantaine » traduit.
- En anglais et en espagnol, le journal de l'analyse gardait le « ; » à la française.
- `mtlm parametres --reinitialiser` d'un paramètre inconnu plantait : message clair.

## [2.6.0] — Très grande bibliothèque : écran fluide, tout traduit

### Corrigé
- **Changer d'onglet figeait l'écran** sur une très grande bibliothèque (700 000 à
  1 000 000 de fichiers). Les écrans lourds (Tableau de bord, Familles, Doublons, Robots
  isolés, Indicateurs isolés, Sources MQ4/MQ5) lisent leurs chiffres **en arrière-plan** :
  le changement d'onglet est immédiat et la liste s'affiche dès qu'elle est prête
  (« Chargement… » en attendant). Mesuré sur 300 000 fichiers : la fenêtre ne bloque
  jamais plus de 0,4 s (avant : jusqu'à 2 s, environ 7 s projetées sur 1 000 000).
- **Longues listes** : les premières lignes apparaissent tout de suite, les suivantes
  arrivent par paquets sans figer la fenêtre. Le nombre de lignes est juste
  immédiatement ; « Tout sélectionner » et les boutons d'action prennent toujours toutes
  les lignes.
- **Valeur du stock** calculée plus vite (le type n'est plus cherché que pour les
  familles qui ont un prix).
- **Traductions (anglais, espagnol)** : plus aucun texte français dans les écrans en
  anglais. Étaient restés en français : noms des étapes et résumés dans le journal de
  l'analyse, état et type des tâches, raisons des liaisons robot ↔ SET et des fichiers
  liés, preuves des associations (avant : « {'communs': 3, …} », maintenant en clair),
  raisons des familles, problèmes des archives, types de fichiers, messages de copie,
  de Corbeille et de sauvegarde, nom de liste « 0 fichier ». Ces textes sont enregistrés
  en français dans la base et traduits à l'affichage : **inutile de relancer l'analyse**.

## [2.5.2] — Correctif

### Corrigé
- « Recommencer l'analyse à zéro » échouait (« FOREIGN KEY constraint failed ») si un
  fichier rangé (SET avec son robot) ou rassemblé depuis Explorer avait ensuite disparu du
  disque. Ces fichiers sont désormais gardés dans l'historique, comme ceux de la Corbeille.

## [2.5.1] — Consulter avant de choisir

### Nouveau
- **Rassembler : voir le contenu de chaque choix.** Dans « Jusqu'où remonter ? », un clic
  sur un choix (le fichier seul, son dossier, le dossier au-dessus…) affiche à droite tout
  ce qu'il contient, dossiers et sous-dossiers compris, avec le nombre de fichiers. Vous
  validez quand vous êtes sûr ; la case « Faire pareil pour les autres » reste disponible.
- **Explorer : « Ouvrir le dossier du fichier choisi »** et **« Dossier au-dessus »** pour
  consulter tout ce que contient un dossier (sous-dossiers compris) et remonter d'un cran à
  chaque clic. Rien n'est modifié.

### Changé
- Dans un dossier ouvert, Explorer montre **tout** son contenu (la recherche, l'extension
  et le type ont servi à le trouver).

## [2.5.0] — Explorer : rassembler dans un nouveau dossier

### Nouveau
- **« Rassembler dans un nouveau dossier… »** (Explorer) : les fichiers choisis (et les
  dossiers choisis dans la liste des dossiers) vont dans un nouveau dossier. Pour chaque
  fichier, vous décidez **jusqu'où remonter** : le fichier seul (« Gold Scalper.ex4 »), tout
  son dossier (« Gold Scalper », avec le nombre de fichiers et la taille), ou le dossier
  au-dessus (« Robot nouveau »)… « Faire pareil pour les autres fichiers » évite de répondre
  pour chacun. L'organisation intérieure des dossiers pris en entier est gardée.
- **Déplacer** (rien n'est dupliqué) ou **Copier** (originaux intacts, copies vérifiées).
  Aperçu avant, jamais d'écrasement, fichier modifié depuis l'analyse refusé. Le déplacement
  garde vos analyses et liens (même fichier dans l'index) et les dossiers d'origine vidés
  sont retirés.
- **« Annuler le dernier rassemblement »** remet tout à sa place.

## [2.4.0] — Prix des robots et valeur de votre stock

### Nouveau
- **« Voir le prix sur le Market MQL5 »** (écran Familles) : ouvre votre navigateur sur la
  recherche du Market avec le nom de la famille choisie. Seul ce nom est envoyé, et
  seulement quand vous cliquez : l'application ne va jamais sur internet toute seule.
- **« Indiquer le prix… »** : vous saisissez le prix lu (49, 49,90 €, $120…). Il est gardé
  d'une analyse à l'autre ; colonne « Prix » dans la liste des familles.
- **Valeur de votre stock** dans Familles et sur le tableau de bord : somme des prix
  indiqués, chaque outil compté **une seule fois** quel que soit le nombre de ses copies,
  seulement pour les outils encore présents. Rien n'est jamais deviné.

### Corrigé
- Test Windows de la 2.3.0 (chemins avec « \ ») : l'installateur Windows est de nouveau
  publié.

## [2.3.0] — Doublons : tout nettoyer, et les dossiers en double

### Nouveau
- **Dossiers en double** (nouvel onglet de Doublons) : les dossiers dont **tout** le contenu
  est identique (mêmes fichiers, mêmes noms, mêmes sous-dossiers, identiques octet pour
  octet) sont regroupés. Un dossier de chaque groupe est **GARDÉ**, les autres sont **EN
  TROP** ; « Garder ce dossier » change celui qui reste. Seuls les dossiers les plus hauts
  sont listés (pas leurs sous-dossiers en plus). Les fichiers du système (.DS_Store,
  Thumbs.db) ne comptent pas. Un dossier dont un fichier n'est pas encore lu en entier
  n'est jamais proposé.
- **Mettre les dossiers en trop à la Corbeille** (groupes choisis ou tous) : chaque dossier
  est relu juste avant ; il reste en place s'il contient un fichier inconnu de l'analyse,
  s'il a changé, ou si un outil ailleurs a besoin de ses fichiers. Chaque fichier est
  revérifié (copie identique gardée, comparée octet par octet) et peut être remis en place ;
  son dossier est alors recréé.
- **« Tout nettoyer »** dans « Doublons exacts » : toutes les copies en trop du type choisi
  (ou de tous les fichiers) partent à la Corbeille en une seule confirmation, avec
  progression et annulation. La référence de chaque groupe reste toujours ; les copies dont
  un outil a besoin (DLL, include, indicateur appelé) sont protégées.
- **Bilan clair** au-dessus des doublons : nombre de groupes, de copies en trop et place
  récupérable ; colonne « Place récupérable » pour chaque groupe.

### Corrigé
- Mettre à la Corbeille le fichier de **référence** d'un groupe de doublons pouvait échouer
  (« CHECK constraint failed ») quand un autre exemplaire devenait la référence.

## [2.2.3] — Explorer : recherche par nom de fichier, dossiers à part

### Changé
- **La recherche d'Explorer porte sur le nom des fichiers**, plus sur leur chemin : un robot
  « Gold » rangé dans un dossier « FTMO » ne sort plus quand on cherche « ftmo ». Une
  archive ZIP/RAR dont le nom contient le mot est bien trouvée.
- **Les dossiers dont le nom correspond sont listés à part**, au-dessus des fichiers, avec
  ce qu'ils contiennent (robots, indicateurs, scripts, SET, autres fichiers) et leur
  emplacement. « Voir les fichiers de ce dossier » (ou un double-clic) montre tous leurs
  fichiers ; « Revenir à tous les dossiers » reprend la recherche.

## [2.2.2] — Vos remarques : sélection, onglets, doublons, robots et indicateurs isolés

### Corrigé
- **La sélection suit la ligne, pas sa place** : après une mise à jour d'une liste (Corbeille,
  changement d'ordre, nouvel onglet), la ligne sélectionnée pouvait rester à la même place
  alors qu'elle montrait un autre élément (« ça garde le premier doublon sélectionné »).
- **Changement d'onglet plus fluide** : la transition néon ne redessine plus toute la page à
  chaque image (lourd sur un écran 5K) ; seule une bande fine se déplace.
- Largeur des colonnes calculée sur les premières lignes, et non sur des dizaines de milliers.

### Plus clair
- **Doublons** : chaque groupe montre le **nom du fichier** et son **type** (robot,
  indicateur, script, SET, autre fichier MetaTrader, autre fichier), et un **filtre par
  type** permet de ne voir que les robots, que les indicateurs en double, etc. Avant, seul
  le n° du fichier de référence était affiché.
- **Robots isolés / Indicateurs isolés** : une ligne = un outil avec **tous** ses fichiers.
  Les colonnes détaillent maintenant ce que contient le nombre de fichiers : copies
  identiques (doublons), versions différentes, compilés EX4/EX5 et SET, avec un résumé
  en haut de la page.
- Ces deux pages s'affichent environ deux fois plus vite (type de chaque outil calculé en
  un seul passage ; résultats identiques).

## [2.2.1] — Premier lancement après une mise à jour : une fenêtre au lieu d'une icône qui rebondit

### Corrigé
- Au premier lancement d'une nouvelle version qui met à jour la base, l'application faisait
  d'abord une **sauvegarde de sécurité complète** de la base, sans rien afficher : sur une
  très grande bibliothèque, l'icône rebondissait plusieurs minutes et l'application semblait
  ne pas s'ouvrir. Une fenêtre « Mise à jour de votre bibliothèque » s'affiche maintenant,
  avec le temps écoulé, pendant la sauvegarde et la mise à jour.
- La vérification de la sauvegarde utilise le contrôle rapide de SQLite (structure de
  chaque page) : environ deux fois plus rapide, la sauvegarde reste vérifiée.

## [2.2.0] — Relier un SET à son robot et le ranger avec lui (déplacement)

### Nouveau (page « Robots et SET »)
- **« Relier le SET choisi à un robot… »** : vous tapez une partie du nom du robot, vous
  cochez le bon, et le lien est enregistré comme **accepté**. Si le moteur l'avait déjà
  proposé, c'est simplement votre accord ; sinon il est créé avec son vrai score et la
  preuve « Relié par vous ». Un nouveau calcul des associations garde votre lien.
- **« Ranger les SET choisis avec leur robot (déplacer)… »** : les SET reliés à un robot
  (association acceptée) sont **déplacés**, pas copiés, au choix :
  - dans le dossier où se trouve déjà le robot ;
  - dans un **nouveau dossier au nom du robot**, créé à côté de lui : le robot, son fichier
    compilé ou source du même nom et les SET y vont ensemble (si le robot est déjà dans un
    dossier à son nom, ce dossier est utilisé).
- **« Annuler le dernier rangement »** : chaque fichier revient à sa place d'origine, et le
  dossier créé est retiré s'il est resté vide.

### Sûreté
- Liste complète (d'où → vers où) et motifs des refus **avant** confirmation.
- **Jamais d'écrasement** : un fichier du même nom à l'arrivée n'est pas déplacé.
- Un fichier modifié depuis l'analyse, absent ou en quarantaine n'est pas déplacé.
- Même disque : simple renommage, le contenu n'est ni lu ni réécrit. Vers un autre disque :
  copie vérifiée par empreinte, puis l'original va **à la Corbeille** (jamais supprimé).
- Les fichiers gardent leur numéro dans l'index : associations, décisions et analyses
  suivent ; une nouvelle analyse les retrouve à leur nouvelle place, sans doublon.
- Chaque rangement et chaque annulation sont inscrits au journal d'audit.

### Corrigé
- Afficher un SET depuis le détail d'un fichier pouvait le désélectionner au lieu de le
  sélectionner (sélection « au clic »).

## [2.1.0] — Analyse sur tous les cœurs, et encore plus d'or et de néon

### Plus rapide (résultats identiques)
- **L'analyse utilise maintenant plusieurs cœurs du processeur** (un par cœur, moins un
  laissé à l'interface) pour les empreintes, la lecture des robots MQ4/MQ5 et les
  associations. La base reste écrite par un seul processus, dans le même ordre : le résultat
  est identique, vérifié table par table. Si les processus de calcul ne peuvent pas
  démarrer, l'analyse continue sur un seul cœur, sans rien perdre.
- **Empreintes** : sur des milliers de petits fichiers, le calcul en plusieurs fils était
  ralenti par un verrou interne de Python (environ 15 fois plus lent qu'un seul fil). Les
  petits fichiers sont maintenant lus par des processus séparés ; les gros fichiers gardent
  la pause possible au milieu de leur lecture.
- **Associations** : le score exact est calculé sans fabriquer les explications, qui ne sont
  préparées que pour les robots retenus ; la comparaison des noms passe d'abord par un
  majorant rapide, et seules les paires qui peuvent encore compter sont comparées en entier.
- **Copies identiques d'un robot** : relues et vérifiées contre leur empreinte, mais
  analysées une seule fois.
- Écritures dans la base groupées, et moins de synchronisations disque pendant l'analyse
  (la base reste toujours cohérente ; les actions sur vos fichiers gardent la
  synchronisation complète).
- Mesuré sur une bibliothèque de test de 150 000 fichiers (4 cœurs) : analyse complète
  **2 min 23 → 53 s** ; associations 41 s → 11 s ; empreintes 44 s → 7 s ; reconnaissance
  29 s → 12 s.

### Design
- **Chiffres de l'accueil qui défilent** jusqu'à leur valeur.
- **Logo « hologramme »** : anneaux or et néon qui tournent autour de l'icône.
- **Barre de progression « énergie »** or → néon, avec une impulsion lumineuse (animée
  seulement pendant un travail).
- **Transition entre les écrans** : un voile de nuit se lève sous une ligne néon.
- Au-dessus des tours : **taxis volants**, anneau de lumière qui monte la grande tour et
  **feu d'artifice doré** de temps en temps.
- Bordures des cartes en dégradé or → néon, menu sélectionné plus lumineux.
- Tout s'arrête avec le réglage « Animations » des Paramètres.

### Vérifié
- Nouveaux tests : analyse complète sur 1 et sur 3 processus, bases identiques ; classement
  des associations identique en parallèle ; repli sur un cœur ; auto-diagnostic de
  l'application installée : il vérifie aussi que les processus de calcul démarrent (Mac
  Intel, Mac Apple Silicon, Windows).

## [2.0.0] — Design « Dubaï 2050 » et re-test complet

### Nouveau
- **Nouveau design futuriste** : nuit profonde, or et cyan néon, cartes en verre, chiffres
  dorés, grille de perspective lumineuse, ligne d'horizon de tours futuristes au bas du
  menu (fenêtres qui scintillent, balise, faisceau, reflet dans l'eau), ligne néon sous
  chaque titre, reflet doré qui passe sur les boutons principaux.
- Réglage **« Animations »** dans les Paramètres pour tout arrêter sur un ordinateur ancien
  (au repos, les animations utilisent environ 4 % d'un cœur du processeur).
- **Comparer deux SET** : cliquez sur deux SET de la liste puis « Comparer ».

### Corrigé
- Boutons dont le texte était coupé (« cepter l'associati… ») quand la fenêtre est étroite :
  ils passent maintenant à la ligne.
- **Aide** : traduite en anglais et en espagnol, noms d'écrans à jour, ancien texte faux
  sur les archives RAR/7z retiré.
- Messages de la Quarantaine qui renvoyaient à une commande « mtlm doublons » au lieu de
  l'analyse.

### Vérifié
- Nouveau parcours de test automatique : bibliothèque réaliste (robots, copies, SET en vrac,
  robot seulement compilé, archive normale, protégée par mot de passe et abîmée), analyse
  complète, robot modifié puis ré-analysé, **chaque bouton des 18 écrans** avec des lignes
  choisies et « oui » à chaque question, remise à zéro puis nouvelle analyse. Aucune erreur
  inattendue, base intacte, aucun fichier d'origine modifié.

## [1.9.4] — Grand disque : beaucoup plus rapide

### Corrigé
- **Étape « Associations robot ↔ SET » interminable** (jusqu'à plusieurs jours sur un
  disque de 800 000 fichiers) : chaque robot compilé était comparé à tous les SET, et
  chaque SET à des milliers de robots qui partagent seulement « Lots » ou
  « MagicNumber ». Les candidats sont maintenant trouvés par index (paramètres peu
  courants, nom, dossier, en-tête du SET, fichiers créés ensemble) et seuls les plus
  prometteurs sont notés. Mesuré : 80 000 robots et 120 000 SET en quelques secondes
  (projection de l'ancienne version : plusieurs jours). Les propositions sont les mêmes,
  sauf dans un dossier de plus de 50 robots où « même dossier » ne suffit plus à proposer
  un robot (il faut aussi des paramètres ou un nom communs).
- **Relancer l'analyse sur une base existante** : index ajoutés dans la base (migration
  0012). Sans eux, chaque SET relisait toute la table des preuves : plus de 10 minutes
  bloqué sur 150 000 fichiers de test, environ 45 secondes maintenant.
- **Écran qui « lague »** : changer de page ne recharge plus rien si les données n'ont
  pas changé ; le tableau de bord ne calcule plus deux fois le placement des SET.

## [1.9.3] — Disques externes : la vraie correction

### Corrigé
- **Disque externe débranché puis rebranché** (exFAT, FAT32, NTFS : « Backup Plus »…) :
  macOS y réattribue les numéros du disque **et de chaque fichier** à chaque branchement ;
  toutes les empreintes finissaient en « modifié depuis l'inventaire ». Un fichier n'est
  plus considéré comme modifié que si sa **taille** ou sa **date de modification** change ;
  les numéros sont simplement rafraîchis. Prouvé sur un vrai Mac (Intel et Apple Silicon) :
  disques exFAT et FAT32 débranchés puis rebranchés entre l'inventaire et les empreintes,
  0 erreur (la 1.9.2 en donnait 101 sur 101).
- **Robot modifié pendant l'analyse** : plus d'erreur ; sa nouvelle version est lue et son
  état mis à jour. (La Corbeille et la quarantaine refusent toujours un fichier modifié
  depuis l'analyse : c'est une sécurité.)
- Dossiers internes du système ignorés à l'inventaire (`.fseventsd`, Spotlight,
  Corbeilles) : macOS les réécrit lui-même et ils ne contiennent jamais de robots.

## [1.9.2] — Disque externe rebranché

### Corrigé
- **Toutes les empreintes en erreur « modifié depuis l'inventaire » sur un disque externe**
  (« Backup Plus »…) : macOS attribue un nouveau numéro au disque à chaque branchement ;
  l'inventaire ne le mettait pas à jour et les contrôles le comparaient, donc chaque
  fichier semblait modifié. L'inventaire rafraîchit maintenant ce numéro, et les contrôles
  (empreintes, copies, Corbeille, décompression) ne dépendent plus de lui : taille, date et
  numéro de fichier suffisent. Une vraie modification reste détectée.
- Test ajouté qui reproduit le cas (échoue sur 1.9.1, passe sur 1.9.2), et vérification sur
  un vrai Mac : disques exFAT et FAT32 débranchés puis rebranchés entre l'inventaire et les
  empreintes.

## [1.9.1] — Disques externes

### Corrigé
- **Empreintes impossibles sur un disque externe** (exFAT, NTFS, FAT32 : « Backup Plus »…) :
  macOS donne un numéro de fichier différent au fichier ouvert et au chemin ; chaque fichier
  était pris pour « modifié » et laissé de côté (toutes les empreintes en erreur, analyse
  vide). Le chemin est maintenant comparé au chemin, le fichier ouvert au fichier ouvert,
  et entre les deux la taille et la date. Une vraie modification reste détectée.
- Même correction pour les copies vérifiées (quarantaine, dossiers proposés).
- « Tout analyser » réessaie les fichiers restés en erreur ; le journal de l'analyse
  affiche la cause principale des erreurs d'empreinte, avec un exemple.
- Vérifié sur un vrai Mac avec des disques exFAT et FAT32 (CI macOS).

## [1.9.0] — Français, English, Español

### Ajouté
- **Trois langues** : français, anglais, espagnol. Choix dans **Paramètres → 🌐 Langue de
  l'application** : toute l'interface est reconstruite aussitôt, sur le même écran, sans
  redémarrer. Au premier lancement, la langue de l'ordinateur est proposée (anglais si elle
  n'est pas disponible).
- Traduits : menus, écrans, boutons, bulles d'aide, confirmations, messages, progression de
  l'analyse, motifs de risque, raisons de reconnaissance, compteurs des listes.
- Un test vérifie que **chaque texte** a sa traduction anglaise et espagnole, avec les mêmes
  valeurs insérées et la même mise en forme.

### Pas traduit (pour l'instant)
- Les noms de fichiers, de dossiers et de paramètres des SET (jamais traduits).
- Les guides d'installation PDF, l'aide détaillée de la ligne de commande et les en-têtes des
  exports CSV/JSON (restent en français).

## [1.8.0] — Version Windows

### Ajouté
- **Windows 10 et 11 (64 bits)** : installateur `…-Windows-Setup.exe` (sans droits
  administrateur), raccourcis Menu Démarrer et Bureau, guide PDF. Testé à chaque version sur
  un vrai Windows (tous les tests, application construite, installation silencieuse puis
  auto-diagnostic de l'application installée).
  - Lecture en mode binaire, identité réelle des fichiers (numéros NTFS/ReFS jusqu'à 128 bits),
    jonctions jamais suivies, fichiers OneDrive non téléchargés jamais lus.
  - **Corbeille de Windows** avec « Remettre en place » ; disques réseau refusés (pas de
    Corbeille, le fichier serait perdu).
  - Archives RAR / 7z / TAR… lues avec la bibliothèque fournie par Windows.
  - Données dans `%APPDATA%\MT4MT5LibraryManagerPro`.
- **« Ajouter les dossiers MetaTrader trouvés… »** (Mes dossiers) : MQL4 / MQL5 de Windows
  (`AppData\Roaming\MetaQuotes\Terminal…`, Program Files) et de MetaTrader pour Mac.
- **Erreurs d'empreinte** visibles : « Voir les erreurs de la tâche choisie » les regroupe
  par cause avec un exemple ; si macOS refuse la lecture, l'application explique comment
  donner l'« Accès complet au disque ».

### Modifié
- Noms créés (dossiers proposés, quarantaine, décompression) valables sous Windows
  (caractères interdits, noms réservés).
- Textes « Corbeille » communs au Mac et à Windows.

## [1.7.0] — Supprimer où je veux, analyse à zéro, progression, SET en vrac

### Corrigé
- **« check constraint failed: member_count >= 2 »** à l'étape « Doublons et similarités » :
  une copie rangée dans un dossier devenu indisponible ne crée plus de groupe d'un seul
  fichier. Les doublons et les similarités sont de nouveau calculés.
- **Décompression des archives** : deux noms qui ne diffèrent que par les majuscules
  (« Lot.set » / « lot.set ») bloquaient tout sur le disque du Mac ; même contenu = écrit une
  fois, contenu différent = « (2) ». Une archive pas encore lue en entier peut être
  décompressée et mise à la Corbeille ; les motifs de refus sont affichés.

### Ajouté
- **Supprimer où je veux** : bouton « Mettre à la Corbeille » dans l'Explorateur, les SET,
  les sources MQ4/MQ5, les robots isolés et les indicateurs isolés (en plus de Doublons,
  Familles, Quarantaine, Archives, Fichiers à risque). Dans **Doublons**, les fichiers choisis
  partent tels quels, **références comprises** (une autre copie devient la référence).
  Un fichier qui serait le **seul exemplaire** de son contenu est signalé et **vous
  décidez** (deuxième confirmation). Un fichier pas encore lu en entier est vérifié au moment
  de partir. Toujours récupérable avec « Remettre en place ».
- **Recommencer l'analyse à zéro** (écran Analyse) : efface les résultats d'analyse, jamais
  les fichiers ; dossiers ajoutés, quarantaine et Corbeille conservés.
- **Progression de chaque étape** : « Étape 3/8 — Archives : 120/450 lue(s) (26 %, reste
  environ 12 min) », aussi pour les formats et la reconnaissance.
- **Nombre d'éléments sous chaque liste** et nombre sélectionné : « 1 234 fichiers — 3
  sélectionnés ».
- **Archives protégées par mot de passe** : filtre « Protégées par mot de passe », ZIP
  partiellement protégés signalés, nombre affiché sur l'Accueil.
- **SET en vrac** : un robot qui n'existe qu'en EX4/EX5 apprend ses noms de paramètres des
  SET rangés avec lui ; les SET en vrac qui ont les mêmes paramètres lui sont proposés
  (« probable », à valider). Pour un SET sans robot, l'écran explique **pourquoi**.

## [1.6.0] — Analyse d'un disque entier plus rapide, rangement Robots / Indicateurs

### Modifié
- **Dossier entier, sans doublon** (Robots isolés, Indicateurs isolés, Sources MQ4/MQ5) :
  un robot ou indicateur est copié avec **son dossier entier** (sous-dossiers, SET, notices,
  images), même s'il n'y a que l'EX4/EX5. Le dossier du robot est trouvé au-dessus des
  dossiers standard (`Gold Pack/MQL4/Experts/Gold.ex4` → dossier `Gold Pack`). Une copie
  identique n'est **jamais recopiée** ; un dossier qui n'apporte rien de nouveau est laissé
  de côté.
- **Empreintes ciblées** (réglage « Lire en entier tous les fichiers du disque », 0 par
  défaut) : seuls les fichiers MetaTrader (.mq4, .mq5, .mqh, .ex4, .ex5, .set, .tpl, .chr,
  .dll, .ini…), les archives, et les fichiers rangés dans un dossier de robot (ou jusqu'à
  2 niveaux en dessous) sont lus en entier. Les autres fichiers du disque (vidéos, photos,
  images disque…) sont seulement listés : l'analyse d'un disque entier est bien plus rapide.
  Les empreintes déjà calculées sont conservées.
- **Progression des empreintes** : Go lus / Go à lire, vitesse et **temps restant estimé**.
- **Accueil** : nombre de fichiers lus dans les archives (dont robots, indicateurs et SET).

### Ajouté
- **L'application dit ce qu'est chaque source**, même rangée n'importe où : robot,
  indicateur, script… reconnu en lisant le code (OnTick, OnCalculate, `#property
  indicator_…`, et pour les vieux MQ4 avec `start()` : passage d'ordres = robot, tampons
  `SetIndexBuffer` = indicateur). « Peut-être mal rangé » si le dossier dit le contraire.
- Écran **Sources MQ4/MQ5** : cases **« Robots MQ4 / MQ5 »**, **« Indicateurs MQ4 / MQ5 »**
  et « Autres », colonnes « C'est un… » et « Reconnu par », compteur robots / indicateurs.
- **Archives** : les sources MQ4/MQ5 contenues sont lues en mémoire (rien n'est extrait) et
  reconnues ; les compilés prennent le type de leur source ou de leur dossier. Colonne
  « Contient » (« 2 robots, 3 indicateurs ») et type de chaque fichier contenu.
- Deux écrans à part, **sans mélange avec « Sources MQ4/MQ5 »** : **Robots isolés** et
  **Indicateurs isolés**. Chaque robot ou indicateur (MQ4, MQ5, EX4, EX5) vient avec tout ce
  qui va avec (versions, compilés, SET, indicateurs utilisés, DLL, modèles, images).
  - **Groupes de dossiers** : « Mettre dans un groupe… » réunit les outils cliqués dans un
    groupe nommé (par exemple « Or », « Scalpers ») qui devient un dossier.
  - Rangement au choix : **un dossier par outil** ou **un seul grand dossier** (tous les
    fichiers ensemble).
  - Nouveau dossier « Robots isolés <date> » ou « Indicateurs isolés <date> » ; aperçu, puis
    copie vérifiée après validation.

## [1.5.0] — Archives, SET en vrac, isolement fidèle, fichiers à risque

### Ajouté
- **Toutes les archives** : RAR, 7z, GZ, BZ2, XZ, TAR (en plus des ZIP) lues sans extraction
  grâce à la bibliothèque de macOS (libarchive) ; chaque fichier contenu a son empreinte.
- Écran **Archives** : « Déjà décompressée : tout est sur le disque » ou « Contient N
  fichier(s) absent(s) du disque », contenu détaillé (type, présent sur le disque où ?),
  décompression des archives choisies, Corbeille des archives déjà décompressées.
- Case **« Décompresser les archives (ZIP, RAR, 7z…) et mettre l'archive à la Corbeille »**
  (écran Analyse, avec confirmation) : extraction vérifiée dans un dossier à côté de
  l'archive, Corbeille seulement si tout est vérifié ; les fichiers extraits sont analysés.
- Écran **Fichiers à risque** : signes repérés en lisant seulement (DLL, téléchargement,
  lancement de programme, effacement, clavier, programmes et scripts, fichiers déguisés,
  archives protégées). Analyse locale, rien envoyé sur Internet — ce n'est pas un antivirus.

### Modifié
- **SET** : l'écran s'ouvre sur les SET **à traiter** (en vrac, peut-être mal rangés, dans
  Presets, sans robot) ; ceux déjà rangés avec leur robot sont considérés comme réglés.
  Certitude en mots : certain / très probable / probable / possible. Accueil : « SET en vrac
  à relier ».
- **Isolement MQ4/MQ5** : un robot qui a son propre dossier est copié avec le **dossier
  complet, tel quel** ; un fichier seul est copié seul. Les fichiers qui peuvent aller avec
  (SET, images, DLL, indicateurs utilisés…) sont **proposés à cocher** : seuls ceux validés
  par l'utilisateur sont ajoutés.

## [1.4.1] — Écran « Sources MQ4/MQ5 », sélection au simple clic

### Ajouté
- Nouvel écran **Sources MQ4/MQ5** (menu Actions) : toutes les sources avec leur type,
  plateforme, SET liés, fichiers liés et dépendances ; filtres ; « Isoler les sources
  choisies… » (une, deux, trois ou plus) ou « Isoler toutes les sources… ». L'isolement quitte
  l'écran « Bibliothèque rangée ».

### Modifié
- Sélection multiple **au simple clic** (un clic ajoute la ligne, un second la retire, sans
  clavier) avec un compteur « N sélectionné(s) » ; « Tout sélectionner » reste disponible.

## [1.4.0] — Tout ce qui va avec un outil, indicateurs, sélection multiple

### Ajouté
- **Indicateurs** : les modèles de graphique `.tpl` sont lus (texte, MT4 et MT5) et reliés de
  façon certaine aux robots et indicateurs qu'ils chargent ; les appels `iCustom(…)` relient un
  robot aux indicateurs qu'il utilise ; filtre Robots / Indicateurs / Scripts dans « Familles
  et versions », colonne Type.
- **DLL et bibliothèques** : `#import "x.dll"` relie la DLL à son robot (elle est seulement
  copiée, jamais chargée ni exécutée) ; `#import "x.ex4"` et `#resource "…ex4"` relient les
  bibliothèques et indicateurs intégrés.
- **Tout ensemble** : le dossier de famille réunit aussi les indicateurs utilisés
  (« Indicateurs utilisés »), bibliothèques et DLL (« Bibliothèques »), modèles (« Modèles »),
  images, sons et documents ; l'isolement MQ4/MQ5 place les indicateurs utilisés avec le robot.
  Plusieurs familles d'un coup : « Familles réunies <date> », un sous-dossier par robot.
- Onglet **Dépendances** (qui utilise quoi) dans « Familles et versions ».
- **Avertissement** avant de mettre à la Corbeille un fichier dont un autre outil a besoin
  (indicateur appelé, DLL, bibliothèque, include), avec le nom de l'outil concerné.
- Placement **« Rangé dans le dossier MetaTrader prévu »** (Libraries, Include, Images,
  Sounds, Files, Templates, Presets) : ces fichiers ne sont plus comptés « en vrac ».
- **Sélection multiple** (Cmd+clic, Maj+clic, Cmd+A) et boutons « Tout sélectionner » /
  « Tout désélectionner » : Corbeille de plusieurs groupes ou fichiers, accepter/rejeter
  plusieurs associations, « Accepter la meilleure proposition des SET choisis », lots de
  quarantaine et remise en place groupées — une seule confirmation à chaque fois.

## [1.3.0] — Corbeille, placement des SET, familles réunies, dossiers proposés

### Ajouté
- **Placement des SET** (écran Robots et SET : colonne et filtre ; résumé sur l'Accueil) :
  « Rangé avec son robot », « En vrac — correspondance trouvée », « Rangé avec un autre robot ».
  Information seulement : tous les SET sont analysés de la même façon.
- **Suppression validée → Corbeille du Mac** : depuis la Quarantaine (« 4. Valider »), les
  Doublons (copies en trop d'un groupe, ou un fichier) et les Familles (un fichier). Copie
  identique conservée vérifiée octet par octet juste avant ; exemplaire unique signalé ;
  historique et « Remettre en place » (onglet Corbeille). Décision D-016.
- **Familles** : un même robot (contenu identique) enregistré sous d'autres noms rejoint sa
  famille.
- **Propositions à valider** (Familles et versions) : dossier de toute une famille au nom du
  robot ; isoler toutes les sources MQ4/MQ5 avec leurs SET associés. Aperçu, puis copie
  vérifiée seulement après validation.

- **Indices « faits pour aller ensemble »** pour relier les SET : nom du robot écrit par
  MetaTrader dans l'en-tête du SET ; petit lot de fichiers datés du même instant (« créés
  ensemble »). Preuves affichées en français.
- **Fichiers liés** (images, sons, documents, modèles, includes) reliés à leur outil : cités
  dans le code (`#resource`, « logo.bmp »…) = certain ; même dossier et nom proche ou créés
  ensemble = probable ; seul outil du dossier = possible. Placement : rangé avec son outil /
  en vrac / rangé avec un autre outil. Onglet dans « Familles et versions », résumé sur
  l'Accueil ; ils suivent leur robot dans les dossiers proposés (Images, Sons, Documents…).
- **Bulles d'aide en français** sur chaque bouton, chaque écran du menu et les listes
  (test : aucun bouton sans bulle).

### Modifié
- « Isoler les MQ4/MQ5 » est séparé du dossier de famille : il se trouve dans « Bibliothèque
  rangée », avec sa propre explication.
- Textes de sécurité : l'analyse ne modifie jamais rien ; seuls les fichiers que vous choisissez
  de supprimer partent dans la Corbeille du Mac, après confirmation.
- Écran Quarantaine en deux onglets : « Lots de quarantaine » et « Corbeille ».
- CI : l'installation « environnement vierge » utilise le Python du projet (le Python système
  d'Ubuntu, plus récent, n'est pas pris en charge par Qt 6.9).

## [1.2.2] — Application universelle (Intel + Apple Silicon)

### Corrigé
- Sur l'iMac Intel du propriétaire (macOS 12.7.6), l'application ouverte affichait « n'est pas
  prise en charge sur ce Mac » : c'était l'application Apple Silicon (le dossier contenait deux
  DMG, le premier de la liste étant celui des puces M). Le DMG Intel 1.2.1 a été vérifié :
  90 binaires, tous x86_64 et compatibles macOS 12.0.
- Désormais **une seule application universelle** (Intel + Apple Silicon), construite avec le
  Python officiel python.org universel, puis testée sur de vrais Mac des deux architectures :
  plus rien à choisir.
- `tools/verifier_minos.sh` exige aussi les deux architectures dans chaque binaire.
- Installateur : vérifie avant toute copie que l'application contient le code du processeur de
  ce Mac (6ᵉ scénario testé en CI) ; guide mis à jour (clic droit → Ouvrir, une seule image).

## [1.2.1] — Compatibilité macOS 12 Monterey (Mac Intel 2015-2016)

### Corrigé
- L'application 1.2.0 ne s'ouvrait pas sur macOS 12 : PySide6 6.12 exige macOS 14 alors que
  l'application déclarait 12.0. PySide6 est désormais limité à la branche 6.9 (macOS 12).
- Nouvelle preuve en CI : `tools/verifier_minos.sh` lit la version minimale réelle de chaque
  binaire de l'application et fait échouer la construction si l'un d'eux exige plus que macOS 12.
- Installateur : refus clair, avant toute copie, si le Mac est trop ancien (scénario testé en
  CI) ; lecture des réglages avec PlistBuddy (disponible sur toutes les versions de macOS).

## [1.2.0] — Direction artistique « Sombre Pro »

### Ajouté
- Dossier d'installation prêt à l'emploi (`…-Installation-macOS.zip`) : `Installer.command`
  (choix automatique Apple Silicon / Intel, vérification SHA-256, installation dans
  Applications, autorisation de l'application, lancement), guide PDF illustré et les deux DMG.
  Installateur testé en CI sur Mac (installation, mise à jour, élément étranger, fichier abîmé).

### Modifié
- Thème sombre haut de gamme : fond `#0B0F19`, cartes surélevées `#131C31` à bordures fines,
  titres blancs, textes secondaires gris doux, marges plus aérées, police système moderne.
- Cartes de résultats de l'accueil interactives (clic = écran concerné) avec halo et liseré
  colorés selon les données réelles : vert « Tout est en ordre », ambre « Action recommandée »
  (doublons, associations à vérifier, copies en trop), bleu pour l'information.
- Tableaux modernisés : en-têtes en petites capitales, lignes alternées très discrètes, sans
  quadrillage, et badges d'état colorés (terminée, erreur, à vérifier, référence…).
- Boutons principaux en dégradé bleu → indigo avec survol lumineux ; boutons de danger
  en contour rouge.

## [1.1.0] — Interface simple et soignée

### Ajouté / modifié
- Nouveau design : barre latérale sombre organisée en sections avec icônes, cartes, couleurs,
  boutons principaux mis en valeur, tableaux aérés ; mode sombre de macOS suivi
  automatiquement ; icône d'application (Finder, Dock).
- Accueil guidé en 3 étapes (choisir la bibliothèque, analyser, voir les résultats) avec la
  progression affichée sur l'accueil, pause/annulation, résumé en phrases simples et cartes
  de résultats cliquables.
- Écrans renommés en langage simple (« Mes dossiers », « Robots et SET », « Bibliothèque
  rangée »…), sous-titre explicatif sur chaque écran, étapes numérotées pour la quarantaine
  et le rangement, explorateur avec nom, type, plateforme et dossier en clair.

## [1.0.0] — Phases 11 et 12 : performance et livraison macOS

### Ajouté
- Application macOS `.app` + DMG (Apple Silicon et Intel) construits et testés sur de vrais Mac.
- Auto-diagnostic `--autotest`, mesure de performance `tools/mesure_performance.py`.
- Guide d'installation, matrice de compatibilité, rapports des phases 11 et 12.

## [0.10.0] — Phase 10 : interface graphique

### Ajouté
- Application PySide6 (`mtlm-gui`) : 13 écrans reliés aux services réels.
- Registre d'actions, tâches de fond avec pause/reprise/annulation, dialogues natifs.
- Tests d'interface sans écran ; captures d'écran réelles sur corpus fictif.

## [0.9.0] — Phases 8 et 9 : doublons, quarantaine par copie, bibliothèque organisée

### Ajouté
- Module `transfer` (seul écrivain) : copie vérifiée sans écrasement, contrôles de destination.
- Doublons exacts avec référence choisie, vérification octet par octet ; similarités séparées.
- Quarantaine : simulation, confirmation par jeton, copie vérifiée, manifeste, reprise, restauration.
- Bibliothèque organisée : prévisualisation, collisions rapportées, copie vérifiée, reprise.
- Exports CSV/JSON, paramètres persistants, pipeline `analyser`. Migration 0005.

## [0.7.0] — Phase 7 : familles et versions

### Ajouté
- Identité logique, séparation des homonymes, relations et versions estimées avec leur base.
- CLI : regrouper, familles, famille.

## [0.6.0] — Phase 6 : SET et associations

### Ajouté
- Lecteur SET MT4/MT5 (valeurs brutes + normalisées, optimisation, avertissements).
- Moteur d'association explicable (preuves pour/contre/incertitude, règles dures, ambiguïté).
- Décisions utilisateur conservées et journalisées. Migration 0004.
- CLI : sets, set, comparer-sets, associer, associations, association, valider, orphelins.

## [0.5.0] — Phase 5 : reconnaissance MetaTrader

### Ajouté
- Détection d'encodage, analyse lexicale MQL (propriétés, paramètres, inclusions, imports).
- Classement type/plateforme/certitude avec preuves et limites ; EX4/EX5 opaques.
- CLI : `reconnaitre`, filtres `--type`/`--plateforme`, détail enrichi.

## [0.4.0] — Phase 4 : formats et archives

### Ajouté
- Signatures binaires, extensions trompeuses.
- Inspection ZIP sans extraction, limites anti-archives piégées, refus des noms dangereux.
- Migration 0003 (`archive_scan`, suivi des analyses). CLI : `formats`, `archive ID`.

## [0.3.0] — Phase 3 : empreintes SHA-256

### Ajouté
- Lecture seule en flux, SHA-256 avec protocole de stabilité, états d'empreinte, reprise.
- Service d'empreintes parallèle, pause/annulation sans empreinte partielle.
- CLI : `empreintes`, `fichier ID`.

## [0.2.0] — Phase 2 : scanner en lecture seule

### Ajouté
- Énumération lecture seule (octets, liens non suivis, cycles évités, erreurs non bloquantes).
- Gestion des sources (ajout avec contrôles, retrait sans suppression).
- Inventaire incrémental avec pause, reprise, annulation ; tâches interrompues détectées.
- Consultation : statistiques, pagination, filtres, recherche plein texte.
- Migration 0002 (type d'entrée). CLI : source, scanner, inventaire, fichiers, taches, erreurs.
- CI macOS lancée à chaque envoi (décision du propriétaire).

## [0.1.0] — Phase 1 : socle (en attente de validation)

### Ajouté
- Paquet Python `mtlm` (Python 3.12+), dépendances verrouillées (`uv.lock`).
- Base locale SQLite (WAL, `synchronous=FULL`, clés étrangères, tables STRICT) avec le schéma
  complet du modèle de données (migration 0001), recherche plein texte FTS5.
- Moteur de migrations versionnées : une transaction par migration, empreinte des scripts
  vérifiée, refus d'une base plus récente, sauvegarde automatique avant migration.
- Sauvegarde vérifiée et restauration (avec sauvegarde de sécurité préalable) de la base.
- Journal d'audit append-only chaîné par SHA-256 (triggers anti-modification, vérification,
  export JSONL sans écrasement).
- Journaux techniques rotatifs horodatés en UTC.
- Ligne de commande `mtlm` : `version`, `init`, `etat`, `sauvegarder`, `restaurer`,
  `audit verifier`, `audit exporter`.
- Générateur de corpus synthétique fictif reproductible (hors application) + outil
  d'instantané pour l'invariant « sources inchangées ».
- Tests : unitaires, intégration, propriétés (Hypothesis), sécurité statique, hygiène du dépôt,
  charge 50 000 / 100 000 fichiers.
- CI GitHub Actions : Linux (Python 3.12 et 3.13), macOS (Apple Silicon et Intel), charge.

### Décisions
- Technologie Python/PySide6 (D-001) ; quarantaine par copie uniquement, après
  confirmation (D-007) — validées par le propriétaire le 2026-11-10.
