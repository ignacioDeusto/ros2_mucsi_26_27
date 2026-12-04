"""Tests de signos_robot/orquestador.py (C4) · Responsable: Keltse.

Sin ROS ni robot: se llama a los eventos en el orden en que pasarían (llega a home, llega una
detección, coge, deja...) y se comprueba qué decide el orquestador. Las fichas son como las de
fichas.simulacion de mesa.yaml, con una segunda O para poder formar LOBO.

Se ejecuta desde la carpeta signos_robot/ con:  python -m pytest test/test_orquestador.py
"""
from signos_robot.orquestador import Estado, Orquestador, elegir_ficha, misma_ficha


def ficha(letra, x, y, theta=0.0, confianza=1.0):
    return {'letra': letra, 'x': x, 'y': y, 'theta': theta, 'confianza': confianza}


BANDEJA = [ficha('B', -0.13, 0.14), ficha('O', -0.18, 0.20, 0.8), ficha('L', -0.23, 0.15, -0.5),
           ficha('A', -0.21, 0.25, 1.57), ficha('O', -0.15, 0.24)]


def colocar_una(o, t):
    """Ciclo completo de una letra desde ESPERA_FICHAS: detección, coger y dejar, vuelta a home."""
    assert o.fichas(BANDEJA, stamp=t + 0.5) == Estado.COGER
    assert o.cogida(True) == Estado.DEJAR
    assert o.dejada(True) == Estado.IR_HOME
    return o.en_home(True, t=t + 1)


# ------------------------------------------------------------------ elegir ficha
def test_elige_una_ficha_de_la_letra():
    assert elegir_ficha(BANDEJA, 'L')['x'] == -0.23


def test_sin_ficha_de_la_letra_da_none():
    assert elegir_ficha(BANDEJA, 'W') is None


def test_no_elige_las_excluidas_aunque_sigan_detectandose():
    primera = elegir_ficha(BANDEJA, 'O')
    segunda = elegir_ficha(BANDEJA, 'O', excluidas=[primera])
    assert segunda is not None and not misma_ficha(primera, segunda)
    assert elegir_ficha(BANDEJA, 'O', excluidas=[primera, segunda]) is None


def test_excluida_se_reconoce_aunque_la_deteccion_varie_unos_milimetros():
    usada = ficha('B', -0.13, 0.14)
    detectada = ficha('B', -0.133, 0.142)          # la visión no da siempre el mismo número
    assert elegir_ficha([detectada], 'B', excluidas=[usada]) is None


def test_prefiere_la_de_mas_confianza_y_luego_la_mas_cercana():
    lejos = ficha('V', 0.0, 0.35, confianza=0.9)
    cerca = ficha('V', 0.0, 0.15, confianza=0.9)
    dudosa = ficha('V', 0.0, 0.10, confianza=0.5)
    assert elegir_ficha([lejos, dudosa, cerca], 'V') is cerca


def test_letra_en_minusculas_tambien_vale():
    assert elegir_ficha(BANDEJA, 'b')['letra'] == 'B'


# ------------------------------------------------------------------ máquina de estados
def test_empieza_yendo_a_home_y_espera_la_palabra():
    o = Orquestador()
    assert o.estado == Estado.IR_HOME
    assert o.en_home(True, t=0.0) == Estado.ESPERA_PALABRA


def test_no_coloca_nada_hasta_que_la_palabra_termina():
    o = Orquestador()
    o.en_home(True, t=0.0)
    assert o.palabra('B', False) == Estado.ESPERA_PALABRA
    assert o.palabra('BO', False) == Estado.ESPERA_PALABRA
    assert o.letra_pendiente() is None
    assert o.palabra('BO', True) == Estado.ESPERA_FICHAS
    assert o.letra_pendiente() == 'B'


def test_una_letra_borrada_antes_de_terminar_no_se_coloca():
    o = Orquestador()
    o.en_home(True, t=0.0)
    for texto in ['B', 'BA', 'B', 'BO']:          # la A se borra inclinando la cabeza
        o.palabra(texto, False)
    o.palabra('BO', True)
    assert colocar_una(o, t=0.0) == Estado.ESPERA_FICHAS
    assert o.colocadas[0]['letra'] == 'B' and o.letra_pendiente() == 'O'


def test_lo_que_llega_despues_de_terminar_se_ignora():
    o = Orquestador()
    o.en_home(True, t=0.0)
    o.palabra('BO', True)
    assert o.palabra('LA', True) == Estado.ESPERA_FICHAS      # otra palabra: no cuenta
    assert o.palabra('', False) == Estado.ESPERA_FICHAS
    assert o.texto == 'BO'


def test_ignora_detecciones_anteriores_a_llegar_a_home():
    o = Orquestador()
    o.palabra('B', True)                           # llega mientras va a home
    assert o.en_home(True, t=10.0) == Estado.ESPERA_FICHAS
    assert o.fichas(BANDEJA, stamp=9.9) == Estado.ESPERA_FICHAS     # imagen de antes: no vale
    assert o.fichas(BANDEJA, stamp=10.1) == Estado.COGER
    assert o.ficha['letra'] == 'B' and o.hueco == 0


def test_lobo_completo_usa_las_dos_o_y_los_huecos_en_orden():
    o = Orquestador()
    o.palabra('LOBO', True)                        # la palabra llega entera (mensajes perdidos)
    o.en_home(True, t=0.0)
    cogidas = []
    for n in range(4):
        assert o.estado == Estado.ESPERA_FICHAS and o.hueco == n
        o.fichas(BANDEJA, stamp=n + 0.5)
        cogidas.append(o.ficha)
        o.cogida(True)
        o.dejada(True)
        o.en_home(True, t=n + 1.0)
    assert o.estado == Estado.FIN
    assert ''.join(f['letra'] for f in cogidas) == 'LOBO'
    assert not misma_ficha(cogidas[1], cogidas[3])  # la segunda O es otra ficha


def test_sin_ficha_reintenta_con_una_deteccion_nueva():
    o = Orquestador()
    o.palabra('W', True)
    o.en_home(True, t=0.0)
    assert o.fichas(BANDEJA, stamp=1.0) == Estado.SIN_FICHA  # no hay ninguna W
    assert o.reintentar(t=5.0) == Estado.ESPERA_FICHAS
    assert o.fichas(BANDEJA + [ficha('W', 0.0, 0.2)], stamp=4.0) == Estado.ESPERA_FICHAS
    assert o.fichas(BANDEJA + [ficha('W', 0.0, 0.2)], stamp=5.5) == Estado.COGER


def test_reintenta_coger_y_tras_n_fallos_busca_otra_ficha():
    o = Orquestador(max_intentos=3)
    o.palabra('O', True)
    o.en_home(True, t=0.0)
    o.fichas(BANDEJA, stamp=1.0)
    primera = o.ficha
    assert o.cogida(False) == Estado.COGER and o.ficha is primera   # reintenta la misma
    assert o.cogida(False) == Estado.COGER
    assert o.cogida(False) == Estado.IR_HOME                        # 3 fallos: se descarta
    o.en_home(True, t=2.0)
    o.fichas(BANDEJA, stamp=3.0)
    assert o.estado == Estado.COGER and not misma_ficha(o.ficha, primera)


def test_fallo_al_dejar_para_el_robot():
    o = Orquestador()
    o.palabra('B', True)
    o.en_home(True, t=0.0)
    o.fichas(BANDEJA, stamp=1.0)
    o.cogida(True)
    assert o.dejada(False) == Estado.ERROR
    assert o.palabra('BO', True) == Estado.ERROR              # ya no hace nada más


def test_fallo_al_ir_a_home_para_el_robot():
    assert Orquestador().en_home(False, t=0.0) == Estado.ERROR


def test_solo_coloca_tantas_letras_como_huecos():
    o = Orquestador(n_huecos=2)
    o.palabra('BOLA', True)
    o.en_home(True, t=0.0)
    colocar_una(o, t=0.0)
    assert colocar_una(o, t=2.0) == Estado.FIN
    assert o.n_colocadas == 2 and o.letras_sobrantes == 'LA'


def test_palabra_terminada_sin_letras_acaba():
    o = Orquestador()
    o.en_home(True, t=0.0)
    assert o.palabra('', True) == Estado.FIN


def test_eventos_fuera_de_su_estado_no_cambian_nada():
    o = Orquestador()
    assert o.fichas(BANDEJA, stamp=1.0) == Estado.IR_HOME     # aún no ha llegado a home
    assert o.cogida(True) == Estado.IR_HOME
    assert o.dejada(True) == Estado.IR_HOME
    assert o.reintentar(t=1.0) == Estado.IR_HOME
    assert o.n_colocadas == 0
