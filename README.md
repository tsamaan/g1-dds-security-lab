# g1-dds-security-lab

Laboratorio de seguridad **100 % en simulación** que reproduce, de forma controlada y
reproducible, una **clase de vulnerabilidad documentada** en los robots Unitree
(Go2/G1/H1/B2): el **plano de comandos DDS sin autenticación**. Un atacante adyacente a
la red, **sin credenciales**, se une al dominio DDS 0, lee los comandos en texto plano e
inyecta los suyos. El lab demuestra el ataque de punta a punta y una **mitigación
criptográfica** de capa de aplicación.

> **Contexto y atribución (CVE).** El canal de comandos de los Unitree corre sobre
> **Eclipse CycloneDDS** (UDP/RTPS) **sin autenticación ni cifrado** en el dominio 0
> (CWE-306, *Missing Authentication for Critical Function*). La *falta de autenticación*
> del plano DDS —unirse al dominio sin credenciales y publicar— está catalogada **sobre
> el Unitree Go2** en **CVE-2026-27509 / CVE-2026-27510** (Olivier Laflamme — *boschko* —
> y Ruikai Peng, "From DDS Packets to Robot Shells"); la *exposición en texto plano* del
> tráfico DDS **sobre el G1**, en la investigación de **Alias Robotics / CAI 2025**
> ([arXiv 2509.14139](https://arxiv.org/abs/2509.14139)).
> **No** es **CVE-2025-35027**, que es inyección de comandos por **BLE/Wi-Fi** (otro
> vector). Una cadena distinta, vía un puente **WebRTC→DDS**, se cubre en
> **CVE-2026-76639**. Encuadre completo y fuentes en [`docs/writeup.md`](docs/writeup.md).
>
> Este lab usa un **topic y un mensaje propios y simplificados** (`rt/g1_cmd_vel`,
> `CmdVel`) y **control cinemático** de la base: reproduce la *clase* de problema, no el
> firmware ni el exploit puntual.

## El arco de la demo

`recon → eavesdropping → replay → inyección →` **`defensa`**

| # | Etapa | Propiedad rota | Qué hace el atacante |
|---|---|---|---|
| 1 | **Recon** | — | Se une al dominio DDS 0 sin credenciales y enumera los topics. |
| 2 | **Eavesdropping** | Confidencialidad | Lee los comandos del operador en texto plano. |
| 3 | **Replay** | Autenticidad | Captura comandos legítimos y los reinyecta más tarde. |
| 4 | **Inyección** | Integridad | Publica comandos forjados que desvían al robot. |
| 5 | **Defensa** | — | HMAC-SHA256 + nonce + timestamp: replay e inyección son rechazados. |

## Estructura

```
config/     parámetros del lab (dominio DDS, topic, red, modelo MuJoCo) + cyclonedds.xml
comun/      mensaje DDS compartido (CmdVel) + helpers de participante/writer/reader
operador/   nodo operador legítimo (teleop por teclado, publica a 10 Hz)
robot/      nodo robot (recibe comandos y mueve al G1 en MuJoCo)
atacante/   cli.py = un solo CLI: recon · sniff · record · replay · inject
defensa/    verificador HMAC + anti-replay (nonce/timestamp)
docs/       writeup (encuadre del CVE, diseño y fuentes)
scripts/    utilidades (activar entorno, instalar el atacante en la VM)
```

Guía práctica para montar el lab en dos máquinas: **[`REPRODUCIR.md`](REPRODUCIR.md)**.

---

## Arquitectura: ¿dónde corre cada rol?

El eje del lab es **un canal DDS compartido** (dominio 0, topic `rt/g1_cmd_vel`): quien
se une puede publicar y leer. La vulnerabilidad **no está en el atacante, está en el
canal**; por eso *desde dónde* corre el atacante no cambia la falla, solo el **modelo de
amenaza**.

### Modo A — todo en una máquina (desarrollo)

Los tres roles son procesos locales que hablan por `localhost`. Sirve para depurar el
arco sin tocar red.

```
                 HOST
 ┌───────────────────────────────────────────┐
 │  robot (MuJoCo)   operador      atacante   │
 │        └──────────────┴─────────────┘      │
 │            canal DDS (localhost)           │
 └───────────────────────────────────────────┘
```

### Modo B — host + VM (demo realista)

El robot y el operador quedan en el host; **solo el atacante se muda a una VM** (Kali),
conectada por una **red virtual aislada** (sin NAT a la LAN real). Reproduce el escenario
real: *una máquina ajena, en la red del robot, sin credenciales, publicando comandos.*
El código del atacante es idéntico; solo cambia la máquina y el archivo de CycloneDDS de
cada lado.

```
            HOST                           red aislada                   VM
 ┌──────────────────────────┐           192.168.123.0/24          ┌──────────────┐
 │  robot (MuJoCo)          │ .1 ──────[ switch virtual ]──── .50 │   atacante   │
 │  operador (CycloneDDS)   │           (sin NAT a la LAN)        │   (cli.py)   │
 └──────────────────────────┘                                     └──────────────┘
```

Montaje completo del Modo B (red aislada, firewall, anti-suspensión de la VM y arranque
de ambos lados) en **[`REPRODUCIR.md`](REPRODUCIR.md)**.

---

## Instalación

Requisitos: **Python 3.12+**. El modelo del G1 (MJCF) viene con
[`unitree_mujoco`](https://github.com/unitreerobotics/unitree_mujoco).

```bash
git clone https://github.com/tsamaan/g1-dds-security-lab.git
cd g1-dds-security-lab
python3 -m venv .venv && source .venv/bin/activate
```

Dependencias **por rol** (la VM atacante no necesita MuJoCo):

```bash
pip install -r requirements-robot.txt       # host: robot + operador + MuJoCo
pip install -r requirements-atacante.txt    # VM atacante: solo cyclonedds
# requirements.txt = set completo del host (equivale a -robot)
```

> En Kali, el helper `./scripts/instalar-atacante-kali.sh` arma el `.venv`, compila la
> librería C de Cyclone DDS si falta y deja el entorno listo (ver [`REPRODUCIR.md`](REPRODUCIR.md)).

**Modelo del G1.** El lab busca los MJCF en
`~/unitree_libs/unitree_mujoco/unitree_robots/g1`. Si están en otro lado:

```bash
export G1_MJCF_DIR=/ruta/a/unitree_mujoco/unitree_robots/g1
```

**Verificación rápida** (sin MuJoCo, con nada corriendo): `recon` debe unirse al dominio
y reportar que no descubrió endpoints — confirma que el entorno DDS está sano.

```bash
python -m atacante.cli recon
# [recon] unido al dominio DDS 0 SIN credenciales.
# [recon] nada descubierto (¿están corriendo robot/operador?).
```

---

## Puesta en marcha (Modo A)

En cada terminal, activá el entorno desde la raíz del repo:

```bash
cd g1-dds-security-lab
source scripts/activar_entorno.sh      # .venv del repo (o ~/.venvs/unitree)
```

La demo se basa en el contraste **antes / después**: los mismos ataques que funcionan
contra el canal vulnerable fallan cuando operador y robot arrancan con `--seguro`.

### Antes — canal vulnerable (los ataques funcionan)

```bash
# Terminal 1 — robot (ventana de MuJoCo con el G1)
python -m robot.nodo_robot

# Terminal 2 — operador (w/a/s/d mover · q/e girar · espacio frenar · x salir)
python -m operador.nodo_operador

# Terminal 3 — atacante
python -m atacante.cli recon                               # enumerar el canal
python -m atacante.cli sniff                                # leer comandos en texto plano
python -m atacante.cli record --out walk.jsonl --secs 3    # capturar (manejá en T2)
python -m atacante.cli replay --in walk.jsonl              # reinyectar lo capturado
python -m atacante.cli inject --vx 0.5 --yaw 1.2 --secs 4  # comando forjado
```

> `record` captura los comandos **reales** del operador: hay que estar manejando en la
> Terminal 2 durante esos segundos, o el archivo sale vacío. `replay` reinyecta lo
> grabado; `inject` forja comandos de la nada.

### Después — canal defendido (los mismos ataques son RECHAZADOS)

Igual que el bloque anterior, pero robot y operador arrancan con `--seguro`: el operador
**firma** cada comando (HMAC + nonce + timestamp) y el robot **verifica y descarta** lo
que no valida. La clave se comparte **solo** entre robot y operador:

```bash
# En las terminales 1 y 2 (NO en la del atacante):
export LAB_HMAC_KEY="algo-secreto-que-el-atacante-no-tiene"

python -m robot.nodo_robot --seguro        # verifica firma, frescura y nonce
python -m operador.nodo_operador --seguro  # firma cada comando

# Terminal 3 — los mismos ataques ahora fallan:
python -m atacante.cli inject --vx 0.9 --yaw 1.5 --secs 3  # RECHAZADO: firma inválida
python -m atacante.cli replay --in walk.jsonl              # RECHAZADO: nonce/ts
```

> Sin `LAB_HMAC_KEY`, el modo seguro **no arranca**: la clave por defecto es pública (está
> en el repo) y no sostiene una demo adversarial. Para una prueba rápida, forzá la clave
> pública con `--demo-insegura`.
>
> En modo seguro el robot imprime `comando RECHAZADO: <motivo>` por cada comando ilegítimo.
> Ese contraste (se mueve → rechazado) es el plano de la mitigación.

## Modo B — atacante desde una VM

Mismo arco, pero el atacante corre en una VM sobre la red aislada; robot y operador siguen
en el host. Cada lado usa su CycloneDDS (`cyclonedds-lab.xml` en el host,
`cyclonedds-lab-kali.xml` en la VM). Una vez que ambos se descubren, el antes/después con
`--seguro` es idéntico al Modo A.

**Paso a paso en [`REPRODUCIR.md`](REPRODUCIR.md)**: incluye el detalle del **firewall**
—el motivo más habitual de que el descubrimiento DDS falle aunque la red responda al ping— y cómo evitar que la VM
se suspenda y pierda la red.

---

## Descargo

Material educativo de **seguridad defensiva**. Reproduce una clase de vulnerabilidad ya
documentada públicamente, en simulación y sobre una red aislada, con fines de investigación
y formación. No interactúa con robots físicos ni con sistemas de terceros.
