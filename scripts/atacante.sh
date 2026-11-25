#!/usr/bin/env bash
# =============================================================================
set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

# colores (ESC reales). [*] cian · [+] verde · [-] amarillo · [!] rojo · [?] azul
CY=$'\033[1;36m'; VE=$'\033[1;32m'; AM=$'\033[1;33m'; RO=$'\033[1;31m'; AZ=$'\033[1;34m'; DI=$'\033[2m'; Z=$'\033[0m'

NOTEBOOK_IP="192.168.123.1"                                   # la notebook victima (robot + operador)
URI_KALI="file://$REPO_DIR/config/cyclonedds-lab-kali.xml"    # config DDS de esta maquina atacante

# --- ayuda detallada (aca va el "choclo", NO en el menu) --------------------
ayuda() {
  cat <<EOF
${CY}G1 DDS · Atacante — ayuda detallada${Z}

Este lab reproduce la vulnerabilidad del canal DDS del Unitree G1: el dominio
DDS 0 no tiene autenticacion, asi que cualquiera en la red puede unirse SIN
credenciales y hablar en el canal de comandos (${AM}rt/g1_cmd_vel${Z}).

El arco de ataque — cada paso rompe una propiedad de seguridad:

  ${VE}recon${Z}    Se une al dominio y lista topics/participantes.
           -> Descubrimiento: ves el canal del robot sin tocar nada.

  ${VE}sniff${Z}    Lee los comandos en texto plano, en vivo (Ctrl+C para cortar).
           -> Rompe CONFIDENCIALIDAD: no hay cifrado.

  ${VE}record${Z}   Graba N segundos de comandos a un archivo .jsonl.
           -> Insumo del replay: capturas una caminata real.

  ${VE}replay${Z}   Reinyecta lo grabado respetando los tiempos originales.
           -> Rompe AUTENTICIDAD: el G1 se mueve solo, nadie toco el teclado.

  ${VE}inject${Z}   Publica un comando FORJADO (vx/vy/yaw a eleccion).
           -> Rompe INTEGRIDAD/CONTROL: el G1 hace lo que vos queres.

Que tiene que estar pasando para que funcione:
  ${DI}·${Z} En la notebook: robot + operador corriendo (el lab vulnerable).
  ${DI}·${Z} La red aislada del lab arriba y esta maquina en 192.168.123.50.
  ${DI}·${Z} Enlace con la notebook ($NOTEBOOK_IP) OK -> lo ves en el menu.

Si en la notebook se levanta el lab SEGURO (firma HMAC), replay e inject salen
RECHAZADOS (firma invalida / repeticion detectada). Eso es la defensa andando.

Esta herramienta arma el entorno sola (venv, CYCLONEDDS_HOME, CYCLONEDDS_URI).
Equivale a correr a mano:  python -m atacante.cli <subcomando> [flags]
EOF
}

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then ayuda; exit 0; fi

# --- preparar entorno --------------------------------------------------------
# venv: preferir el .venv del repo (maquina atacante); si no, el unitree del host (debug).
if [ -f "$REPO_DIR/.venv/bin/activate" ]; then
  set +u; source "$REPO_DIR/.venv/bin/activate"; set -u
elif [ -f "$HOME/.venvs/unitree/bin/activate" ]; then
  set +u; source "$HOME/.venvs/unitree/bin/activate"; set -u
else
  printf '%s[!]%s No encuentro un venv. Corre primero:\n    ./scripts/instalar-atacante-kali.sh\n' "$RO" "$Z"
  exit 1
fi
# libreria C compilada (existe tras el instalador)
if [ -d "$HOME/cyclonedds/install" ]; then export CYCLONEDDS_HOME="$HOME/cyclonedds/install"; fi
# config de red del atacante (respeta una CYCLONEDDS_URI ya seteada por el usuario)
: "${CYCLONEDDS_URI:=$URI_KALI}"; export CYCLONEDDS_URI

# --- helpers -----------------------------------------------------------------
run() {
  printf '%s$ python -m atacante.cli %s%s\n\n' "$DI" "$*" "$Z"
  trap ':' INT                       # Ctrl+C corta el comando, no la herramienta
  python -m atacante.cli "$@" || true
  trap - INT
}
pausa() { printf '\n'; read -rp "${DI}[Enter] para volver al menu…${Z} " _; }

# --- acciones (piden los flags con defaults; Enter = default) ---------------
do_recon()  { local s;  read -rp "${AZ}>>${Z} Segundos de escucha [3]: " s
              run recon --secs "${s:-3}"; pausa; }
do_sniff()  { printf '%s[-]%s Ctrl+C corta el sniff y vuelve al menu.\n\n' "$AM" "$Z"
              run sniff; pausa; }
do_record() { local o s; read -rp "${AZ}>>${Z} Archivo de salida [walk.jsonl]: " o
              read -rp "${AZ}>>${Z} Segundos a grabar [3]: " s
              run record --out "${o:-walk.jsonl}" --secs "${s:-3}"; pausa; }
do_replay() { local i;  read -rp "${AZ}>>${Z} Archivo a reinyectar [walk.jsonl]: " i
              run replay --in "${i:-walk.jsonl}"; pausa; }
do_inject() { local vx vy yaw s
              read -rp "${AZ}>>${Z} vx (adelante) [0.5]: " vx
              read -rp "${AZ}>>${Z} vy (lateral)  [0.0]: " vy
              read -rp "${AZ}>>${Z} yaw (giro)    [0.0]: " yaw
              read -rp "${AZ}>>${Z} Segundos      [4]: "   s
              run inject --vx "${vx:-0.5}" --vy "${vy:-0.0}" --yaw "${yaw:-0.0}" --secs "${s:-4}"; pausa; }

# --- menu (home cortito) -----------------------------------------------------
menu() {
  clear
  if ping -c1 -W1 "$NOTEBOOK_IP" >/dev/null 2>&1; then
    estado="${VE}[+]${Z} enlace con la notebook (${NOTEBOOK_IP}): ${VE}OK${Z}"
  else
    estado="${RO}[!]${Z} enlace con la notebook (${NOTEBOOK_IP}): ${RO}sin respuesta${Z} ${DI}(¿lab levantado?)${Z}"
  fi
  cat <<EOF
${CY}┌───────────────────────────────┐
│       G1 DDS · Atacante       │
└───────────────────────────────┘${Z}
  $estado

   ${VE}[1]${Z}  recon     ver que hay en el canal
   ${VE}[2]${Z}  sniff     espiar comandos en vivo
   ${VE}[3]${Z}  record    grabar una secuencia
   ${VE}[4]${Z}  replay    reinyectar lo grabado
   ${VE}[5]${Z}  inject    comando forjado (el G1 obedece)

   ${DI}[h]${Z}  ayuda detallada
   ${DI}[q]${Z}  salir
EOF
  printf '\n'
  read -rp "${AZ}>>${Z} " op
  case "$op" in
    1) do_recon ;;
    2) do_sniff ;;
    3) do_record ;;
    4) do_replay ;;
    5) do_inject ;;
    h|H) clear; ayuda; pausa ;;
    q|Q) clear; exit 0 ;;
    *) ;;
  esac
}

while true; do menu; done
