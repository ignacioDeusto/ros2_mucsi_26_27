"""Tests de signos_robot/geometria.py. Se ejecuta desde signos_robot/: python -m pytest test/test_geometria.py"""

import os
from math import atan2, cos, isclose, pi

import yaml

from signos_robot.geometria import (alturas, giro_coger, giro_dejar, girar_z, normalizar, objeto_cercano,
                                    posicion_hueco)

RUTA_MESA = os.path.join(os.path.dirname(__file__), "..", "..", "signos_bringup", "config", "mesa.yaml")


def cargar():
    with open(RUTA_MESA) as f:
        return yaml.safe_load(f)


def yaw(q):
    return 2 * atan2(q[2], q[3])


def test_giro_coger_cierra_perpendicular_a_la_letra_y_gira_poco():
    for theta in (0.0, 0.8, -0.5, 1.57, 3.0, -2.9):
        for cierre in (0.0, 1.0, -2.0, pi):
            giro = giro_coger(theta, cierre)
            assert -pi / 2 <= giro < pi / 2
            # Tras girar, la dirección de cierre es perpendicular a theta: cos(cierre nuevo - theta) = 0
            assert isclose(cos(cierre + giro - theta), 0.0, abs_tol=1e-9)


def test_giro_dejar_deja_la_letra_derecha():
    for theta in (0.0, 0.8, -0.5, 3.0):
        assert isclose(normalizar(theta + giro_dejar(theta, pi / 2) - pi / 2), 0.0, abs_tol=1e-9)


def test_girar_z_suma_giros():
    q = girar_z(girar_z((0.0, 0.0, 0.0, 1.0), 0.3), 0.5)
    assert isclose(yaw(q), 0.8, abs_tol=1e-9)
    # Pinza hacia abajo (180° alrededor de X): girar en Z no la inclina, la x y la y del cuaternión siguen siendo un giro de 180°
    abajo = girar_z((1.0, 0.0, 0.0, 0.0), 0.7)
    assert isclose(abajo[0] ** 2 + abajo[1] ** 2, 1.0, abs_tol=1e-9)


def test_huecos_en_fila_y_alcanzables():
    config = cargar()
    x0, y0 = posicion_hueco(config, 0)
    x5, y5 = posicion_hueco(config, 5)
    assert y0 == y5 and isclose(x5 - x0, 5 * config["palabra"]["separacion"])
    assert (x5 ** 2 + y5 ** 2) ** 0.5 < 0.40  # El UR3e llega cómodo hasta ~40 cm


def test_alturas_coger_en_la_bandeja_y_dejar_en_la_mesa():
    config = cargar()
    z_coger, z_dejar = alturas(config)
    punta_coger = z_coger - config["robot"]["longitud_pinza"]
    assert punta_coger > config["mesa"]["z"] + config["bandeja"]["grosor_base"]  # Los dedos no tocan el fondo
    assert punta_coger < config["mesa"]["z"] + config["fichas"]["tamano"][2]     # pero bajan hasta la ficha
    assert z_dejar - config["robot"]["longitud_pinza"] > config["mesa"]["z"]


def test_objeto_cercano():
    objetos = {"ficha_B_0": (-0.13, 0.20), "ficha_O_1": (-0.18, 0.26)}
    assert objeto_cercano(objetos, -0.132, 0.201) == "ficha_B_0"
    assert objeto_cercano(objetos, 0.0, 0.0) is None
    assert objeto_cercano({}, 0.0, 0.0) is None
