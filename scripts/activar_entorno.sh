#!/usr/bin/env bash
# Activa el venv del laboratorio (lado host: robot + operador).
# Uso (desde la raiz del repo):  source scripts/activar_entorno.sh
#
# Busca, en orden:  .venv del repo  ->  ~/.venvs/unitree  ->  avisa como crearlo.
# (Se ejecuta con 'source': el color va inline en el printf para no ensuciar el shell.
#  Etiquetas:  [+] ok verde · [!] error rojo.)

_venv=""
if [ -f ".venv/bin/activate" ]; then
  _venv=".venv/bin/activate"
elif [ -f "$HOME/.venvs/unitree/bin/activate" ]; then
  _venv="$HOME/.venvs/unitree/bin/activate"
fi

if [ -n "$_venv" ]; then
  # shellcheck disable=SC1090
  source "$_venv"
  printf '\033[1;32m[+]\033[0m venv activado · python=%s\n' "$(command -v python)"
else
  printf '\033[1;31m[!]\033[0m No encontre un venv. Crealo desde la raiz del repo:\n'
  printf '      python3 -m venv .venv && source .venv/bin/activate\n'
  printf '      pip install -r requirements-robot.txt\n'
fi
unset _venv
