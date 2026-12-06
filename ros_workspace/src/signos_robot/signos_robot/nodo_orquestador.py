"""Nodo orquestador (R1): une la visión con el robot · Responsable: Keltse.

Escucha /signos/palabra y /signos/fichas, se lo cuenta al Orquestador (orquestador.py, la máquina
de estados) y mueve el robot con CogerDejar (coger_dejar.py, C2) según el estado:

    IR_HOME    → ir_home()          COGER → coger(ficha)          DEJAR → dejar(hueco)
    SIN_FICHA  → esperar X s y volver a mirar
    ESPERA_PALABRA / ESPERA_FICHAS → nada: avanzan cuando llegan los mensajes
    FIN / ERROR → el robot se queda quieto y el nodo termina

    ros2 run signos_robot orquestador                                    # simulación
    ros2 run signos_robot orquestador --ros-args -p simulacion:=false    # robot real
    ros2 run signos_robot orquestador --ros-args -p config:=/ruta/a/mesa.yaml

En simulación la escena lleva las fichas de ejemplo de mesa.yaml (las mismas que publica el nodo
falso de fichas) y no se comprueba el agarre; con el robot real, al revés.

Hilos: ControlRobot atiende los callbacks en un hilo propio. Los callbacks de los topics SOLO
actualizan el Orquestador (con un lock); los movimientos, que tardan, van en el hilo principal
(bucle()). bucle() no sabe nada de ROS: se prueba con un robot falso
(test/test_nodo_orquestador.py).
"""
import os
import threading
import time

from signos_robot.orquestador import Estado, Orquestador

# Valores acordados en docs/REPARTO_ROBOTICA.md (Equipo 4). La sección `orquestador:` de mesa.yaml
# la añade R2; mientras no esté, se usan estos.
POR_DEFECTO = {'n_huecos': 5, 'max_intentos': 3, 'espera_reintento': 5.0}
ESPERA_S = 0.05   # en ESPERA_PALABRA / ESPERA_FICHAS, cada cuánto se vuelve a mirar el estado
CONTROLADOR = 'scaled_joint_trajectory_controller'   # el que usa MoveIt para mover el brazo


def controlador_activo(controladores, nombre=CONTROLADOR):
    """Di si `nombre` está activo en la lista que devuelve /controller_manager/list_controllers.

    move_group responde antes de que el robot active este controlador: si el orquestador se mueve
    antes, el movimiento falla y acaba en ERROR nada más arrancar.
    """
    return any(c.name == nombre and c.state == 'active' for c in controladores)


def config_orquestador(config):
    """Sección `orquestador:` de mesa.yaml, completada con POR_DEFECTO."""
    return {**POR_DEFECTO, **(config.get('orquestador') or {})}


def fichas_de_mensaje(mensaje):
    """Pasa un FichaArray a dicts {letra, x, y, theta, confianza}, lo que usa el Orquestador."""
    return [{'letra': f.letra, 'x': f.x, 'y': f.y, 'theta': f.theta, 'confianza': f.confianza}
            for f in mensaje.fichas]


def describir(o):
    """Una línea para el log cuando cambia el estado."""
    letra = o.letra_pendiente()
    textos = {
        Estado.IR_HOME: 'Voy a home',
        Estado.ESPERA_PALABRA: 'Espero a que la palabra esté terminada',
        Estado.ESPERA_FICHAS: f'Busco una {letra} para el hueco {o.hueco}: espero una detección',
        Estado.SIN_FICHA: f'No hay ninguna {letra} libre en la bandeja: lo vuelvo a mirar',
        Estado.COGER: f'Cojo la {letra} (intento {o.intentos + 1} de {o.max_intentos})',
        Estado.DEJAR: f'Dejo la {letra} en el hueco {o.hueco}',
        Estado.FIN: f'Palabra «{o.texto[:o.n_colocadas]}» colocada',
        Estado.ERROR: 'ERROR: el robot se para. Revisad la pinza y la zona antes de seguir',
    }
    return textos[o.estado]


def bucle(orq, robot, lock, ahora, esperar, espera_reintento, log):
    """Hace lo que pide el estado del Orquestador hasta FIN o ERROR. Devuelve el estado final.

    robot: algo con ir_home(), coger(ficha) y dejar(hueco) que devuelven True/False (CogerDejar).
    ahora(): instante actual en segundos, en el mismo reloj que el stamp de las FichaArray.
    esperar(s): dormir s segundos (mientras, los callbacks pueden cambiar el estado).
    log(texto): para avisar de cada cambio de estado.
    """
    anterior = None
    while True:
        with lock:
            estado = orq.estado
            if estado != anterior:
                log(describir(orq))
                anterior = estado
            ficha, hueco = orq.ficha, orq.hueco
        if estado in (Estado.FIN, Estado.ERROR):
            return estado
        if estado == Estado.IR_HOME:
            ok = robot.ir_home()
            with lock:
                orq.en_home(ok, ahora())
        elif estado == Estado.COGER:
            ok = robot.coger(ficha)
            with lock:
                reintenta = orq.cogida(ok) == Estado.COGER
            if reintenta:
                log('No la he cogido: lo vuelvo a intentar')
                anterior = None       # para que vuelva a avisar del intento
        elif estado == Estado.DEJAR:
            ok = robot.dejar(hueco)
            with lock:
                orq.dejada(ok)
        elif estado == Estado.SIN_FICHA:
            esperar(espera_reintento)
            with lock:
                orq.reintentar(ahora())
        else:                          # ESPERA_PALABRA o ESPERA_FICHAS: esperan a los mensajes
            esperar(ESPERA_S)


def main():
    """Nodo ROS: lee mesa.yaml, prepara la escena y ejecuta bucle() con el robot de verdad."""
    import rclpy
    import yaml
    from ament_index_python.packages import get_package_share_directory
    from controller_manager_msgs.srv import ListControllers
    from moveit_msgs.msg import AttachedCollisionObject, CollisionObject
    from moveit_msgs.srv import ApplyPlanningScene
    from rclpy.time import Time
    from signos_interfaces.msg import FichaArray, PalabraEnCurso

    from signos_robot.coger_dejar import CogerDejar, _esperar
    from signos_robot.control_robot import ControlRobot
    from signos_robot.escena import cajas_escena, escena_moveit

    rclpy.init()
    control = ControlRobot()            # espera a MoveIt y atiende los callbacks en su hilo
    log = control.get_logger()
    controladores = control.create_client(ListControllers, '/controller_manager/list_controllers')
    controladores.wait_for_service()
    log.info(f'Esperando a que el robot active {CONTROLADOR}...')
    while not controlador_activo(
            _esperar(controladores.call_async(ListControllers.Request())).controller):
        time.sleep(0.5)
    defecto = os.path.join(get_package_share_directory('signos_bringup'), 'config', 'mesa.yaml')
    ruta = control.declare_parameter('config', defecto).value
    simulacion = control.declare_parameter('simulacion', True).value
    with open(ruta, encoding='utf-8') as f:
        config = yaml.safe_load(f)
    ajustes = config_orquestador(config)

    # Escena de nuevo y la pinza vacía. Las fichas de ejemplo, solo en simulación.
    escena = escena_moveit(cajas_escena(config, con_fichas=simulacion))
    soltar = AttachedCollisionObject(link_name=control.efector_final)   # id vacío = todo
    soltar.object.operation = CollisionObject.REMOVE
    escena.robot_state.attached_collision_objects.append(soltar)
    _esperar(control.scene_client.call_async(ApplyPlanningScene.Request(scene=escena)))

    robot = CogerDejar(control, config, comprobar_agarre=not simulacion)
    orq = Orquestador(ajustes['n_huecos'], ajustes['max_intentos'])
    lock = threading.Lock()

    def ahora():
        return control.get_clock().now().nanoseconds / 1e9

    def al_recibir_palabra(mensaje):
        with lock:
            if not mensaje.terminada and not orq.terminada:
                log.info(f'Palabra en curso: «{mensaje.texto}» (el robot espera a que termine)')
            orq.palabra(mensaje.texto, mensaje.terminada)
            if orq.letras_sobrantes:
                log.warning(f'Solo hay {orq.n_huecos} huecos: '
                            f'«{orq.letras_sobrantes}» no se coloca', once=True)

    def al_recibir_fichas(mensaje):
        stamp = Time.from_msg(mensaje.header.stamp).nanoseconds / 1e9
        with lock:
            orq.fichas(fichas_de_mensaje(mensaje), stamp)

    control.create_subscription(PalabraEnCurso, '/signos/palabra', al_recibir_palabra, 10)
    control.create_subscription(FichaArray, '/signos/fichas', al_recibir_fichas, 10)
    modo = 'simulación' if simulacion else 'robot real'
    log.info(f'Orquestador listo ({modo}, {ruta})')

    try:
        bucle(orq, robot, lock, ahora, time.sleep, ajustes['espera_reintento'], log.info)
    except KeyboardInterrupt:
        pass
    finally:
        control.ejecutor.shutdown()
        control.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
