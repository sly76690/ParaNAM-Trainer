# CHANGELOG SLY — ParaNAM Trainer



## Packaging PKG SLY — 2026-11-29

- Construction macOS arm64 dédiée sans entraîner, installer ou démarrer l'interface
  audio. Application SLY distincte de l'amont ; ressources/licences natives conservées.
- Vérification sûre de l'application gelée (--bundle-check), manifeste du commit,
  contrôle de la signature ad hoc et package sans script de lancement/installation.
- PKG local non signé/non notarié en l'absence de certificat Developer ID.
- Paquet arm64 généré et contrôlé : 390 Mio, macOS 26 minimum d'après les Mach-O
  embarqués ; application gelée valide sans GUI/audio/entraînement. Aucun installateur
  exécuté et aucune application existante remplacée.

## Virtual Reamp — correctif de workflow — 2026-11-29

- Projets natifs, imports et Virtual Reamp : défaut ~/Downloads/PNAM ; dossier de
  projets mémorisé séparément des fichiers NAM/exports. L'ancienne racine Documents
  est exclue des nouveaux défauts, même après sélection d'une source historique.
- Create Derived Project : chargement automatique dans le Trainer sur Train après
  fin du worker ; aucun entraînement ni régénération implicite du plan.
- Progression maintenue à 100 % après réussite, y compris publication du projet ;
  signaux tardifs ignorés après la fin d'une opération réussie.
- Migration vérifiée du projet Awake Lead V3 Virtual vers Downloads/PNAM : 25 prises,
  20 Train et 5 Validation, WAV et métadonnées intacts ; original intégral conservé.
  Références actives déjà relatives, aucune réécriture réelle nécessaire.
- Migration par copie avec vérification SHA-256, rebasage des références absolues
  si nécessaire, contrôle des checkpoints et refus de tout écrasement. Aucun DSP.
- Préférences réelles sauvegardées puis répertoire PNAM mémorisé ; copie validée
  ajoutée aux récents sans retirer les entrées existantes. Bibliothèque actualisée
  avec la nouvelle localisation, sans supprimer les références de l'original.
- Un projet déjà créé est validé puis ouvert sans republication ; les modifications
  descriptives de l'utilisateur restent intactes et les avertissements enregistrés
  sont conservés. Les changements de paramètres/splits/délais/WAV restent bloquants.
- Validation : 552 tests réussis, zéro échec et zéro erreur (59,36 s), neuf
  avertissements natifs Python/Qt/SNR. Aucun réamping du projet réel recalculé,
  aucune acquisition, aucun entraînement, aucune suppression ni nouvel environnement.

## Virtual Reamp & Model Fusion — 2026-11-29

- Phase 1 : moteur NAM hors ligne sur NativeModel/playback-runtime. Chargement
  réel de l'architecture, sélection Full/Lite vérifiée et refus des taux inconnus
  ou différents (pas de resampling implicite). Gains explicites, aucune normalisation.
- État natif neuf par capture, pré-roll de silence propagé dans la chaîne, état
  conservé entre blocs. Phase musicale conservée ; seules les latences de transport
  explicitement déclarées sont compensées, avec maintien de la longueur originale.
- WAV FLOAT 32 bits sans écrêtage silencieux ; niveaux et dépassements documentés.
- Six tests réels d'inférence réussis dans pnam-sly, sans interface audio ni entraînement.

- Phase 2 : jobs dérivés indépendants avec sorties FLOAT, provenance SHA-256
  des sources/modèles/runtime et copies vérifiées des entrées originales. Paramètres,
  splits, fenêtres et délais sources conservés ; QA du nouveau signal non inventée.
- Annulation et reprise par checkpoints vérifiés, publication explicite du projet
  natif et indexation de bibliothèque. Aucun fichier existant écrasé. Sorties écrêtées
  et alignements sources inconnus hors dataset ; pas d'entraînement automatique.
- Onze tests réussis (inférence + datasets), dont vrais NAM A2 statiques Full/Lite,
  conservation des originaux, reprise sans retraitement et refus des altérations.

- Phase 3 : neuvième page Virtual Reamp & Model Fusion, sans déplacer les pages
  natives. Chaîne NAM ordonnée, Full/Lite, gains, contrôles fixes JSON et latence
  vérifiée ; préécoute rendue en WAV hors lecture, analyse, progression, annulation,
  génération puis création explicite du projet et inscription dans la bibliothèque.
- QA des signaux dérivés non inventée ; calibration physique de sortie inconnue,
  métadonnées/calibrations historiques archivées octet pour octet. Les gains sont
  des facteurs numériques bruts, pas des mesures physiques ni de la normalisation.
- Interface et actions testées hors écran avec vrai DSP, sans périphérique audio.

- Phase 4 validée : chaîne réelle NAM A2 Full → Lite avec gains intermédiaires
  comparée à la référence PyTorch ; aucun assemblage de poids. Projet natif dérivé
  prêt pour entraînement HyperA2 manuel, sans régénération.
- Reprise testée aussi après interruption entre checkpoint et publication du WAV ;
  contradictions de métadonnées et délais hors fichier refusés.
- Validation finale : 543 tests réussis dans pnam-sly / Python 3.11, zéro échec et
  zéro erreur (61,00 s). 522 tests antérieurs, 18 nouveaux Virtual Reamp et trois
  tests natifs DSP supplémentaires. Neuf avertissements natifs Python/Qt/SNR.
- La dépendance déjà déclarée psutil manquait dans pnam-sly : installation hors
  réseau de la version 7.2.2 ABI3 depuis les fichiers locaux existants, sans nouvel
  environnement ni mise à jour des autres dépendances.
- Guide VIRTUAL_REAMP.md et protocole de comparaison ultérieure du PNAM entraîné.
  Aucun entraînement réel ni accès audio ; aucune modification des projets utilisateur.

- Relecture finale : calibrations absentes des sources 0.8.5 conservées inconnues
  (pas de zéro injecté) ; fenêtres inconnues explicitement bloquantes pour apprendre
  sur les dérivés. Régression dédiée validée, métadonnées originales inchangées.

## 0.8.6-SLY.2.2 — UX visible et centralisation — 2026-11-29

- Remplacement des boutons miniatures d'en-tête par une barre visible au-dessus de
  la table : Add Capture, Extend Grid, Generate Missing, Import, Recapture, Exclude,
  Include et Delete. Menu contextuel avancé conservé ; sélection multiple inchangée.
- Compteurs des acquisitions existantes, Pending et combinaisons complémentaires.
  Actions adaptées à la sélection, au type de projet et à l'état occupé.
- Ouverture automatique de la nouvelle copie après import réussi.
- Custom Values directement dans les Control Settings du Plan ; enrichissement
  d'un plan peuplé sans régénération ni perte de captures/valeurs précédentes.
- Titre ParaNAM Trainer SLY 0.8.6-SLY.2.2 ; version Python 0.8.6+sly.2.2.
- Dépôt actif unique PARANAM_TRAINER_SLY ; environnement canonique .venv Python 3.12
  avec dépendances Conda existantes en lecture seule. Aucun Conda existant modifié.
- Ancien dépôt sauvegardé intégralement dans une archive vérifiée (395 fichiers),
  conservé sur place comme historique. Audit des 162 chemins Python communs,
  dont 124 identiques, et matrice des fonctionnalités portées.
- Espace séparé ~/Documents/ParaNAM Trainer SLY : Archives, CaptureLibrary,
  Projects (futurs projets), Exports/NAM et Exports/PNAM. Aucun projet existant déplacé.
- Catalogue de références SHA-256 avec provenance, sélections partagées et résolution
  vérifiant l'intégrité. Awake Lead V3 indexé : 25 captures, zéro WAV copié.
- Huit exports existants centralisés en sept contenus distincts, sans réécriture du
  format ni modification des originaux. Les snapshots et exports des jobs restent natifs.
- Références partagées préparées comme recettes : l'utilisation transparente dans
  un projet natif entraînable reste une migration future ; imports actuels sûrs conservés.
- Validation : 522 tests réussis (514 précédents + 8 nouveaux), zéro échec et
  zéro erreur ; six avertissements natifs Qt/SNR. Aucun audio réel ni entraînement.
- Organisation et commandes documentées dans ORGANIZATION_SLY.md ; nouvelles
  non-régressions UX, conservation du plan et intégrité/déduplication de bibliothèque.

## 0.8.6-SLY.2.1 — Import historique non bloquant — 2026-11-29

- Correction : les calibrations, réglages fixes et références d'alignement absents
  sont des inconnues, distinctes des incompatibilités avérées. Lors de l'import
  complet d'un projet unique dans une nouvelle copie, ces inconnues produisent
  des avertissements non bloquants ; elles ne désactivent plus les acquisitions.
- Les champs de calibration absents restent `None`, y compris le niveau de capture
  historiquement absent : aucune valeur par défaut n'est injectée à l'import.
- Toutes les entrées d'un import complet sont présélectionnées, y compris Pending,
  Skipped et Excluded ; les statuts/splits et classifications préexistantes sont
  conservés. Les prises réellement invalides restent exclues du dataset, avec
  leurs fichiers archivés. Les doublons internes d'une copie complète sont conservés.
- Pour une fusion/enrichissement entre projets, les conditions inconnues nécessitent
  une note persistante et une confirmation explicite : matériel/réglages identiques
  et alignement vérifié. Les preuves de timing natives des sources et de la destination
  sont contrôlées (impulsion, timing de fin, dérive et délai plausible).
- Cette confirmation n'invente aucune calibration et ne contourne ni les différences
  connues de signaux/taux/niveaux/références, ni les échecs QA ou fichiers invalides.
- Le bilan affiche séparément les avertissements et les motifs bloquants. La note de
  validation est conservée dans les métadonnées importées et le reçu de fusion.
- Validation réelle sur une copie indépendante d'Awake Lead V3 : 25/25 captures
  récupérées et utilisables, zéro exclusion ; WAV, paramètres, délais, QA, statuts,
  splits et références originales conservés. Calibrations inconnues toujours nulles.
  Vérification SHA-256 de tous les fichiers originaux avant/après : identiques.
- Validation finale : 514 tests réussis, zéro échec et zéro erreur (43,67 s),
  plus le contrôle réel des 25 captures. Six avertissements natifs Qt/SNR.
- Tests de non-régression ajoutés : inconnues non bloquantes, absence de valeurs
  inventées, états/splits conservés, fusion documentée et blocages maintenus.
- Aucune acquisition audio, aucun entraînement et aucune modification du projet
  original. Les essais utilisent des copies et le harnais hors audio/entraînement.

## 0.8.6 — Portage applicatif SLY.1 / SLY.2 — 2026-11-29

Base auditée : `5eaaf49333bd0d31e877d893546c4a2cf9c27e2e`, branche
`sly/development`. Version applicative native conservée : `0.8.6`.
Point d’entrée : `paranam.__main__:main` (`python -m paranam`).

### Audit et choix de portage

- L’ancien dossier `PNAM_TRAINER_SLY` contient le moteur et son GUI de capture.
  Ses développements ne constituent pas l’interface de ParaNAM Trainer.
- L’application complète utilise `paranam/wizard.py`, `Workspace`, ses recettes,
  sa queue gelée et ses mécanismes natifs de récupération des JSON.
- Les huit pages Projects, Plan, Capture, Train, Queue, Compare, Settings et
  Model editor sont conservées. Les graphiques ESR et le contrôleur de queue
  ne sont pas remplacés. Le moteur HyperA2 et les formats d’export restent natifs.
- Le portage du prototype n’est pas une copie globale : ParaNAM dispose déjà
  de switches, de validations issues du tail, de groupes Static, d’une calibration
  de volume et de Mute synthétiques. Ces comportements restent prioritaires.

### Grilles irrégulières

- Ajout facultatif de `allowed_values` aux knobs, modèles de projet et paramètres
  internes de capture ; saisie Custom Values dans le dialogue natif de contrôle.
- Tri, déduplication et validation des valeurs finies dans Min/Max. Le défaut est
  ramené à une valeur autorisée. Un champ vide conserve le comportement historique.
- Quantification au plus proche, égalités vers la valeur inférieure. Planification,
  capacités, coins et propositions AL utilisent cette même grille.
- Le sens natif d’`avoid_zero` est préservé : Avoid MINIMUM, même lorsque ce minimum
  est négatif. Les bornes Avoid et les règles natives restent appliquées.
- Les endpoints utilisés par Mute ou Linear Volume doivent appartenir à la grille.
- `ParamSpec.to_dict()` conserve le contrat PNAM/Sonulab. Les métadonnées de grille
  ont un sérialiseur interne distinct pour la capture et Active Learning.

### Capture Manager dans l’interface native

- Commandes dans l’en-tête et le menu contextuel de la table Capture. Aucune
  nouvelle page, aucun remplacement de diagramme, de navigation ou de graphique.
- Ajout manuel ou par lot, édition des Pending non enregistrées, exclusion,
  inclusion, Skip, Delete avec confirmation, Recapture et ouverture du WAV.
- Les captures Static sont manipulées par groupes natifs : leurs signaux train
  et validation ne sont pas dissociés lors d’une exclusion ou suppression.
- Les statuts persistants du moteur restent Pending/Captured ; les exclusions et
  erreurs du gestionnaire sont des métadonnées additionnelles. Le Mute synthétique
  conserve son affichage natif Captured + tag Mute et son fonctionnement explicite.
- Les paramètres d’une prise enregistrée sont verrouillés, y compris lorsqu’un
  WAV brut subsiste. Recapture conserve l’ancienne prise et utilise un nouveau nom.
- Delete retire les entrées, jamais les WAV. Les anciennes métadonnées restent
  dans `unused_recordings` et dans `history/sly-*`.
- Les configurations actives sont actualisées, sans modifier les jobs gelés ni
  la queue. Les erreurs d’écriture restaurent les JSON antérieurs et la mémoire.

### Import, fusion et enrichissement

- Import Existing Project, Import Captures, Merge Projects, Extend Parameter Grid
  et Generate Missing Captures sont intégrés aux commandes de l’application.
- Inspection en lecture seule des projets natifs de schéma v1 et adaptation des
  anciens états SLY du moteur, sans instancier Workspace sur les originaux.
- Bilan avant écriture : prises compatibles, exclues/incompatibles, invalides,
  doublons, Pending, sélection et combinaisons manquantes. Le bilan suit la sélection.
- Vérification des signaux et fréquences par empreinte des échantillons décodés,
  des niveaux historiques, du niveau de sortie pendant capture, des réglages
  fixes, des références d’alignement et des courbes natives de volume.
- Les métadonnées inconnues ne sont pas inventées. Un dialogue permet de fournir
  explicitement des faits vérifiés, sans contredire des valeurs déjà enregistrées.
  Sinon les prises peuvent être archivées mais restent hors du dataset.
- Les entrées propres à chaque prise, les fenêtres signées natives et la latence
  enregistrée sont conservées. Les données de projet et `data.json` contradictoires
  sont signalées, les WAV silencieux/invalides ou en échec timing sont exclus.
- Copie indépendante des WAV/JSON et conservation des métadonnées sources, y compris
  des champs non exposés. Remappage des bruts, playbacks et manifestes disponibles.
  Vérification des empreintes avant copie et avant publication.
- Destination distincte et vide pour un nouvel import. Les originaux ne sont ni
  modifiés, ni supprimés. Une fusion conserve les captures déjà présentes.
- Les doublons de paramètres sont refusés entre train et validation lorsqu’un
  contrôle neural continu existe. L’exception native des projets uniquement à
  switches est conservée : mêmes positions sur deux signaux distincts autorisées.
- Enrichissement des valeurs sans régénération du plan. Generate Missing propose
  uniquement des combinaisons non utilisables actuellement et garde les splits.
  L’énumération est bornée à 100 000 combinaisons ; au-delà, ajout manuel.

### Préservation des entraînements et validation

- Les snapshots de queue gèlent aussi les signaux propres aux prises importées.
  Les captures exclues ne nécessitent pas de copier un WAV manquant.
- La validation native issue du tail des Static reste une validation distincte.
  Training Ready exige un dataset train et validation non vide.
- Les recettes, HyperA2 Full + Lite, les options de switches PNAM, les graphiques
  ESR, le contrôleur de queue et le runtime Sonulab ne sont pas remplacés.
- Tests sur projets temporaires et WAV synthétiques, Qt hors écran avec audio
  simulé. Les appels matériels, workers et entraînements réels sont interdits par
  le harnais de validation. Les tests qui lancent un entraînement sont exclus.

### Résultat de validation du portage

- 508 tests réussis, zéro échec et zéro erreur, sous Python 3.12 ; Qt hors écran.
- Harnais reproductible : `python tests/run_sly_validation.py --report-dir /tmp/paranam-sly-tests`.
- Les tests lançant un entraînement réel sont volontairement exclus. Six avertissements
  natifs concernent une API Qt dépréciée et des données de test sans préambule SNR.
- Aucun lancement applicatif réel, aucune acquisition et aucun entraînement.
