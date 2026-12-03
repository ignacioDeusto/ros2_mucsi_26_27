"""
Nodo falso de fichas: publica en /signos/fichas las fichas de ejemplo de mesa.yaml.

Sustituye a signos_fichas mientras el robot se desarrolla en simulación. Como hará el nodo de
visión, publica de forma continua una FichaArray con todas las fichas, con frame_id "world" y el
instante actual como stamp. Las fichas son las de fichas.simulacion en mesa.yaml, las mismas que
pone en MoveIt la escena de signos_robot. No sabe qué fichas ha cogido el robot: las sigue
publicando todas.

    ros2 run signos_bringup fichas_falsas
    ros2 run signos_bringup fichas_falsas --ros-args -p config:=/ruta/a/mesa.yaml
"""

import os

TOPIC = '/signos/fichas'
PERIODO_S = 0.5  # se publica 2 veces por segundo, como una cámara lenta


def fichas_de_config(config):
    """Devuelve las fichas de ejemplo de mesa.yaml como dicts {letra, x, y, theta, confianza}."""
    return [{'letra': str(f['letra']).upper(), 'x': float(f['x']), 'y': float(f['y']),
             'theta': float(f['theta']), 'confianza': 1.0}
            for f in config['fichas']['simulacion']]


def main():
    """Publica las fichas de mesa.yaml hasta que se pare el nodo."""
    import rclpy
    from rclpy.executors import ExternalShutdownException
    import yaml
    from ament_index_python.packages import get_package_share_directory
    from signos_interfaces.msg import Ficha, FichaArray

    rclpy.init()
    nodo = rclpy.create_node('fichas_falsas')
    defecto = os.path.join(get_package_share_directory('signos_bringup'), 'config', 'mesa.yaml')
    ruta = nodo.declare_parameter('config', defecto).value
    with open(ruta, encoding='utf-8') as f:
        fichas = [Ficha(**ficha) for ficha in fichas_de_config(yaml.safe_load(f))]
    publicador = nodo.create_publisher(FichaArray, TOPIC, 10)

    def publicar():
        mensaje = FichaArray(fichas=fichas)
        mensaje.header.stamp = nodo.get_clock().now().to_msg()
        mensaje.header.frame_id = 'world'
        publicador.publish(mensaje)

    nodo.create_timer(PERIODO_S, publicar)
    letras = ' '.join(f.letra for f in fichas)
    nodo.get_logger().info(f'Publicando {len(fichas)} fichas ({letras}) en {TOPIC}, de {ruta}')
    try:
        rclpy.spin(nodo)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        nodo.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
