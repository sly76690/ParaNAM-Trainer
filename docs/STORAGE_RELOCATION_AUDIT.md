# Storage & Relocation Manager — audit préalable

2 décembre 2026. Base development : 9e8e271. Branche créée :
feature/storage-relocation-manager. Version inchangée : 0.8.6+sly.2.2.
Le dépôt demandé était propre ; le tag sly-v0.8.6-2.2 existe.
Aucun catalogue réel, original audio ou volume NAS n'est utilisé pour les tests.

## Catalogue et identité

paranam/sly_library.py stocke un catalogue version 1 (projects, captures, assets,
exports). Les assets sont adressés par SHA-256 et peuvent avoir plusieurs locations
absolues. Les captures utilisent project_id:offset. project_id dépend du chemin
absolu et des octets de capture_project.json : une réinscription après déplacement
produit une autre identité. Les sélections sont des JSON indépendants contenant
les identifiants, les références de projets et original_entry. Ce sont des recettes,
pas des datasets natifs. resolve() vérifie le contenu jusqu'à trouver une alternative
valide, mais une erreur I/O peut interrompre cette recherche. read() renvoie un
catalogue vide si index.json manque ; un montage absent n'est pas distingué d'une
nouvelle bibliothèque.

## Racines

PARANAM_SLY_DATA_ROOT surcharge Documents/ParaNAM Trainer SLY. Le catalogue est
sous CaptureLibrary/index.json ; exports sous Exports/NAM et Exports/PNAM ; previews
sous VirtualPreviews. UIPreferences utilise séparément sly_projects_directory et
Downloads/PNAM. Le wizard possède QSettings. La file utilise AppLocalDataLocation
avec surcharge PARANAM_QUEUE_ROOT. PARANAM_RUNTIME_ROOT relève du runtime et ne
doit pas migrer avec les données. Les temporaires de remplacement atomique doivent
rester sur le même système de fichiers que leur cible.

## Dépendances et références

Workspace conserve principalement des chemins relatifs aux projets, mais accepte
certains absolus historiques. Il réconcilie le disque et peut sauver la calibration :
son ouverture n'est pas une primitive d'audit strictement en lecture seule.
CaptureManager protège les chemins par safe_path(), conserve l'historique et refuse
les instances gelées. Capture Merge copie les sources dans des archives internes,
conserve la provenance et distingue les hashes de fichiers du contenu audio.
DerivedJob conserve config.source, source_files, stages, completed et project_files.
Les chemins de provenance ne doivent pas être confondus avec les références actives.
virtual_project_migration.py fournit déjà inventory(), owned_path(), validate_project()
et migrate_project() : copie, SHA-256, rebasing JSON, conservation des originaux,
refus des symlinks et de training/. project_files.py possède un autre rebasing pour
renommage/copie, intégré à queue_store et avec rollback des JSON.
training_queue.py possède un cache audio immuable adressé par contenu, des snapshots
et hardlinks avec copie de secours. Les références spec, progress, instance, queue
et _queue_source_project ne doivent pas être modifiées isolément.

## Transactions et SMB

CaptureLibrary._edit() crée index.lock avec O_EXCL ; _write() utilise un temporaire
voisin, flush, fsync et os.replace. Aucun backup indépendant, contrôle entre analyse
et application, historique ou restauration. initialize() crée les dossiers même si
une racine réseau disparue est devenue un dossier local.
nam.capture.project.atomic_write_json() conserve un .bak valide et tente le fsync
du dossier. Ce dernier est tolérant aux erreurs et ne prouve pas la durabilité.
CaptureManager conserve des snapshots et un rollback ; la file utilise filelock ;
les jobs virtuels utilisent un verrou exclusif.
Sur SMB, les garanties de durabilité et de verrouillage doivent être testées réellement.
En cas de publication incertaine après déconnexion : rapport explicite et inspection,
pas de réécriture automatique. Une transaction multi-JSON exige un journal de reprise
et ne peut être présentée comme équivalente à un simple remplacement atomique.

## Architecture proposée

Configuration locale versionnée, profils et racines logiques séparés du catalogue
réseau. Changer de profil configure seulement les chemins. Références portables
additionnelles avec lecture des absolus historiques, protection contre les traversées
et symlinks, détection des montages absents. Préserver tous les IDs existants ; aucune
réinscription pour migrer. Pour les nouveaux projets, identité UUID persistante à
définir sans réécrire les archives ni fusionner deux projets sur leur nom.
Plan lié aux octets du catalogue, prévisualisation et SHA-256 des destinations.
Relocation Only sans copie ; Copy & Relocate sans suppression ni écrasement des
sources. Application sous verrou, contrôle de concurrence, backup indépendant,
rapport daté et restauration protégée contre les modifications postérieures.
Les documents virtuels et jobs gelés requièrent leurs validateurs existants : modifier
les locations du catalogue ne suffit pas à déclarer tous les projets migrés.
Integrity Checker avec cache SHA par fichier pendant l'analyse, progression et
annulation ; worker Qt suivant ReampWorker ; intégration dans Settings sans changement
des indices de navigation existants.

## Tests de référence

Python : /opt/anaconda3/envs/pnam-sly/bin/python.
Collecte : 1 877 tests en 17,15 s.
Premier lancement : 423 réussis, 1 échec puis arrêt -x, 26,95 s.
Échec : cache Numba inaccessible dans le fallback Librosa pour WAV FLOAT,
test_repeat_pass_is_automatic_and_hidden. Aucun code modifié.
Seconde baseline : NUMBA_CACHE_DIR sous /private/tmp, -x désactivé ; résultats ci-dessous.

## Validation réelle différée

3 projets / 75 captures / 50 assets / 75 références : chiffres fournis par
l'utilisateur, non mesurés dans cette session. Aucun accès NAS. Migration réelle
et entraînement réseau séparés, après validation utilisateur et vérification des
mappings, références et sauvegarde. Aucun résultat matériel n'est simulé.

Point de vigilance supplémentaire : reconcile_with_disk() remet une capture
captured à pending quand son WAV est momentanément inaccessible et efface delay,
captured_at et QA en mémoire. Le contrôle de disponibilité du stockage devra donc
précéder l'ouverture du Workspace ; une déconnexion ne doit pas être interprétée
comme la perte définitive d'une capture.

La file sépare son petit index dans AppLocalDataLocation des grandes copies audio :
TrainingQueue.snapshot_root() les place dans <projet source>/training/queue-data.
Les modèles d'une instance sont actuellement publiés sous <projet source>/models/.
Une préférence Models ne peut donc pas être intégrée en changeant seulement le
sélecteur d'export ; les chemins enregistrés dans spec doivent rester cohérents.

### Résultat de la suite native ParaNAM

684 tests : 673 réussis, 11 échecs, 74 avertissements, 536,63 s.
Le processus termine ensuite avec code 139 ; le résumé pytest n'est donc pas une
sortie propre. Le contrôle DSP isolé test_virtual_reamp.py : 8/8 réussis, 6,32 s.
Les premiers marqueurs F proches de la section Virtual Reamp provenaient en fait
des tests Updates voisins ; aucun échec Virtual Reamp ou Virtual Dataset ne figure
dans le résumé final de la suite native.

Échecs observés avant modification du code :
- Deux tests single_instance : PermissionError sur ~/.cache/paranam/gui-instance.lock,
  hors des racines autorisées à cette session.
- Six tests Updates : ValueError « Unrecognized ParaNAM version » ou conséquences
  de cette erreur ; défaut de cohérence version/parser/fixtures à examiner séparément.
- test_workflow052 : attend le dernier dossier de sélection, alors que le code
  centralise déjà les exports PNAM sous le répertoire de données.
- test_workflow053 : attend une navigation sans la page Virtual Reamp existante.
- test_workflow062 : attend rig_ready décoché après l'avance automatique ; reste coché.
Ces constats ne sont pas des régressions du Storage Manager, qui n'est pas encore
implémenté. Ils empêchent d'annoncer une baseline verte. Les tests obsolètes et les
véritables défauts de comportement doivent être distingués, pas simplement ignorés.

### Résultat de la suite complète

1 877 tests : 1 827 réussis, 20 échecs, 30 ignorés, 115 avertissements,
1 073,03 s (17 min 53). Le processus termine ensuite avec code 139.
Les 11 échecs natifs précédents sont reproduits. Neuf autres échecs :
- Deux Active Learning (parallel_matches_serial et example_configs_train_one_epoch)
  rencontrent torch_shm_manager « Operation not permitted » ; une erreur de teardown
  CombinedLoader apparaît également dans le second.
- test_export_config_appends_params : écart entre schémas de paramètres attendus
  et exportés, sans modification de ce chantier.
- Deux tests CLI et graceful shutdown : nam-full trouvé dans /opt/anaconda3/bin,
  avec Python 3.13 et l'ancien package global ; le pytest parent tourne pourtant
  sous pnam-sly / Python 3.11. Recontrôle ciblé détaillé ci-dessous.
- test_extensions : PermissionError sur ~/.neural-amp-modeler, hors sandbox.
- Trois test_export_metadata : clé input_z attendue absente de l'export actuel.

La baseline entière ne doit pas être présentée comme verte. Les permissions de
mémoire partagée, le PATH des sous-processus, les attentes historiques et le code
139 doivent être traités explicitement avant d'affirmer l'absence de régression.

### Liste exacte des échecs de la suite complète

```text
FAILED tests/parametric/test_active_learning.py::test_find_disagreement_settings_parallel_matches_serial
FAILED tests/parametric/test_active_learning_configs.py::test_example_configs_train_one_epoch_ensemble
FAILED tests/parametric/test_base.py::test_export_config_appends_params - Ass...
FAILED tests/paranam/test_single_instance.py::test_two_gui_guards_cannot_coexist_and_release_cleanly
FAILED tests/paranam/test_single_instance.py::test_gui_lock_is_cross_process_and_recovers_after_exit
FAILED tests/paranam/test_updates.py::test_dismiss_persists_for_that_release_but_led_and_new_release_remain
FAILED tests/paranam/test_updates.py::test_release_notes_render_github_markdown_and_expand_on_resize
FAILED tests/paranam/test_updates.py::test_download_installs_only_after_safe_app_shutdown
FAILED tests/paranam/test_updates.py::test_check_worker_uses_paginated_history_but_only_latest_verified_installer
FAILED tests/paranam/test_updates.py::test_missing_history_shows_latest_notes_and_clearly_marks_missing_versions
FAILED tests/paranam/test_updates.py::test_update_notes_render_each_version_in_single_scrollable_browser
FAILED tests/paranam/test_workflow052.py::test_file_pickers_share_last_folder_and_cancelling_keeps_it
FAILED tests/paranam/test_workflow053.py::test_navigation_brand_recent_rows_and_responsive_queue
FAILED tests/paranam/test_workflow062.py::test_capture_auto_advance_resets_progress_and_blinks_only_changes
FAILED tests/test_bin/test_train/test_main.py::Test::test_cpu - subprocess.Ca...
FAILED tests/test_graceful_shutdown.py::TestGracefulShutdown::test_graceful_shutdown_generates_model
FAILED tests/test_nam/test_cli.py::test_extensions - PermissionError: [Errno ...
FAILED tests/test_nam/test_models/test_exportable.py::TestExportable::test_export_metadata[user_metadata1-None]
FAILED tests/test_nam/test_models/test_exportable.py::TestExportable::test_export_metadata[user_metadata2-None]
FAILED tests/test_nam/test_models/test_exportable.py::TestExportable::test_export_metadata[user_metadata4-other_metadata4]
```


### Recontrôle des deux tests CLI

Avec PATH corrigé seul : deux échecs (ModuleNotFoundError: nam). Les scripts
pnam-sly existent mais ne trouvent pas le module source. Aucun package réinstallé.
Avec PATH et PYTHONPATH pointant vers le dépôt demandé : 2 réussis en 18,35 s,
code de sortie 0. Cela confirme une cause de lancement pour ces deux échecs,
sans transformer rétrospectivement la suite complète en réussite.

Pour les prochaines exécutions, définir uniquement dans le processus de tests :
- PATH préfixé par /opt/anaconda3/envs/pnam-sly/bin ;
- PYTHONPATH=/Users/sylvainfassio/Downloads/PARANAM_TRAINER_SLY ;
- NUMBA_CACHE_DIR=/private/tmp/paranam-numba-cache ;
- OMP_NUM_THREADS=1, MKL_NUM_THREADS=1 ;
- QT_QPA_PLATFORM=offscreen, PYTHONDONTWRITEBYTECODE=1.
Puis : python -m pytest -q -o addopts='' -p no:cacheprovider --basetemp=<dossier temporaire neuf>.
Ne pas utiliser les catalogues ni les captures réels comme fixtures.

## État à la fin de l'audit

Seul ce rapport est ajouté au dépôt. Aucune modification du code applicatif,
aucune nouvelle dépendance, aucun changement de version ou tag, aucun push ou merge.
La branche dédiée est créée ; les sources originales et catalogues réels restent
intacts. Le Storage & Relocation Manager reste à implémenter. La baseline contient
des échecs préexistants et des limitations de sandbox ; aucune absence globale
de régression ne peut être déclarée sur cette exécution.
