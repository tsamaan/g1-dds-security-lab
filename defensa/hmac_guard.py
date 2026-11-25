"""Defensa de capa de aplicación: firma HMAC + nonce + timestamp.

Mata los dos ataques activos de la Fase 4:
  - INYECCIÓN: el atacante no tiene la clave compartida, así que no puede producir
    un HMAC válido -> su comando forjado se rechaza.
  - REPLAY: aunque capture un comando legítimo entero (con su firma válida) y lo
    reenvíe tal cual, lo frenan dos chequeos:
       * frescura: el timestamp quedó viejo (> VENTANA_REPLAY_S) -> rechazo.
       * nonce único: ese nonce ya se usó -> rechazo.

La firma se calcula sobre (vx, vy, yaw, seq, ts, nonce). El robot vulnerable
ignora estos campos; el robot en modo --seguro los exige y verifica.
"""

import hashlib
import hmac as _hmac
import os
import time

from config.lab_config import LAB_HMAC_KEY, VENTANA_REPLAY_S


def _payload(cmd) -> bytes:
    """Bytes CANÓNICOS de los campos protegidos (mismo orden al firmar/verificar).

    Importante: se normaliza cada número (float() / int()) antes de serializar.
    DDS transporta los números como float64, así que un `0` (int) en el emisor
    llegaría como `0.0` al receptor; sin normalizar, el str() de Python daría
    bytes distintos y la firma no coincidiría. Firmar sobre una serialización
    canónica es la forma correcta (y una lección clásica de HMAC).
    """
    return "|".join([
        repr(float(cmd.vx)), repr(float(cmd.vy)), repr(float(cmd.yaw)),
        str(int(cmd.seq)), repr(float(cmd.ts)), cmd.nonce,
    ]).encode()


def firmar(cmd, clave: bytes = LAB_HMAC_KEY):
    """Rellena cmd.nonce (un solo uso) y cmd.hmac (HMAC-SHA256). Devuelve el cmd."""
    cmd.nonce = os.urandom(12).hex()
    cmd.hmac = _hmac.new(clave, _payload(cmd), hashlib.sha256).hexdigest()
    return cmd


class Verificador:
    """Verifica firma + frescura + unicidad de nonce. Mantiene los nonces vistos."""

    def __init__(self, clave: bytes = LAB_HMAC_KEY, ventana_s: float = VENTANA_REPLAY_S):
        self.clave = clave
        self.ventana = ventana_s
        self._vistos: dict[str, float] = {}

    def verificar(self, cmd) -> tuple[bool, str]:
        """Devuelve (aceptado, motivo)."""
        # 1. Firma válida (constante en tiempo). Sin clave, el atacante falla acá.
        esperado = _hmac.new(self.clave, _payload(cmd), hashlib.sha256).hexdigest()
        if not cmd.hmac or not _hmac.compare_digest(esperado, cmd.hmac):
            return False, "firma inválida (forjado/inyectado)"

        # 2. Frescura del timestamp (mata el replay diferido).
        ahora = time.time()
        if abs(ahora - cmd.ts) > self.ventana:
            return False, "timestamp viejo (replay)"

        # 3. Nonce de un solo uso (mata el replay inmediato).
        self._podar(ahora)
        if cmd.nonce in self._vistos:
            return False, "nonce repetido (replay)"
        # Guardamos el ts DEL MENSAJE, no el de recepción: así el nonce se retiene
        # exactamente mientras un mensaje con ese ts siga pasando la frescura. Si
        # usáramos el tiempo de recepción y el reloj del emisor viene adelantado,
        # el nonce podría olvidarse mientras el mensaje todavía es "fresco" -> el
        # replay volvería a aceptarse (bug encontrado en revisión).
        self._vistos[cmd.nonce] = cmd.ts
        return True, "ok"

    def _podar(self, ahora: float) -> None:
        """Olvida nonces cuyo mensaje ya cayó fuera de la ventana de frescura.

        Coincide con el chequeo de frescura: una vez que |ahora - ts| > ventana,
        un replay de ese mensaje se rechazaría por timestamp, así que ya no hace
        falta recordar su nonce.
        """
        viejos = [n for n, ts in self._vistos.items() if abs(ahora - ts) > self.ventana]
        for n in viejos:
            del self._vistos[n]
