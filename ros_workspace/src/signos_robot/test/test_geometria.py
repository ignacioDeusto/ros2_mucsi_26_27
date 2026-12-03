"""Tests de signos_robot/geometria.py. Se ejecuta desde signos_robot/: python -m pytest test/test_geometria.py"""

import os
from math import atan2, cos, isclose, pi

import yaml

from signos_robot.geometria import (alturas, cierre_coger, cierre_dejar, girar_z, muneca, normalizar, objeto_cercano,
                                    posicion_hueco)

RUTA_MESA = os.path.join(os.path.dirname(__file__), "..", "..", "signos_bringup", "config", "mesa.yaml")


def cargar():
    with open(RUTA_MESA) as f:
        return yaml.safe_load(f)


def yaw(q):
    return 2 * atan2(q[2], q[3])


def test_cierre_coger_perpendicular_a_la_letra_y_muneca_lejos_de_pi_al_dejar():
    for theta in (0.0, 0.8, -0.5, 1.57, 3.0, -2.9):
        for base in (-1.55, 0.0, 1.0):
            cierre = cierre_coger(theta, pi / 2, base)
            assert isclose(cos(cierre - theta), 0.0, abs_tol=1e-9)  # Perpendicular a la letra
            assert abs(muneca(cierre_dejar(theta, cierre, pi / 2), base)) <= pi / 2 + 1e-9


def test_cierre_dejar_deja_la_letra_derecha():
    # La ficha gira lo mismo que los dedos
    for theta, cierre in ((0.0, pi / 2), (0.8, 0.8 - pi / 2), (-0.5, 1.07)):
        giro_dedos = cierre_dejar(theta, cierre, pi / 2) - cierre
        assert isclose(normalizar(giro_dedos - (pi / 2 - theta)), 0.0, abs_tol=1e-9)


def test_muneca_medida_en_simulacion():
    # Medido en la postura palabra (base -1.55)
    assert isclose(muneca(0.02, -1.55), 0.0, abs_tol=0.01)
    assert isclose(muneca(-1.55, -1.55), 1.57, abs_tol=0.01)


def test_girar_z_suma_giros():
    q = girar_z(girar_z((0.0, 0.0, 0.0, 1.0), 0.3), 0.5)
    assert isclose(yaw(q), 0.8, abs_tol=1e-9)
    # Pinza hacia abajo: girar en Z no la inclina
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
