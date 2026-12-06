"""Tests de signos_robot/nodo_orquestador.py (R1) · Responsable: Keltse.

bucle() se prueba sin ROS ni MoveIt: un robot falso apunta qué le mandan hacer y un reloj falso
hace de tiempo. Lo que en el nodo llega por los topics (palabra y fichas) se mete aquí a mano,
desde esperar(), que es cuando el nodo de verdad deja pasar los callbacks.

Se ejecuta desde la carpeta signos_robot/ con:  python -m pytest test/test_nodo_orquestador.py
"""
import threading
from types import SimpleNamespace

from signos_robot.nodo_orquestador import (bucle, config_orquestador, controlador_activo,
                                           fichas_de_mensaje)
from signos_robot.orquestador import Estado, Orquestador

# Las fichas de ejemplo de mesa.yaml (fichas.simulacion)
BANDEJA = [{'letra': 'B', 'x': -0.13, 'y': 0.20, 'theta': 0.0, 'confianza': 1.0},
           {'letra': 'O', 'x': -0.18, 'y': 0.26, 'theta': 0.8, 'confianza': 1.0},
           {'letra': 'L', 'x': -0.23, 'y': 0.21, 'theta': -0.5, 'confianza': 1.0},
           {'letra': 'A', 'x': -0.21, 'y': 0.31, 'theta': 1.57, 'confianza': 1.0}]


class RobotFalso:
    """Apunta cada orden. `fallos` dice qué órdenes fallan: {'coger': 2} = las 2 primeras."""

    def __init__(self, fallos=None):
        self.ordenes, self.fallos = [], dict(fallos or {})

    def _hacer(self, orden, detalle=''):
        self.ordenes.append(f'{orden} {detalle}'.strip())
        if self.fallos.get(orden, 0) > 0:
            self.fallos[orden] -= 1
            return False
        return True

    def ir_home(self):
        return self._hacer('home')

    def coger(self, ficha):
        return self._hacer('coger', ficha['letra'])

    def dejar(self, hueco):
        return self._hacer('dejar', hueco)


def ejecutar(orq, robot, palabras, fichas=BANDEJA):
    """Corre bucle() con un reloj falso. `palabras`: lista de (texto, terminada) que van llegando,
    una cada vez que el robot espera la palabra. Las fichas llegan cada vez que espera."""
    reloj = {'t': 0.0}
    pendientes = list(palabras)
    log = []

    def esperar(segundos):
        reloj['t'] += segundos
        if orq.estado == Estado.ESPERA_PALABRA and pendientes:
            orq.palabra(*pendientes.pop(0))            # llega /signos/palabra
        orq.fichas(fichas, stamp=reloj['t'])           # llega /signos/fichas (imagen de ahora)
        if reloj['t'] > 1000:
            raise RuntimeError('el bucle no termina')

    def ahora():
        reloj['t'] += 0.001
        return reloj['t']

    final = bucle(orq, robot, threading.Lock(), ahora, esperar, 5.0, log.append)
    return final, log


def test_bola_completa():
    robot = RobotFalso()
    final, log = ejecutar(Orquestador(n_huecos=5), robot, [('BOLA', True)])
    assert final == Estado.FIN
    assert robot.ordenes == ['home',
                             'coger B', 'dejar 0', 'home', 'coger O', 'dejar 1', 'home',
                             'coger L', 'dejar 2', 'home', 'coger A', 'dejar 3', 'home']
    assert log[-1] == 'Palabra «BOLA» colocada'


def test_espera_a_la_palabra_terminada_aunque_se_borren_letras():
    """Como llega de gestos con el control por la cara: se deletrea, se borra la A y se termina."""
    robot = RobotFalso()
    palabras = [('B', False), ('BA', False), ('B', False), ('BO', False), ('BO', True)]
    final, log = ejecutar(Orquestador(), robot, palabras)
    assert final == Estado.FIN
    assert robot.ordenes == ['home', 'coger B', 'dejar 0', 'home', 'coger O', 'dejar 1', 'home']
    assert 'Espero a que la palabra esté terminada' in log


def test_reintenta_coger_y_lo_dice_en_el_log():
    robot = RobotFalso(fallos={'coger': 1})
    final, log = ejecutar(Orquestador(max_intentos=3), robot, [('B', True)])
    assert final == Estado.FIN
    assert robot.ordenes[:3] == ['home', 'coger B', 'coger B']
    assert 'No la he cogido: lo vuelvo a intentar' in log
    assert 'Cojo la B (intento 2 de 3)' in log


def test_sin_ficha_espera_y_reintenta_hasta_que_aparece():
    robot = RobotFalso()
    orq = Orquestador()
    reloj = {'t': 0.0, 'esperas': 0}

    def esperar(segundos):
        reloj['t'] += segundos
        reloj['esperas'] += 1
        if orq.estado == Estado.ESPERA_PALABRA and not orq.texto:
            orq.palabra('W', True)
        # La W solo aparece en la bandeja a partir de la tercera espera
        hay_w = [{'letra': 'W', 'x': 0.0, 'y': 0.25, 'theta': 0.0, 'confianza': 1.0}]
        orq.fichas(BANDEJA + (hay_w if reloj['esperas'] >= 3 else []), stamp=reloj['t'])

    def ahora():
        return reloj['t']

    log = []
    final = bucle(orq, robot, threading.Lock(), ahora, esperar, 5.0, log.append)
    assert final == Estado.FIN
    assert 'No hay ninguna W libre en la bandeja: lo vuelvo a mirar' in log
    assert robot.ordenes == ['home', 'coger W', 'dejar 0', 'home']


def test_error_al_dejar_para_y_no_vuelve_a_home():
    robot = RobotFalso(fallos={'dejar': 1})
    final, log = ejecutar(Orquestador(), robot, [('BO', True)])
    assert final == Estado.ERROR
    assert robot.ordenes == ['home', 'coger B', 'dejar 0']      # quieto tras el fallo
    assert log[-1].startswith('ERROR')


def test_fallo_al_ir_a_home_es_error():
    robot = RobotFalso(fallos={'home': 1})
    final, _ = ejecutar(Orquestador(), robot, [('B', True)])
    assert final == Estado.ERROR and robot.ordenes == ['home']


def test_config_usa_lo_de_mesa_yaml_y_completa_lo_que_falta():
    assert config_orquestador({}) == {'n_huecos': 5, 'max_intentos': 3, 'espera_reintento': 5.0}
    assert config_orquestador({'orquestador': {'n_huecos': 6}})['n_huecos'] == 6
    assert config_orquestador({'orquestador': {'n_huecos': 6}})['max_intentos'] == 3


def test_fichas_de_mensaje_pasa_a_dicts():
    mensaje = SimpleNamespace(fichas=[SimpleNamespace(letra='L', x=0.1, y=0.2, theta=0.3,
                                                      confianza=0.9)])
    assert fichas_de_mensaje(mensaje) == [{'letra': 'L', 'x': 0.1, 'y': 0.2, 'theta': 0.3,
                                           'confianza': 0.9}]


def test_controlador_activo_solo_si_el_del_brazo_esta_activo():
    def controlador(nombre, estado):
        return SimpleNamespace(name=nombre, state=estado)

    cargando = [controlador('joint_state_broadcaster', 'active'),
                controlador('scaled_joint_trajectory_controller', 'inactive')]
    listo = [controlador('joint_state_broadcaster', 'active'),
             controlador('scaled_joint_trajectory_controller', 'active')]
    assert not controlador_activo([])
    assert not controlador_activo(cargando)
    assert controlador_activo(listo)
