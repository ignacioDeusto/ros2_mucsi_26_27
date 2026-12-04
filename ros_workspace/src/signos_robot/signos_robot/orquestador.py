"""Lógica del orquestador del robot (C3), sin ROS · Responsable: Keltse.

Decide QUÉ hace el robot y en qué orden; el CÓMO (mover el brazo, coger y dejar una ficha) es de
C2 (coger(ficha) y dejar(hueco)) y lo hace el nodo. Así la máquina de estados se prueba con pytest,
sin robot ni simulación (test/test_orquestador.py).

Máquina de estados (CLAUDE.md, apartado «Robot»)
------------------------------------------------
    IR_HOME ──llega──► ¿letra pendiente? ──sí──► ESPERA_FICHAS ──ficha──► COGER ──ok──► DEJAR
       ▲                      │ no                    │ ninguna            │ falla       │ ok
       │                      ▼                       ▼                    │ N veces     │
       │              ESPERA_PALABRA ◄─┐         SIN_FICHA ──X s──►        │             │
       │               (o FIN si ya    │         ESPERA_FICHAS             ▼             │
       │                está colocada) └── palabra terminada ──► ESPERA_FICHAS          │
       │                                                              descartar ficha    │
       └──────────────────────────────────────────────────────────────────────────────┘

- El robot NO coloca nada mientras la palabra se está deletreando: la persona puede borrar la
  última letra (gesto de la cara), así que hasta `terminada = true` la palabra puede cambiar.
  Se queda con el `texto` del PRIMER mensaje con `terminada = true` y lo coloca entero, letra a
  letra; los mensajes de después se ignoran (una palabra por ejecución).
- Solo hay `n_huecos` huecos: lo que sobre no se coloca.
- Antes de CADA ficha el robot vuelve a home (fuera del campo de la cámara) y solo vale una
  detección con `stamp` posterior a su llegada: la de antes puede ser de cuando el brazo tapaba
  la bandeja o no tener en cuenta la ficha que acaba de coger.
- Las fichas ya colocadas no se vuelven a elegir aunque sigan apareciendo en la detección (el nodo
  falso de fichas las publica siempre); tampoco las que han fallado `max_intentos` veces.
- Si falla al dejar una ficha, la ficha puede estar en la pinza o caída: ERROR y se para. Lo
  resuelve una persona (seguridad: nadie mete la mano mientras el robot se mueve).
"""
from enum import Enum
from math import hypot

# Dos detecciones a menos de esto son la misma ficha. Las fichas miden 18 x 20 mm y se garantiza
# una separación mínima entre ellas, así que 1 cm no confunde dos fichas distintas.
TOLERANCIA_M = 0.01


class Estado(Enum):
    IR_HOME = 'ir_home'                # el nodo lleva el robot a home
    ESPERA_PALABRA = 'espera_palabra'  # en home, esperando a que la palabra esté terminada
    ESPERA_FICHAS = 'espera_fichas'    # en home, esperando una detección posterior a t_minimo
    SIN_FICHA = 'sin_ficha'            # no hay ficha de la letra: el nodo reintenta cada X s
    COGER = 'coger'                    # el nodo coge self.ficha
    DEJAR = 'dejar'                    # el nodo deja la ficha en self.hueco
    FIN = 'fin'                        # palabra terminada y colocada
    ERROR = 'error'                    # algo ha fallado y necesita a una persona


def misma_ficha(a, b, tolerancia=TOLERANCIA_M):
    """Di si dos fichas (dicts con x, y en metros) están en el mismo sitio."""
    return hypot(a['x'] - b['x'], a['y'] - b['y']) < tolerancia


def elegir_ficha(fichas, letra, excluidas=(), tolerancia=TOLERANCIA_M):
    """Ficha de esa letra para coger, o None si no hay ninguna.

    fichas: dicts {letra, x, y, theta, confianza} (los de FichaArray, en el marco world).
    Se descartan las que coinciden con alguna de `excluidas`. Entre las demás, la de más confianza
    y, a igual confianza, la más cercana a la base del robot (más fácil de alcanzar).
    """
    candidatas = [f for f in fichas if f['letra'].upper() == letra.upper()
                  and not any(misma_ficha(f, e, tolerancia) for e in excluidas)]
    return max(candidatas, key=lambda f: (f['confianza'], -hypot(f['x'], f['y'])), default=None)


class Orquestador:
    """Estado del trabajo: qué palabra hay, cuántas letras se han colocado y qué toca hacer.

    El nodo llama a un método por cada cosa que pasa y luego hace lo que diga `estado`.
    """

    def __init__(self, n_huecos=6, max_intentos=3):
        self.n_huecos, self.max_intentos = n_huecos, max_intentos
        self.estado = Estado.IR_HOME          # lo primero, ir a home
        self.texto, self.terminada = '', False
        self.n_colocadas = 0
        self.colocadas = []                   # fichas ya colocadas (dónde estaban en la bandeja)
        self.descartadas = []                 # fichas que no se han podido coger
        self.ficha = None                     # la que se está cogiendo o llevando
        self.intentos = 0
        self.t_minimo = None                  # solo vale una detección posterior a esto

    # ------------------------------------------------------------------ consultas
    def letra_pendiente(self):
        """La siguiente letra que hay que colocar, o None."""
        if self.n_colocadas < min(len(self.texto), self.n_huecos):
            return self.texto[self.n_colocadas]
        return None

    @property
    def hueco(self):
        """Hueco de la zona de la palabra donde va la ficha actual (0 .. n_huecos - 1)."""
        return self.n_colocadas

    @property
    def letras_sobrantes(self):
        """Letras de la palabra que no caben en los huecos (para avisar por log)."""
        return self.texto[self.n_huecos:]

    # ------------------------------------------------------------------ eventos
    def palabra(self, texto, terminada):
        """Llega un PalabraEnCurso por /signos/palabra.

        Solo cuenta el primero con terminada = true: los de antes son una palabra que aún puede
        cambiar y los de después, otra palabra (una por ejecución).
        """
        if not terminada or self.terminada:
            return self.estado
        self.texto, self.terminada = texto.upper(), True
        if self.estado == Estado.ESPERA_PALABRA:
            self._decidir_en_home()
        return self.estado

    def en_home(self, ok, t):
        """El robot ha llegado a home (ok) o no ha podido, en el instante t (segundos)."""
        if self.estado != Estado.IR_HOME:
            return self.estado
        if not ok:
            self.estado = Estado.ERROR
            return self.estado
        self.t_minimo = t
        self._decidir_en_home()
        return self.estado

    def fichas(self, fichas, stamp):
        """Llega un FichaArray por /signos/fichas, con el instante de su imagen."""
        if self.estado != Estado.ESPERA_FICHAS or stamp <= self.t_minimo:
            return self.estado                # no toca, o es una imagen de antes de llegar
        self.ficha = elegir_ficha(fichas, self.letra_pendiente(),
                                  self.colocadas + self.descartadas)
        self.intentos = 0
        self.estado = Estado.COGER if self.ficha else Estado.SIN_FICHA
        return self.estado

    def reintentar(self, t):
        """Han pasado X s en SIN_FICHA: se vuelve a mirar con una detección nueva."""
        if self.estado == Estado.SIN_FICHA:
            self.t_minimo = t
            self.estado = Estado.ESPERA_FICHAS
        return self.estado

    def cogida(self, ok):
        """Resultado de coger self.ficha: ok si la pinza ha detectado el agarre."""
        if self.estado != Estado.COGER:
            return self.estado
        if ok:
            self.estado = Estado.DEJAR
            return self.estado
        self.intentos += 1
        if self.intentos >= self.max_intentos:   # esta ficha no hay manera: se busca otra
            self.descartadas.append(self.ficha)
            self.ficha = None
            self.estado = Estado.IR_HOME
        return self.estado                        # si no, COGER otra vez la misma

    def dejada(self, ok):
        """Resultado de dejar la ficha en self.hueco."""
        if self.estado != Estado.DEJAR:
            return self.estado
        if not ok:
            self.estado = Estado.ERROR
            return self.estado
        self.colocadas.append(self.ficha)
        self.n_colocadas += 1
        self.ficha = None
        self.estado = Estado.IR_HOME              # vuelve a home antes de la siguiente
        return self.estado

    # ------------------------------------------------------------------ interno
    def _decidir_en_home(self):
        if self.letra_pendiente():
            self.estado = Estado.ESPERA_FICHAS
        elif self.terminada:
            self.estado = Estado.FIN
        else:
            self.estado = Estado.ESPERA_PALABRA
