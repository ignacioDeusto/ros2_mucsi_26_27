import rclpy
from rclpy.node import Node

from signos_interfaces.msg import PalabraEnCurso

class NodoGestos(Node):

    def __init__(self):
        super().__init__('nodo_gestos')

        # Publicador de palabras reconocidas.
        self.publicador = self.create_publisher(
            PalabraEnCurso,
            '/signos/palabra',
            10
        )

        # Simulamos el reconocimiento de una palabra.
        self.palabra = 'BOLA'
        self.indice = 0

        # Publicamos una letra cada segundo.
        self.temporizador = self.create_timer(
            1.0,
            self.publicar_palabra
        )

    def publicar_palabra(self):
        if self.indice >= len(self.palabra):
            self.temporizador.cancel()
            return

        self.indice += 1

        mensaje = PalabraEnCurso()
        mensaje.texto = self.palabra[:self.indice]
        mensaje.terminada = self.indice == len(self.palabra)

        self.publicador.publish(mensaje)

        self.get_logger().info(
            f'Palabra: {mensaje.texto}, '
            f'Terminada: {mensaje.terminada}'
        )


def main(args=None):
    rclpy.init(args=args)
    nodo = NodoGestos()

    try:
        rclpy.spin(nodo)
    except KeyboardInterrupt:
        pass
    finally:
        nodo.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
