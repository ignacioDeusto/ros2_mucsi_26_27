"""Cuentas de coger y dejar fichas, sin ROS: giros de la pinza, alturas y huecos (C2).

Ángulos en radianes en el plano XY de world. theta es la orientación de la letra (ver Ficha.msg).
"""

from math import cos, hypot, pi, sin


def normalizar(angulo: float, periodo: float = 2 * pi) -> float:
    """Lleva el ángulo a [-periodo/2, periodo/2)."""
    return (angulo + periodo / 2) % periodo - periodo / 2


def giro_coger(theta: float, direccion_cierre: float) -> float:
    """Cuánto girar la pinza (alrededor de Z) para que los dedos cierren sobre el lado de 18 mm de la ficha.

    El lado largo (20 mm) va en la dirección de theta, así que los dedos tienen que cerrar en perpendicular.
    La pinza es simétrica: basta girar como mucho ±90°.
    """
    return normalizar(theta + pi / 2 - direccion_cierre, pi)


def giro_dejar(theta_ficha: float, theta_destino: float) -> float:
    """Cuánto girar la pinza con la ficha cogida para que la letra quede en theta_destino."""
    return normalizar(theta_destino - theta_ficha)


def girar_z(q: tuple, angulo: float) -> tuple:
    """Cuaternión (x, y, z, w) girado `angulo` alrededor del eje Z de world."""
    x, y, z, w = q
    s, c = sin(angulo / 2), cos(angulo / 2)
    return (c * x - s * y, c * y + s * x, c * z + s * w, c * w - s * z)


def posicion_hueco(config: dict, n: int) -> tuple:
    """(x, y) del hueco n de la zona de la palabra."""
    palabra = config["palabra"]
    x0, y0 = palabra["hueco_0"]
    return x0 + n * palabra["separacion"], y0


def alturas(config: dict) -> tuple:
    """Altura de wrist_3_link (z_coger, z_dejar): con la ficha en la bandeja y al soltarla en la mesa."""
    robot, z_mesa = config["robot"], config["mesa"]["z"]
    punta = robot["altura_agarre"] + robot["longitud_pinza"]
    return z_mesa + config["bandeja"]["grosor_base"] + punta, z_mesa + punta + robot["margen_dejar"]


def objeto_cercano(objetos: dict, x: float, y: float, tolerancia: float = 0.01):
    """Id del objeto {id: (x, y)} más cercano a (x, y) si está a menos de `tolerancia`, si no None."""
    cerca = [(hypot(ox - x, oy - y), ident) for ident, (ox, oy) in objetos.items()]
    distancia, ident = min(cerca, default=(None, None))
    return ident if cerca and distancia < tolerancia else None
