"""Bulles d'aide (infobulles) en français : à quoi sert chaque bouton, liste et zone.

Elles s'affichent quand la souris reste un instant sur un élément. Toutes les bulles sont
réunies ici pour être relues et corrigées facilement ; un test vérifie qu'aucun bouton n'en
est dépourvu et que chaque bulle de zone désigne un élément qui existe.
"""

from __future__ import annotations

_VOIR = "Ouvre l'écran qui détaille ce chiffre."

#: Boutons : identifiant de l'action → explication.
ACTION_TIPS: dict[str, str] = {
    # Accueil
    "tableau.ajouter": "Étape 1 : choisissez le dossier qui contient vos robots, indicateurs "
    "et SET. Il est seulement lu : rien n'y est modifié.",
    "tableau.analyser": "Étape 2 : lance toute l'analyse (inventaire, empreintes, "
    "reconnaissance, SET, familles, doublons). Vous pouvez la mettre en pause ou l'annuler.",
    "tableau.resultats": "Étape 3 : ouvre les résultats, en commençant par les associations "
    "robot ↔ SET à vérifier.",
    "tableau.pause": "Met l'analyse en pause, ou la relance si elle est déjà en pause.",
    "tableau.annuler": "Arrête l'analyse en cours. Ce qui est déjà fait est conservé ; vous "
    "pourrez relancer plus tard.",
    "tableau.voir_robots": _VOIR,
    "tableau.voir_sets": _VOIR,
    "tableau.voir_assoc_strong": _VOIR,
    "tableau.voir_assoc_check": "Ouvre les associations robot ↔ SET qui attendent votre avis.",
    "tableau.voir_dup_groups": _VOIR,
    "tableau.voir_reclaim": "Ouvre la quarantaine pour mettre de côté les copies en trop.",
    "tableau.voir_families": _VOIR,
    "tableau.voir_files": "Ouvre l'explorateur de tous les fichiers analysés.",
    "tableau.actualiser": "Recharge les chiffres de l'accueil.",
    # Mes dossiers
    "sources.ajouter": "Ajoute un dossier de votre bibliothèque MetaTrader. Il sera seulement lu.",
    "sources.inventorier": "Relit le dossier choisi dans la liste pour trouver les fichiers "
    "ajoutés, modifiés ou disparus.",
    "sources.retirer": "Retire le dossier choisi de l'application. Aucun fichier n'est "
    "supprimé sur votre disque.",
    "sources.actualiser": "Recharge la liste de vos dossiers.",
    # Analyse
    "analyse.lancer": "Lance seulement les étapes cochées ci-dessus.",
    "analyse.tout": "Lance toutes les étapes de l'analyse, dans l'ordre.",
    "analyse.pause": "Met l'analyse en pause (elle reprend là où elle s'est arrêtée).",
    "analyse.reprendre": "Reprend l'analyse mise en pause.",
    "analyse.annuler": "Arrête l'analyse en cours ; ce qui est fait est conservé.",
    "analyse.erreurs": "Affiche les fichiers qui n'ont pas pu être lus pendant la tâche "
    "choisie dans la liste, avec la raison.",
    # Explorer et détail
    "explorateur.rechercher": "Applique les filtres et la recherche à la liste des fichiers.",
    "explorateur.precedente": "Affiche la page précédente de la liste.",
    "explorateur.suivante": "Affiche la page suivante de la liste.",
    "explorateur.detail": "Ouvre la fiche complète du fichier choisi.",
    "explorateur.ouvrir_dossier": "Montre tous les fichiers du dossier cliqué dans la liste des "
    "dossiers trouvés (et de ses sous-dossiers).",
    "explorateur.tous_dossiers": "Quitte le dossier ouvert : la liste montre de nouveau les "
    "fichiers de tous les dossiers.",
    "detail.afficher": "Affiche la fiche du fichier dont vous avez saisi le numéro.",
    "detail.famille": "Ouvre la famille (versions, copies, SET, fichiers liés) de ce fichier.",
    "detail.associations": "Ouvre les SET associés à ce robot, ou les robots de ce SET.",
    # Robots et SET
    "sets.accepter": "Confirme que ce SET va bien avec ce robot. Rien n'est jamais validé "
    "sans vous.",
    "sets.rejeter": "Indique que ce SET ne va pas avec ce robot ; la proposition ne sera plus "
    "retenue.",
    "sets.annuler": "Efface votre décision : l'association redevient « non décidée ».",
    "sets.comparer": "Compare le SET choisi avec le SET dont vous avez saisi le numéro, "
    "paramètre par paramètre.",
    "sets.actualiser": "Recharge la liste des SET et des associations.",
    # Familles
    "familles.rechercher": "Cherche une famille par le nom du robot ou de l'outil.",
    "familles.actualiser": "Recharge la liste des familles.",
    "familles.dossier": "Propose de réunir CETTE famille (versions, copies, compilés, SET, "
    "images…) dans un nouveau dossier au nom du robot. Vous voyez la proposition avant de "
    "valider ; la copie est vérifiée et vos originaux ne bougent pas.",
    "familles.corbeille": "Met le fichier choisi dans « Fichiers de la famille » à la "
    "Corbeille, après confirmation. Si c'est le seul exemplaire, vous êtes prévenu.",
    "familles.prix_market": "Ouvre dans votre navigateur la recherche du Market MQL5 avec le "
    "nom de la famille choisie : vous voyez le vrai prix. Seul ce nom est envoyé, et "
    "seulement quand vous cliquez ; l'application ne va jamais sur internet seule.",
    "familles.prix": "Indique le prix de la famille choisie (ex. 49, 49,90 €, $120). Il est "
    "gardé d'une analyse à l'autre et compté une seule fois dans la valeur du stock.",
    "familles.retirer_prix": "Retire le prix de la famille choisie.",
    "explorateur.dossier_du_fichier": "Montre tout ce que contient le dossier du fichier "
    "choisi, sous-dossiers compris (colonne « Dossier »). Rien n'est modifié.",
    "explorateur.dossier_parent": "Montre le dossier au-dessus de celui qui est ouvert, avec "
    "tout son contenu. Rien n'est modifié.",
    "explorateur.rassembler": "Met les fichiers choisis (et/ou les dossiers choisis dans la "
    "liste des dossiers) dans un nouveau dossier. Pour chaque fichier, vous décidez jusqu'où "
    "remonter : le fichier seul, son dossier, ou un dossier au-dessus. Déplacer (annulable) "
    "ou copier ; aperçu avant, jamais d'écrasement.",
    "explorateur.annuler_rassemblement": "Remet à leur place les fichiers du dernier "
    "rassemblement déplacé ; le dossier créé est retiré s'il est resté vide.",
    # Doublons
    "doublons.reference": "Garde le fichier choisi comme exemplaire de référence du groupe : "
    "c'est lui qui reste en place.",
    "doublons.octets": "Compare octet par octet tous les fichiers du groupe pour être "
    "absolument sûr qu'ils sont identiques.",
    "doublons.actualiser": "Recharge la liste des doublons.",
    "doublons.calculer": "Calcule seulement les doublons et les similarités avec les "
    "empreintes déjà lues (utile après une analyse interrompue) ; rien n'est modifié dans "
    "vos dossiers.",
    "doublons.corbeille_groupe": "Met à la Corbeille toutes les copies en trop du "
    "groupe choisi ; la référence reste. Chaque copie est revérifiée avant.",
    "doublons.corbeille_fichier": "Met à la Corbeille le fichier choisi du groupe, "
    "après confirmation. La référence est protégée.",
    "doublons.nettoyer_tout": "Met à la Corbeille TOUTES les copies en trop du type "
    "choisi au-dessus (ou de tous les fichiers). Le fichier RÉFÉRENCE de chaque groupe reste "
    "en place ; chaque copie est revérifiée avant. Une seule confirmation, annulable.",
    "doublons.chercher_dossiers": "Cherche les dossiers dont tout le contenu est identique "
    "(mêmes fichiers, mêmes noms, mêmes sous-dossiers). Rien n'est modifié.",
    "doublons.garder_dossier": "Le dossier choisi dans la liste du bas devient celui qui "
    "reste en place ; les autres du groupe sont en trop.",
    "doublons.corbeille_dossiers": "Met à la Corbeille les dossiers EN TROP des groupes "
    "choisis ; le dossier GARDÉ reste. Chaque dossier est relu et chaque fichier revérifié.",
    "doublons.nettoyer_dossiers": "Met à la Corbeille tous les dossiers EN TROP trouvés ; "
    "dans chaque groupe le dossier GARDÉ reste. Une seule confirmation, annulable.",
    # Quarantaine
    "quarantaine.destination": "Étape 1 : choisissez un dossier de quarantaine, de préférence "
    "sur un autre disque et en dehors de vos bibliothèques.",
    "quarantaine.simuler": "Étape 2 : montre ce qui serait copié en quarantaine, sans rien copier.",
    "quarantaine.executer": "Étape 3 : copie les doublons en quarantaine et vérifie chaque "
    "copie. Vos originaux restent en place.",
    "quarantaine.restaurer": "Sort les fichiers du lot choisi de la quarantaine (ils "
    "réapparaissent normalement dans l'application).",
    "quarantaine.recopier": "Comme « Restaurer », et recopie depuis la quarantaine les "
    "originaux disparus entre-temps, sans rien écraser.",
    "quarantaine.annuler": "Annule un lot simulé ou interrompu.",
    "quarantaine.corbeille": "Étape 4 : vous validez la suppression des originaux en trop "
    "du lot choisi. Ils vont dans la Corbeille ; une copie identique est conservée.",
    "quarantaine.remettre": "Remet le fichier choisi à son emplacement d'origine (s'il est "
    "encore dans la Corbeille), sans rien écraser.",
    "quarantaine.actualiser": "Recharge les lots et la liste de la Corbeille.",
    # Bibliothèque rangée
    "organisation.destination": "Étape 1 : choisissez où créer la copie rangée (un nouveau "
    "dossier y sera créé).",
    "organisation.previsualiser": "Étape 2 : montre le rangement prévu, sans rien copier.",
    "organisation.executer": "Étape 3 : crée la copie rangée et vérifie chaque fichier.",
    "organisation.actualiser": "Recharge la liste des plans de rangement.",
    # Rapports
    "rapports.exporter": "Enregistre le rapport choisi dans un fichier CSV (tableur) ou JSON.",
    "rapports.audit_exporter": "Enregistre le journal de toutes les actions sensibles.",
    "rapports.audit_verifier": "Vérifie que le journal d'audit n'a pas été modifié.",
    "rapports.sauvegarder": "Crée une sauvegarde vérifiée de la base de l'application (pas de "
    "vos fichiers MetaTrader).",
    "rapports.actualiser": "Recharge le journal et les rapports.",
    # Paramètres et aide
    "parametres.enregistrer": "Enregistre les réglages modifiés.",
    "parametres.defaut": "Remet tous les réglages à leur valeur d'origine.",
    "aide.demarrer": "Ouvre l'écran « Mes dossiers » pour ajouter votre bibliothèque.",
}

#: Zones des écrans : (écran, attribut) → explication.
WIDGET_TIPS: dict[tuple[str, str], str] = {
    ("sets", "search"): "Tapez une partie du nom d'un SET puis Entrée pour filtrer la liste.",
    ("sets", "placement"): "Filtre les SET selon leur rangement : avec leur robot, en vrac "
    "(robot retrouvé ailleurs) ou rangés avec un autre robot.",
    ("sets", "only_orphans"): "N'affiche que les SET pour lesquels aucun robot n'a été trouvé.",
    ("sets", "sets"): "Tous vos SET. Cliquez sur un SET pour voir ses paramètres et les robots "
    "proposés. Colonne « Placement » : où il est rangé par rapport à son robot.",
    ("sets", "params"): "Paramètres du SET choisi, tels qu'écrits dans le fichier.",
    ("sets", "assoc"): "Robots proposés pour ce SET, du plus probable au moins probable. "
    "Choisissez une ligne puis Accepter ou Rejeter.",
    ("sets", "evidence"): "Les preuves de l'association choisie : ce qui va pour, ce qui va "
    "contre, et leur poids dans la note.",
    ("sets", "compare_with"): "Numéro (colonne N°) du SET à comparer avec le SET choisi.",
    ("familles", "search"): "Tapez le nom d'un robot ou d'un outil, puis Entrée.",
    ("familles", "families"): "Chaque ligne est un robot ou outil avec tout ce qui va avec. "
    "Cliquez pour voir ses fichiers.",
    ("familles", "reasons"): "Pourquoi ces fichiers ont été regroupés dans cette famille.",
    ("familles", "members"): "Versions, copies, fichiers compilés et SET de la famille choisie.",
    ("familles", "linked"): "Images, sons, documents et includes reliés à cette famille, avec "
    "l'indice (cité dans le code, même dossier, créés ensemble…) et leur placement.",
    ("doublons", "groups"): "Groupes de fichiers identiques octet pour octet. Cliquez pour voir "
    "les fichiers du groupe.",
    ("doublons", "members"): "Fichiers du groupe : la RÉFÉRENCE reste en place, les autres "
    "peuvent aller en quarantaine ou à la Corbeille.",
    ("doublons", "similar"): "Fichiers seulement ressemblants : ce ne sont PAS des doublons, "
    "rien n'est proposé à la suppression.",
    ("quarantaine", "batches"): "Vos lots de quarantaine. Choisissez un lot pour voir ses "
    "fichiers ou valider leur suppression.",
    ("quarantaine", "entries"): "Fichiers du lot choisi et l'état de leur copie.",
    ("quarantaine", "trashed"): "Tout ce qui a été mis à la Corbeille, avec la copie conservée. "
    "Choisissez une ligne pour la remettre en place.",
    ("organisation", "with_duplicates"): "Cochez pour copier aussi chaque doublon exact ; "
    "sinon une seule copie de chaque contenu.",
    ("organisation", "plans"): "Vos plans de rangement et leur état.",
    ("organisation", "items"): "Fichiers du plan choisi et leur emplacement dans la copie rangée.",
}

_TOUT = (
    "Sélectionne toutes les lignes de la liste (raccourci : Cmd+A ou Ctrl+A dans la liste). "
    "Pour en choisir plusieurs : Cmd+clic (Ctrl+clic sous Windows) ajoute une ligne, Maj+clic "
    "sélectionne une plage."
)
_AUCUN = "Désélectionne toutes les lignes de la liste."
for _name in (
    "familles.tout_familles",
    "familles.tout_fichiers",
    "doublons.tout_groupes",
    "doublons.tout_fichiers",
    "sets.tout_sets",
    "sets.tout_associations",
    "quarantaine.tout_lots",
    "quarantaine.tout_corbeille",
    "sources_mq.tout_sources",
    "doublons.tout_dossiers_en_trop",
    "doublons.tout_dossiers_vides",
    "doublons.tout_dossiers_doubles",
    "doublons.tout_similaires",
):
    ACTION_TIPS[_name] = _TOUT
    ACTION_TIPS[_name.replace(".tout_", ".aucun_")] = _AUCUN
ACTION_TIPS.update(
    {
        "sets.accepter_meilleure": "Pour chaque SET sélectionné, accepte la proposition la "
        "mieux notée (jamais une proposition que vous avez rejetée). Vous confirmez une seule "
        "fois ; les propositions qui ne sont pas « forte » sont signalées.",
        "familles.dossier": "Propose de réunir la ou les familles choisies (robot ou "
        "indicateur avec ses versions, copies, compilés, SET, modèles, indicateurs utilisés, "
        "DLL, images…) dans un nouveau dossier au nom du robot. Vous voyez la proposition "
        "avant de valider ; la copie est vérifiée et vos originaux ne bougent pas.",
        "familles.corbeille": "Met les fichiers choisis (onglet « Fichiers de la famille » ou "
        "« Fichiers liés ») à la Corbeille, après une seule confirmation. Les "
        "exemplaires uniques et les fichiers utilisés par un autre outil sont signalés.",
        "doublons.corbeille_groupe": "Met à la Corbeille les copies en trop de tous les "
        "groupes choisis ; la référence de chaque groupe reste. Chaque copie est revérifiée.",
        "doublons.corbeille_fichier": "Met à la Corbeille les fichiers choisis dans la "
        "liste du bas, après une seule confirmation. Un exemplaire de chaque contenu est "
        "toujours gardé.",
        "doublons.octets": "Compare octet par octet tous les fichiers des groupes choisis.",
        "doublons.chercher_en_trop": "Cherche les dossiers dont chaque fichier existe déjà "
        "ailleurs, identique (rien n'est modifié pendant la recherche).",
        "doublons.corbeille_en_trop": "Met les dossiers en trop choisis à la Corbeille, "
        "après confirmation. Chaque fichier est revérifié : une copie identique reste "
        "ailleurs.",
        "tableau.dossiers_vides": "Ouvre la recherche des dossiers vides (écran Doublons) : "
        "vous choisissez ensuite ceux à mettre à la Corbeille. L'onglet voisin « Dossiers en "
        "trop » liste les dossiers dont tout le contenu existe déjà ailleurs.",
        "doublons.chercher_vides": "Cherche les dossiers où il n'y a rien (lecture seule de "
        "la liste des dossiers).",
        "doublons.corbeille_vides": "Met les dossiers vides choisis à la Corbeille, après "
        "confirmation ; chacun est relu juste avant.",
        "doublons.reference": "Garde le fichier choisi comme exemplaire de référence de son "
        "groupe : c'est lui qui reste en place.",
        "sets.accepter": "Confirme que les associations choisies sont justes. Rien n'est "
        "jamais validé sans vous.",
        "sets.rejeter": "Indique que les associations choisies sont fausses.",
        "sets.annuler": "Efface votre décision sur les associations choisies.",
        "quarantaine.corbeille": "Étape 4 : vous validez la suppression des originaux en trop "
        "des lots choisis. Ils vont dans la Corbeille ; une copie identique est "
        "conservée.",
        "quarantaine.remettre": "Remet les fichiers choisis à leur emplacement d'origine "
        "(s'ils sont encore dans la Corbeille), sans rien écraser.",
    }
)
WIDGET_TIPS.update(
    {
        ("familles", "tool_type"): "N'affiche que les familles d'un type : robots, "
        "indicateurs, scripts, bibliothèques…",
        ("familles", "deps"): "Ce dont les outils de la famille ont besoin (indicateurs appelés "
        "par iCustom, bibliothèques importées) et qui les utilise.",
        ("familles", "families"): "Chaque ligne est un robot, un indicateur ou un script avec "
        "tout ce qui va avec. Cmd+clic ou Maj+clic pour en choisir plusieurs.",
        ("doublons", "groups"): "Groupes de fichiers identiques octet pour octet. Cmd+clic ou "
        "Maj+clic pour en choisir plusieurs.",
        ("sets", "sets"): "Tous vos SET. Cliquez pour voir ses paramètres et les outils "
        "proposés ; Cmd+clic ou Maj+clic pour en choisir plusieurs.",
    }
)

ACTION_TIPS.update(
    {
        "sources_mq.isoler": "Copie les sources cliquées (une, deux, trois ou plus) dans un "
        "nouveau dossier : le dossier complet du robot s'il en a un, sinon le fichier seul. "
        "Les fichiers qui peuvent aller avec (SET, images, DLL…) vous sont proposés à cocher.",
        "sources_mq.isoler_tout": "Comme « Isoler les sources choisies », pour toutes les "
        "sources de la liste.",
        "sources_mq.actualiser": "Recharge la liste des sources MQ4/MQ5.",
    }
)
_CLIC = (
    "Un clic sur une ligne l'ajoute à la sélection, un second clic la retire : choisissez-en "
    "une, deux, trois ou plus. "
)
ACTION_TIPS["sources_mq.tout_sources"] = _TOUT

for _key in [k for k in ACTION_TIPS if ".tout_" in k]:
    ACTION_TIPS[_key] = _CLIC + "Ce bouton les sélectionne toutes."
WIDGET_TIPS.update(
    {
        ("sources_mq", "search"): "Tapez une partie du nom ou du dossier, puis Entrée.",
        ("sources_mq", "platform"): "N'afficher que les sources MQ4 ou MQ5.",
        ("sources_mq", "show_robots"): "Affiche les robots (Expert Advisors) MQ4 et MQ5. Le "
        "type est reconnu en lisant le code (OnTick, passage d'ordres…), même si le fichier "
        "n'est pas rangé dans « Experts ».",
        ("sources_mq", "show_indicators"): "Affiche les indicateurs MQ4 et MQ5. Le type est "
        "reconnu en lisant le code (OnCalculate, #property indicator_…, SetIndexBuffer…), même "
        "si le fichier n'est pas rangé dans « Indicators ».",
        ("sources_mq", "show_others"): "Affiche aussi les scripts, bibliothèques et les "
        "sources dont le type n'a pas pu être reconnu.",
        ("sources_mq", "sources"): _CLIC + "Colonnes : SET associés, fichiers liés (images, "
        "sons, modèles, DLL…) et indicateurs ou bibliothèques que la source utilise.",
        ("familles", "families"): _CLIC + "Chaque ligne est un robot, un indicateur ou un "
        "script avec tout ce qui va avec.",
        ("doublons", "groups"): _CLIC + "Groupes de fichiers identiques octet pour octet.",
        ("sets", "sets"): _CLIC + "Le détail (paramètres, outils proposés) montre le premier SET "
        "choisi.",
        ("sets", "assoc"): _CLIC + "Puis Accepter ou Rejeter : la décision s'applique à toutes "
        "les associations choisies.",
    }
)

ACTION_TIPS["archives.tout_archives"] = _CLIC + "Ce bouton les sélectionne toutes."
ACTION_TIPS["archives.aucun_archives"] = _AUCUN
ACTION_TIPS["archives.tout_archives_doubles"] = _CLIC + "Ce bouton les sélectionne toutes."
ACTION_TIPS["archives.aucun_archives_doubles"] = _AUCUN
ACTION_TIPS["archives.chercher_doubles"] = (
    "Cherche les archives en double : identiques (même empreinte), même contenu (archive "
    "refaite ou renommée avec les mêmes fichiers dedans) et contenues dans une archive plus "
    "grande. Lecture seule : rien n'est décompressé ni déplacé."
)
ACTION_TIPS["archives.corbeille_doubles"] = (
    "Met à la Corbeille (récupérable) les archives en trop cliquées. L'archive gardée de "
    "chaque groupe reste en place et est relue juste avant ; si elle a changé, rien ne part."
)
ACTION_TIPS.update(
    {
        "archives.decompresser": "Décompresse les archives cliquées dans la liste, chacune dans "
        "un nouveau dossier à son nom, à côté d'elle. Chaque fichier extrait est vérifié par "
        "son empreinte ; l'archive part ensuite à la Corbeille, seulement si tout est "
        "vérifié. Une archive protégée, abîmée ou piégée n'est jamais touchée.",
        "archives.corbeille": "Met à la Corbeille les archives cliquées dont TOUT le "
        "contenu existe déjà sur le disque (« Déjà décompressée ») : rien n'est perdu. Les "
        "autres restent en place.",
        "archives.actualiser": "Recharge la liste des archives.",
    }
)
WIDGET_TIPS.update(
    {
        ("archives", "archives"): _CLIC + "Colonne « État » : déjà décompressée, fichiers absents "
        "du disque, protégée, abîmée…",
        ("archives", "entries"): "Fichiers contenus dans la première archive choisie : type, "
        "et s'ils existent déjà sur le disque (et où).",
        ("analyse", "decompress"): "Cochée : à chaque analyse, les archives lues sans problème "
        "sont décompressées dans un dossier à leur nom (fichiers vérifiés), puis mises à la "
        "Corbeille. Décochée : les archives sont seulement lues, sans rien extraire.",
    }
)

ACTION_TIPS["risques.tout_fichiers"] = _CLIC + "Ce bouton les sélectionne tous."
ACTION_TIPS["risques.aucun_fichiers"] = _AUCUN
ACTION_TIPS.update(
    {
        "risques.rechercher": "Lit vos fichiers sur ce Mac pour repérer des signes de risque "
        "(DLL, téléchargement, lancement de programme, programmes cachés…). Analyse locale : "
        "rien n'est exécuté ni envoyé sur Internet. Ce n'est pas un antivirus.",
        "risques.corbeille": "Met les fichiers cliqués à la Corbeille (récupérables), "
        "après confirmation.",
    }
)
WIDGET_TIPS.update(
    {
        ("risques", "findings"): _CLIC + "« Risque élevé » : rarement utile à un robot "
        "(téléchargement, lancement de programme, programme caché…). « À surveiller » : "
        "souvent normal mais à connaître (DLL, Internet). Un signe n'est pas une preuve de "
        "virus.",
    }
)


# ---- 1.6.0 : robots et indicateurs isolés ---------------------------------------------------
for _page, _one, _many in (
    ("robots_isoles", "robot", "robots"),
    ("indicateurs_isoles", "indicateur", "indicateurs"),
):
    ACTION_TIPS.update(
        {
            f"{_page}.tout_outils": _CLIC + "Ce bouton les sélectionne tous.",
            f"{_page}.aucun_outils": _AUCUN,
            f"{_page}.grouper": f"Réunit les {_many} cliqués dans un groupe que vous nommez "
            "(par exemple « Scalpers » ou « Or ») : le groupe deviendra un dossier. Un "
            f"{_one} déjà dans un groupe change de groupe.",
            f"{_page}.degrouper": f"Retire les {_many} cliqués de leur groupe : ils seront "
            "rangés à la racine du nouveau dossier.",
            f"{_page}.isoler": f"Propose un nouveau dossier « {_many.capitalize()} isolés » avec "
            f"les {_many} cliqués, chacun avec tout ce qui va avec (versions, compilés, SET, "
            "indicateurs utilisés, DLL, modèles, images). Aperçu d'abord ; copie vérifiée "
            "seulement si vous validez. Vos originaux ne bougent pas.",
            f"{_page}.isoler_tout": f"Comme « Isoler les {_many} choisis », pour tous les "
            f"{_many} reconnus.",
            f"{_page}.actualiser": f"Recharge la liste des {_many}.",
            f"{_page}.calculer": f"Reconnaît les fichiers pas encore lus puis regroupe les "
            f"{_many} (étapes « Reconnaissance » et « Familles »), sans relancer toute "
            "l'analyse. Utile si l'analyse a été interrompue et que la liste est vide.",
        }
    )
    WIDGET_TIPS.update(
        {
            (_page, "search"): "Tapez une partie du nom, puis Entrée.",
            (_page, "tools"): _CLIC + "Colonne « Groupe » : le dossier de groupe choisi.",
            (_page, "mode"): f"« Un dossier par {_one} » : chaque {_one} a son dossier avec "
            "tout dedans. « Un seul grand dossier » : tous les fichiers ensemble, sans "
            "sous-dossiers (dans chaque groupe s'il y en a).",
        }
    )

# ---- 1.6.0 : supprimer où je veux ------------------------------------------------------------
_CORBEILLE = (
    "Met les {what} cliqués à la Corbeille, après confirmation (récupérables avec "
    "« Remettre en place » dans l'écran Quarantaine). Chaque fichier est revérifié avant. Si "
    "un fichier est le SEUL exemplaire de son contenu, c'est signalé et vous décidez."
)
ACTION_TIPS.update(
    {
        "explorateur.tout_fichiers": _CLIC + "Ce bouton les sélectionne tous (page affichée).",
        "explorateur.aucun_fichiers": _AUCUN,
        "explorateur.corbeille": _CORBEILLE.format(what="fichiers"),
        "sets.corbeille": _CORBEILLE.format(what="SET"),
        "sets.relier": "Relie vous-même le SET cliqué au robot de votre choix : tapez une partie "
        "du nom du robot, puis cochez-le. L'association est enregistrée comme acceptée, avec son "
        "vrai score et la preuve « Relié par vous ». Aucun fichier n'est déplacé.",
        "sets.ranger": "Déplace (sans copie) les SET choisis à côté du robot qui leur est relié "
        "(association acceptée) : dans le dossier du robot, ou dans un nouveau dossier au nom du "
        "robot où le robot va aussi. Liste complète avant confirmation ; rien n'est jamais "
        "écrasé ; un fichier modifié depuis l'analyse n'est pas déplacé.",
        "sets.annuler_rangement": "Remet à leur place d'origine les fichiers du dernier rangement, "
        "et retire le dossier créé s'il est resté vide.",
        "sources_mq.corbeille": _CORBEILLE.format(what="fichiers sources"),
        "robots_isoles.corbeille": "Met à la Corbeille tous les fichiers des robots cliqués "
        "(versions MQ4/MQ5, compilés EX4/EX5, SET de la famille), après confirmation ; "
        "récupérables avec « Remettre en place ». Les exemplaires uniques sont signalés.",
        "indicateurs_isoles.corbeille": "Met à la Corbeille tous les fichiers des indicateurs "
        "cliqués (versions MQ4/MQ5, compilés EX4/EX5), après confirmation ; récupérables avec "
        "« Remettre en place ». Les exemplaires uniques sont signalés.",
        "doublons.corbeille_fichier": "Met à la Corbeille exactement les fichiers cliqués, "
        "références comprises (un autre exemplaire devient la référence). Si tous les "
        "exemplaires d'un contenu sont choisis, le dernier est signalé « exemplaire unique » et "
        "vous décidez.",
    }
)
ACTION_TIPS["analyse.zero"] = (
    "Efface les résultats de l'analyse précédente (empreintes, archives lues, reconnaissance, "
    "SET, associations, familles, doublons) pour repartir de rien, au lieu d'analyser "
    "« par-dessus ». Rien n'est touché sur le disque ; vos dossiers ajoutés, la quarantaine "
    "et la Corbeille sont conservés. Confirmation demandée."
)
WIDGET_TIPS[("archives", "archive_filter")] = (
    "Filtrer : toutes les archives, seulement celles protégées par mot de passe (en entier ou "
    "en partie : leur contenu ne peut pas être lu), ou celles qui ont un problème. Une "
    "archive protégée n'est jamais décompressée ni mise à la Corbeille automatiquement."
)
ACTION_TIPS["sources.metatrader"] = (
    "Cherche les dossiers MQL4 et MQL5 de MetaTrader aux emplacements habituels de cet "
    "ordinateur (Windows : AppData\\Roaming\\MetaQuotes\\Terminal et Program Files ; Mac : "
    "MetaTrader pour Mac) et vous laisse cocher ceux à ajouter. Rien n'est modifié."
)
