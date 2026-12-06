"""
Sistema completo (R2): robot 205 simulado, nodos de gestos y fichas, y orquestador.

    ros2 launch signos_bringup sistema.launch.py palabra:=BOLA        # la palabra llega sola
    ros2 launch signos_bringup sistema.launch.py                      # y en otra terminal:
    ros2 run signos_bringup gestos_falsos                             # deletrear por teclado
    ros2 launch signos_bringup sistema.launch.py gestos:=clasico      # gestos reales
    ros2 launch signos_bringup sistema.launch.py palabra:=BOLA launch_rviz:=false

- gestos:=falso|clasico|dl y fichas:=falso|clasico|dl eligen cada nodo de visión. Con falso se
  lanzan los nodos falsos de este paquete; con clasico o dl, el nodo real con metodo:=clasico|dl.
- palabra solo se usa con gestos:=falso.
- El nodo real de fichas (signos_fichas/nodo_fichas) todavía no existe: con fichas:=clasico|dl
  el launch falla hasta que el Equipo 9 lo añada con ese nombre.

Parte de simulacion.launch.py (robot y nodos falsos) y añade el orquestador, que crea la escena
de MoveIt, espera a la palabra terminada y la coloca ficha a ficha. Todos leen el mismo mesa.yaml.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (AndSubstitution, EqualsSubstitution, LaunchConfiguration,
                                  NotEqualsSubstitution, PathJoinSubstitution)
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare

METODOS = ['falso', 'clasico', 'dl']


def generate_launch_description():
    palabra = LaunchConfiguration('palabra')
    gestos = LaunchConfiguration('gestos')
    fichas = LaunchConfiguration('fichas')
    config = PathJoinSubstitution([FindPackageShare('signos_bringup'), 'config', 'mesa.yaml'])

    robot = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare('launcher_robots_lab_robotica'), 'launch', 'sim_205.launch.py'])),
        launch_arguments={'launch_rviz': LaunchConfiguration('launch_rviz')}.items(),
    )
    fichas_falsas = Node(
        package='signos_bringup', executable='fichas_falsas', output='screen',
        parameters=[{'config': config}],
        condition=IfCondition(EqualsSubstitution(fichas, 'falso')),
    )
    fichas_reales = Node(
        package='signos_fichas', executable='nodo_fichas', output='screen',
        parameters=[{'metodo': fichas}],
        condition=IfCondition(NotEqualsSubstitution(fichas, 'falso')),
    )
    gestos_falsos = Node(
        package='signos_bringup', executable='gestos_falsos', output='screen',
        parameters=[{'palabra': palabra}],
        condition=IfCondition(AndSubstitution(EqualsSubstitution(gestos, 'falso'),
                                              NotEqualsSubstitution(palabra, ''))),
    )
    gestos_reales = Node(
        package='signos_gestos', executable='nodo_gestos', output='screen',
        parameters=[{'metodo': gestos}],
        condition=IfCondition(NotEqualsSubstitution(gestos, 'falso')),
    )
    orquestador = Node(
        package='signos_robot', executable='orquestador', output='screen',
        parameters=[{'config': config, 'simulacion': True}],
    )
    return LaunchDescription([
        DeclareLaunchArgument('gestos', default_value='falso', choices=METODOS,
                              description='Nodo de gestos: falso, clasico o dl'),
        DeclareLaunchArgument('fichas', default_value='falso', choices=METODOS,
                              description='Nodo de fichas: falso, clasico o dl'),
        DeclareLaunchArgument('palabra', default_value='',
                              description='Con gestos:=falso, palabra que llega sola, una letra '
                                          'cada 2 s. Vacía: deletrear con ros2 run '
                                          'signos_bringup gestos_falsos'),
        DeclareLaunchArgument('launch_rviz', default_value='true', description='¿Lanzar RViz?'),
        robot, fichas_falsas, fichas_reales, gestos_falsos, gestos_reales, orquestador,
    ])
