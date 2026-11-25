"""Helpers DDS compartidos: crear participante, writer y reader en el dominio del lab.

Centraliza la creación de objetos CycloneDDS para que robot, operador y atacante
usen exactamente el mismo dominio y topic. Esto es lo que hace que el atacante
pueda "colarse" sin credenciales: solo necesita el dominio y el nombre del topic.
"""

import os
from pathlib import Path

from cyclonedds.domain import DomainParticipant
from cyclonedds.topic import Topic
from cyclonedds.pub import DataWriter
from cyclonedds.sub import DataReader

from config.lab_config import DDS_DOMAIN_ID, TOPIC_CMD
from comun.mensajes import CmdVel

# Ruta al cyclonedds.xml del lab (descubrimiento unicast localhost, fase host-only).
_CONFIG_XML = Path(__file__).resolve().parent.parent / "config" / "cyclonedds.xml"


def _asegurar_config_dds() -> None:
    """Carga el cyclonedds.xml del lab si el usuario no definió uno propio.

    Sin esto, el descubrimiento DDS por multicast falla entre procesos en el
    mismo host y el robot no recibe nada. Respeta un CYCLONEDDS_URI ya seteado
    (p.ej. en la Fase 6 con la config de la red aislada de Kali).
    """
    if not os.environ.get("CYCLONEDDS_URI"):
        os.environ["CYCLONEDDS_URI"] = _CONFIG_XML.as_uri()


def crear_participante(domain_id: int = DDS_DOMAIN_ID) -> DomainParticipant:
    """Crea un participante DDS en el dominio dado (0 por defecto)."""
    _asegurar_config_dds()
    return DomainParticipant(domain_id)


def crear_topic_cmd(participante: DomainParticipant) -> Topic:
    """Crea/obtiene el topic de comandos de velocidad."""
    return Topic(participante, TOPIC_CMD, CmdVel)


def crear_writer(participante: DomainParticipant) -> DataWriter:
    """Writer para PUBLICAR comandos (lo usan operador y atacante)."""
    return DataWriter(participante, crear_topic_cmd(participante))


def crear_reader(participante: DomainParticipant) -> DataReader:
    """Reader para RECIBIR comandos (lo usan robot y el sniffer del atacante)."""
    return DataReader(participante, crear_topic_cmd(participante))
