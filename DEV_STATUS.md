# ParaNAM Trainer SLY — état du développement

## Virtual Reamp

- Phase 1 validée : 6 tests d'inférence native hors ligne, Full/Lite et blocs.
- Phase 2 validée : datasets natifs dérivés, checkpoints, intégrité, bibliothèque ;
  onze tests cumulés réussis dans pnam-sly.
- Phase 3 validée : neuvième page native, deux tests UI/worker hors écran, sans
  déplacer les indices historiques. La préécoute produit un WAV sans démarrer de lecture.
- Phase 4 : validation de fusion en série et non-régression complète en cours.
- Aucun entraînement autorisé automatiquement. La comparaison d'un futur modèle
  fusionné entraîné avec la chaîne de référence reste une validation ultérieure.

Audit : NativeModel appelle pn_load/pn_process ; aucun PlayWorker ni route audio
utilisé. Le DSP natif vérifie les architectures et la présence de branches.
Le binaire local a été compilé via native/CMakeLists.txt avec les sources locales
(patches natifs prévus par ce build), puis les sources des sous-modules remises à
leur état initial propre ; patch et en-tête générés conservés dans build/playback.
Les contrats de modèle et le runtime Sonulab ne sont pas modifiés.
