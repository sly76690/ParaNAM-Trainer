# PKG macOS Apple Silicon — ParaNAM Trainer SLY

Depuis le dépôt et l'environnement existant `pnam-sly` :

```sh
/opt/anaconda3/envs/pnam-sly/bin/python packaging/build_sly_pkg.py
```

Le build utilise PyInstaller et les outils Apple pkgbuild/productbuild existants.
Le DSP doit déjà avoir été compilé dans `paranam/native`. Aucun environnement ni
dépôt supplémentaire n'est créé. Le script amont `packaging/build.py` n'est pas
utilisé : il lance des validations d'entraînement et génère un DMG.

La variante SLY du spec amont conserve sa collecte de bibliothèques, ressources et
licences. Elle gèle **ParaNAM Trainer SLY.app**, identifiant distinct
`com.sly.paranamtrainer`, pour `/Applications/ParaNAM Trainer SLY.app`.
L'application amont `/Applications/ParaNAM Trainer.app` reste indépendante.
Le manifeste embarqué conserve la version SLY et le commit exact, repris dans le
nom du PKG. Les trois parties numériques Apple restent celles de la version amont.

La vérification `--bundle-check` s'exécute dans l'application gelée, avec chemins
Conda/Python externes retirés. Elle ne crée pas de fenêtre, bloque PortAudio et les
entraînements, contrôle les derniers correctifs (PNAM, Train, progression), les
ressources/Qt et le DSP avec un vecteur identité synthétique. Aucun projet utilisateur
n'est lu ni modifié, et aucun réamping existant n'est recalculé.

Le paquet n'a ni script de pré/post-installation ni action de lancement. Il installe
uniquement l'application, sans déplacer de projets et sans démarrer d'audio ou de
formation. L'architecture est limitée à arm64 et la version macOS minimum est dérivée
des dépendances Mach-O gelées. Le contenu et la structure du PKG sont vérifiés sans
l'installer. Un SHA-256 et un rapport JSON accompagnent le résultat.

Sans certificat Developer ID disponible, le PKG est **non signé et non notarié**.
La signature ad hoc des binaires de l'application est contrôlée ; elle ne remplace
pas une signature de distribution Apple. Le paquet n'est jamais installé par le build.
