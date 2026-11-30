from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():

    nodo_gestos = Node(
        package='signos_gestos',
        executable='nodo_gestos',
        name='nodo_gestos',
        output='screen',
    )

    return LaunchDescription([
        nodo_gestos,
    ])