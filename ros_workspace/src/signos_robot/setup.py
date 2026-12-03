from setuptools import find_packages, setup

package_name = 'signos_robot'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='laboratorio',
    maintainer_email='laboratorio@todo.todo',
    description='TODO: Package description',
    license='Apache-2.0',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'escena = signos_robot.escena:main',
            'probar_coger_dejar = signos_robot.coger_dejar:main',
            'orquestador = signos_robot.nodo_orquestador:main',
        ],
    },
)
