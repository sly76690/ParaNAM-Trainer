# ParaNAM Trainer SLY — état du développement

## Paquet macOS SLY généré — 2026-11-29

- PKG Apple Silicon arm64 construit depuis le commit cc6c3d23, avec tous les
  correctifs de workflow. Application distincte : /Applications/ParaNAM Trainer SLY.app.
- Bundle gelé contrôlé avec --bundle-check : imports, ressources Qt, correctifs
  PNAM/Train/progression et DSP identité synthétique ; aucune fenêtre ni accès audio.
- Contrôle codesign ad hoc strict, contenu PKG et SHA-256 réussis ; aucune installation.
- 409439895 octets (390 Mio) ; macOS minimum 26.0.0 dérivé des binaires embarqués.
- Paquet local non signé Developer ID et non notarié. Aucun entraînement lancé.
- Outils PyInstaller 6.22.3 et dépendances de build ajoutés à pnam-sly existant,
  sans nouvel environnement ni changement de PyTorch. Voir PACKAGING_SLY.md.

## Dernier correctif : workflow Virtual Reamp — 2026-11-29

- Répertoire de projets par défaut : ~/Downloads/PNAM ; mémoire dédiée persistante.
- Create Derived Project charge automatiquement la copie sur Train, sans refaire
  le plan ni démarrer d'entraînement ; progression finale maintenue à 100 %.
- Projet réel Awake Lead V3 Virtual migré par copie validée : 25 prises (20/5),
  39 fichiers originaux intacts, toutes les empreintes WAV conservées ; aucun DSP.
- Copie prête à entraîner ; plan inchangé. Original sous Documents conservé.
- Les modifications ultérieures de nom/modèle/notes sont préservées ; Create ouvre
  le projet existant sans republication ni modification du checkpoint historique.
- 552 tests réussis (543 antérieurs + 9 nouveaux), zéro échec/erreur, code final 0 ;
  durée 59,36 s. Les tests DSP historiques emploient uniquement des fixtures
  synthétiques, jamais les WAV du projet réel migré.
- Aucun nouvel environnement, capture, entraînement ni suppression de données.

## Virtual Reamp

- Phase 1 validée : 6 tests d'inférence native hors ligne, Full/Lite et blocs.
- Phase 2 validée : datasets natifs dérivés, checkpoints, intégrité, bibliothèque ;
  onze tests cumulés réussis dans pnam-sly.
- Phase 3 validée : neuvième page native, deux tests UI/worker hors écran, sans
  déplacer les indices historiques. La préécoute produit un WAV sans démarrer de lecture.
- Phase 4 validée : série NAM A2 Full → Lite comparée à PyTorch avec niveaux
  intermédiaires ; 543 tests réussis (522 antérieurs + 18 nouveaux + 3 DSP natifs),
  zéro échec/erreur, code de sortie 0, en 61,00 s sous pnam-sly / Python 3.11.
- Les projets dérivés passent les contrôles natifs de validation, training_ready
  et plan_changed ; l'utilisateur lance ensuite son entraînement manuellement.
- Neuf avertissements natifs Python/Qt/SNR ; application réelle non lancée.
- Aucun entraînement autorisé automatiquement. La comparaison d'un futur modèle
  fusionné entraîné avec la chaîne de référence reste une validation ultérieure.

Audit : NativeModel appelle pn_load/pn_process ; aucun PlayWorker ni route audio
utilisé. Le DSP natif vérifie les architectures et la présence de branches.
Le binaire local a été compilé via native/CMakeLists.txt avec les sources locales
(patches natifs prévus par ce build), puis les sources des sous-modules remises à
leur état initial propre ; patch et en-tête générés conservés dans build/playback.
Les contrats de modèle et le runtime Sonulab ne sont pas modifiés.

## Points de sauvegarde et limites

- Phase 1 : `9a7762e` — Native offline NAM inference.
- Phase 2 : `7de62a9` — Resumable derived capture datasets.
- Phase 3 : `d389f71` — Native offline fusion workspace.
- Phase 4 : `c98b8f2` — Serial A2 fusion validation and guide.
- Durcissement final : métadonnées anciennes inconnues préservées (voir git log).

Aucun nouveau dépôt ou environnement créé. Le Conda pnam-sly existant a été utilisé
pour toute cette validation. psutil, déjà déclaré par le projet mais absent, a été
installé hors réseau en version 7.2.2 via une wheel ABI3 reconstruite à partir des
fichiers locaux de la distribution existante ; autres environnements inchangés.

Limites explicites : mono ; fréquences modèle/WAV connues et égales ; pas de transfert
automatique de courbes analytiques Linear Volume dans une chaîne non linéaire ;
préécoute rendue en WAV sans lecture matérielle. L'alignement conserve le délai source
et compense uniquement les latences de transport déclarées vérifiées, pas la phase
musicale. La QA transformée et une calibration de sortie physique ne sont pas inventées.

Voir VIRTUAL_REAMP.md pour le parcours et la validation future Full/Lite du PNAM
réentraîné face aux prises Validation de référence. Cette qualité de fusion entraînée
n'est pas évaluée ici, car aucun entraînement n'a été lancé.
