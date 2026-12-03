"""Tests de gestos_falsos.py: los mensajes que salen de lo que se escribe."""

from signos_bringup.gestos_falsos import Deletreo, mensajes_de_palabra


def test_cada_letra_publica_la_palabra_entera():
    # Como signos_gestos: se vuelve a publicar la palabra entera cada vez que se valida una letra
    deletreo = Deletreo()
    assert deletreo.escribir('b') == [('B', False)]
    assert deletreo.escribir('OL') == [('BO', False), ('BOL', False)]


def test_intro_sin_nada_termina_la_palabra_y_lo_siguiente_empieza_otra():
    deletreo = Deletreo()
    deletreo.escribir('LOBO')
    assert deletreo.escribir('') == [('LOBO', True)]
    assert deletreo.escribir('a') == [('A', False)]


def test_intro_sin_nada_y_sin_letras_no_publica():
    assert Deletreo().escribir('   ') == []


def test_se_ignora_lo_que_no_son_letras():
    assert Deletreo().escribir('b 1-o') == [('B', False), ('BO', False)]


def test_mensajes_de_una_palabra_entera():
    assert mensajes_de_palabra('bola') == [('B', False), ('BO', False), ('BOL', False),
                                           ('BOLA', False), ('BOLA', True)]
