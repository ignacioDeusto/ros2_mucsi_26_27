"""Escena de colisión de MoveIt: mesa, bandeja con bordes y fichas, a partir de signos_bringup/config/mesa.yaml.

    ros2 run signos_robot escena                                  # usa el mesa.yaml instalado
    ros2 run signos_robot escena --ros-args -p fichas:=false      # sin las fichas de ejemplo (robot real)
"""

import os
from math import cos, sin

import yaml

HUECO_FICHA_M = 0.0005


def cajas_escena(config: dict, con_fichas: bool = True) -> list:
    """Devuelve las cajas de la escena como dicts {id, centro (x, y, z), tamano (x, y, z), yaw}. Sin ROS."""
    mesa, bandeja = config["mesa"], config["bandeja"]
    z_mesa = mesa["z"]
    cajas = [{
        "id": "mesa",
        "centro": (0.0, mesa["y_borde"] + mesa["fondo"] / 2, z_mesa - mesa["grosor"] / 2),
        "tamano": (mesa["ancho"], mesa["fondo"], mesa["grosor"]),
        "yaw": 0.0,
    }]

    bx, by = bandeja["centro"]
    ancho, fondo, g = bandeja["ancho"], bandeja["fondo"], bandeja["grosor_bordes"]
    h = bandeja["altura_bordes"]
    cajas.append({"id": "bandeja_base", "centro": (bx, by, z_mesa + bandeja["grosor_base"] / 2),
                  "tamano": (ancho, fondo, bandeja["grosor_base"]), "yaw": 0.0})
    for nombre, dx, dy, tamano in [
        ("cerca", 0.0, -(fondo / 2 - g / 2), (ancho, g, h)),  # El borde más cercano al robot
        ("lejos", 0.0, fondo / 2 - g / 2, (ancho, g, h)),
        ("x_pos", ancho / 2 - g / 2, 0.0, (g, fondo, h)),
        ("x_neg", -(ancho / 2 - g / 2), 0.0, (g, fondo, h)),
    ]:
        cajas.append({"id": f"bandeja_borde_{nombre}", "centro": (bx + dx, by + dy, z_mesa + h / 2),
                      "tamano": tamano, "yaw": 0.0})

    if con_fichas:
        ancho_f, largo_f, alto_f = config["fichas"]["tamano"]
        # HUECO_FICHA_M por encima de la base: si se tocan, MoveIt lo cuenta como choque y no deja levantarla
        z_ficha = z_mesa + bandeja["grosor_base"] + HUECO_FICHA_M + alto_f / 2
        for i, ficha in enumerate(config["fichas"]["simulacion"]):
            # theta apunta hacia la parte de arriba de la letra: ese es el eje largo de la ficha
            cajas.append({"id": f"ficha_{ficha['letra']}_{i}", "centro": (ficha["x"], ficha["y"], z_ficha),
                          "tamano": (largo_f, ancho_f, alto_f), "yaw": ficha["theta"]})
    return cajas


# Colores en RViz (r, g, b, a) según el principio del id
COLORES = {"mesa": (0.75, 0.75, 0.72, 1.0), "bandeja": (0.15, 0.15, 0.18, 1.0), "ficha": (0.95, 0.75, 0.35, 1.0)}


def escena_moveit(cajas: list):
    """PlanningScene (diff) que añade las cajas a MoveIt, con sus colores."""
    from geometry_msgs.msg import Pose
    from moveit_msgs.msg import CollisionObject, ObjectColor, PlanningScene
    from shape_msgs.msg import SolidPrimitive
    from std_msgs.msg import ColorRGBA

    escena = PlanningScene(is_diff=True)
    escena.robot_state.is_diff = True
    for caja in cajas:
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = (float(v) for v in caja["centro"])
        pose.orientation.z, pose.orientation.w = sin(caja["yaw"] / 2), cos(caja["yaw"] / 2)
        objeto = CollisionObject(id=caja["id"], operation=CollisionObject.ADD)
        objeto.header.frame_id = "world"
        objeto.primitives.append(SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[float(v) for v in caja["tamano"]]))
        objeto.primitive_poses.append(pose)
        escena.world.collision_objects.append(objeto)
        r, g, b, a = COLORES[caja["id"].split("_")[0]]
        escena.object_colors.append(ObjectColor(id=caja["id"], color=ColorRGBA(r=r, g=g, b=b, a=a)))
    return escena


def main() -> None:
    import rclpy
    from ament_index_python.packages import get_package_share_directory
    from moveit_msgs.srv import ApplyPlanningScene

    rclpy.init()
    nodo = rclpy.create_node("escena")
    defecto = os.path.join(get_package_share_directory("signos_bringup"), "config", "mesa.yaml")
    ruta = nodo.declare_parameter("config", defecto).value
    con_fichas = nodo.declare_parameter("fichas", True).value
    with open(ruta) as f:
        cajas = cajas_escena(yaml.safe_load(f), con_fichas)
    escena = escena_moveit(cajas)

    cliente = nodo.create_client(ApplyPlanningScene, "apply_planning_scene")
    nodo.get_logger().info("Esperando a MoveIt (apply_planning_scene)...")
    cliente.wait_for_service()
    futuro = cliente.call_async(ApplyPlanningScene.Request(scene=escena))
    rclpy.spin_until_future_complete(nodo, futuro)
    if futuro.result() and futuro.result().success:
        nodo.get_logger().info(f"Escena añadida: {len(cajas)} objetos ({ruta})")
    else:
        nodo.get_logger().error("MoveIt no ha aceptado la escena")
    nodo.destroy_node()
    rclpy.try_shutdown()


if __name__ == "__main__":
    main()
