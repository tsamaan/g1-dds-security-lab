"""Gemelo digital del G1 en MuJoCo con control CINEMÁTICO de la base.

Alcance (ver README): el G1 es un humanoide de 29 DOF; hacerlo caminar de verdad
exige un controlador de locomoción (RL/MPC) que está fuera de este lab de
seguridad. Acá el robot aparece parado en su pose por defecto y se DESPLAZA/GIRA
por la escena según el comando vx/vy/yaw que llega por DDS. Lo que la demo debe
mostrar es "comando del canal -> movimiento del robot", y eso queda claro.

El estado de la base vive en qpos[0:7] = [x, y, z, qw, qx, qy, qz].
Las articulaciones (qpos[7:]) se mantienen en la pose por defecto (qpos0).
"""

import math

import mujoco
import mujoco.viewer

# Escena = G1 + piso + luces + skybox. La ruta sale de config (env G1_MJCF_DIR).
from config.lab_config import G1_SCENE_29DOF as _SCENE


class G1Sim:
    """Carga el G1 en MuJoCo y mueve su base según comandos de velocidad."""

    def __init__(self, ruta_scene: str = _SCENE):
        self.model = mujoco.MjModel.from_xml_path(ruta_scene)
        self.data = mujoco.MjData(self.model)
        mujoco.mj_resetData(self.model, self.data)

        # Pose de la base (world): posición plana + altura y orientación del XML.
        self.x = 0.0
        self.y = 0.0
        self.z = float(self.model.qpos0[2])   # 0.793
        self.yaw = 0.0
        self._aplicar_base()
        mujoco.mj_forward(self.model, self.data)

        self.viewer = mujoco.viewer.launch_passive(self.model, self.data)

    def _aplicar_base(self) -> None:
        """Escribe x/y/z/yaw en qpos[0:7] (posición + cuaternión wxyz)."""
        self.data.qpos[0] = self.x
        self.data.qpos[1] = self.y
        self.data.qpos[2] = self.z
        self.data.qpos[3] = math.cos(self.yaw / 2.0)   # qw
        self.data.qpos[4] = 0.0                         # qx
        self.data.qpos[5] = 0.0                         # qy
        self.data.qpos[6] = math.sin(self.yaw / 2.0)   # qz

    def aplicar_cmd(self, vx: float, vy: float, yaw_rate: float, dt: float) -> None:
        """Integra el comando. vx/vy están en el marco del robot -> se rotan a world."""
        self.yaw += yaw_rate * dt
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        self.x += (vx * c - vy * s) * dt
        self.y += (vx * s + vy * c) * dt
        self._aplicar_base()
        mujoco.mj_forward(self.model, self.data)   # cinemático, no step dinámico

    def sync(self) -> bool:
        """Refresca la ventana. Devuelve False si el usuario la cerró."""
        if not self.viewer.is_running():
            return False
        self.viewer.sync()
        return True

    def cerrar(self) -> None:
        self.viewer.close()
