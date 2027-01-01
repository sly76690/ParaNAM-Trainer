# SLYTrainer R01 — P0 reprise et consolidation
Date : 2027-01-01. Périmètre : dépôt GitHub sly76690/ParaNAM-Trainer. Audit distant uniquement ; aucune exécution sur le Mac ni modification du moteur.

## Références figées
- Stable main : 4cc85d52d0a035485bfdb49472ec2a786cd19315 (0.8.6-SLY.2.2).
- Candidat : a9f8a1238f097a61f00a8c2b2d3081c8ccd5e4b7 (feature/user-first-experience).
- Branche de consolidation : sly/r01-consolidation, créée depuis le candidat.
- 61 commits d'avance, 0 de retard, 124 fichiers changés (71 sous paranam/ ou nam/, 48 sous tests/). Tous les autres sommets distants comparés sont des ancêtres du candidat : aucune fusion successive nécessaire.

## Cartographie des branches
| Ref | Avance sur main | Retard du ref sur candidat |
|---|---:|---:|
| main / research | 0 | 61 |
| development / backup/pre-progressive-pnam-20261202 | 1 | 60 |
| feature/storage-relocation-manager | 14 | 47 |
| feature/native-capture-tracker | 32 | 29 |
| feature/progressive-pnam-enrichment | 40 | 21 |
| feature/acquisition-intelligence | 52 | 9 |
| feature/sly-design-system | 57 | 4 |
| feature/human-controlled-acquisition | 58 | 3 |
| feature/acquisition-studio | 59 | 2 |
| feature/user-first-experience | 61 | 0 |

## Inventaire fonctionnel
Présence dans le code ou les diffs confirmée ; fonctionnement complet non certifié sans tests.
- Stockage et relocalisation, contrôles d'intégrité et restauration (storage_relocation.py).
- Capture Tracker, matrices de couverture, progression et sessions persistantes.
- Rig Context, métadonnées historiques, profils, calibration et provenance.
- Progressive PNAM : compatibilité, intégrité, projection, évaluation et workflow ; warm-start et export multidimensionnel à qualifier.
- Acquisition Intelligence, contrôle humain, planification et Acquisition Studio.
- Profil matériel TriAxis, inventaire versionné, configuration du rig, équipements et connexions.
- User First : accueil NAM/PNAM/enrich/combine et bibliothèque de profils.
- parametric_validation.py : comparateur audio indépendant, ESR brut/aligné, RMS, corrélation, bandes spectrales, clipping, empreintes. Ne pas réécrire ces fonctions ; vérifier ce qui manque pour un Model Stability Checker (inférence réelle Full/Lite, balayage paramétrique, transitions, silence/longue durée, compatibilité SonuLab).
- Moteur existant et Virtual Reamp conservés dans l'historique ; non-régression à mesurer.

## Risques et preuves existantes
- CHANGELOG_SLY.md : 552 tests ciblés réussis sur l'ancienne référence, non rejoués sur le candidat.
- docs/STORAGE_RELOCATION_TESTS.md : suite complète du 02/12 : 1849 réussis, 18 échecs déjà présents dans la référence, 30 ignorés, sortie 139. 24 tests ciblés réussis, sortie 0. Le code 139 et les échecs doivent être reproduits et traités ; ne pas assimiler cette suite au harnais 552.
- tests/run_sly_validation.py utilise une liste explicite de tests ; les nouveaux modules ne sont pas tous inclus. Étendre la qualification contrôlée après inventaire, sans lancer de capture physique ou d'entraînement involontaire.
- Comparaison locale encore requise : branches non poussées, fichiers modifiés et non suivis, environnement Python réel, captures et dépendances. Aucun git reset, clean, stash automatique, rebase, merge ou suppression de branche.

## P0 local — inspection sans modification du working tree
```sh
cd ~/Downloads/PARANAM_TRAINER_SLY || exit 1
git status --short --branch
git remote -v
git branch -vv
git rev-parse HEAD
git log -8 --oneline --decorate
git worktree list
git fetch origin
git rev-list --left-right --count HEAD...origin/sly/r01-consolidation
git log --left-right --oneline HEAD...origin/sly/r01-consolidation
git diff --stat
git diff --cached --stat
```
Le fetch ne modifie pas les fichiers de travail mais actualise les références distantes. Si origin ne correspond pas au dépôt SLY, arrêter avant fetch. Ne transmettre ni secrets ni URL contenant des identifiants. Si un delta local existe, sauvegarder et auditer avant intégration.

## Conditions avant promotion vers main
1. Examiner et préserver toute modification locale utile.
2. Exécuter le harnais historique et les tests ciblés des 47 modules de test ajoutés/modifiés (hors runner), dans un environnement isolé approprié. Enregistrer versions, sorties, échecs et code de retour.
3. Reproduire et résoudre le crash de fin de processus 139 et les échecs pertinents ; démontrer l'absence de régression par rapport à la base.
4. Qualifier les flux NAM/PNAM, import, capture, enrichissement, stockage, Virtual Reamp et export Full/Lite sur données de test ; vérifier ensuite le matériel réel sans modifier les captures existantes.
5. Conserver main intacte jusqu'à qualification et décision de promotion. Ne supprimer aucune branche historique.

Statut : consolidation de l'historique distant effectuée par choix d'un ancêtre commun descendant de toutes les branches ; comparaison locale et qualification non réalisées. Aucun nouveau PKG.
