#!/usr/bin/env bash
# =============================================================================
#  instalar-atacante-kali.sh
#
#  Instala el atacante del lab DDS en una VM Kali (o cualquier Debian) DE CERO.
#  Deja listo: venv + cyclonedds 0.10.2 (binding Python) compilado contra su
#  libreria C nativa, de forma reproducible.
#
#  Uso:   ./scripts/instalar-atacante-kali.sh
#  Re ejecucion valida: saltea lo que da ok
# =============================================================================
set -euo pipefail

# --- rutas y constantes ------------------------------------------------------
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CDDS_VER="0.10.2"
CDDS_SRC="$HOME/cyclonedds"              # clon + build de la libreria C
CDDS_HOME="$HOME/cyclonedds/install"    # prefijo donde queda instalada la C lib
VENV="$REPO_DIR/.venv"

# --- colores y etiquetas de estado ------------------------------------------
CY=$'\033[1;36m'; VE=$'\033[1;32m'; AM=$'\033[1;33m'; RO=$'\033[1;31m'; AZ=$'\033[1;34m'; DI=$'\033[2m'; Z=$'\033[0m'
info() { printf '\n%s[*]%s %s\n' "$CY" "$Z" "$*"; }
ok()   { printf '%s[+]%s %s\n'  "$VE" "$Z" "$*"; }
warn() { printf '%s[-]%s %s\n'  "$AM" "$Z" "$*"; }
die()  { printf '%s[!]%s %s\n'  "$RO" "$Z" "$*" >&2; exit 1; }

[ -f "$REPO_DIR/requirements-atacante.txt" ] \
  || die "No parece el repo del lab (falta requirements-atacante.txt). Corre el script desde el repo clonado."

# --- 1. dependencias del sistema --------------------------------------------
info "1/5 · Dependencias del sistema (apt)"
sudo apt update
sudo apt install -y git cmake build-essential python3-dev python3-venv
ok "git, cmake, compilador y headers de Python"

# --- 2. libreria C de CycloneDDS (desde fuente, version exacta) --------------
info "2/5 · Libreria C de CycloneDDS $CDDS_VER  (compila, ~3-5 min)"
if ls "$CDDS_HOME"/lib/libddsc.so* >/dev/null 2>&1; then
  ok "Ya estaba compilada en $CDDS_HOME (salteo)"
else
  rm -rf "$CDDS_SRC"
  git clone -b "$CDDS_VER" --depth 1 https://github.com/eclipse-cyclonedds/cyclonedds.git "$CDDS_SRC"
  cmake -S "$CDDS_SRC" -B "$CDDS_SRC/build" -DCMAKE_INSTALL_PREFIX="$CDDS_HOME"
  cmake --build "$CDDS_SRC/build" --target install -j"$(nproc)"
  ok "Libreria C instalada en $CDDS_HOME"
fi
export CYCLONEDDS_HOME="$CDDS_HOME"

# --- 3. entorno virtual de Python (interprete soportado) --------------------
info "3/5 · Entorno virtual (.venv)"
# cyclonedds 0.10.2 NO soporta Python 3.14 (su capa IDL en Python puro se rompe
# por PEP 649: anotaciones diferidas). Elegimos el interprete mas alto soportado
# (<= 3.13). En 3.13 hace falta el parche del paso 4; en <= 3.12 ni eso.
PYBIN=""
for c in python3.12 python3.13 python3.11 python3.10; do
  command -v "$c" >/dev/null 2>&1 && { PYBIN="$c"; break; }
done
if [ -z "$PYBIN" ]; then
  warn "No hay Python 3.10–3.13 (tu python3 es $(python3 -V 2>&1)); intento instalar python3.13..."
  sudo apt install -y python3.13 python3.13-venv || true
  command -v python3.13 >/dev/null 2>&1 && PYBIN="python3.13"
fi
[ -n "$PYBIN" ] || die "No pude conseguir un Python soportado (3.10–3.13). cyclonedds 0.10.2 no anda en 3.14."
# asegurar el modulo venv del interprete elegido
"$PYBIN" -m venv --help >/dev/null 2>&1 || sudo apt install -y "${PYBIN}-venv"
# recrear el venv si el existente usa un Python no soportado (p.ej. un 3.14 viejo)
if [ -d "$VENV" ]; then
  cur="$("$VENV/bin/python" -c 'import sys;print(sys.version_info[0]*100+sys.version_info[1])' 2>/dev/null || echo 0)"
  if [ "$cur" -ge 314 ] || [ "$cur" -lt 310 ]; then
    warn ".venv existente usa un Python no soportado → lo recreo con $PYBIN"
    rm -rf "$VENV"
  fi
fi
[ -d "$VENV" ] || "$PYBIN" -m venv "$VENV"
set +u; source "$VENV/bin/activate"; set -u
pip install -q --upgrade pip
ok "venv activo · $(python --version 2>&1)"

# --- 4. binding de Python (parche condicional para Python >= 3.13) ----------
info "4/5 · Binding cyclonedds $CDDS_VER para Python"
PYVER="$(python -c 'import sys; print(sys.version_info[0]*100+sys.version_info[1])')"
SDIST="$HOME/.cache/cdds-src"
rm -rf "$SDIST"; mkdir -p "$SDIST"
pip download --no-binary :all: --no-deps "cyclonedds==$CDDS_VER" -d "$SDIST" -q
tar xzf "$SDIST/cyclonedds-$CDDS_VER.tar.gz" -C "$SDIST"
SRC="$SDIST/cyclonedds-$CDDS_VER"

if [ "$PYVER" -ge 313 ]; then
  # Python 3.13 elimino _Py_IsFinalizing(); la publica Py_IsFinalizing() hace lo mismo.
  sed -i 's/_Py_IsFinalizing/Py_IsFinalizing/g' "$SRC/clayer/pysertype.c"
  ok "Python >= 3.13 → parche _Py_IsFinalizing aplicado"
else
  ok "Python < 3.13 → no hace falta parche"
fi
pip install "$SRC"
pip install -r "$REPO_DIR/requirements-atacante.txt"
ok "Atacante instalado"

# --- 5. persistir CYCLONEDDS_HOME (menu) + verificar ------------------------
info "5/5 · Dejar CYCLONEDDS_HOME fija y verificar"

# El atacante necesita CYCLONEDDS_HOME en CADA terminal. La dejamos en el rc del
# shell. No todos usan zsh (Kali si por defecto, pero puede ser bash), asi que
# preguntamos. El default se elige segun tu shell actual.
sh_now="$(basename "${SHELL:-}")"
case "$sh_now" in
  zsh)  def=1 ;;
  bash) def=2 ;;
  *)    def=1 ;;
esac
printf '    tu shell actual parece ser: %s%s%s\n\n' "$AM" "${sh_now:-desconocido}" "$Z"
printf '    %s[?]%s ¿Donde agrego  export CYCLONEDDS_HOME=...  para terminales nuevas?\n' "$AZ" "$Z"
printf '        %s[1]%s ~/.zshrc\n'                              "$VE" "$Z"
printf '        %s[2]%s ~/.bashrc\n'                             "$VE" "$Z"
printf '        %s[3]%s ambos\n'                                 "$VE" "$Z"
printf '        %s[4]%s ninguno (la exporto a mano cada vez)\n\n' "$VE" "$Z"
read -rp "    ${AZ}>>${Z} " rc_opt || true
rc_opt="${rc_opt:-$def}"

agregar_rc() {
  local rc="$1"; touch "$rc"
  if grep -q 'CYCLONEDDS_HOME=' "$rc"; then
    warn "$rc ya tenia CYCLONEDDS_HOME (no lo toco)"
  else
    echo "export CYCLONEDDS_HOME=$CDDS_HOME" >> "$rc"
    ok "Agregada a $rc"
  fi
}
case "$rc_opt" in
  1) agregar_rc "$HOME/.zshrc" ;;
  2) agregar_rc "$HOME/.bashrc" ;;
  3) agregar_rc "$HOME/.zshrc"; agregar_rc "$HOME/.bashrc" ;;
  4) warn "No toque ningun rc. Antes de usar el atacante, exporta a mano:"
     printf '        export CYCLONEDDS_HOME=%s\n' "$CDDS_HOME" ;;
  *) warn "Opcion no valida; no toque ningun archivo. Exporta a mano cuando uses el atacante:"
     printf '        export CYCLONEDDS_HOME=%s\n' "$CDDS_HOME" ;;
esac

# verificacion real: cargar la C lib y crear un participante DDS
if python -c "from cyclonedds.domain import DomainParticipant; DomainParticipant(0)"; then
  ok "cyclonedds carga su libreria C y crea un participante DDS"
else
  die "El binding no pudo cargar la libreria C. Revisa los pasos 2 y 4."
fi

printf '\n%s[+] LISTO.%s Atacante instalado.\n\n' "$VE" "$Z"
printf '  Para usarlo:\n'
printf '    %ssource %s/bin/activate%s\n' "$DI" "$VENV" "$Z"
printf '    %s./scripts/atacante.sh%s\n\n' "$DI" "$Z"
