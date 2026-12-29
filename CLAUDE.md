# tellyplay

Lit une vidéo locale sur une TV Google TV depuis un Mac : daemon Python (`tellyplay/`), fenêtre Neutralinojs en React (`ui/`).
À lire avant de changer un comportement, et à mettre à jour avec le code : le README pour l'utilisation et les formats acceptés,
`docs/developpement.md` pour le rôle de chaque module, l'API et les choix.

## Commandes

```sh
python3 -m venv .venv && .venv/bin/pip install -e .     # installation ; ffmpeg requis, aussi pour les tests
.venv/bin/python -m unittest                            # tous les tests, environ 30 s
.venv/bin/python -m unittest tests.test_player          # un seul module
.venv/bin/python -m tests.demo                          # daemon sur une fausse TV, avec des vidéos d'exemple

cd ui && pnpm install
pnpm check                                              # types seulement
pnpm build                                              # types et construction Vite, dans ui/build
pnpm app                                                # ui/dist/tellyplay.app
```

L'interface n'a pas de tests : vérifier avec `pnpm check`, puis à l'écran avec la démo et `pnpm dev`.

## Architecture

- Fenêtre et ligne de commande → API HTTP locale (`server.py`) → `player.py` → `media.py` (ffmpeg) et `tv.py` (pychromecast).
  Sans daemon, la ligne de commande utilise `Player` directement.
- Chaque lecture vit dans son propre thread. La TV va chercher le fichier elle-même, sur le `FileServer` ouvert le temps de la lecture.
- La fenêtre relève l'état du daemon chaque seconde (`ui/src/useDaemon.ts`) ; `ui/src/native.ts` est le seul accès aux fonctions natives.

## Règles et pièges

- L'original n'est jamais modifié et l'image n'est jamais réencodée : les copies vont dans le cache.
- Tout chemin de fichier passe par `media.canonical`, sinon la position de reprise se perd (liens, accents NFC et NFD).
- ffmpeg et ffprobe reçoivent leurs arguments en liste, jamais par un shell.
- L'API n'écoute que sur `127.0.0.1` et refuse les requêtes venant d'un site web (`_allowed` dans `server.py`) : ne pas l'assouplir.
- Les tests bloquent toute connexion hors de la machine. Passer par `tests/fake_tv.py`, jamais par une vraie TV.
- La démo et le daemon utilisent le même port, 8421. En changer : `python -m tests.demo PORT`, `TELLYPLAY_PORT` pour le daemon.
- `TELLYPLAY_BIN` et `TELLYPLAY_PORT` sont figés dans la fenêtre à la construction (`ui/vite.config.js`).
- Une nouvelle fonction native doit être ajoutée à `nativeAllowList` dans `ui/neutralino.config.json`. Y garder `injectGlobals`.
- Outils manquants : le daemon installe ffmpeg (`tellyplay/installer.py`), l'app répare ce qui l'empêche de démarrer (`ui/src/setup.sh`,
  embarqué à la construction : reconstruire l'app après l'avoir changé). `setup.sh` ne fait que regarder et n'écrit rien.
- Rien ne s'installe sans un clic, et la commande affichée est exactement celle lancée. `POST /install` ne lit rien de la requête.
- Ne pas mémoriser le chemin de ffmpeg : `Config` le cherche à chaque usage, pour reconnaître un outil installé entre-temps.
- Simuler une absence : `PATH=/usr/bin:/bin` et `TELLYPLAY_EXTRA_PATH=/un/dossier/vide`, jamais en désinstallant un outil.
- Pas d'icône de barre de menus : avec elle, Neutralino 6.11 plante en quittant.
- Les couleurs par défaut de Tailwind sont désactivées : utiliser celles de `ui/src/style.css` (`ink`, `soft`, `accent`…).
- La version est écrite à trois endroits : `pyproject.toml`, `ui/package.json`, `ui/neutralino.config.json`.

## Conventions

- Textes affichés, commentaires, documentation et messages de commit en français ; identifiants en anglais.
- Commits conventionnels : `feat:`, `fix:`, `refactor:`, `docs:`…
- Dépôt destiné à être public : aucune donnée personnelle (chemin de dossier personnel, adresse IP, nom de TV, vrai titre de vidéo),
  y compris dans les exemples et les tests.

## README

- Il s'adresse à qui découvre le projet : les détails techniques vont dans `docs/developpement.md`.
- `docs/captures/` : chaque écran en clair et en sombre, à refaire si l'interface change. Seulement des films libres, crédités
  dans le README, et une TV fictive.

## Icône

- `design/icon.svg` : l'icône validée de l'app, « Double lumière » (deux triangles de lecture emboîtés, style Fluent 2). C'est la source à utiliser partout où l'icône apparaît.
- `ui/icon.svg` : la copie que `ui/scripts/pack.sh` met dans l'app Mac. À recopier depuis `design/icon.svg` si celle-ci change.
- Pas de filtre SVG (`filter`, flou) dans l'icône : `sips`, utilisé par `pack.sh`, les ignore. Les ombres sont faites de contours superposés.
- `design/icons/` : les pistes explorées et leurs planches (`planche.html`), pour mémoire.
