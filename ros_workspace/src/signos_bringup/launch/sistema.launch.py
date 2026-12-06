"""
Sistema completo (R2): robot 205 simulado, nodos falsos de gestos y fichas, y orquestador.

    ros2 launch signos_bringup sistema.launch.py palabra:=BOLA        # la palabra llega sola
    ros2 launch signos_bringup sistema.launch.py                      # y en otra terminal:
    ros2 run signos_bringup gestos_falsos                             # deletrear por teclado
    ros2 launch signos_bringup sistema.launch.py palabra:=BOLA launch_rviz:=false

Parte de simulacion.launch.py (robot y nodos falsos) y añade el orquestador, que crea la escena
de MoveIt, espera a la palabra terminada y la coloca ficha a ficha. Todos leen el mismo mesa.yaml.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    palabra = LaunchConfiguration('palabra')
    config = PathJoinSubstitution([FindPackageShare('signos_bringup'), 'config', 'mesa.yaml'])

    robot = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare('launcher_robots_lab_robotica'), 'launch', 'sim_205.launch.py'])),
        launch_arguments={'launch_rviz': LaunchConfiguration('launch_rviz')}.items(),
    )
    fichas = Node(
        package='signos_bringup', executable='fichas_falsas', output='screen',
        parameters=[{'config': config}],
    )
    gestos = Node(
        package='signos_bringup', executable='gestos_falsos', output='screen',
        parameters=[{'palabra': palabra}],
        condition=IfCondition(PythonExpression(["'", palabra, "' != ''"])),
    )
    orquestador = Node(
        package='signos_robot', executable='orquestador', output='screen',
        parameters=[{'config': config, 'simulacion': True}],
    )
    return LaunchDescription([
        DeclareLaunchArgument('palabra', default_value='',
                              description='Palabra que llega sola, una letra cada 2 s. Vacía: '
                                          'deletrear con ros2 run signos_bringup gestos_falsos'),
        DeclareLaunchArgument('launch_rviz', default_value='true', description='¿Lanzar RViz?'),
        robot, fichas, gestos, orquestador,
    ])
