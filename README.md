<div align="center">

<img src="design/icon.svg" alt="Icône de tellyplay : deux triangles de lecture emboîtés" width="180">

# tellyplay

**Dépose une vidéo sur ton Mac, regarde-la sur ta TV.**

Le bon format, la bonne langue, et la lecture reprend là où tu t'étais arrêté.

[Installation](#installation) · [Utilisation](#utilisation) · [Formats](#formats) · [Développement](docs/developpement.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/captures/lecture-sombre.png">
  <img src="docs/captures/lecture-clair.png" alt="tellyplay pendant la lecture d'un film : image, temps restant, barre de position, pause et sauts de 30 secondes" width="760">
</picture>

</div>

## Pourquoi tellyplay

Envoyer un fichier vidéo à une TV Google TV peut échouer sans explication : il suffit de sous-titres intégrés à un MP4.
tellyplay vérifie le fichier avant de l'envoyer et corrige ce qui bloque.

- **Prêt pour la TV** : si besoin, une copie compatible est préparée. L'image n'est pas réencodée et l'original n'est jamais modifié.
- **Reprise** : la position est gardée, même si la lecture est coupée ou quittée depuis la télécommande.
- **Choix de la langue** : pour les fichiers qui ont plusieurs pistes audio.
- **Tout en local** : du Mac à la TV, sans compte ni serveur média.
- **Fenêtre ou terminal** : une app Mac, et la commande `tellyplay`.

<table>
  <tr>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/captures/accueil-sombre.png">
        <img src="docs/captures/accueil-clair.png" alt="Accueil : zone de dépôt et liste des vidéos à reprendre">
      </picture>
    </td>
    <td width="50%">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/captures/fichier-sombre.png">
        <img src="docs/captures/fichier-clair.png" alt="Fichier analysé : corrections prévues et choix de la langue">
      </picture>
    </td>
  </tr>
  <tr>
    <td align="center">Reprendre une vidéo commencée</td>
    <td align="center">Voir ce qui sera corrigé, choisir la langue</td>
  </tr>
</table>

## Installation

Il faut un Mac et une TV Google TV, ou avec Chromecast intégré, sur le même réseau, ainsi que :

- Python 3.11 ou plus récent ;
- ffmpeg : `brew install ffmpeg` ;
- pour la fenêtre, Node.js 22.12 ou plus récent et [pnpm](https://pnpm.io/fr/installation).

```sh
git clone https://github.com/dalexanco/tellyplay.git
cd tellyplay
python3 -m venv .venv
.venv/bin/pip install -e .
```

Puis, pour construire l'app Mac :

```sh
cd ui
pnpm install
pnpm app
open dist/tellyplay.app
```

Au démarrage, l'app vérifie qu'il ne manque rien. Si Python, ffmpeg ou l'environnement `.venv` est absent, un assistant montre la
commande qui règle le problème et ne la lance que si tu cliques sur « Installer ». Seul Homebrew s'installe à part, depuis
[brew.sh](https://brew.sh/fr).

> [!IMPORTANT]
> L'app utilise le dossier du dépôt pour fonctionner. Si tu le déplaces, relance `pnpm app`.

## Utilisation

### Dans la fenêtre

1. Choisis ta TV, en haut à droite.
2. Dépose une vidéo, ou clique sur « Ouvrir… ».
3. Clique sur « Lire sur la TV ».

Fermer la fenêtre la masque seulement : le film continue, et l'icône du Dock la rouvre. Quitter l'app arrête le film, position
gardée.

### Dans le terminal

Depuis le dossier du dépôt :

```sh
source .venv/bin/activate

tellyplay scan                         # cherche les TV et retient la seule trouvée
tellyplay film.mkv                     # lit, en proposant de reprendre
tellyplay film.mkv --at 12:30          # commence à 12 min 30 s
tellyplay film.mkv --audio 1           # deuxième piste audio
tellyplay film.mkv --check             # analyse seulement, sans parler à la TV
```

Si l'app est ouverte, la commande lui confie la lecture et rend la main.

## Formats

| | Lu tel quel | Corrigé dans une copie | Refusé |
|---|---|---|---|
| **Conteneur** | MP4 | MKV, MOV et autres | |
| **Vidéo** | H.264 8 bits | | HEVC, AV1, 10 bits… |
| **Audio** | AAC mono ou stéréo | AC3, 5.1… | |
| **Sous-titres** | aucun | retirés | |

<details>
<summary>Comment la copie est préparée, et ce qui a été vérifié sur une TV</summary>

<br>

La copie équivaut à :

```sh
ffmpeg -i in.mkv -map 0:V:0 -map 0:a:0 -c:v copy -c:a aac -b:a 192k -ac 2 -sn -movflags +faststart out.mp4
```

Constaté sur une TV Google TV :

- vérifié : H.264 High 4.1, de 720×406 à 1920×1080, avec AAC stéréo ;
- un MP4 avec des sous-titres `mov_text` n'est pas lu, le même fichier sans eux l'est ;
- jamais testés seuls : AAC 5.1, AC3 dans un MP4, MKV envoyé directement, HEVC et 10 bits.

La TV refuse parfois d'ouvrir le lecteur alors qu'elle est bien visible : tellyplay essaie trois fois.

</details>

## Où sont mes données

Tout reste sur le Mac :

- `~/Library/Caches/tellyplay` : les copies, à vider depuis la page Activité ;
- `~/Library/Application Support/tellyplay` : les positions, la TV choisie et le journal.

## Limites

Une TV à la fois, sur Mac seulement. Pas de réencodage de l'image, et les sous-titres ne sont pas affichés.

## Contribuer

Un problème ou une idée : ouvre une [issue](../../issues), avec le journal de la page Activité si une lecture échoue. Relis-le
avant : il contient des noms de fichiers et l'adresse de ta TV. Le code, l'API et les tests sont décrits dans
[docs/developpement.md](docs/developpement.md).

## Crédits

tellyplay s'appuie sur [PyChromecast](https://github.com/home-assistant-libs/pychromecast), [FFmpeg](https://ffmpeg.org) et
[Neutralinojs](https://neutralino.js.org). Les captures montrent [Sintel](https://durian.blender.org) et
[Big Buck Bunny](https://peach.blender.org), © Blender Foundation, sous licence
[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) ; les images sont recadrées.

## Licence

© 2026 Dalexanco. tellyplay est sous licence [CC BY 4.0](LICENSE) : tu peux l'utiliser, le modifier et le partager, même à des fins
commerciales, à condition de citer l'auteur et d'indiquer tes modifications.
