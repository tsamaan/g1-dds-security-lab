"""Configuración central del laboratorio.

Todos los nodos (robot, operador, atacante, defensa) importan de acá
para hablar sobre el MISMO canal DDS. Replica los parámetros reales del G1.
"""

import os
from pathlib import Path

# --- Canal DDS ---------------------------------------------------------------
# Dominio DDS por defecto del G1 real = 0. El atacante se une a este mismo
# dominio sin credenciales: ahí está la vulnerabilidad (canal DDS sin auth,
# documentado por Alias Robotics/CAI 2025; NO es CVE-2025-35027, ver docs/writeup.md).
DDS_DOMAIN_ID = 0

# Nombre del topic de comandos de locomoción (simplificado para la demo).
# En el G1 real sería algo como "rt/lowcmd"; acá usamos uno propio y mínimo.
TOPIC_CMD = "rt/g1_cmd_vel"

# --- Defensa (Fase 5): firma HMAC + anti-replay ------------------------------
# Clave compartida SOLO entre operador y robot para firmar/verificar comandos.
# En un despliegue real es un SECRETO. OJO: si no exportás LAB_HMAC_KEY, se usa un
# default que está EN EL REPO -> es PÚBLICO, el atacante lo conoce y podría forjar
# firmas. Para una demo adversarial honesta, exportá una clave privada únicamente
# en las terminales del operador y del robot:
#     export LAB_HMAC_KEY="algo-secreto-que-el-atacante-no-tiene"
_KEY_ENV = os.environ.get("LAB_HMAC_KEY")
# "Pública" = no se exportó una clave propia NO vacía. Incluye el caso LAB_HMAC_KEY=""
# (string vacío): sin este cuidado, `"" or default` usaría la pública sin avisar.
LAB_HMAC_KEY_ES_PUBLICA = not (_KEY_ENV and _KEY_ENV.strip())
_CLAVE_PUBLICA = b"clave-demo-PUBLICA-insegura"
LAB_HMAC_KEY = _CLAVE_PUBLICA if LAB_HMAC_KEY_ES_PUBLICA else _KEY_ENV.encode()


def chequear_clave_segura(permitir_publica: bool) -> None:
    """Para los nodos en modo --seguro: frena si la clave es pública y no se optó
    explícitamente por ella. Así el modo seguro EXIGE una clave propia no vacía,
    salvo que se pida la pública a propósito (--demo-insegura) para una demo rápida.
    """
    if LAB_HMAC_KEY_ES_PUBLICA and not permitir_publica:
        raise SystemExit(
            "[seguro] LAB_HMAC_KEY no está seteada (o está vacía). La clave por defecto "
            "es PÚBLICA (está en el repo): el atacante la conoce y podría forjar firmas.\n"
            "  - Demo seria:   export LAB_HMAC_KEY='algo-secreto'   (solo en robot y operador)\n"
            "  - Demo rápida:  agregá --demo-insegura para usar la clave pública a propósito")

# Tolerancia de frescura del timestamp: un comando fuera de ±esta ventana se
# rechaza (mata el replay diferido). Combinado con el nonce único, mata también el
# replay inmediato. El Verificador retiene cada nonce mientras su mensaje siga
# dentro de esta ventana (ver defensa/hmac_guard.py).
VENTANA_REPLAY_S = 2.0

# Watchdog de comandos: si el robot no recibe un comando válido en este tiempo,
# frena (vx=vy=yaw=0). Evita que siga a la última velocidad para siempre si el
# operador desaparece (pérdida de comunicación, o cuando termina un ataque).
TIMEOUT_CMD_S = 0.5

# --- Red del lab (informativo / para la fase VM Kali) ------------------------
# Subred del robot real: 192.168.123.0/24. En el lab usaremos una red
# libvirt AISLADA (sin NAT a la LAN). Discovery multicast de CycloneDDS:
DDS_MULTICAST = "239.255.0.2"
DDS_DISCOVERY_PORT = 7400

# --- Modelo MuJoCo -----------------------------------------------------------
# Los MJCF del G1 viven FUERA del repo (vienen con unitree_mujoco). Para que el
# lab sea reproducible en otra máquina, la carpeta se toma de la variable de
# entorno G1_MJCF_DIR; si no está, se usa la ruta por defecto de esta notebook.
#   export G1_MJCF_DIR=/ruta/a/unitree_mujoco/unitree_robots/g1
_DEFAULT_MJCF_DIR = "~/unitree_libs/unitree_mujoco/unitree_robots/g1"
G1_MJCF_DIR = Path(os.path.expanduser(os.environ.get("G1_MJCF_DIR", _DEFAULT_MJCF_DIR)))

G1_MJCF_29DOF = str(G1_MJCF_DIR / "g1_29dof.xml")
G1_MJCF_23DOF = str(G1_MJCF_DIR / "g1_23dof.xml")
G1_SCENE_29DOF = str(G1_MJCF_DIR / "scene_29dof.xml")   # escena con piso/luz/skybox
