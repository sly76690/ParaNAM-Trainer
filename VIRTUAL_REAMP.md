# Virtual Reamp & Model Fusion

## Parcours utilisateur

Une neuvième page **Virtual Reamp & Model Fusion** s'ajoute à l'application sans
changer les indices des huit pages historiques. Elle reste indépendante du projet
actuellement ouvert.

1. **Select Source Project** : choisir le dossier original, lu uniquement. Les
   projets utilisent par défaut `~/Downloads/PNAM`, puis le dernier dossier de
   projets choisi. L'ancienne racine `~/Documents/ParaNAM Trainer SLY` est exclue
   de ces destinations par défaut ; elle reste utilisable pour bibliothèque/exports.
2. **Select NAM Model** : ajouter une ou plusieurs étapes ; Move Up/Down définit
   l'ordre série. Choisir Full/Lite et les Input Gain / Output Gain en dB par étape.
3. Pour un modèle paramétrique, renseigner **Fixed controls (JSON)** avec toutes
   ses positions numériques, par exemple `{"Gain": 5}`. Ces positions sont fixes
   pour cette étape, distinctes des paramètres du projet source conservés dans le dataset.
4. **Preview Audio** rend la première prise en WAV et produit son reçu JSON sous
   `~/Documents/ParaNAM Trainer SLY/VirtualPreviews`. Le chemin apparaît dans le bilan.
   Aucun lecteur ni périphérique audio n'est démarré automatiquement.
5. **Analyze Levels** calcule les niveaux d'entrée/sortie et avertissements pour
   les prises existantes, sans créer de projet ni lancer d'entraînement.
6. Choisir une destination indépendante, vide ou contenant un job compatible.
   **Generate Virtual Captures** produit les sorties et leurs checkpoints.
7. **Create Derived Project** publie explicitement les métadonnées natives, conserve
   les entrées d'origine et inscrit le dataset dans la Capture Library centrale.
8. Après **Create Derived Project**, le Trainer charge automatiquement le projet
   et ouvre **Train**, une fois le worker terminé, sans régénérer le plan ni lancer
   l'entraînement. La progression reste à 100 % après réussite. L'entraînement
   HyperA2 reste une action manuelle du parcours Train/Queue existant.

Le fichier `virtual-reamp-job.json` conserve la configuration, les empreintes,
l'état et les reçus par prise. Les modèles utilisés sont archivés à l'identique dans
`virtual_models`, les JSON historiques dans `virtual_sources`. Les WAV sources ne
sont ni écrits ni remplacés. Les sorties sont de nouveaux signaux, pas des copies
systématiques des acquisitions originales.

## Inférence native et niveaux

Le moteur utilise `paranam.playback.NativeModel`, donc les mêmes chargeurs et DSP que
le playback-runtime. Aucun PlayWorker, stream sounddevice, calibration matérielle ou
entraînement n'est utilisé. Le chargeur natif doit accepter réellement l'architecture ;
l'extension du fichier ne suffit pas. La sélection Lite est refusée si le modèle ne
possède pas de branche vérifiée. Les NAM A2 statiques SlimmableContainer et les modèles
paramétriques HyperA2 sont testés en Full et Lite contre leurs références PyTorch.

Le traitement est mono, FLOAT 32 bits, au taux original du WAV. Une fréquence modèle
inconnue ou différente est refusée : le resampling natif disponible en lecture live
n'est pas activé implicitement, car il ajouterait une latence à vérifier séparément.
Les gains sont des facteurs numériques bruts `10 ** (dB / 20)`. Aucune correction
issue d'une calibration manquante, aucune normalisation individuelle ou automatique,
aucun limiteur ni écrêtage silencieux n'est appliqué.

Un état natif neuf est créé pour chaque prise. Un pré-roll de silence de 250 ms est
propagé à travers toute la chaîne pour initialiser aussi les étapes recevant un biais
amont ; il est retiré du résultat final. L'état est conservé entre les blocs d'une même
prise. Les durées de pré-roll et tailles de blocs sont configurables via l'API Python.

Les statistiques donnent peak/RMS, leurs valeurs dBFS et le nombre d'échantillons à
ou au-dessus de 0 dBFS. Le FLOAT conserve ces valeurs sans saturation d'écriture ;
les prises dérivées dépassant cette limite sont néanmoins exclues du dataset natif.
Ajuster les gains et générer un nouveau job plutôt que normaliser chaque fichier.

La calibration physique de sortie du projet dérivé reste inconnue (`None`) : un gain
numérique n'est pas une mesure de convertisseur. Les calibrations historiques sont
conservées dans les JSON sources archivés ; l'entrée/excitation d'origine reste celle
utilisée pour l'apprentissage. Les métadonnées QA de l'ancien signal ne sont pas
présentées comme nouvellement mesurées sur sa transformation.

## Alignement et compatibilité des données

À taux identique, le DSP causal natif n'introduit pas de délai de transport lié à un
périphérique ou à la taille des blocs. La phase musicale et le retard de groupe appris
font partie du modèle ; une corrélation audio ne doit pas les supprimer arbitrairement.
Le champ **Verified latency (samples)** est réservé à un retard de transport réellement
mesuré de l'étape (zéro par défaut). Ce délai explicite est compensé en alimentant la
queue du DSP, sans changer le nombre d'échantillons du fichier.

Le projet dérivé conserve les délais, fenêtres (y compris signées), références
historiques, valeurs paramétriques et splits Train/Validation. Les entrées originales
sont copiées octet pour octet et vérifiées. Le nombre d'échantillons et le taux du
retour doivent correspondre à son entrée ; les contradictions de paramètres/délai,
les QA de timing invalides et les sources écrêtées sont bloquées. Un délai source
inconnu n'est pas inventé : la sortie reste exclue jusqu'à vérification. Il en va de
même d'une fenêtre d'apprentissage absente. Une calibration absente du JSON historique
reste inconnue ; aucun zéro n'est injecté pour remplir la valeur manquante.

Les prises sources Skipped/Excluded/Error/Pending ne sont pas de nouvelles acquisitions
utilisables ; elles restent dans le projet original et ne sont pas réactivées. Les
Mute synthétiques restent des cibles virtuelles intentionnelles, sans fausse acquisition
NAM. Une calibration analytique Linear Volume ne peut pas être transportée à travers
un modèle non linéaire : ce cas est refusé avec une explication, au lieu de promettre
une courbe incorrecte. Utiliser une grille de volume réellement acquise pour ce cas.

## Annulation, reprise et sécurité

Cancel arrête le traitement à une frontière de blocs/fichiers ; les sorties terminées
restent disponibles. Relancer Generate avec exactement les mêmes sources, modèles,
gains, blocs, pré-roll et destination reprend les prises manquantes. Les empreintes
SHA-256 des sorties existantes sont revérifiées avant réutilisation. Un checkpoint
écrit avant le renommage final permet de récupérer une publication WAV interrompue.

Des sources, modèles, réglages ou runtime natif différents nécessitent une nouvelle
destination. Une sortie altérée est refusée. Aucun projet utilisateur existant n'est
écrasé ; un projet dérivé publié et ensuite édité ne peut pas être remplacé par le job.
La publication des métadonnées est transactionnelle et courte ; elle peut se terminer
avant qu'une demande d'annulation tardive soit effective. Fermer la fenêtre pendant
le traitement demande l'annulation et garde la fenêtre jusqu'à l'arrêt du worker.

La bibliothèque enregistre les dérivés et leur provenance sans dupliquer leurs WAV.
Cela ne transforme pas les anciens projets en références externes et ne modifie pas
les formats PNAM/Sonulab ou les snapshots de queue existants.

## Model Fusion et validation ultérieure du PNAM entraîné

La fusion est une chaîne audio : par exemple captures TriAxis → NAM Mesa 2:90 →
projet dérivé → apprentissage manuel HyperA2 → PNAM. Aucun poids de réseaux indépendants
n'est concaténé. Le rendu de la chaîne de référence est conservé dans les sorties et
reçus du dataset dérivé.

La chaîne de deux NAM A2 réels Full puis Lite, avec gains intermédiaires, est comparée
dans les tests au calcul PyTorch en série. Cela valide la génération, **pas la qualité
d'un PNAM qui n'a pas encore été entraîné**.

Après un entraînement explicitement demandé, effectuer la validation suivante :

- Geler le modèle fusionné exporté et ses SHA-256, ainsi que les reçus de référence.
- Utiliser les prises Validation conservées, jamais celles d'entraînement pour
  annoncer la qualité de généralisation.
- Rendre le PNAM Full et Lite avec l'excitation originale et les mêmes positions
  paramétriques, sans normalisation indépendante.
- Appliquer les fenêtres et délais natifs du dataset (y compris délais fractionnaires
  le cas échéant) avec les fonctions de données existantes ; ne pas réaligner chaque
  fichier pour masquer une erreur du modèle.
- Rapporter ESR, RMSE, peak/RMS, écarts de niveau et éventuels défauts temporels pour
  chaque position, puis les agrégats Full/Lite. Les graphiques ESR et Compare natifs
  restent disponibles pour l'examen.

Cet entraînement et cette comparaison finale sont volontairement ultérieurs ; aucun
résultat de fidélité d'un modèle fusionné entraîné n'est revendiqué ici.

## Build et tests

Le checkout peut ne pas contenir le binaire DSP. Les sources et dépendances locales
sont dans `native` et `external/playback-runtime` ; le build ne nécessite pas d'interface audio :

```sh
cmake -S native -B build/playback -DCMAKE_BUILD_TYPE=Release
cmake --build build/playback --parallel 2
cmake --install build/playback --prefix "$PWD/paranam/native"
```

La configuration applique les patches natifs prévus par le dépôt à la dépendance
locale. Les modifications de dépendances de ce build ont été sauvegardées dans
`build/playback` puis retirées des sources après compilation ; le binaire local est
ignoré par Git, conformément au packaging existant. Les algorithmes DSP et le contrat
d'export ne sont pas modifiés par Virtual Reamp.

Les validations de cette tâche utilisent le Conda existant `pnam-sly`, sans créer de
nouveau dépôt ni environnement. La dépendance déjà déclarée `psutil`, absente de
`pnam-sly`, a été installée hors réseau en version 7.2.2 ABI3 à partir de sa
distribution locale existante. Aucun autre environnement n'a été modifié :

```sh
/opt/anaconda3/envs/pnam-sly/bin/python tests/run_sly_validation.py --report-dir /tmp/paranam-virtual-tests
```

Le harnais bloque périphériques, entraînements et workers réels ; les seuls workers
Virtual Reamp testés appellent le DSP hors ligne. Qt est utilisé hors écran, sans
lancer l'application réelle.

## Correctif de workflow et projet existant

Le projet `SLY_TriAxis_V1_Awake_Lead_V3_Virtual` a été copié et vérifié sous
`~/Downloads/PNAM`. Ses 25 captures (20 Train, 5 Validation), paramètres, délais,
entrées et modèles archivés ont été contrôlés contre les reçus et SHA-256 existants.
Les références actives étaient déjà relatives : aucune réécriture n'était nécessaire.
L'original sous Documents est conservé sans modification. Aucun réamping n'a été
recalculé lors de cette migration ; le DSP était interdit par le script de contrôle.

Le module `virtual_project_migration` réalise une copie vers une destination absente,
valide les fichiers et références avant publication, puis contrôle le résultat final.
Les chemins internes absolus sont rebasés quand nécessaire et les hashes de checkpoint
actualisés ; les références historiques extérieures restent des provenances.
Aucun projet existant n'est écrasé. Une migration contenant des instances d'entraînement
figées doit utiliser leur parcours natif de déplacement dédié.

Les modifications descriptives apportées ensuite au projet copié restent intactes.
Create valide alors les acquisitions et ouvre le projet déjà publié sans le republier,
sans remplacer ses métadonnées ni réécrire son checkpoint historique. Les contrôles
de paramètres, splits, délais, entrées, modèles et intégrité des WAV restent actifs.
