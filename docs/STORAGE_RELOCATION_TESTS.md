# Vérification du Storage & Relocation Manager

Le 2 décembre 2026, sur la branche locale `feature/storage-relocation-manager`. La comparaison porte sur la base `development` au commit `9e8e271`. Les catalogues, projets et configurations créés par les tests sont temporaires. SlyNAS et les enregistrements réels sont hors du périmètre de ces mesures.

## Résultats

| Révision et périmètre | Réussis | Échecs | Ignorés | Sortie |
| --- | ---: | ---: | ---: | ---: |
| `9e8e271`, suite de référence | 1 827 | 20 | 30 | 139 |
| `e071a8c`, première intégration, suite complète | 1 839 | 18 | 30 | 139 |
| `84b3cd5`, suite complète finale (1 897 tests, 16 min 02 s) | 1 849 | 18 | 30 | 139 |
| `84b3cd5`, gestionnaire et Capture Library depuis le dépôt de livraison | 24 | 0 | 0 | 0 |
| `84b3cd5`, dix modules de stockage, capture, projets, Virtual Reamp, datasets et file | 150 | 0 | 0 | 139 |

Les 24 cas ciblés comprennent 20 tests du nouveau gestionnaire et 4 tests existants de la Capture Library. La sélection de 150 tests les inclut aussi. Pytest affiche les 150 réussites avant la sortie anormale du processus. Le code 139 était déjà présent lors de l’audit. Sa cause reste à établir.

Les deux suites complètes après intégration présentent exactement les mêmes 18 identifiants en échec. Tous figuraient dans la référence. La suite finale signale également 115 avertissements, comme la référence. Les tests CLI `test_cpu` et `test_graceful_shutdown_generates_model` réussissent avec le Python et le chemin d’import du dépôt explicitement définis. Les autres échecs de référence concernent Active Learning (2), le schéma d’export des paramètres (1), le verrou d’instance (2), Updates (6), les workflows GUI (3), les extensions (1) et les métadonnées d’export (3). [Détail des échecs et conditions de la référence](STORAGE_RELOCATION_AUDIT.md)

## Contrôles sur données synthétiques

- Le scénario à deux correspondances utilise un index v1 avec ses identifiants historiques, 3 projets, 75 captures, 50 assets et 75 références physiques. Après relocalisation puis retrait des anciens dossiers temporaires, les 75 références passent le SHA-256 et chaque capture se résout à destination.
- Les deux modes conservent les identifiants et les octets des sélections. Une nouvelle analyse des mêmes correspondances ne propose aucun changement. En mode **Relocation Only**, le fichier audio de destination conserve son inode et sa date de modification.
- Les tests couvrent un fichier absent ou corrompu, un montage manquant, une écriture refusée, un échappement de racine, une alternative valide, une modification concurrente et l’annulation après une première copie. Une erreur de publication simulée conserve la sauvegarde. La restauration restitue les octets exacts et refuse un catalogue modifié depuis.
- Un projet natif copié se rouvre après retrait de la source. Un projet Virtual Reamp synthétique garde des reçus valides. Une entrée active modifiée, y compris entre prévisualisation et validation lorsque l’ancien dossier est hors ligne, bloque la publication. Un catalogue sur un autre disque reste accessible quand la racine par défaut du profil hybride disparaît.

## Reproduire les tests

Dans la racine du dépôt sous macOS, avec l’environnement Conda `pnam-sly` installé, ces commandes créent un dossier temporaire neuf et donnent aux processus enfants le même Python et le même code. Le chemin de configuration de test est initialement absent.

```sh
conda activate pnam-sly
export PATH="$CONDA_PREFIX/bin:$PATH"
export PYTHONPATH="$PWD"
test_dir="$(mktemp -d)"
export PARANAM_STORAGE_CONFIG="$test_dir/storage.json"
export NUMBA_CACHE_DIR="$test_dir/numba"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
python -m pytest -q -o addopts='' -p no:cacheprovider --basetemp="$test_dir/focused" \
    tests/paranam/test_storage_relocation.py tests/paranam/test_sly_library.py
python -m pytest -q -o addopts='' -p no:cacheprovider --basetemp="$test_dir/full"
```

## Fichiers livrés

| Statut | Fichiers | Objet |
| --- | --- | --- |
| Créés | `paranam/storage.py`, `paranam/storage_relocation.py`, `paranam/storage_ui.py` | Profils et chemins, intégrité, transactions, restauration et dialogue Qt |
| Créé | `tests/paranam/test_storage_relocation.py` | Scénarios du gestionnaire et intégration native |
| Créés | `docs/STORAGE_RELOCATION_AUDIT.md`, `docs/STORAGE_RELOCATION.md`, `docs/STORAGE_RELOCATION_TESTS.md` | Audit, architecture, procédures et résultats |
| Modifiés | `paranam/sly_library.py`, `paranam/workspace.py` | Identité, résolution, sélection et accès aux projets |
| Modifiés | `paranam/ui_preferences.py`, `paranam/wizard.py`, `paranam/sly_capture_ui.py` | Accès au gestionnaire et choix des chemins |
| Modifiés | `paranam/__main__.py`, `paranam/training_queue.py` | Temporaires et sorties des nouvelles instances |
| Modifiés | `paranam/virtual_dataset.py`, `paranam/virtual_reamp_ui.py` | Dossiers des projets dérivés et des préécoutes |
| Modifié | `README.md` | Accès au guide |

## Validation matérielle restante

Le comportement du serveur SMB lors d’une coupure, la résolution sur le partage réel, l’ouverture des trois projets, Virtual Reamp et l’entraînement sur le MacBook Pro restent à valider avec l’utilisateur. Le guide décrit les vérifications, la confirmation du plan, le journal et le retour arrière. [Procédure SlyNAS et restauration](STORAGE_RELOCATION.md)
