# Gérer le stockage et relocaliser un catalogue

Dans **Settings → Storage & Relocation Manager**, le nom affiché sous **Active profile** indique la configuration utilisée pour les prochaines opérations. Les installations existantes conservent leurs valeurs historiques jusqu’à la création d’un profil.

## Configurer les emplacements

Dans **Storage paths**, choisissez un profil, donnez-lui un nom dans **Save as**, puis sélectionnez la racine principale. Un champ vide hérite du sous-dossier affiché en grisé. **Browse…** permet de choisir un dossier existant sur un autre disque. **Reset fields** efface les surcharges en cours d’édition. **Save and activate profile** enregistre localement ces réglages. Pour créer un deuxième profil, partez du premier et saisissez un autre nom. L’activation prend effet lors de la prochaine opération et ne déclenche aucune migration.

| Champ | Utilisation |
| --- | --- |
| Root | Racine des sous-dossiers par défaut. Un champ vide utilise `PARANAM_SLY_DATA_ROOT`, puis le dossier historique dans Documents. |
| Projects | Dossier proposé pour ouvrir et créer les projets. |
| Library | Dossier qui contient directement `index.json` et `selections/`. |
| Originals | Dossier proposé pour importer les projets sources et racine de résolution des prises. Les captures natives restent organisées dans leur projet. |
| Models | Sorties des nouvelles instances d’entraînement, dans un sous-dossier par instance. |
| Datasets | Destination proposée pour les nouveaux projets dérivés. |
| Exports | Exports NAM et PNAM centralisés et boîte de dialogue d’export. |
| Archives | Répertoire d’archives du profil. Les historiques propres aux projets et les sauvegardes transactionnelles conservent leur emplacement dédié. |
| Previews | WAV de préécoute de Virtual Reamp. |
| Temporary | Espace temporaire des nouveaux workers d’entraînement. Les temporaires de publication atomique restent voisins de leur cible. |

Pour Projects, Originals, Library et Root, le champ **Alternatives** accepte plusieurs racines séparées par `|`. La résolution vérifie le SHA-256 avant de livrer un fichier. **Refresh availability** relit la disponibilité, les accès et l’espace libre. Après une déconnexion, remontez le volume et utilisez cette commande. Pour une bibliothèque existante, sélectionnez le dossier contenant l’index. **Initialize new catalogue** sert uniquement à créer une bibliothèque neuve sur décision explicite.

## Migration réelle SlyNAS, à effectuer après validation sur le Mac

1. Fermez les projets concernés et laissez finir les captures, imports et traitements. Montez le partage et vérifiez dans Finder que les données copiées sont bien présentes.
2. Créez le profil **SlyNAS** avec la racine `/Volumes/SAMSUNG_4TO/SLY_ENGINEERING_HUB/Projets/ParaNAM/CaptureLibrary`. Avec cette racine, le champ **Library** hérité pointe vers le second niveau `CaptureLibrary` qui contient l’index. Configurez **Projects**, **Models**, **Datasets** et **Exports** sur les dossiers correspondants sous `…/Projets/ParaNAM`.
3. Ouvrez **Integrity → Verify catalogue**. Vérifiez les nombres attendus du relevé utilisateur, soit 3 projets, 75 captures, 50 assets et 75 références physiques. À ce stade, le diagnostic porte sur les emplacements encore inscrits dans l’index.
4. Dans **Relocation**, sélectionnez **Relocation Only** et ajoutez les deux lignes suivantes. Un ancien chemin déjà hors ligne peut être saisi à la main dans sa cellule.

   | Ancien dossier | Nouveau dossier |
   | --- | --- |
   | `~/Downloads/PNAM` | `/Volumes/SAMSUNG_4TO/SLY_ENGINEERING_HUB/Projets/ParaNAM/Projects` |
   | `~/Documents/ParaNAM Trainer SLY` | `/Volumes/SAMSUNG_4TO/SLY_ENGINEERING_HUB/Projets/ParaNAM/CaptureLibrary` |

5. Cliquez sur **Analyze**. Examinez les chemins et empreintes des 75 références audio, ainsi que les lignes supplémentaires pour les répertoires de projets et les éventuels exports. Une erreur empêche l’application. Une différence du JSON de projet, même avec des WAV identiques, nécessite de vérifier quelle version du projet est la bonne.
6. Après votre validation, cliquez sur **Apply reviewed plan** et confirmez. **Migration history** donne accès au rapport daté et à la sauvegarde. Relancez **Integrity**, vérifiez les 75 références et les sélections. Ouvrez les projets depuis **Projects** sur le partage et essayez Virtual Reamp. Pour vérifier l’indépendance vis-à-vis des anciens chemins, contrôlez les chemins résolus. Conservez les originaux.
7. Sur le MacBook Pro, lancez explicitement un entraînement de validation depuis le projet réseau. Contrôlez les données d’entrée, la reprise et le modèle exporté. Ce test matériel et cette migration du catalogue réel restent à réaliser.

## Copie et retour arrière

**Copy & Relocate** convient si les données manquent à destination. Le moteur copie les fichiers des projets enregistrés, plus les fichiers d’assets et d’exports mappés. Une copie est d’abord vérifiée dans un temporaire voisin, puis publiée avec refus d’écrasement. Un fichier existant est accepté seulement si son contenu correspond. Après annulation, des copies déjà vérifiées peuvent rester à destination. L’index original reste utilisable et une nouvelle analyse peut réutiliser ces copies. Les fichiers étrangers à ces projets et au catalogue ne sont pas inclus.

Pour revenir à l’index précédent, sélectionnez l’opération dans **Migration history**, cliquez sur **Restore selected backup** et confirmez. La restauration vérifie les empreintes de l’index actuel et de la sauvegarde avant de restaurer les octets d’origine. Un catalogue modifié depuis la migration doit être examiné séparément. Remontez les anciens emplacements avant d’utiliser leurs références restaurées.

## Contrats techniques et limites

- Le schéma v1 conserve `locations` et ses chaînes absolues. Le champ facultatif `portable` associe un emplacement à une racine logique et un chemin relatif. Les logiciels antérieurs peuvent encore lire les chemins absolus. Les profils et leurs priorités sont propres à chaque poste.
- La relocalisation modifie les références actives dans **un index**. Les clés des projets, les clés des captures, les hashes, les paramètres, les recettes de sélection et les reçus restent inchangés. Un nouvel enregistrement utilise un UUID de catalogue pour l’instantané. Réenregistrer le même dossier avec le même JSON réutilise son identité. Une copie indépendante doit être rattachée par une relocalisation explicite. Le nom seul ne détermine jamais l’identité.
- Une recette de sélection reste dans `selections/`, à côté de l’index. Si vous déplacez **le catalogue lui-même**, préparez auparavant une copie complète de son dossier, sélections comprises, puis choisissez cette copie dans le profil. Le wizard opère sur l’index sélectionné.
- Les projets dérivés complets passent par le validateur Virtual Reamp avant publication du catalogue. Un projet contenant des entrées absolues à réécrire requiert la migration native dédiée. La copie des projets contenant `training/` est refusée. Les instances gelées existantes, les références de reprise et les reçus historiques restent sous le contrôle du workflow d’entraînement. Une relocalisation d’index seule ne rend pas les anciennes instances transportables.
- Le plan est lié aux octets du catalogue, au profil et aux fichiers vérifiés. Les autres écrivains doivent respecter `index.lock`. L’application et la restauration remplacent l’index par un temporaire voisin. La configuration et le journal résident sur le poste, par défaut dans `~/Library/Application Support/ParaNAM Trainer SLY/` sur macOS. Chaque opération possède son propre `before.json` et son `report.json`. Le journal est indexé par le chemin du catalogue.
- Une perte de connexion au moment de publier peut laisser le statut **publishing** ou **verify publication**. Reconnectez le même partage et comparez le SHA-256 de l’index aux champs `before` et `after` du rapport avant toute action. Si aucune empreinte ne correspond, conservez les trois fichiers pour examen. Un verrou orphelin doit être examiné lorsque tous les clients ont libéré la bibliothèque. Les garanties de renommage, de verrouillage et de persistance dépendent du serveur SMB. Une destination qui ne prend en charge aucune publication exclusive provoque une erreur.
- Les contrôles de montage détectent notamment un dossier ordinaire remplaçant le montage attendu. Un autre partage réellement monté au même chemin doit aussi être identifié par l’utilisateur. Les contrôles SHA-256 portent sur le contenu. Les statuts d’accès et d’espace affichés sont des instantanés.

Les tests automatisés, leurs résultats et les contrôles à effectuer sur le partage réel sont détaillés dans le [rapport de vérification](STORAGE_RELOCATION_TESTS.md).

## Réconciliation descriptive (Relocation Only)

Si le JSON a changé depuis son enregistrement, l'analyse peut proposer une
réconciliation limitée à des changements de chaînes existantes dans
`user_metadata.gear_model`, `gear_type`, `name` et `notes`. Le fichier local
indépendant doit être disponible et strictement identique à la destination.
Tout autre changement reste bloquant. Les projets Virtual Reamp doivent
également passer le validateur natif et la vérification des dépendances.

La prévisualisation affiche les valeurs avant/après et les empreintes. L'action
Apply reviewed plan demande une confirmation spécifique des changements
descriptifs, puis la confirmation habituelle. Les identifiants, captures,
sélections et fichiers sources restent inchangés. Le journal conserve les
changements et la sauvegarde complète précédente. La réconciliation est
publiée avec le catalogue dans la même transaction ; toute modification entre
analyse et publication invalide le plan lors des contrôles existants.
Aucun contournement du SHA-256 ni modification du projet sur disque.
