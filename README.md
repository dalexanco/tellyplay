# tvcast

Lire une vidéo locale sur une TV Google TV, depuis un Mac. Le contexte et les décisions sont dans [BRIEF.md](BRIEF.md).

## Utilisation

Prérequis : Python 3.11+, `ffmpeg`, `catt`. Aucune dépendance Python.

```sh
python3 -m tvcast FICHIER --check        # analyse seulement, ne parle pas à la TV
python3 -m tvcast scan                   # cherche les TV et retient la seule trouvée
python3 -m tvcast FICHIER                # lit, en proposant de reprendre
python3 -m tvcast FICHIER --at 12:30 --audio 1
python3 -m tvcast daemon                 # API sur 127.0.0.1:8421
```

Si le daemon tourne, la commande lui confie la lecture et rend la main.

## Code

- `media.py` : analyse, verdict, copie convertie, image de repère
- `catt.py` : seul module qui parle à la TV
- `player.py` : déroulé d'une lecture, relevé de position, retry, coupures
- `store.py` : positions, TV choisie, journal (`state.json`)
- `server.py` : API HTTP locale ; `cli.py` : ligne de commande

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
python3 -m unittest
```

Ils fabriquent de vraies petites vidéos avec ffmpeg et remplacent `catt` par `tests/fake_catt.py` : rien ne sort sur le réseau.

## Limites connues de catt 0.13.3 (lues dans son code)

- `catt cast` quitte dès le premier état `IDLE` ou `UNKNOWN`, même passager, ce qui coupe le serveur de fichier.
- Son serveur ne traite qu'une requête à la fois.
- Il ignore l'erreur envoyée par la TV quand elle refuse un fichier, d'où la sortie avec le code 0.

Les deux premières pourraient expliquer les coupures notées dans le brief. Ce n'est pas vérifié sur la TV.
