# Développement

Pour installer et utiliser tellyplay, voir le [README](../README.md).

## Code

- `media.py` : analyse, verdict, copie convertie, image de repère
- `tv.py` : seul module qui parle à la TV, avec pychromecast
- `fileserver.py` : sert le fichier à la TV, le temps d'une lecture
- `player.py` : déroulé d'une lecture, relevé de position, nouvel essai, coupures
- `store.py` : positions, TV choisie, journal (`state.json`)
- `installer.py` : installation de ffmpeg avec Homebrew, à la demande
- `server.py` : API HTTP locale ; `cli.py` : ligne de commande
- `ui/` : fenêtre Neutralinojs, en React et Tailwind CSS (couleurs dans `ui/src/style.css`) ; `ui/scripts/pack.sh` assemble le `.app`

## Interface

```sh
cd ui
pnpm check      # types seulement
pnpm build      # types et construction Vite, dans ui/build
pnpm app        # construit ui/dist/tellyplay.app
pnpm dev        # dans un navigateur, sans « Ouvrir… » ni dépôt de fichier
```

`pnpm dev` ne lance pas le daemon : garder `tellyplay daemon` ouvert dans un autre terminal, ou la démo.

`injectGlobals` est indispensable dans `neutralino.config.json` : sans lui, la page construite par Vite n'a accès à aucune
fonction native et se croit dans un navigateur.

## Assistant d'installation

S'il manque ffmpeg, Homebrew, Python ou le `.venv`, un assistant s'affiche au démarrage : il montre la commande à lancer et
ne l'exécute que sur un clic. Le daemon installe ffmpeg (`tellyplay/installer.py`) ; ce qui empêche le daemon de démarrer est
trouvé par `ui/src/setup.sh` et réparé par l'app.

Pour simuler une absence, sans rien désinstaller : `PATH=/usr/bin:/bin` et `TELLYPLAY_EXTRA_PATH=/un/dossier/vide`.

## Essayer sans TV

```sh
.venv/bin/python -m tests.demo
```

La démo remplace le daemon, sur le même port : une fausse TV et des vidéos d'exemple. L'en-tête de `tests/demo.py` explique
comment simuler des incidents.

## Tests

```sh
.venv/bin/python -m unittest
```

Ils fabriquent de vraies petites vidéos avec ffmpeg et les lisent sur une fausse TV locale (`tests/fake_tv.py`), qui parle
le vrai protocole Cast. Toute connexion hors de la machine est bloquée.

## API

| Route | Rôle |
|---|---|
| `GET /status` | outils, TV, lecture en cours |
| `GET /recents`, `DELETE /recents` {path} | vidéos commencées |
| `GET /frame?path=&at=` | image à la position de reprise |
| `POST /analyze` {path, audio} | verdict et corrections |
| `POST /play` {path, device, at, audio, convert} | sans `at`, reprend à la dernière position |
| `POST /control` {action, value} | `pause`, `resume`, `stop`, `seek` (absolu), `skip` (relatif) |
| `POST /device` {ip}, `POST /rescan` | choix et recherche de TV |
| `POST /install`, `DELETE /install` | installe ffmpeg avec Homebrew, ou annule ; suivi dans `/status` |
| `GET /events?since=` | journal |
| `GET /cache`, `DELETE /cache` | copies converties |

Phases d'une lecture : `idle`, `analyzing`, `converting`, `starting`, `playing`, `paused`, puis `finished`, `stopped`,
`cut`, `rejected` ou `error`. Les requêtes venant d'un site web sont refusées.

## Choix

- Pas de serveur média : un fichier à la fois, une TV à la fois.
- Le daemon est un processus enfant de l'app, sans launchd. Quitter l'app arrête le film, position gardée.
- Les copies converties restent dans le cache jusqu'à ce qu'on le vide depuis la page Activité.
- Fenêtre en Neutralinojs : léger, le chemin complet d'un fichier déposé est disponible, pas de Rust ni de Go à installer.
- Hors périmètre pour l'instant : Windows et Linux, plusieurs TV à la fois, réencodage de l'image, extraction des sous-titres.

## Pourquoi pas la commande catt

Lu dans le code de catt 0.13.3 :

- `catt cast` quitte dès le premier état `IDLE` ou `UNKNOWN`, même passager, ce qui coupe le serveur de fichier ;
- son serveur ne traite qu'une requête à la fois ;
- il ignore l'erreur envoyée par la TV quand elle refuse un fichier, d'où la sortie avec le code 0.

tellyplay utilise donc la même bibliothèque, pychromecast, directement. Avec catt, des lectures se coupaient sans erreur ; que ce
soit bien la cause reste à confirmer sur une vraie TV.
