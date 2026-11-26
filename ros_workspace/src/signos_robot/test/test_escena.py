import os

import yaml

from signos_robot.escena import cajas_escena

RUTA_MESA = os.path.join(os.path.dirname(__file__), "..", "..", "signos_bringup", "config", "mesa.yaml")


def cargar():
    with open(RUTA_MESA) as f:
        return yaml.safe_load(f)


def test_mesa_bajo_la_base_y_bandeja_sobre_la_mesa():
    config = cargar()
    cajas = {c["id"]: c for c in cajas_escena(config)}
    mesa = cajas["mesa"]
    assert abs(mesa["centro"][2] + mesa["tamano"][2] / 2 - config["mesa"]["z"]) < 1e-9  # cara superior = z de la mesa
    for nombre in ("cerca", "lejos", "x_pos", "x_neg"):
        borde = cajas[f"bandeja_borde_{nombre}"]
        assert abs(borde["centro"][2] - borde["tamano"][2] / 2 - config["mesa"]["z"]) < 1e-9  # apoyado en la mesa


def test_fichas_dentro_de_la_bandeja_y_sobre_su_base():
    config = cargar()
    b = config["bandeja"]
    x_min = b["centro"][0] - b["ancho"] / 2 + b["grosor_bordes"]
    x_max = b["centro"][0] + b["ancho"] / 2 - b["grosor_bordes"]
    y_min = b["centro"][1] - b["fondo"] / 2 + b["grosor_bordes"]
    y_max = b["centro"][1] + b["fondo"] / 2 - b["grosor_bordes"]
    radio = max(config["fichas"]["tamano"][:2]) / 2 * 2 ** 0.5  # la ficha girada cabe en este círculo
    fichas = [c for c in cajas_escena(config) if c["id"].startswith("ficha_")]
    assert len(fichas) == len(config["fichas"]["simulacion"])
    for f in fichas:
        x, y, z = f["centro"]
        assert x_min + radio <= x <= x_max - radio and y_min + radio <= y <= y_max - radio, f["id"]
        assert abs(z - f["tamano"][2] / 2 - (config["mesa"]["z"] + b["grosor_base"])) < 1e-3


def test_bandeja_dentro_de_la_mesa():
    config = cargar()
    m, b = config["mesa"], config["bandeja"]
    assert -m["ancho"] / 2 <= b["centro"][0] - b["ancho"] / 2 and b["centro"][0] + b["ancho"] / 2 <= m["ancho"] / 2
    assert m["y_borde"] <= b["centro"][1] - b["fondo"] / 2 and b["centro"][1] + b["fondo"] / 2 <= m["y_borde"] + m["fondo"]


def test_sin_fichas():
    assert not [c for c in cajas_escena(cargar(), con_fichas=False) if c["id"].startswith("ficha_")]
