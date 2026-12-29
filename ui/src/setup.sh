# What the daemon needs in order to start, and the command that fixes the first thing missing.
# Arguments: the repository folder, the tellyplay command the app runs (a leading ~/ is the user's home folder).
# Installs nothing and writes nothing: the app shows `command`, then runs it as is when asked to.
# Passed to /bin/sh by the app (ui/src/native.ts), tested by tests/test_setup.py.
repo=${1%/}
bin=$2
# Releases are built with such a path. Only this prefix is expanded, as in ui/src/native.ts.
case $bin in
  "~/"*) bin=$HOME/${bin#"~/"} ;;
esac
venv=$repo/.venv
search=$PATH:${TELLYPLAY_EXTRA_PATH-/opt/homebrew/bin:/usr/local/bin}

find_tool() (
  IFS=:
  for dir in $search; do
    [ -f "$dir/$1" ] && [ -x "$dir/$1" ] && echo "$dir/$1" && return
  done
)

recent() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; }

# Apple's, in /usr/bin, is too old, and calling it can open an Xcode installation window.
find_python() (
  IFS=:
  for dir in $search; do
    [ "$dir" = /usr/bin ] && continue
    for python in "$dir"/python3 "$dir"/python3.1[1-9]; do
      [ -x "$python" ] && recent "$python" && echo "$python" && return
    done
  done
)

# Quoted only when the path requires it: the command is meant to be read.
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
  # Command chosen by hand (TELLYPLAY_BIN): leave an unknown environment alone.
  "$bin" --help >/dev/null 2>&1 || problem=custom
elif [ ! -f "$repo/pyproject.toml" ]; then
  problem=repo
elif ! "$bin" --help >/dev/null 2>&1; then
  install="$(quote "$venv/bin/python") -m pip install -e $(quote "$repo")"
  if recent "$venv/bin/python" && "$venv/bin/python" -m pip --version >/dev/null 2>&1; then
    problem=venv command=$install
  elif [ -n "$python" ]; then
    # --clear: a broken environment (Python uninstalled, too old) is rebuilt from scratch.
    clear=
    [ -e "$venv" ] && clear='--clear ' rebuild=1
    problem=venv command="$(quote "$python") -m venv $clear$(quote "$venv") && $install"
  elif [ -n "$brew" ]; then
    problem=python command="$(quote "$brew") install python"
  else
    problem=brew
  fi
fi

# Python is fine if the daemon starts with it, even when it is not in the PATH.
case $problem in
  python | brew) has_python= ;;
  custom) has_python=${python:+1} ;;  # nothing proves that the daemon has one
  *) has_python=1 ;;
esac

echo "problem=$problem"
echo "command=$command"
echo "rebuild=$rebuild"  # the command erases the current .venv: the screen must say so
echo "brew=$brew"
echo "python=$has_python"
echo "ffmpeg=$(find_tool ffmpeg)"
echo "ffprobe=$(find_tool ffprobe)"
