from unittest.mock import Mock
import rclpy
from signos_gestos.nodo_gestos import NodoGestos


def test_publicacion_palabra():
    rclpy.init()
    nodo = None

    try:
        nodo = NodoGestos()

        # Sustituimos el publicador por uno simulado.
        nodo.publicador = Mock()

        # Simulamos cuatro detecciones.
        for _ in range(4):
            nodo.publicar_palabra()

        # Recuperamos los mensajes enviados.
        mensajes = [
            llamada.args[0]
            for llamada in nodo.publicador.publish.call_args_list
        ]

        # Comprobamos la construcción de la palabra.
        assert [m.texto for m in mensajes] == [
            'B', 'BO', 'BOL', 'BOLA'
        ]

        # Solo el último mensaje indica el final.
        assert [m.terminada for m in mensajes] == [
            False, False, False, True
        ]

    finally:
        if nodo is not None:
            nodo.destroy_node()
        rclpy.try_shutdown()