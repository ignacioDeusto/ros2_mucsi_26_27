"""
Simulación del sistema: robot 205 simulado (MoveIt, RViz y la pinza) con los nodos falsos.

    ros2 launch signos_bringup simulacion.launch.py                   # y en otra terminal:
    ros2 run signos_bringup gestos_falsos                             # deletrear por teclado
    ros2 launch signos_bringup simulacion.launch.py palabra:=BOLA     # la palabra llega sola
    ros2 launch signos_bringup simulacion.launch.py launch_rviz:=false

- El robot es el sim_205 de launcher_robots_lab_robotica, sin cambios.
- fichas_falsas publica en /signos/fichas las fichas de ejemplo de mesa.yaml.
- gestos_falsos solo se lanza con `palabra` (una letra cada 2 s): un launch no puede leer el
  teclado, así que para deletrear a mano se lanza aparte con ros2 run.

La escena de MoveIt (ros2 run signos_robot escena) se añadirá aquí cuando se fusione la rama
robot-escena-simulacion.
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
    robot = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(PathJoinSubstitution(
            [FindPackageShare('launcher_robots_lab_robotica'), 'launch', 'sim_205.launch.py'])),
        launch_arguments={'launch_rviz': LaunchConfiguration('launch_rviz')}.items(),
    )
    fichas = Node(
        package='signos_bringup', executable='fichas_falsas', output='screen',
        parameters=[{'config': PathJoinSubstitution(
            [FindPackageShare('signos_bringup'), 'config', 'mesa.yaml'])}],
    )
    gestos = Node(
        package='signos_bringup', executable='gestos_falsos', output='screen',
        parameters=[{'palabra': palabra}],
        condition=IfCondition(PythonExpression(["'", palabra, "' != ''"])),
    )
    return LaunchDescription([
        DeclareLaunchArgument('palabra', default_value='',
                              description='Palabra que llega sola, una letra cada 2 s. Vacía: '
                                          'deletrear con ros2 run signos_bringup gestos_falsos'),
        DeclareLaunchArgument('launch_rviz', default_value='true', description='¿Lanzar RViz?'),
        robot, fichas, gestos,
    ])
