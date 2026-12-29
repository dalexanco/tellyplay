# tvcast

Lire une vidéo locale sur une TV Google TV, depuis un Mac. Le contexte et les décisions sont dans [BRIEF.md](BRIEF.md).

## Utilisation

Prérequis : Python 3.11+ et `ffmpeg`.

```sh
python3 -m venv .venv && .venv/bin/pip install -e .
source .venv/bin/activate

tvcast FICHIER --check        # analyse seulement, ne parle pas à la TV
tvcast scan                   # cherche les TV et retient la seule trouvée
tvcast FICHIER                # lit, en proposant de reprendre
tvcast FICHIER --at 12:30 --audio 1
tvcast daemon                 # API sur 127.0.0.1:8421
```

Si le daemon tourne, la commande lui confie la lecture et rend la main.

## Fenêtre

```sh
cd ui && pnpm install
pnpm app        # construit ui/dist/tvcast.app
pnpm dev        # dans un navigateur, sans dépôt de fichier ni « Ouvrir… »
```

L'app lance elle-même le daemon (`.venv/bin/tvcast` de ce dépôt : s'il bouge, il faut la reconstruire) et l'arrête en
quittant. Fermer la fenêtre la masque seulement : la lecture continue, et l'icône du Dock la rouvre.
Un daemon déjà lancé dans un terminal est réutilisé.

`injectGlobals` est indispensable dans `neutralino.config.json` : sans lui, la page construite par Vite n'a accès à aucune
fonction native et se croit dans un navigateur.

Pour l'essayer sans vraie TV : `.venv/bin/python -m tests.demo` (voir l'en-tête du fichier pour simuler des incidents).

## Code

- `media.py` : analyse, verdict, copie convertie, image de repère
- `tv.py` : seul module qui parle à la TV, avec pychromecast
- `fileserver.py` : sert le fichier à la TV, le temps d'une lecture
- `player.py` : déroulé d'une lecture, relevé de position, nouvel essai, coupures
- `store.py` : positions, TV choisie, journal (`state.json`)
- `server.py` : API HTTP locale ; `cli.py` : ligne de commande
- `ui/` : fenêtre Neutralinojs, en TypeScript sans framework ; `ui/scripts/pack.sh` assemble le `.app`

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
| `GET /events?since=` | journal |
| `GET /cache`, `DELETE /cache` | copies converties |

Phases d'une lecture : `idle`, `analyzing`, `converting`, `starting`, `playing`, `paused`, puis `finished`, `stopped`,
`cut`, `rejected` ou `error`. Les requêtes venant d'un site web sont refusées.

## Tests

```sh
.venv/bin/python -m unittest
```

Ils fabriquent de vraies petites vidéos avec ffmpeg et les lisent sur une fausse TV locale (`tests/fake_tv.py`), qui parle
le vrai protocole Cast. Toute connexion hors de la machine est bloquée.

## Pourquoi pas la commande catt

Lu dans le code de catt 0.13.3 :

- `catt cast` quitte dès le premier état `IDLE` ou `UNKNOWN`, même passager, ce qui coupe le serveur de fichier ;
- son serveur ne traite qu'une requête à la fois ;
- il ignore l'erreur envoyée par la TV quand elle refuse un fichier, d'où la sortie avec le code 0.

tvcast utilise donc la même bibliothèque, pychromecast, directement. Que ce soit la cause des coupures notées dans le brief
reste à confirmer sur la TV.
