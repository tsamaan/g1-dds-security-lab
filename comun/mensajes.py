"""Definición del mensaje de comando que viaja por el canal DDS.

Canal SIMPLIFICADO: en vez de los ~35 campos del LowCmd real del G1, usamos
un comando de velocidad mínimo. El ataque (replay/inyección) funciona igual,
porque la vulnerabilidad está en la FALTA DE AUTENTICACIÓN del canal, no en
la complejidad del mensaje.

Usa el sistema de tipos IDL de CycloneDDS para que sea un mensaje DDS real.
"""

from dataclasses import dataclass

from cyclonedds.idl import IdlStruct
from cyclonedds.idl.types import float64, uint32


@dataclass
class CmdVel(IdlStruct, typename="g1lab.CmdVel"):
    """Comando de locomoción mínimo del G1 simulado."""

    vx: float64        # velocidad adelante/atrás (m/s)
    vy: float64        # velocidad lateral (m/s)
    yaw: float64       # velocidad de giro (rad/s)
    seq: uint32        # número de secuencia (para detectar replay en la defensa)
    ts: float64        # timestamp de emisión (epoch segundos)

    # --- Campos de la DEFENSA (vacíos en la versión vulnerable) --------------
    # En la fase de defensa se rellenan con firma HMAC + nonce. El nodo robot
    # vulnerable los ignora; el nodo robot endurecido los exige y verifica.
    nonce: str = ""    # valor de un solo uso (anti-replay)
    hmac: str = ""     # firma HMAC-SHA256 del payload (anti-inyección/forja)
