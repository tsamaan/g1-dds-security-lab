"""Nodo operador legítimo: teleoperación por teclado publicada por DDS.

Fase 2. El humano maneja al G1 con el teclado; cada cambio se traduce en un
comando CmdVel que se publica CONTINUAMENTE (~10 Hz) en el canal DDS. Ese
stream continuo y predecible es, además, lo que el atacante grabará y
reinyectará en la Fase 4 (replay).

El comando es CON ESTADO: una tecla fija una velocidad y el robot "sigue"
a esa velocidad hasta que la cambiás o frenás con ESPACIO.

Controles:
    w / s   adelante / atrás   (vx +/-)
    a / d   izquierda / derecha (vy +/-)
    q / e   girar izq / der     (yaw +/-)
    espacio FRENAR (todo a 0)
    x       salir

Uso:  python -m operador.nodo_operador           # canal vulnerable (Fase 2-4)
      python -m operador.nodo_operador --seguro   # firma HMAC (Fase 5)
"""

import select
import sys
import termios
import time
import tty

from comun.dds import crear_participante, crear_writer
from comun.mensajes import CmdVel

HZ = 10.0                 # frecuencia de publicación
PASO_LIN = 0.1            # m/s que suma/resta cada tecla lineal
PASO_YAW = 0.2            # rad/s que suma/resta cada tecla de giro
MAX_LIN = 0.6            # tope de velocidad lineal
MAX_YAW = 1.0            # tope de velocidad de giro


def _clamp(v: float, lim: float) -> float:
    return max(-lim, min(lim, v))


def _leer_tecla(timeout: float):
    """Devuelve una tecla si hay alguna pulsada dentro de `timeout`, o None.

    Lee sin bloquear para no frenar el bucle de publicación.
    """
    listo, _, _ = select.select([sys.stdin], [], [], timeout)
    if listo:
        return sys.stdin.read(1)
    return None


def _aplicar_tecla(tecla: str, vx: float, vy: float, yaw: float):
    if tecla == "w":
        vx = _clamp(vx + PASO_LIN, MAX_LIN)
    elif tecla == "s":
        vx = _clamp(vx - PASO_LIN, MAX_LIN)
    elif tecla == "a":
        vy = _clamp(vy + PASO_LIN, MAX_LIN)
    elif tecla == "d":
        vy = _clamp(vy - PASO_LIN, MAX_LIN)
    elif tecla == "q":
        yaw = _clamp(yaw + PASO_YAW, MAX_YAW)
    elif tecla == "e":
        yaw = _clamp(yaw - PASO_YAW, MAX_YAW)
    elif tecla == " ":
        vx = vy = yaw = 0.0
    return vx, vy, yaw


def main() -> None:
    seguro = "--seguro" in sys.argv
    participante = crear_participante()
    writer = crear_writer(participante)
    if seguro:
        from defensa.hmac_guard import firmar
        from config.lab_config import chequear_clave_segura, LAB_HMAC_KEY_ES_PUBLICA
        chequear_clave_segura("--demo-insegura" in sys.argv)   # frena si clave pública sin opt-in
        if LAB_HMAC_KEY_ES_PUBLICA:
            print("[operador] AVISO: usando clave HMAC PÚBLICA a propósito (--demo-insegura). "
                  "No sostiene una demo adversarial real.")

    print(__doc__)
    modo = "SEGURO (firma HMAC)" if seguro else "VULNERABLE (sin firma)"
    print(f"[operador] teleop activa [{modo}]. Publicando en el canal DDS del G1.\n")

    vx = vy = yaw = 0.0
    seq = 0
    periodo = 1.0 / HZ

    fd = sys.stdin.fileno()
    estado_previo = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)  # tecla a tecla, sin Enter
        while True:
            tecla = _leer_tecla(periodo)
            if tecla == "x":
                break
            if tecla:
                vx, vy, yaw = _aplicar_tecla(tecla, vx, vy, yaw)

            cmd = CmdVel(vx=vx, vy=vy, yaw=yaw, seq=seq, ts=time.time())
            if seguro:
                firmar(cmd)   # rellena nonce + hmac
            writer.write(cmd)
            seq += 1
            # \r sobrescribe la misma línea para no inundar la terminal
            print(f"\r[operador] vx={vx:+.1f} vy={vy:+.1f} yaw={yaw:+.1f} "
                  f"seq={seq}   ", end="", flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, estado_previo)
        print("\n[operador] fin.")


if __name__ == "__main__":
    main()
