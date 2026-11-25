# Writeup — Canal DDS sin autenticación en robots Unitree (lab en simulación)

> Reproducción controlada, **100 % en simulación**, de una clase de vulnerabilidad
> real y documentada de los robots Unitree: el canal de comandos **DDS sin
> autenticación**. Material educativo de seguridad defensiva. Autor: Brou.

---

## 0. Qué demuestra este lab (y qué NO)

**Demuestra**, en simulación, la *clase* de problema: un canal **DDS en el dominio 0
sin autenticación** sobre el que un adyacente de red, sin credenciales, puede
**descubrir**, **leer** (confidencialidad) y **publicar** comandos forjados
(integridad/autenticidad); y una **mitigación de capa de aplicación** (firma HMAC +
nonce/timestamp) que frena replay e inyección.

**NO** es:
- Una reproducción del firmware real del G1. Usamos un **topic y un mensaje propios
  y simplificados** (`rt/g1_cmd_vel`, `CmdVel`), no los topics reales del robot.
- Una demostración de locomoción: el G1 se mueve por **control cinemático de la
  base**, no con un controlador de piernas.
- La reproducción de un CVE puntual con su exploit: ver §2 sobre la atribución.

Presentado con esos límites explícitos, es un lab defendible para materia/portfolio.

---

## 1. Resumen ejecutivo

Los robots de Unitree (Go2, G1, H1, B2) coordinan módulos internos y reciben comandos
por **Eclipse CycloneDDS sobre UDP**. Investigación pública de 2025 documentó que el
stack expone **topics DDS/ROS2 sin autenticación ni autorización**: un atacante
adyacente en la red puede unirse al **dominio DDS 0** sin credenciales, observar el
tráfico y publicar mensajes. Este lab reproduce esa clase de problema en un entorno
seguro y muestra una defensa.

El arco: **recon → eavesdropping → replay → inyección → defensa (HMAC + nonce/ts)**.

---

## 2. Atribución de CVE — importante y corregido

Una versión anterior de este material atribuía el canal DDS sin autenticación a
**CVE-2025-35027**. **Eso es incorrecto.** Según el aviso original, CVE-2025-35027 es
una **inyección de comandos de SO** (CWE-78) en el script `wpa_supplicant_restart.sh`,
alcanzable por la **configuración de Wi-Fi vía Bluetooth (BLE)** — otro mecanismo, no
el canal DDS.

Encuadre correcto. La investigación pública distingue **rutas distintas**, con
requisitos y mecanismos diferentes — conviene no mezclarlas ni generalizar "cero
autenticación" a todas:

- **Ruta BLE (configuración Wi-Fi):** inyección de comandos de SO vía
  `wpa_supplicant_restart.sh` → **CVE-2025-35027**. Requiere alcance Bluetooth y el
  flujo de aprovisionamiento. **No** involucra DDS.
- **Ruta DDS nativo (la que reproduce este lab):** el robot publica a topics DDS en la
  red local **sin autenticación** (CWE-306); un adyacente de red puede observar y
  publicar. La *exposición en texto plano* del tráfico la documentó **Alias Robotics /
  CAI (2025)** sobre el G1 (arXiv 2509.14139); la *falta de autenticación* del dominio
  (unirse sin credenciales y publicar, hasta shell) está catalogada **sobre el Go2** en
  **CVE-2026-27509 / CVE-2026-27510** (Olivier Laflamme — *boschko* — y Ruikai Peng,
  "From DDS Packets to Robot Shells"). Es la misma clase de falla en la línea Unitree.
- **Ruta bridge WebRTC→DDS:** un puente WebRTC→DDS expuesto —más una clave AES estática y
  un path traversal— permite llegar al plano DDS y escalar a **RCE root** en el G1 EDU →
  **CVE-2026-76639** (Olivier Laflamme). Tiene sus propios prerrequisitos; no es solo
  "entrar al dominio DDS". (La **CVE-2026-76640** de la misma investigación es la cadena
  de aprovisionamiento **BLE/Wi-Fi**, **no** DDS.)

Este lab reproduce específicamente la **ruta DDS nativo**. **CVE-2025-35027** (BLE) y
los CVE-2023-3103/3104 (cámara) se mencionan solo como **contexto** de que el stack de
Unitree acumuló varios fallos; no son lo que el lab demuestra.

> Nota de rigor: los identificadores 2026 son recientes y las fuentes difieren en
> fechas/detalles; verificá cada hallazgo en su fuente (y en NVD/MITRE) antes de
> citarlo en una presentación, y citá cada ruta por separado.

---

## 3. Dónde vive la vulnerabilidad

**No está en el atacante — está en el canal:** *"dominio DDS 0, sin autenticación,
cualquiera se une"*. Explotarla es, literalmente, **unirse al canal sin credenciales**;
es idéntico corra el atacante donde corra.

Por eso correr el atacante en el host (localhost) o en una VM Kali sobre red aislada
**no cambia la vulnerabilidad, cambia el modelo de amenaza** (quién es el atacante):

- **En el host:** prueba el *mecanismo* ("un proceso se coló en el canal"). Sirve para
  depurar; relato flojo.
- **En Kali por la red aislada:** el relato real — *"una máquina ajena, en la red del
  robot, sin credenciales, publica comandos"*.

> Fidelidad: para que el atacante *lea* (`sniff`) necesita la definición del mensaje.
> Es fiel a la realidad: el SDK de Unitree es público, así que un atacante conoce los
> tipos de los mensajes.

---

## 4. Diseño del laboratorio

Tres roles sobre un **canal DDS compartido** (dominio 0, topic `rt/g1_cmd_vel`):

| Rol | Qué hace | Dónde corre |
|---|---|---|
| **robot** | Carga el G1 (MJCF) en MuJoCo y aplica los comandos | notebook |
| **operador** | Teleop legítima por teclado, publica a 10 Hz | notebook |
| **atacante** | `recon · sniff · record · replay · inject` (un CLI) | notebook o Kali |

- **Mensaje:** `CmdVel(vx, vy, yaw, seq, ts, nonce, hmac)` — propio y simplificado.
- **Control del G1:** cinemático de la base (decisión de alcance; para estudiar la
  autenticación del canal no hace falta resolver la locomoción).
- **Transporte:** mismo stack que el G1 real (CycloneDDS 0.10.2 / UDP), para fidelidad
  sin riesgo.

---

## 5. El arco de ataque

1. **Recon** — unirse al dominio 0 sin credenciales y listar topics.
2. **Eavesdropping (`sniff`)** — leer los comandos en **texto plano**. → Confidencialidad.
3. **Replay** — grabar (`record`) y reinyectar (`replay`): el G1 se mueve solo. → Autenticidad.
4. **Inyección** — publicar un comando forjado (`inject`) que desvía al G1. → Integridad.

Todo por el mismo CLI (`atacante/cli.py`), que usa los **mismos helpers DDS que los
nodos legítimos**: no hay nada especial en el atacante; el canal lo deja entrar.

---

## 6. La defensa

- **Respuesta correcta del ecosistema:** **DDS-Security / SROS2** (autenticación +
  control de acceso + **cifrado**). Pendiente opcional de realismo.
- **Mitigación implementada (capa de aplicación):** comandos firmados con
  **HMAC-SHA256 + nonce + timestamp**:
  - **Inyección** → sin la clave, el HMAC no valida → RECHAZADO.
  - **Replay** → nonce ya visto, o timestamp fuera de la ventana de frescura → RECHAZADO.
- **Defensa en profundidad:** segmentación de red, no exponer el dominio DDS a
  segmentos no confiables.

### Límites honestos de la defensa

- **HMAC autentica, NO cifra.** El `sniff` sigue leyendo los comandos aun con la
  defensa activa: se protege integridad/autenticidad, no confidencialidad. Para
  confidencialidad hace falta cifrado (DDS-Security/SROS2).
- **La clave es un secreto compartido.** Si se usa la clave de desarrollo que viene en
  el repo, un atacante la conoce y puede forjar firmas. Para una demostración
  adversarial seria hay que exportar `LAB_HMAC_KEY` **solo** en operador y robot; los
  nodos avisan por consola si están usando la clave pública.
- **Anti-replay y relojes.** La frescura usa una ventana de ±`VENTANA_REPLAY_S`. El
  verificador retiene cada nonce mientras su mensaje pueda seguir siendo fresco (se
  poda por el timestamp del mensaje, no por el de recepción); así un emisor con el
  reloj adelantado no abre una ventana de replay. Aun así, relojes muy desincronizados
  degradan la frescura: en producción corresponde sincronizar relojes (NTP/PTP).

### Detalle de implementación: payload canónico

La firma se calcula sobre una **serialización canónica** (`repr(float(x))` por campo).
DDS normaliza los números a `float64`, así que un `0` entero del emisor llegaría como
`0.0`; sin normalizar, el `str()` daría bytes distintos y la firma no coincidiría.
**Lección de HMAC: firmar siempre una serialización canónica y determinista.**

### Watchdog de comandos

El robot frena (`vx=vy=yaw=0`) si no recibe un comando válido en `TIMEOUT_CMD_S`.
Autenticar un comando no garantiza que siga siendo apropiado ejecutarlo para siempre:
ante pérdida de comunicación (o cuando termina un ataque) el robot no debe quedar a la
última velocidad.

---

## 7. Verificación

El lab fue verificado end-to-end (canal DDS real, sin pytest, headless):

- parámetros del canal y campos de `CmdVel`;
- pub/sub **en orden** (10/10);
- serialización JSONL de comandos (record/replay a nivel de datos);
- defensa **en memoria**: legítimo ACEPTADO; inyección, replay por nonce y replay
  diferido por ts, RECHAZADOS;
- **regresión** del anti-replay con reloj adelantado (nonce retenido);
- defensa **atravesando DDS**: firmado ACEPTADO, forjado RECHAZADO, replay del comando
  capturado RECHAZADO.

Resultado actual: **todos los chequeos OK**.

---

## 8. Alcance y limitaciones

- Simulación, no robot físico; control cinemático, no locomoción.
- Topic/mensaje propios y simplificados, no los del firmware real.
- HMAC es capa de aplicación; no reemplaza a DDS-Security/SROS2 ni cifra.
- El Modo B (atacante en una VM Kali sobre red libvirt aislada) fue probado y funciona
  end-to-end; el montaje está en [`../REPRODUCIR.md`](../REPRODUCIR.md).

---

## Fuentes

- Aviso original de CVE-2025-35027 (BLE/Wi-Fi command injection) —
  https://takeonme.org/cves/cve-2025-35027/
- Alias Robotics / CAI (2025), "Cybersecurity AI: Humanoid Robots as Attack Vectors"
  (exposición en texto plano del tráfico DDS) — https://arxiv.org/abs/2509.14139
- Olivier Laflamme (*boschko*) y Ruikai Peng, "From DDS Packets to Robot Shells" (Unitree
  **Go2**, dominio DDS 0 sin autenticación → RCE; CVE-2026-27509 / CVE-2026-27510) —
  https://boschko.ca/unitree-go2-rce/
- Olivier Laflamme, *UniBLEed* (cadena del G1: WebRTC→DDS = CVE-2026-76639; BLE/Wi-Fi =
  CVE-2026-76640) — https://github.com/OlivierLaflamme/UniBLEed — verificar en NVD/MITRE
  antes de citar.
- Unitree CVEs (índice) — https://cve.yack.one/vendors/unitree
