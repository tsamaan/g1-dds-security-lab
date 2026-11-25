"""Nodo robot: recibe comandos por DDS y mueve al G1 en MuJoCo.

Fase 3. Abre la ventana de MuJoCo con el G1 y aplica el último vx/vy/yaw que
llega por el canal (control cinemático de la base; ver robot/simulador.py).

Fase 5: con --seguro, verifica la firma HMAC + frescura + nonce de cada comando
y DESCARTA los que no pasan (replay e inyección quedan afuera).

    python -m robot.nodo_robot            # con ventana MuJoCo, canal vulnerable
    python -m robot.nodo_robot --seguro   # verifica firma (rechaza replay/inject)
    python -m robot.nodo_robot --texto    # sin ventana, solo imprime (headless)
"""

import sys
import time

from comun.dds import crear_participante, crear_reader
from config.lab_config import TIMEOUT_CMD_S

HZ = 60.0            # frecuencia del bucle de render/control
_PERIODO = 1.0 / HZ


def _leer(reader, verificador=None):
    """Lee el canal. Devuelve (ultimo_valido, n_ok, n_rechazados, ultima_razon).

    - Descarta muestras inválidas de DDS (solo metadata).
    - Si hay verificador (modo seguro), descarta las que no pasan la firma.
    """
    ultimo = None
    n_ok = n_rech = 0
    razon = ""
    for muestra in reader.take(N=50):
        if not hasattr(muestra, "vx"):        # muestra DDS sin datos
            continue
        if verificador is not None:
            aceptado, razon = verificador.verificar(muestra)
            if not aceptado:
                n_rech += 1
                continue
        n_ok += 1
        ultimo = muestra
    return ultimo, n_ok, n_rech, razon


def watchdog(cmd, vel, ahora: float, t_ultimo_cmd: float):
    """Decide la velocidad a aplicar y el instante del último comando.

    Función pura (testeable): si llegó un comando, lo usa y refresca el reloj;
    si no llegó ninguno hace más de TIMEOUT_CMD_S, frena (0,0,0). `ahora` y
    `t_ultimo_cmd` deben venir de un reloj MONÓTONO (duraciones, no calendario).
    Devuelve (vel_nueva, t_ultimo_cmd_nuevo).
    """
    if cmd is not None:
        return (cmd.vx, cmd.vy, cmd.yaw), ahora
    if ahora - t_ultimo_cmd > TIMEOUT_CMD_S:
        return (0.0, 0.0, 0.0), t_ultimo_cmd
    return vel, t_ultimo_cmd


def run_texto(reader, verificador=None) -> None:
    print("[robot/texto] escuchando el canal DDS (Ctrl+C para salir)\n")
    vel = (0.0, 0.0, 0.0)
    aceptados = rechazados = 0
    t_ultimo_cmd = time.monotonic()
    try:
        while True:
            cmd, n_ok, n_rech, razon = _leer(reader, verificador)
            aceptados += n_ok
            rechazados += n_rech
            vel, t_ultimo_cmd = watchdog(cmd, vel, time.monotonic(), t_ultimo_cmd)
            vx, vy, yaw = vel
            extra = f" | RECHAZADOS={rechazados} ({razon})" if verificador else ""
            print(f"\r[robot] <- vx={vx:+.1f} vy={vy:+.1f} yaw={yaw:+.1f} "
                  f"| ok={aceptados}{extra}   ", end="", flush=True)
            time.sleep(_PERIODO)
    except KeyboardInterrupt:
        print("\n[robot] fin.")


def run_sim(reader, verificador=None) -> None:
    # Import local: solo si vamos a abrir ventana (MuJoCo puede tardar en cargar).
    from robot.simulador import G1Sim

    sim = G1Sim()
    modo = "SEGURO (verifica firma)" if verificador else "VULNERABLE"
    print(f"[robot] G1 en MuJoCo [{modo}]. Esperando comandos del canal DDS...")
    vel = (0.0, 0.0, 0.0)
    rechazados = 0
    try:
        t_prev = time.monotonic()
        t_ultimo_cmd = t_prev
        while True:
            ahora = time.monotonic()
            dt = ahora - t_prev
            t_prev = ahora

            cmd, _n_ok, n_rech, razon = _leer(reader, verificador)
            rechazados += n_rech
            if n_rech and verificador:
                print(f"[robot] comando RECHAZADO: {razon} (total={rechazados})")
            vel, t_ultimo_cmd = watchdog(cmd, vel, ahora, t_ultimo_cmd)

            sim.aplicar_cmd(vel[0], vel[1], vel[2], dt)
            if not sim.sync():        # usuario cerró la ventana
                break
            time.sleep(_PERIODO)
    except KeyboardInterrupt:
        pass
    finally:
        sim.cerrar()
        print("\n[robot] fin.")


def main() -> None:
    participante = crear_participante()
    reader = crear_reader(participante)
    verificador = None
    if "--seguro" in sys.argv:
        from defensa.hmac_guard import Verificador
        from config.lab_config import chequear_clave_segura, LAB_HMAC_KEY_ES_PUBLICA
        chequear_clave_segura("--demo-insegura" in sys.argv)   # frena si clave pública sin opt-in
        if LAB_HMAC_KEY_ES_PUBLICA:
            print("[robot] AVISO: usando clave HMAC PÚBLICA a propósito (--demo-insegura). "
                  "No sostiene una demo adversarial real.")
        verificador = Verificador()
    if "--texto" in sys.argv:
        run_texto(reader, verificador)
    else:
        run_sim(reader, verificador)


if __name__ == "__main__":
    main()
