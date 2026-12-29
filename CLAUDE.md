# tvcast

## Icône

- `design/icon.svg` : l'icône validée de l'app, « Double lumière » (deux triangles de lecture emboîtés, style Fluent 2). C'est la source à utiliser partout où l'icône apparaît.
- `ui/icon.svg` : l'icône que `ui/scripts/pack.sh` met dans l'app Mac. C'est encore l'ancienne ; la remplacer par une copie de `design/icon.svg` pour appliquer la nouvelle.
- Pas de filtre SVG (`filter`, flou) dans l'icône : `sips`, utilisé par `pack.sh`, les ignore. Les ombres sont faites de contours superposés.
- `design/icons/` : les pistes explorées et leurs planches (`planche.html`), pour mémoire.
