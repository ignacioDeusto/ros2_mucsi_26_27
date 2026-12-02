#!/usr/bin/python3
"""Compara el estado de la RG2 que publica rg2_driver (RTDE) con el que da la pinza por XML-RPC.

Uso (con el robot lanzado): python3 pruebas/leer_pinza.py
Si la anchura de /joint_states no cambia al abrir/cerrar y la de XML-RPC sí, la lectura RTDE del driver está congelada.
"""

from math import sin
from xmlrpc.client import ServerProxy

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool

IP_ROBOT = "10.172.21.205"


def main() -> None:
    rclpy.init()
    nodo = Node("leer_pinza")
    estado = {}

    def cb_articulaciones(msg: JointState) -> None:
        if "finger_joint" in msg.name:
            estado["angulo"] = msg.position[msg.name.index("finger_joint")]

    nodo.create_subscription(JointState, "/joint_states", cb_articulaciones, 10)
    nodo.create_subscription(Bool, "/rg2/grip_detected", lambda m: estado.update(agarre=m.data), 10)
    while rclpy.ok() and not {"angulo", "agarre"} <= estado.keys():
        rclpy.spin_once(nodo, timeout_sec=0.1)

    # Inversa de anchura_a_rad() de rg2_driver.gripper_state
    anchura_driver = 110.6835961023352 * sin(0.855211333 - estado["angulo"]) - 7.720897365417915
    pinza = ServerProxy(f"http://{IP_ROBOT}:41414/")
    print(f"Driver (RTDE):  anchura {anchura_driver:5.1f} mm  (finger_joint {estado['angulo']:.3f} rad)  "
          f"agarre {estado['agarre']}")
    print(f"Pinza (XML-RPC): anchura {pinza.rg_get_width(0):5.1f} mm  agarre {pinza.rg_get_grip_detected(0)}")

    nodo.destroy_node()
    rclpy.try_shutdown()


if __name__ == "__main__":
    main()
