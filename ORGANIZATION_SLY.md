# ParaNAM Trainer SLY — Organisation centralisée

Version applicative : **0.8.6-SLY.2.2** (`0.8.6+sly.2.2` pour Python).

## Dépôt et environnement de référence

- Seul dépôt de développement : `~/Downloads/PARANAM_TRAINER_SLY`.
- Interpréteur canonique : `.venv/bin/python` dans ce dépôt ; lancement manuel :
  `.venv/bin/paranam-trainer`. Ce lanceur n'a pas été exécuté durant la validation.
- Ce venv Python 3.12 utilise les dépendances déjà installées dans le Conda
  `paranamidi` via `system-site-packages`. Le lien `.pth` est local au venv et
  pointe vers le dépôt applicatif. Aucun environnement Conda existant n'a été modifié.
  Il ne s'agit donc pas encore d'un runtime distribuable autonome : conserver le
  Conda de base. Les environnements de travail antérieurs ne sont plus la référence.
- Vérification : `.venv/bin/python scripts/setup_sly_environment.py --check`.
  Reconstruction uniquement en l'absence de `.venv` : exécuter
  `/opt/anaconda3/envs/paranamidi/bin/python scripts/setup_sly_environment.py`.
  Le script refuse d'écraser un environnement existant et ne lance pas l'application.
- Tests hors audio/entraînement : `.venv/bin/python tests/run_sly_validation.py`.
  Ne pas lancer les tests de workers/entraînement pendant une acquisition réelle.
- Version visible dans le titre de la fenêtre ; pages, ESR, queue et modèles natifs
  conservés. Les ressources WAV livrées par l'application et les fixtures de test
  restent dans les sources ; les acquisitions utilisateur en sont séparées.

## Espace de données

Racine : `~/Documents/ParaNAM Trainer SLY` ; surcharge CLI possible avec
`PARANAM_SLY_DATA_ROOT` ou `--root`.

| Dossier | Contenu |
| --- | --- |
| `Archives` | Sauvegardes vérifiées, manifestes d'intégrité et bilan de centralisation |
| `CaptureLibrary/index.json` | Catalogue de provenance et références SHA-256 vers les WAV existants |
| `CaptureLibrary/selections` | Sélections réutilisables de captures, sans copie audio |
| `Projects` | Ancienne destination historique, conservée ; plus utilisée par défaut |
| `Exports/NAM` | Exports NAM centralisés par empreinte de contenu |
| `Exports/PNAM` | Exports PNAM centralisés par empreinte de contenu |

Les projets actuels sous `~/Downloads/PNAM` restent à leur emplacement d'origine.
**Tous les nouveaux projets, y compris Virtual Reamp, proposent désormais
`~/Downloads/PNAM`**, puis mémorisent le dernier dossier de projets choisi. Les
sélecteurs de modèles/exports ne modifient pas ce choix dédié. L'ancienne racine
Documents ne redevient pas une destination par défaut après sélection d'une source
historique. Le premier projet dérivé Virtual a été copié et validé dans Downloads/PNAM,
avec conservation intégrale de l'original sous Documents.
Leurs WAV, JSON, fichiers de queue et modèles n'ont reçu aucune écriture. La première
indexation concerne Awake Lead V3 : **25 références, zéro WAV copié**. Les huit fichiers
NAM/PNAM trouvés sous `~/Downloads/PNAM` représentent sept contenus distincts ; les
sept exemplaires centraux conservent leurs octets et leurs originaux restent en place.
Les noms centraux correspondent au SHA-256 complet ; le catalogue conserve les noms
et chemins d'origine. Le format NAM/PNAM n'est ni réécrit ni converti.

## Ancien dépôt archivé

`~/Downloads/PNAM_TRAINER_SLY` est désormais un dépôt historique : ne plus y développer.
Son contenu intégral, y compris `.git`, les fichiers non commités et les caches,
a été sauvegardé dans `Archives/PNAM_TRAINER_SLY-2026-11-29-legacy-full.tar.gz`.
Les **395 fichiers** de l'archive ont été comparés à la source, et celle-ci contrôlée
après sauvegarde. Le SHA-256 de l'archive et le manifeste détaillé sont adjacents.
Le dossier original est conservé sur place : pas de suppression, de renommage, ni de
changement de permissions qui pourrait perturber un outil déjà lancé.

### Audit des développements utiles

162 chemins Python sont communs aux deux dépôts, dont 124 identiques. Les différences
restantes incluent les adaptations nécessaires à l'application complète ; remplacer
ces fichiers par ceux de l'ancien moteur ferait perdre des comportements natifs.
Le relevé de chemins et d'empreintes est livré avec le bilan de centralisation.

| Développement ancien | Adaptation dans le dépôt applicatif |
| --- | --- |
| Grilles irrégulières et quantification | `nam/capture/params.py`, planner, ParamSpec et AL ; édition native du Plan |
| Gestion individuelle/batch des prises | `paranam/capture_manager.py` et barre native Capture ; groupes Static et switches conservés |
| États, exclusions et filtrage dataset | Métadonnées compatibles avec Pending/Captured, filtres export/Workspace et Mute natif |
| Import, fusion, déduplication | `paranam/capture_merge.py`, bilans, copie sûre, latences et splits conservés |
| Métadonnées 0.8.5 inconnues | Correctif SLY.2.1 : avertissements non bloquants, pas de calibration inventée |
| Enrichissement sans perte | Extend Grid / Generate Missing et Custom Values du Plan ; entrées conservées |
| Récupération après erreur | Transactions de métadonnées, sauvegardes natives et restauration testée |
| Queue et exports | Snapshots natifs, entrées propres aux imports gelées ; HyperA2 Full/Lite et Sonulab préservés |

L'ancien GUI du moteur n'est pas porté : l'interface complète ParaNAM le remplace.
Les tests de l'ancien moteur ne sont pas ajoutés aveuglément ; leurs comportements
pertinents sont couverts par les tests applicatifs et les adaptations natives.

## Bibliothèque partagée : fonctionnement et limites

Le catalogue distingue l'identité audio (SHA-256) de la provenance : deux acquisitions
aux mêmes octets mais aux paramètres/splits distincts gardent deux fiches séparées.
Plusieurs sélections de projets peuvent référencer les mêmes acquisitions. Chaque
résolution vérifie le SHA-256 ; un fichier absent ou altéré est refusé. Plusieurs
emplacements identiques peuvent servir de copies de secours. Aucun WAV n'est déplacé
ni écrit par le catalogue. Les écritures de catalogue sont atomiques et verrouillées.

Les sélections sont **des recettes de références, pas encore des projets natifs
entraînables**. Le chargement transparent de WAV externes dans Workspace, le dataset
et les instances gelées exige une migration ultérieure validée de bout en bout.
Les imports natifs actuels conservent donc leurs copies sûres. Aucune conversion
silencieuse des projets existants vers des liens, hardlinks ou chemins externes n'a
été effectuée. L'indexation ne certifie pas la compatibilité matérielle : les contrôles
de fusion SLY.2.1 restent nécessaires avant de combiner des prises.

Exemples depuis le dépôt, avec l'environnement canonique :

```sh
.venv/bin/python -m paranam.sly_library init
.venv/bin/python -m paranam.sly_library register-project /chemin/projet
.venv/bin/python -m paranam.sly_library resolve IDENTIFIANT_CAPTURE
.venv/bin/python -m paranam.sly_library selection "Projet complémentaire" ID1 ID2
.venv/bin/python -m paranam.sly_library register-export /chemin/modele.pnam
```

L'enregistrement est explicite : aucun balayage de nouveaux projets au démarrage.
Les exports issus de travaux existants ont été centralisés une fois lors de cet audit.
Les dialogues Export best NAM/PNAM proposent désormais les dossiers centraux.
Pour les futurs exports, `register-export` ajoute une copie centrale dédupliquée ;
les dossiers de modèles des jobs natifs restent inchangés afin de préserver la queue.

## UX SLY.2.2

La table Capture possède une barre visible : Add Capture, Extend Grid, Generate Missing,
Import, Recapture, Exclude, Include, Delete. Le menu contextuel conserve aussi les actions
avancées. Import crée une copie et l'ouvre automatiquement après réussite ; les fusions
restent accessibles dans le menu contextuel. Les actions sélectionnées sont désactivées
sans sélection et les modifications bloquées pendant une opération audio active.
Les compteurs distinguent les prises enregistrées, les Pending et les combinaisons
complémentaires non encore planifiées. Extend Grid et l'édition de Custom Values sur
un plan existant conservent les valeurs et captures précédentes ; Generate Missing
ajoute uniquement la sélection confirmée, sans effacer le plan.
