"""Cuentas de coger y dejar fichas, sin ROS (C2). Ángulos en rad en el plano XY de world."""

from math import cos, hypot, pi, sin


def normalizar(angulo: float, periodo: float = 2 * pi) -> float:
    """Lleva el ángulo a [-periodo/2, periodo/2)."""
    return (angulo + periodo / 2) % periodo - periodo / 2


# Con la pinza hacia abajo: cierre de los dedos = DESFASE_CIERRE + base - muñeca (medido en simulación)
DESFASE_CIERRE = pi / 2


def muneca(cierre: float, base: float) -> float:
    """Ángulo de la muñeca (wrist_3) para que los dedos cierren en `cierre`."""
    return normalizar(DESFASE_CIERRE + base - cierre)


def cierre_coger(theta: float, theta_destino: float, base_palabra: float) -> float:
    """Dirección de cierre para coger la ficha: perpendicular a theta (lado de 18 mm).

    Hay dos opciones (giradas 180°); se elige la que deja la muñeca más cerca de 0 al dejarla,
    porque MoveIt no sabe pasar la muñeca por ±pi.
    """
    opciones = (theta + pi / 2, theta - pi / 2)
    mejor = min(opciones, key=lambda c: abs(muneca(cierre_dejar(theta, c, theta_destino), base_palabra)))
    return normalizar(mejor)


def cierre_dejar(theta: float, cierre: float, theta_destino: float) -> float:
    """Dirección de cierre al dejar la ficha con la letra en theta_destino."""
    return normalizar(theta_destino + cierre - theta)


def girar_z(q: tuple, angulo: float) -> tuple:
    """Cuaternión (x, y, z, w) girado `angulo` en Z."""
    x, y, z, w = q
    s, c = sin(angulo / 2), cos(angulo / 2)
    return (c * x - s * y, c * y + s * x, c * z + s * w, c * w - s * z)


def posicion_hueco(config: dict, n: int) -> tuple:
    """(x, y) del hueco n de la zona de la palabra."""
    palabra = config["palabra"]
    x0, y0 = palabra["hueco_0"]
    return x0 + n * palabra["separacion"], y0


def alturas(config: dict) -> tuple:
    """Altura de la muñeca (z_coger, z_dejar): en la bandeja y en la mesa."""
    robot, z_mesa = config["robot"], config["mesa"]["z"]
    punta = robot["altura_agarre"] + robot["longitud_pinza"]
    return z_mesa + config["bandeja"]["grosor_base"] + punta, z_mesa + punta + robot["margen_dejar"]


def objeto_cercano(objetos: dict, x: float, y: float, tolerancia: float = 0.01):
    """Id del objeto {id: (x, y)} a menos de `tolerancia` de (x, y), o None."""
    cerca = [(hypot(ox - x, oy - y), ident) for ident, (ox, oy) in objetos.items()]
    distancia, ident = min(cerca, default=(None, None))
    return ident if cerca and distancia < tolerancia else None
