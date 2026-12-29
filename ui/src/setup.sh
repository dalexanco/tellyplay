# Ce qu'il faut pour que le daemon démarre, et la commande qui règle le premier manque.
# Arguments : le dossier du dépôt, la commande tellyplay que lance l'app.
# N'installe rien et n'écrit rien : l'app affiche `command`, puis la lance telle quelle si on le demande.
# Passé à /bin/sh par l'app (ui/src/native.ts), testé par tests/test_setup.py.
repo=${1%/}
bin=$2
venv=$repo/.venv
search=$PATH:${TELLYPLAY_EXTRA_PATH-/opt/homebrew/bin:/usr/local/bin}

find_tool() (
  IFS=:
  for dir in $search; do
    [ -f "$dir/$1" ] && [ -x "$dir/$1" ] && echo "$dir/$1" && return
  done
)

recent() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; }

# Celui d'Apple, dans /usr/bin, est trop ancien, et l'appeler peut ouvrir une fenêtre d'installation de Xcode.
find_python() (
  IFS=:
  for dir in $search; do
    [ "$dir" = /usr/bin ] && continue
    for python in "$dir"/python3 "$dir"/python3.1[1-9]; do
      [ -x "$python" ] && recent "$python" && echo "$python" && return
    done
  done
)

# Entre apostrophes seulement si le chemin l'exige : la commande est faite pour être lue.
quote() {
  case $1 in
    *[!A-Za-z0-9_./@+-]*) printf "'%s'" "$(printf %s "$1" | sed "s/'/'\\\\''/g")" ;;
    *) printf %s "$1" ;;
  esac
}

brew=$(find_tool brew)
python=$(find_python)
problem= command= rebuild=

if [ "$bin" != "$venv/bin/tellyplay" ]; then
  # Commande choisie à la main (TELLYPLAY_BIN) : on ne touche pas à un environnement inconnu.
  "$bin" --help >/dev/null 2>&1 || problem=custom
elif [ ! -f "$repo/pyproject.toml" ]; then
  problem=repo
elif ! "$bin" --help >/dev/null 2>&1; then
  install="$(quote "$venv/bin/python") -m pip install -e $(quote "$repo")"
  if recent "$venv/bin/python" && "$venv/bin/python" -m pip --version >/dev/null 2>&1; then
    problem=venv command=$install
  elif [ -n "$python" ]; then
    # --clear : un environnement abîmé (Python désinstallé, trop ancien) est refait de zéro.
    clear=
    [ -e "$venv" ] && clear='--clear ' rebuild=1
    problem=venv command="$(quote "$python") -m venv $clear$(quote "$venv") && $install"
  elif [ -n "$brew" ]; then
    problem=python command="$(quote "$brew") install python"
  else
    problem=brew
  fi
fi

# Python est bon si le daemon démarre avec, même s'il n'est pas dans le PATH.
case $problem in
  python | brew) has_python= ;;
  *) has_python=1 ;;
esac

echo "problem=$problem"
echo "command=$command"
echo "rebuild=$rebuild"  # la commande efface le .venv actuel : l'écran doit le dire
echo "brew=$brew"
echo "python=$has_python"
echo "ffmpeg=$(find_tool ffmpeg)"
echo "ffprobe=$(find_tool ffprobe)"
