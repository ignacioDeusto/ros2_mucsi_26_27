"""Tests de fichas_falsas.py con el mesa.yaml del paquete."""

import os

from signos_bringup.fichas_falsas import fichas_de_config
import yaml

MESA = os.path.join(os.path.dirname(__file__), '..', 'config', 'mesa.yaml')


def cargar_mesa():
    """Lee el mesa.yaml del paquete."""
    with open(MESA, encoding='utf-8') as f:
        return yaml.safe_load(f)


def test_fichas_de_mesa_yaml():
    config = cargar_mesa()
    simulacion = config['fichas']['simulacion']
    fichas = fichas_de_config(config)
    assert [f['letra'] for f in fichas] == [f['letra'] for f in simulacion]
    for ficha, original in zip(fichas, simulacion):
        for campo in ('x', 'y', 'theta'):
            assert ficha[campo] == original[campo]
        assert ficha['confianza'] == 1.0


def test_letra_en_mayusculas_y_numeros_como_float():
    # Ficha.msg pide la letra en mayúsculas y float64: un 0 entero en el yaml no debe romper nada
    config = {'fichas': {'simulacion': [{'letra': 'b', 'x': 0, 'y': 1, 'theta': 2}]}}
    ficha = fichas_de_config(config)[0]
    assert ficha == {'letra': 'B', 'x': 0.0, 'y': 1.0, 'theta': 2.0, 'confianza': 1.0}
    assert all(isinstance(ficha[campo], float) for campo in ('x', 'y', 'theta', 'confianza'))


def test_fichas_de_ejemplo_dentro_de_la_bandeja():
    # Si una ficha de ejemplo cae fuera de la bandeja, el robot iría a buscarla donde no hay nada
    config = cargar_mesa()
    bandeja = config['bandeja']
    for ficha in fichas_de_config(config):
        assert abs(ficha['x'] - bandeja['centro'][0]) < bandeja['ancho'] / 2
        assert abs(ficha['y'] - bandeja['centro'][1]) < bandeja['fondo'] / 2
