#!/usr/bin/python3
"""Prueba de coger una ficha de la bandeja y dejarla, derecha, en un hueco de la zona de la palabra.

Las posiciones salen de signos_bringup/config/mesa.yaml (la ficha, de fichas.simulacion).
1. Carga la escena (mesa, bandeja y fichas) y lleva el robot a la postura inicial, con la pinza hacia abajo.
2. Va encima de la ficha, con la pinza girada para cerrar sobre su lado de 18 mm.
   En el robot real espera a que pulses Enter: coloca la ficha justo debajo de la pinza.
3. Baja, cierra la pinza, comprueba el agarre (solo en el robot real) y sube con la ficha.
4. La lleva al hueco, girada para quedar derecha, la deja y vuelve a la postura inicial.

Uso (con la simulación o el robot ya lanzados, en otra terminal):
    cd /home/laboratorio/ros_workspace && source install/setup.bash
    python3 pruebas/prueba_coger_soltar.py --sim                 # simulación
    python3 pruebas/prueba_coger_soltar.py --sim --letra A --hueco 2
    python3 pruebas/prueba_coger_soltar.py --en-aire             # robot real, ensayo 5 cm por encima
    python3 pruebas/prueba_coger_soltar.py                       # robot real, coge la ficha de verdad
"""

import argparse
import copy
import os
import time
from math import atan2, cos, pi, sin

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Pose
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, PlanningScene
from moveit_msgs.srv import ApplyPlanningScene
from sensor_msgs.msg import JointState
from signos_robot.escena import cajas_escena, escena_moveit

import control_robot
from control_robot import ControlRobot

# Postura articular con la pinza vertical hacia abajo (rad, base -> muñeca)
POSTURA_INICIAL = [0.0, -pi / 2, -pi / 2, -pi / 2, pi / 2, 0.0]
ESLABONES_PINZA = ["onrobot_rg2_base_link", "left_outer_knuckle", "left_inner_knuckle", "left_inner_finger",
                   "right_outer_knuckle", "right_inner_knuckle", "right_inner_finger"]

# --- Medidas a calibrar en el laboratorio (las de la mesa están en mesa.yaml) ---
# Desde wrist_3_link (brida) hasta la punta de los dedos con la pinza cerrada sobre la ficha (18 mm), medido en el
# modelo: 0.233 m. Comprobar en el robot real.
LONGITUD_PINZA_M = 0.233
ALTURA_AGARRE_M = 0.0015    # Altura de la punta de los dedos sobre la superficie al cerrar (ficha de 5 mm)
ALTURA_APROXIMACION_M = 0.05  # Cuánto por encima se para antes de bajar despacio
EN_AIRE_M = 0.05            # Margen extra en --en-aire

# --- Pinza (mm y N) ---
ANCHURA_ABIERTA_MM = 40.0   # La ficha mide 18 x 20 mm
ANCHURA_CERRADA_MM = 10.0   # Menor que la ficha, para que apriete
FUERZA_N = 20.0
MARGEN_AGARRE_MM = 4.0      # Hay ficha si la pinza se queda al menos esto por encima de ANCHURA_CERRADA_MM

# --- Velocidades (fracción de la máxima del robot) ---
VELOCIDAD_GENERAL = 0.1
VELOCIDAD_APROXIMACION = 0.03


def velocidad(factor: float) -> None:
    # ponytail: ControlRobot lee el factor de una global del módulo; cambiarlo así basta para la prueba
    control_robot.FACTOR_ESCALA = factor


def normalizar(angulo: float, periodo: float) -> float:
    """Lleva el ángulo a [-periodo/2, periodo/2)."""
    return (angulo + periodo / 2) % periodo - periodo / 2


def girar_z(pose: Pose, angulo: float) -> Pose:
    """Copia de la pose con la orientación girada `angulo` alrededor del eje Z de world."""
    nueva = copy.deepcopy(pose)
    q, s, c = pose.orientation, sin(angulo / 2), cos(angulo / 2)
    nueva.orientation.x = c * q.x - s * q.y
    nueva.orientation.y = c * q.y + s * q.x
    nueva.orientation.z = c * q.z + s * q.w
    nueva.orientation.w = c * q.w - s * q.z
    return nueva


def mover_lineal(control: ControlRobot, pose, nombre: str) -> None:
    if not control.mover_trayectoria([pose]):
        raise RuntimeError(f"No se ha podido {nombre} (¿fuera de alcance o choca con algo?)")


def mover(control: ControlRobot, pose, nombre: str) -> None:
    if not control.mover_a_pose(pose):
        raise RuntimeError(f"No se ha podido {nombre} (¿fuera de alcance o choca con algo?)")


def aplicar_escena(control: ControlRobot, escena: PlanningScene) -> None:
    escena.is_diff = escena.robot_state.is_diff = True
    futuro = control.scene_client.call_async(ApplyPlanningScene.Request(scene=escena))
    while not futuro.done():
        time.sleep(0.01)


def cargar_escena(control: ControlRobot, config: dict) -> None:
    escena = escena_moveit(cajas_escena(config))
    # Suelta lo que haya quedado pegado a la pinza de una ejecución anterior (id vacío = todo); las ADD de la
    # escena vuelven a dejar las fichas en su sitio
    soltar = AttachedCollisionObject(link_name=control.efector_final)
    soltar.object.operation = CollisionObject.REMOVE
    escena.robot_state.attached_collision_objects.append(soltar)
    # El suelo que añade ControlRobot (cara superior en z=0) está por encima de la mesa: se quita
    escena.world.collision_objects.append(CollisionObject(id="suelo", operation=CollisionObject.REMOVE))
    aplicar_escena(control, escena)


def sujetar_ficha(control: ControlRobot, id_ficha: str, sujetar: bool) -> None:
    """Pega la ficha a la pinza en MoveIt (o la suelta, y vuelve a la escena donde esté)."""
    adjunto = AttachedCollisionObject(link_name=control.efector_final, touch_links=ESLABONES_PINZA)
    adjunto.object.id = id_ficha
    adjunto.object.operation = CollisionObject.ADD if sujetar else CollisionObject.REMOVE
    escena = PlanningScene()
    escena.robot_state.attached_collision_objects.append(adjunto)
    aplicar_escena(control, escena)


def direccion_cierre(control: ControlRobot) -> float:
    """Ángulo en el plano XY de world de la línea por la que se cierran los dedos."""
    a, b = (control.tf_buffer.lookup_transform("world", dedo, rclpy.time.Time()).transform.translation
            for dedo in ("left_inner_finger", "right_inner_finger"))
    return atan2(b.y - a.y, b.x - a.x)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sim", action="store_true", help="simulación: no espera a la ficha ni comprueba el agarre")
    parser.add_argument("--en-aire", action="store_true", help=f"todo {EN_AIRE_M * 100:.0f} cm más alto (ensayo)")
    parser.add_argument("--letra", default="B", help="ficha de fichas.simulacion de mesa.yaml (por defecto B)")
    parser.add_argument("--hueco", type=int, default=0, help="hueco de la palabra donde dejarla (0..5)")
    args = parser.parse_args()

    with open(os.path.join(get_package_share_directory("signos_bringup"), "config", "mesa.yaml")) as f:
        config = yaml.safe_load(f)
    indice, ficha = next((i, f) for i, f in enumerate(config["fichas"]["simulacion"]) if f["letra"] == args.letra)
    id_ficha = f"ficha_{ficha['letra']}_{indice}"  # El mismo id que le da escena.py
    palabra, z_mesa = config["palabra"], config["mesa"]["z"]
    extra = EN_AIRE_M if args.en_aire else 0.0
    z_coger = z_mesa + config["bandeja"]["grosor_base"] + ALTURA_AGARRE_M + LONGITUD_PINZA_M + extra
    z_dejar = z_mesa + ALTURA_AGARRE_M + LONGITUD_PINZA_M + extra + 0.001  # 1 mm más alto para no aplastarla

    rclpy.init()
    control = ControlRobot()
    cargar_escena(control, config)
    pinza = {"anchura_mm": None}

    def leer_anchura(msg: JointState) -> None:
        if "finger_joint" in msg.name:
            angulo = msg.position[msg.name.index("finger_joint")]
            # Inversa de anchura_a_rad() de rg2_driver.gripper_state
            pinza["anchura_mm"] = 110.6835961023352 * sin(0.855211333 - angulo) - 7.720897365417915

    control.create_subscription(JointState, "/joint_states", leer_anchura, 10)

    try:
        velocidad(VELOCIDAD_GENERAL)
        control.mover_pinza(ANCHURA_ABIERTA_MM, FUERZA_N)
        if not control.mover_articulaciones(POSTURA_INICIAL):
            raise RuntimeError("No se ha podido ir a la postura inicial")
        inicial = control.pose_actual()

        # Coger: los dedos se cierran perpendiculares a theta (sobre el lado de 18 mm). La pinza es simétrica,
        # así que basta girar como mucho ±90°.
        giro = normalizar(ficha["theta"] + pi / 2 - direccion_cierre(control), pi)
        encima = girar_z(inicial, giro)
        encima.position.x, encima.position.y, encima.position.z = ficha["x"], ficha["y"], z_coger + ALTURA_APROXIMACION_M
        abajo = copy.deepcopy(encima)
        abajo.position.z = z_coger
        control.get_logger().info(f"Cogiendo {id_ficha} en x={ficha['x']:.3f} y={ficha['y']:.3f} z={z_coger:.3f}")
        mover(control, encima, "ir encima de la ficha")
        if not args.sim:
            input("Coloca la ficha justo debajo de la pinza y pulsa Enter...")

        velocidad(VELOCIDAD_APROXIMACION)
        mover_lineal(control, abajo, "bajar a la ficha")
        sujetar_ficha(control, id_ficha, True)
        control.mover_pinza(ANCHURA_CERRADA_MM, FUERZA_N)
        time.sleep(0.5)  # Que llegue el estado de la pinza
        # Si la ficha está entre los dedos, la pinza se para antes de llegar a ANCHURA_CERRADA_MM.
        # No se usa rg2/grip_detected: en el robot real no se activa con esta ficha.
        anchura = pinza["anchura_mm"]
        control.get_logger().info(f"Pinza cerrada a {anchura:.1f} mm")
        if not args.sim and not args.en_aire and anchura < ANCHURA_CERRADA_MM + MARGEN_AGARRE_MM:
            control.mover_pinza(ANCHURA_ABIERTA_MM, FUERZA_N)
            sujetar_ficha(control, id_ficha, False)
            mover_lineal(control, encima, "subir")
            raise RuntimeError("La pinza se ha cerrado sin ficha: revisa la altura de la mesa / la posición de la ficha")
        mover_lineal(control, encima, "subir con la ficha")
        velocidad(VELOCIDAD_GENERAL)

        # Dejar: girando lo mismo que tiene que girar la ficha para quedar derecha
        x_hueco = palabra["hueco_0"][0] + args.hueco * palabra["separacion"]
        destino_encima = girar_z(encima, normalizar(palabra["theta"] - ficha["theta"], 2 * pi))
        destino_encima.position.x, destino_encima.position.y = x_hueco, palabra["hueco_0"][1]
        destino_abajo = copy.deepcopy(destino_encima)
        destino_abajo.position.z = z_dejar
        control.get_logger().info(f"Dejándola en el hueco {args.hueco}: x={x_hueco:.3f} y={palabra['hueco_0'][1]:.3f}")
        mover_lineal(control, destino_encima, "ir encima del hueco")
        velocidad(VELOCIDAD_APROXIMACION)
        mover_lineal(control, destino_abajo, "bajar al hueco")
        control.mover_pinza(ANCHURA_ABIERTA_MM, FUERZA_N)
        sujetar_ficha(control, id_ficha, False)
        mover_lineal(control, destino_encima, "subir")
        velocidad(VELOCIDAD_GENERAL)
        control.mover_articulaciones(POSTURA_INICIAL)
        control.get_logger().info("Prueba completada")
    except RuntimeError as error:
        control.get_logger().error(str(error))
    finally:
        control.ejecutor.shutdown()
        control.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
