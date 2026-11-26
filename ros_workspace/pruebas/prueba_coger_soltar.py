#!/usr/bin/python3
"""Prueba controlada de coger y soltar una ficha con el robot y la pinza RG2.

1. Abre la pinza y lleva el robot a una postura con la pinza mirando hacia abajo.
2. Espera a que pulses Enter: coloca la ficha justo debajo de la pinza.
3. Baja, cierra la pinza, comprueba el agarre y sube.
4. Gira la muñeca, se desplaza DESPLAZAMIENTO_M, baja, suelta la ficha y vuelve.

Uso (con la simulación o el robot ya lanzados, en otra terminal):
    cd /home/laboratorio/ros_workspace && source install/setup.bash
    python3 pruebas/prueba_coger_soltar.py --sim       # simulación (no comprueba el agarre)
    python3 pruebas/prueba_coger_soltar.py --en-aire   # robot real, ensayo 5 cm por encima de la mesa
    python3 pruebas/prueba_coger_soltar.py             # robot real, coge la ficha de verdad
"""

import argparse
import copy
import time
from math import pi, sin

import rclpy
from geometry_msgs.msg import Pose
from sensor_msgs.msg import JointState

import control_robot
from control_robot import ControlRobot

# Postura articular con la pinza vertical hacia abajo, delante del robot (rad, base -> muñeca)
POSTURA_INICIAL = [0.0, -pi / 2, -pi / 2, -pi / 2, pi / 2, 0.0]

# --- Medidas a calibrar en el laboratorio ---
# Altura de la mesa en el marco world (la base del robot está en z=0). Si la pinza se cierra X mm por encima de la
# ficha, la mesa está más baja: restar X/1000 (p. ej. -0.015). El suelo de colisión de MoveIt se mueve con ella.
Z_MESA_M = -0.012
# Desde wrist_3_link (brida) hasta la punta de los dedos con la pinza cerrada sobre la ficha (18 mm), medido en el
# modelo: 0.233 m. Los dedos de la RG2 bajan al cerrarse (abierta a 40 mm: 0.229 m), así que se baja con la pinza
# abierta y la punta queda ALTURA_AGARRE_M sobre la mesa al cerrar. Comprobar en el robot real.
LONGITUD_PINZA_M = 0.233
ALTURA_AGARRE_M = 0.0015    # Altura de la punta de los dedos sobre la mesa al cerrar (ficha de 5 mm)
ALTURA_APROXIMACION_M = 0.05  # Cuánto por encima de la ficha se para antes de bajar despacio
DESPLAZAMIENTO_M = (0.0, 0.10)  # (x, y) en world desde donde coge hasta donde suelta
GIRO_MUNECA_RAD = pi / 2    # Giro de la ficha entre coger y soltar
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


def mover_lineal(control: ControlRobot, pose, nombre: str) -> None:
    if not control.mover_trayectoria([pose]):
        raise RuntimeError(f"No se ha podido {nombre} (¿fuera de alcance o choca con la mesa?)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sim", action="store_true", help="simulación: no comprueba el agarre")
    parser.add_argument("--en-aire", action="store_true", help=f"todo {EN_AIRE_M * 100:.0f} cm más alto (ensayo)")
    args = parser.parse_args()

    rclpy.init()
    control = ControlRobot()
    suelo = Pose()  # Sustituye al suelo que añade ControlRobot (cara superior en z=0) por uno a la altura real
    suelo.position.z = Z_MESA_M - 0.025
    suelo.orientation.w = 1.0
    control.añadir_caja_a_escena_de_planificacion(suelo, "suelo", (2, 2, 0.05))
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

        input("Coloca la ficha justo debajo de la pinza y pulsa Enter...")

        z_agarre = Z_MESA_M + ALTURA_AGARRE_M + LONGITUD_PINZA_M + (EN_AIRE_M if args.en_aire else 0.0)
        encima = control.pose_actual()
        encima.position.z = z_agarre + ALTURA_APROXIMACION_M
        abajo = copy.deepcopy(encima)
        abajo.position.z = z_agarre
        control.get_logger().info(f"Cogiendo en x={abajo.position.x:.3f} y={abajo.position.y:.3f} z={z_agarre:.3f}")

        # Coger
        mover_lineal(control, encima, "ir encima de la ficha")
        velocidad(VELOCIDAD_APROXIMACION)
        mover_lineal(control, abajo, "bajar a la ficha")
        control.mover_pinza(ANCHURA_CERRADA_MM, FUERZA_N)
        time.sleep(0.5)  # Que llegue el estado de la pinza
        # Si la ficha está entre los dedos, la pinza se para antes de llegar a ANCHURA_CERRADA_MM.
        # No se usa rg2/grip_detected: en el robot real no se activa con esta ficha.
        anchura = pinza["anchura_mm"]
        control.get_logger().info(f"Pinza cerrada a {anchura:.1f} mm")
        if not args.sim and not args.en_aire and anchura < ANCHURA_CERRADA_MM + MARGEN_AGARRE_MM:
            control.mover_pinza(ANCHURA_ABIERTA_MM, FUERZA_N)
            mover_lineal(control, encima, "subir")
            raise RuntimeError("La pinza se ha cerrado sin ficha: revisa Z_MESA_M / la posición de la ficha")
        mover_lineal(control, encima, "subir con la ficha")
        velocidad(VELOCIDAD_GENERAL)

        # Girar la muñeca y llevarla encima del destino
        articulaciones = control.articulaciones_actuales()
        articulaciones[5] += GIRO_MUNECA_RAD
        if not control.mover_articulaciones(articulaciones):
            raise RuntimeError("No se ha podido girar la muñeca")
        destino_encima = control.pose_actual()
        destino_encima.position.x += DESPLAZAMIENTO_M[0]
        destino_encima.position.y += DESPLAZAMIENTO_M[1]
        destino_abajo = copy.deepcopy(destino_encima)
        destino_abajo.position.z = z_agarre + 0.001  # 1 mm más alto para no aplastarla al soltar
        mover_lineal(control, destino_encima, "ir encima del destino")

        # Soltar
        velocidad(VELOCIDAD_APROXIMACION)
        mover_lineal(control, destino_abajo, "bajar al destino")
        control.mover_pinza(ANCHURA_ABIERTA_MM, FUERZA_N)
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
