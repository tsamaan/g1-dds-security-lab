# Cómo reproducir el lab (Modo B: robot en el host + atacante en una VM)

Esta guía explica, en pasos simples, cómo montar el laboratorio en tu propia
máquina: el **robot y el operador** corren en tu host Linux, y el **atacante**
corre en una **VM** (Kali u otra) conectada por una **red virtual aislada**.

No necesitás ningún script extra: son todos comandos estándar de `virsh` y Python.
Hay **dos detalles** que suelen hacer fallar el lab aunque todo "parezca" bien
(el **firewall** del host y la **suspensión** de la VM); están explicados abajo.

> El arco de ataque en sí (recon → sniff → record → replay → inject) y el modo
> seguro con HMAC están detallados en el [`README`](README.md). Esta guía es solo
> el **cómo montarlo** para que ese arco funcione.

---

## 0. Qué necesitás

- **Host Linux** con `libvirt` + `virt-manager` (`virsh`) y Python 3.12.
- El modelo del G1 (MJCF) de `unitree_mujoco` (ver instalación en el README).
- Una **VM** para el atacante (en los ejemplos: Kali). Solo necesita Python y la
  librería Cyclone DDS; **no** necesita MuJoCo.
- Dos roles de red fijos:
  - host → **192.168.123.1**
  - VM atacante → **192.168.123.50**

La subred `192.168.123.0/24` es la que usan de fábrica los robots Unitree; por eso
el lab la imita. Podés usar otra, pero entonces tenés que ajustar las IPs en los
archivos de `config/` (ver paso 5).

> **Antes de seguir: hacé la instalación del [`README`](README.md) en las dos máquinas.**
> Esta guía es solo el *montaje de red*; da por hecho que ya instalaste:
> - **Host:** clonar el repo, crear el venv e instalar `requirements-robot.txt`, y tener
>   el modelo G1 de `unitree_mujoco`.
> - **VM atacante:** clonar el repo y correr `./scripts/instalar-atacante-kali.sh` (arma
>   el `.venv` e instala la librería Cyclone DDS).

---

## 1. Crear la red virtual aislada (una vez, en el host)

```bash
cd g1-dds-security-lab
virsh net-define config/g1lab-net.xml
virsh net-start g1lab
```

Esto crea un switch virtual `g1lab` con el bridge `virbr-g1lab` (host = .1), **sin
NAT**: conecta host ↔ VM pero no sale a tu red real ni a internet. El ataque queda
encerrado en el lab.

> **No la pongas en autostart.** Dejala activa solo mientras usás el lab; cuando
> termines, `virsh net-destroy g1lab` la baja. Así no te queda una red colgada.

El archivo `config/g1lab-net.xml` reserva la IP `.50` para la VM atacante según su
**MAC**. El MAC que trae es un ejemplo (`52:54:00:3a:50:50`); si tu VM usa otro,
cambialo en ese archivo, o fijá la IP `.50` a mano dentro de la VM.

---

## 2. Conectar la VM atacante a la red del lab

En `virt-manager`, en la configuración de red de la VM, elegí la red **`g1lab`**
(no la "default"/NAT). Arrancá la VM y confirmá que quedó en `192.168.123.50`:

```bash
# dentro de la VM
ip -4 addr show        # la interfaz del lab debe tener 192.168.123.50/24
ping -c3 192.168.123.1 # ¿responde el host?
```

Si el ping responde, la red está bien. Si **no**, es problema de red (pasos 1-2),
todavía no de DDS.

---

## 3. ⚠️ Firewall del host (el error más común)

Si tu host tiene un firewall activo (ufw / nftables / iptables), es muy probable
que **el ping funcione pero el atacante no descubra nada**. Motivo: muchos firewalls
dejan pasar el ICMP (ping) pero **dropean el UDP de descubrimiento DDS (7400-7500)**
que manda la VM.

> **Ojo con `ufw`:** puede reportar `inactive` y aun así tener las reglas cargadas
> en el kernel (siguen dropeando). Por eso conviene abrir el puerto **directo con
> `iptables`**, que es quien maneja esa tabla, en vez de confiar en `ufw`.

**Abrir** el puerto entrante por el bridge del lab (en el host):

```bash
sudo iptables -I INPUT 1 -i virbr-g1lab -p udp --dport 7400:7500 -j ACCEPT
```

Verificar que quedó:

```bash
sudo iptables -S INPUT | grep 7400
```

**Cerrar** (importante: hacelo al terminar, para no dejar el firewall abierto):

```bash
sudo iptables -D INPUT -i virbr-g1lab -p udp --dport 7400:7500 -j ACCEPT
```

> Si tu host **no** tiene firewall que corte el tráfico entrante, podés saltearte
> este paso.

---

## 4. ⚠️ Que la VM no se suspenda (la segunda causa de porque se cae)

Si dejás la VM un rato sin usar, puede **suspenderse por inactividad y perder la
red** (el ping deja de responder de golpe). Para evitarlo, **dentro de la VM**,
desactivá la suspensión del sistema (una sola vez):

```bash
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

Si alguna vez se cae igual, revivís la interfaz sin reiniciar la VM:

```bash
# dentro de la VM (ajustá el nombre de la interfaz, p.ej. eth1)
sudo ip link set eth1 down && sudo ip link set eth1 up
sudo dhclient -v eth1
```

---

## 5. Levantar el lab en los dos lados

La clave es que **cada lado** use su archivo de CycloneDDS (si no, todo vuelve a
localhost y host y VM no se descubren).

**En el HOST** (2 terminales):

```bash
cd g1-dds-security-lab
source scripts/activar_entorno.sh                            # activa el venv del host
export CYCLONEDDS_URI=file://$PWD/config/cyclonedds-lab.xml   # anuncia por el bridge

# Terminal 1 — robot (abre la ventana de MuJoCo)
python -m robot.nodo_robot

# Terminal 2 — operador (teclado: w/a/s/d mover, q/e girar, espacio frenar, x salir)
python -m operador.nodo_operador
```

**En la VM atacante** (Terminal 3):

```bash
cd g1-dds-security-lab
source .venv/bin/activate
export CYCLONEDDS_URI=file://$PWD/config/cyclonedds-lab-kali.xml  # anuncia por la IP .50

python -m atacante.cli recon      # debería listar rt/g1_cmd_vel del robot
```

Si `recon` lista los endpoints `[PUB]`/`[SUB] rt/g1_cmd_vel`, **ya está todo
conectado** y podés correr el resto del arco (sniff, record, replay, inject) y
después el modo seguro — todo explicado en el [`README`](README.md).

> Si cambiaste la subred o las IPs, tenés que ajustar el `address` en
> `config/cyclonedds-lab-kali.xml` (lado VM) y el `<Peer>` en
> `config/cyclonedds-lab.xml` (lado host) para que coincidan.

---

## 6. Bajar todo al terminar

```bash
# en el host:
sudo iptables -D INPUT -i virbr-g1lab -p udp --dport 7400:7500 -j ACCEPT  # cerrar firewall
virsh net-destroy g1lab                                                   # bajar la red aislada
```

(Los procesos de robot/operador/atacante se cierran con `x` o `Ctrl+C`.)

---

## Checklist si el atacante no descubre nada

1. ¿`ping 192.168.123.1` desde la VM responde? → si no, es la red (pasos 1-2) o la
   VM se suspendió (paso 4).
2. ¿Abriste el UDP 7400-7500 en el firewall del host? (paso 3)
3. ¿Exportaste `CYCLONEDDS_URI` en **las dos** máquinas, cada una con su archivo?
4. ¿La VM tiene la IP `.50` (o ajustaste las configs)?
