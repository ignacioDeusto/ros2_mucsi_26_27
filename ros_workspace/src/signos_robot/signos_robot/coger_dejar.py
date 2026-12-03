"""Coger una ficha de la bandeja y dejarla derecha en un hueco de la palabra (C2).

ir_home(), coger(ficha) y dejar(hueco) devuelven True o False; el orquestador decide qué hacer.

    ros2 run signos_robot probar_coger_dejar                                  # B al hueco 0
    ros2 run signos_robot probar_coger_dejar --ros-args -p letra:=A -p hueco:=1
    ros2 run signos_robot probar_coger_dejar --ros-args -p simulacion:=false # robot real
"""

import os
import time
from math import atan2, sin

from geometry_msgs.msg import Pose
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, PlanningScene, PlanningSceneComponents
from moveit_msgs.srv import ApplyPlanningScene, GetPlanningScene
from sensor_msgs.msg import JointState
from shape_msgs.msg import SolidPrimitive

from signos_robot.geometria import (alturas, cierre_coger, cierre_dejar, girar_z, muneca, normalizar, objeto_cercano,
                                    posicion_hueco)

ESLABONES_PINZA = ["onrobot_rg2_base_link", "left_outer_knuckle", "left_inner_knuckle", "left_inner_finger",
                   "right_outer_knuckle", "right_inner_knuckle", "right_inner_finger"]


def _esperar(futuro):
    while not futuro.done():
        time.sleep(0.01)
    return futuro.result()


class CogerDejar:
    """Mueve el robot (un ControlRobot ya creado) para coger y dejar fichas."""

    def __init__(self, control, config: dict, comprobar_agarre: bool = True) -> None:
        self.control, self.config, self.comprobar_agarre = control, config, comprobar_agarre
        self.robot, self.pinza = config["robot"], config["pinza"]
        self.z_coger, self.z_dejar = alturas(config)
        self.cliente_escena = control.create_client(GetPlanningScene, "get_planning_scene")
        self.cliente_escena.wait_for_service()
        self.anchura_mm = None
        control.create_subscription(JointState, "/joint_states", self._leer_anchura, 10)
        self.cogida = None   # (theta, cierre de los dedos, id en MoveIt) de la ficha que lleva
        self.n_cogidas = 0

    # ------------------------------------------------------------------ lo que usa el orquestador
    def ir_home(self) -> bool:
        self.control.velocidad = self.robot["velocidad_general"]
        return self.control.mover_articulaciones(self.robot["home"])

    def coger(self, ficha: dict) -> bool:
        """Coge la ficha {letra, x, y, theta} y sube con ella. False si no la ha cogido."""
        log = self.control.get_logger()
        try:
            cierre = cierre_coger(ficha["theta"], self.config["palabra"]["theta"], self.robot["palabra"][0])
            giro = normalizar(cierre - self._direccion_cierre())
            encima = self._pose(self.control.pose_actual(), giro, ficha["x"], ficha["y"],
                                self.z_coger + self.robot["altura_aproximacion"])
            abajo = self._pose(encima, 0.0, ficha["x"], ficha["y"], self.z_coger)
            log.info(f"Cogiendo la {ficha['letra']} en x={ficha['x']:.3f} y={ficha['y']:.3f}")

            self.control.velocidad = self.robot["velocidad_general"]
            self.control.mover_pinza(self.pinza["anchura_abierta"], self.pinza["fuerza"])
            self._mover(encima, "ir encima de la ficha", lineal=False)
            self.control.velocidad = self.robot["velocidad_aproximacion"]
            self._mover(abajo, "bajar a la ficha")
            id_ficha = self._sujetar(ficha)
            self.control.mover_pinza(self.pinza["anchura_cerrada"], self.pinza["fuerza"])
            time.sleep(0.5)  # Esperar a que llegue la anchura de la pinza
            if self.comprobar_agarre and not self._hay_ficha():
                log.warning(f"La pinza se ha cerrado sin ficha ({self.anchura_mm:.1f} mm)")
                self.control.mover_pinza(self.pinza["anchura_abierta"], self.pinza["fuerza"])
                self._soltar(id_ficha)
                self._mover(encima, "subir")
                return False
            self._mover(encima, "subir con la ficha")
            self.control.velocidad = self.robot["velocidad_general"]
            self.cogida = (ficha["theta"], cierre, id_ficha)
            return True
        except RuntimeError as error:
            log.error(str(error))
            return False

    def dejar(self, hueco: int) -> bool:
        """Deja la ficha en el hueco con la letra derecha. False si algo falla."""
        log = self.control.get_logger()
        theta, cierre_al_coger, id_ficha = self.cogida
        x, y = posicion_hueco(self.config, hueco)
        try:
            log.info(f"Dejándola en el hueco {hueco}: x={x:.3f} y={y:.3f}")
            # Subir para no rozar la bandeja
            p = self.control.pose_actual()
            self._mover(self._pose(p, 0.0, p.position.x, p.position.y, self.z_coger + self.robot["altura_transporte"]),
                        "subir la ficha")
            # Ir encima de la palabra con la muñeca ya girada; desde ahí, solo líneas rectas sin girar
            articulaciones = list(self.robot["palabra"])
            cierre = cierre_dejar(theta, cierre_al_coger, self.config["palabra"]["theta"])
            articulaciones[5] = muneca(cierre, articulaciones[0])
            if not self.control.mover_articulaciones(articulaciones):
                raise RuntimeError("No se ha podido ir a la zona de la palabra")
            encima = self._pose(self.control.pose_actual(), 0.0, x, y, self.z_coger + self.robot["altura_aproximacion"])
            abajo = self._pose(encima, 0.0, x, y, self.z_dejar)
            self._mover(encima, "ir encima del hueco")
            self.control.velocidad = self.robot["velocidad_aproximacion"]
            self._mover(abajo, "bajar al hueco")
            self.control.mover_pinza(self.pinza["anchura_abierta"], self.pinza["fuerza"])
            self._soltar(id_ficha)
            self.cogida = None
            self._mover(encima, "subir")
            self.control.velocidad = self.robot["velocidad_general"]
            return True
        except RuntimeError as error:
            log.error(str(error))
            return False

    # ------------------------------------------------------------------ movimiento
    def _mover(self, pose, que: str, lineal: bool = True) -> None:
        ok = self.control.mover_trayectoria([pose]) if lineal else self.control.mover_a_pose(pose)
        if not ok:
            raise RuntimeError(f"No se ha podido {que} (¿fuera de alcance o choca con algo?)")

    @staticmethod
    def _pose(base, giro: float, x: float, y: float, z: float):
        """Pose en (x, y, z) con la orientación de `base` girada `giro` en Z."""
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = float(x), float(y), float(z)
        q = base.orientation
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w = girar_z(
            (q.x, q.y, q.z, q.w), giro)
        return pose

    def _direccion_cierre(self) -> float:
        """Dirección (rad, en XY) en la que se cierran los dedos."""
        import rclpy
        a, b = (self.control.tf_buffer.lookup_transform("world", dedo, rclpy.time.Time()).transform.translation
                for dedo in ("left_inner_finger", "right_inner_finger"))
        return atan2(b.y - a.y, b.x - a.x)

    # ------------------------------------------------------------------ pinza
    def _leer_anchura(self, msg: JointState) -> None:
        if "finger_joint" in msg.name:
            angulo = msg.position[msg.name.index("finger_joint")]
            # Inversa de anchura_a_rad() de rg2_driver
            self.anchura_mm = 110.6835961023352 * sin(0.855211333 - angulo) - 7.720897365417915

    def _hay_ficha(self) -> bool:
        """Con la ficha dentro, la pinza se para antes de cerrarse del todo."""
        return self.anchura_mm is not None and self.anchura_mm > self.pinza["anchura_cerrada"] + self.pinza["margen_agarre"]

    # ------------------------------------------------------------------ escena de MoveIt
    def _sujetar(self, ficha: dict) -> str:
        """Pega la ficha a la pinza en MoveIt (la de la escena o, si no hay, una caja nueva). Devuelve su id."""
        id_ficha = objeto_cercano(self._fichas_en_escena(), ficha["x"], ficha["y"])
        adjunto = AttachedCollisionObject(link_name=self.control.efector_final, touch_links=ESLABONES_PINZA)
        adjunto.object.operation = CollisionObject.ADD
        if id_ficha is None:
            self.n_cogidas += 1
            id_ficha = f"ficha_cogida_{self.n_cogidas}"
            ancho, largo, alto = self.config["fichas"]["tamano"]
            z = self.config["mesa"]["z"] + self.config["bandeja"]["grosor_base"] + alto / 2
            pose = self._pose(Pose(), ficha["theta"], ficha["x"], ficha["y"], z)
            adjunto.object.header.frame_id = "world"
            adjunto.object.primitives.append(SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[largo, ancho, alto]))
            adjunto.object.primitive_poses.append(pose)
        adjunto.object.id = id_ficha
        self._aplicar(adjunto)
        return id_ficha

    def _soltar(self, id_ficha: str) -> None:
        """Despega la ficha de la pinza; se queda donde está."""
        adjunto = AttachedCollisionObject(link_name=self.control.efector_final)
        adjunto.object.id, adjunto.object.operation = id_ficha, CollisionObject.REMOVE
        self._aplicar(adjunto)

    def _aplicar(self, adjunto: AttachedCollisionObject) -> None:
        escena = PlanningScene(is_diff=True)
        escena.robot_state.is_diff = True
        escena.robot_state.attached_collision_objects.append(adjunto)
        _esperar(self.control.scene_client.call_async(ApplyPlanningScene.Request(scene=escena)))

    def _fichas_en_escena(self) -> dict:
        """{id: (x, y)} de las fichas de la escena."""
        peticion = GetPlanningScene.Request()
        peticion.components.components = (PlanningSceneComponents.WORLD_OBJECT_NAMES
                                          | PlanningSceneComponents.WORLD_OBJECT_GEOMETRY)
        escena = _esperar(self.cliente_escena.call_async(peticion)).scene
        return {o.id: (o.pose.position.x + o.primitive_poses[0].position.x,
                       o.pose.position.y + o.primitive_poses[0].position.y)
                for o in escena.world.collision_objects if o.id.startswith("ficha") and o.primitive_poses}


def main() -> None:
    """Prueba: coge la ficha `letra` de mesa.yaml y la deja en `hueco`."""
    import rclpy
    import yaml
    from ament_index_python.packages import get_package_share_directory

    from signos_robot.control_robot import ControlRobot
    from signos_robot.escena import cajas_escena, escena_moveit

    rclpy.init()
    control = ControlRobot()
    defecto = os.path.join(get_package_share_directory("signos_bringup"), "config", "mesa.yaml")
    with open(control.declare_parameter("config", defecto).value) as f:
        config = yaml.safe_load(f)
    letra = control.declare_parameter("letra", "B").value
    hueco = control.declare_parameter("hueco", 0).value
    simulacion = control.declare_parameter("simulacion", True).value

    # Escena de nuevo: fichas en la bandeja y la pinza vacía
    escena = escena_moveit(cajas_escena(config))
    soltar = AttachedCollisionObject(link_name=control.efector_final)  # id vacío = todo
    soltar.object.operation = CollisionObject.REMOVE
    escena.robot_state.attached_collision_objects.append(soltar)
    _esperar(control.scene_client.call_async(ApplyPlanningScene.Request(scene=escena)))

    robot = CogerDejar(control, config, comprobar_agarre=not simulacion)
    ficha = next(f for f in config["fichas"]["simulacion"] if f["letra"] == letra)
    if robot.ir_home() and robot.coger(ficha) and robot.dejar(hueco) and robot.ir_home():
        control.get_logger().info("Prueba completada")
    else:
        control.get_logger().error("La prueba no se ha completado")
    control.ejecutor.shutdown()
    control.destroy_node()
    rclpy.try_shutdown()
