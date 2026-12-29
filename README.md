# tellyplay

Lire une vidéo locale sur une TV Google TV (Chromecast intégré), depuis un Mac, sans se battre avec les formats ni perdre
sa place : on dépose un fichier, tellyplay prépare une copie compatible si besoin, l'envoie à la TV et retient la position.

## Utilisation

Prérequis : macOS, Python 3.11+ et `ffmpeg` (`brew install ffmpeg`).

```sh
git clone https://github.com/dalexanco/tellyplay.git && cd tellyplay
python3 -m venv .venv && .venv/bin/pip install -e .
source .venv/bin/activate

tellyplay FICHIER --check        # analyse seulement, ne parle pas à la TV
tellyplay scan                   # cherche les TV et retient la seule trouvée
tellyplay FICHIER                # lit, en proposant de reprendre
tellyplay FICHIER --at 12:30 --audio 1
tellyplay daemon                 # API sur 127.0.0.1:8421
```

Si le daemon tourne, la commande lui confie la lecture et rend la main.

## Fenêtre

Prérequis en plus : Node.js 22.12+ et `pnpm`. L'installation ci-dessus doit être faite : la fenêtre utilise `.venv`.

```sh
cd ui && pnpm install
pnpm app        # construit ui/dist/tellyplay.app
pnpm dev        # dans un navigateur, sans dépôt de fichier ni « Ouvrir… » ; lancer `tellyplay daemon` à côté
```

L'app lance elle-même le daemon (`.venv/bin/tellyplay` de ce dépôt : s'il bouge, il faut la reconstruire) et l'arrête en
quittant. Fermer la fenêtre la masque seulement : la lecture continue, et l'icône du Dock la rouvre.
Un daemon déjà lancé dans un terminal est réutilisé.

`injectGlobals` est indispensable dans `neutralino.config.json` : sans lui, la page construite par Vite n'a accès à aucune
fonction native et se croit dans un navigateur.

S'il manque ffmpeg, Homebrew, Python ou le `.venv`, un assistant s'affiche au démarrage : il montre la commande à lancer et
ne l'exécute que sur un clic. Le daemon installe ffmpeg (`tellyplay/installer.py`) ; ce qui empêche le daemon de démarrer est
trouvé par `ui/src/setup.sh` et réparé par l'app. Pour simuler une absence : `PATH=/usr/bin:/bin` et
`TELLYPLAY_EXTRA_PATH=/un/dossier/vide`.

Pour l'essayer sans vraie TV : `.venv/bin/python -m tests.demo`, à la place du daemon, puis ouvrir la fenêtre (voir l'en-tête du fichier pour simuler des incidents).

## Formats

Accepté tel quel : MP4, vidéo H.264 8 bits (4:2:0), audio AAC-LC mono ou stéréo, aucun flux de sous-titres.

Sinon, une copie est préparée dans `~/Library/Caches/tellyplay`, sans jamais toucher à l'original : conteneur MP4, image copiée
sans réencodage, une piste audio en AAC stéréo, sous-titres retirés. C'est l'équivalent de :

```sh
ffmpeg -i in.mkv -map 0:V:0 -map 0:a:0 -c:v copy -c:a aac -b:a 192k -ac 2 -sn -movflags +faststart out.mp4
```

Une vidéo qui n'est pas en H.264 (HEVC, AV1…) est refusée : tellyplay ne réencode pas l'image.

Constaté sur une TV Google TV :

- vérifié : H.264 High 4.1, de 720×406 à 1920×1080, avec AAC stéréo ;
- un MP4 avec des sous-titres `mov_text` n'est pas lu, le même fichier sans eux l'est ;
- jamais testés seuls : AAC 5.1, AC3 dans un MP4, MKV envoyé directement, HEVC et 10 bits.

La TV refuse parfois d'ouvrir le lecteur alors qu'elle est bien visible : tellyplay essaie trois fois.

## Choix

- Pas de serveur média : un fichier à la fois, une TV à la fois.
- Le daemon est un processus enfant de l'app, sans launchd. Quitter l'app arrête le film, position gardée.
- Les copies converties restent dans le cache jusqu'à ce qu'on le vide depuis la page Activité.
- Fenêtre en Neutralinojs : léger, le chemin complet d'un fichier déposé est disponible, pas de Rust ni de Go à installer.
- Hors périmètre pour l'instant : Windows et Linux, plusieurs TV à la fois, réencodage de l'image, extraction des sous-titres.

Données : `~/Library/Application Support/tellyplay/state.json` (positions, TV choisie, journal).

## Code

- `media.py` : analyse, verdict, copie convertie, image de repère
- `tv.py` : seul module qui parle à la TV, avec pychromecast
- `fileserver.py` : sert le fichier à la TV, le temps d'une lecture
- `player.py` : déroulé d'une lecture, relevé de position, nouvel essai, coupures
- `store.py` : positions, TV choisie, journal (`state.json`)
- `server.py` : API HTTP locale ; `cli.py` : ligne de commande
- `ui/` : fenêtre Neutralinojs, en React et Tailwind CSS (couleurs dans `ui/src/style.css`) ; `ui/scripts/pack.sh` assemble le `.app`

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

tellyplay utilise donc la même bibliothèque, pychromecast, directement. Avec catt, des lectures se coupaient sans erreur ; que ce
soit bien la cause reste à confirmer sur une vraie TV.
