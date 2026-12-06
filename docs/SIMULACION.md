# Simulación con nodos falsos

Para desarrollar el robot sin cámaras ni visión: el robot 205 simulado (MoveIt, RViz y la pinza) y dos nodos
falsos que publican lo mismo que publicarán `signos_gestos` y `signos_fichas`. Está en `signos_bringup`.

| Nodo | Topic | Qué publica |
|---|---|---|
| `fichas_falsas` | `/signos/fichas` | Una `FichaArray` 2 veces por segundo con las fichas de ejemplo de `mesa.yaml` (`fichas.simulacion`), `frame_id` `world` y el instante actual como `stamp` |
| `gestos_falsos` | `/signos/palabra` | `PalabraEnCurso`: la palabra entera cada vez que se valida una letra (`B`, `BO`, `BOL`…) y al final la misma con `terminada: true` |

## Lanzarlo

Dentro del contenedor (`./lab.sh terminal`), después de `./lab.sh compilar` y `source install/setup.bash`:

```bash
ros2 launch signos_bringup simulacion.launch.py
```

En otra terminal, la palabra se deletrea por teclado: cada letra escrita y pulsar Intro es una letra validada (se
pueden escribir varias de golpe), e Intro sin nada termina la palabra, como cuando la persona baja los brazos.

```bash
ros2 run signos_bringup gestos_falsos
```

O la palabra llega sola, una letra cada 2 s. Es lo que hace falta dentro de un launch, que no puede leer el teclado:

```bash
ros2 launch signos_bringup simulacion.launch.py palabra:=BOLA
```

Sin RViz: `launch_rviz:=false`. Para ver lo que se publica:

```bash
ros2 topic echo /signos/fichas
```

```bash
ros2 topic echo /signos/palabra
```

## Con el orquestador (R1)

Tres terminales dentro del contenedor, cada una con `cd ~/ros_workspace && source install/setup.bash`:

```bash
ros2 launch signos_bringup simulacion.launch.py                      # 1: robot simulado + fichas falsas
ros2 run signos_robot orquestador                                    # 2: cuando MoveIt diga "You can start planning now!"
ros2 run signos_bringup gestos_falsos --ros-args -p palabra:=BOLA    # 3: la palabra
```

El robot **no se mueve hasta que la palabra está terminada** (CLAUDE.md: mientras se deletrea, la persona puede
borrar letras). Con `palabra:=BOLA`, `gestos_falsos` manda una letra cada 2 s y la palabra terminada al final, así
que el robot espera unos 8 s; en el log van saliendo `Palabra en curso: «B»`, `«BO»`…

El orquestador pone él mismo la escena (con las fichas de ejemplo en simulación) y avisa en el log de cada paso:
`Busco una B para el hueco 0…`, `Cojo la B…`, `Dejo la B en el hueco 0`, `Voy a home`… y al final
`Palabra «BOLA» colocada`. Si algo falla al ir a home o al dejar una ficha, dice `ERROR` y el robot se queda quieto.

## Todo con un comando (R2)

`sistema.launch.py` lanza en una sola terminal el robot, los nodos de gestos y fichas y el orquestador:

```bash
ros2 launch signos_bringup sistema.launch.py palabra:=BOLA
```

| Argumento | Valores | Qué hace |
|---|---|---|
| `simulacion` | `true` (por defecto) / `false` | Robot simulado (`sim_205`) o el 205 real (`robot_205`, desde la red del laboratorio). Con `false` el orquestador comprueba el agarre y no pone fichas falsas en la escena |
| `gestos` | `falso` (por defecto) / `clasico` / `dl` | Nodo falso de gestos o `signos_gestos/nodo_gestos` con `metodo:=clasico\|dl` |
| `fichas` | `falso` (por defecto) / `clasico` / `dl` | Nodo falso de fichas o `signos_fichas/nodo_fichas` con `metodo:=clasico\|dl` |
| `palabra` | p. ej. `BOLA` | Solo con `gestos:=falso`: la palabra llega sola, una letra cada 2 s |
| `launch_rviz` | `true` (por defecto) / `false` | Abrir RViz o no |

Lo que no se pone vale lo de por defecto. Ejemplos:

```bash
ros2 launch signos_bringup sistema.launch.py                      # deletrear a mano: en otra terminal,
ros2 run signos_bringup gestos_falsos                             # (un launch no puede leer el teclado)
ros2 launch signos_bringup sistema.launch.py gestos:=clasico      # gestos reales, fichas falsas
ros2 launch signos_bringup sistema.launch.py gestos:=dl fichas:=clasico   # visión real (la demo)
ros2 launch signos_bringup sistema.launch.py simulacion:=false palabra:=BO  # robot real, nodos falsos
```

- Para probar los nodos reales de uno en uno (Fase 2 de `TAREAS.md`): primero uno real y el otro falso.
- El nodo real de fichas todavía no existe: con `fichas:=clasico|dl` el launch falla hasta que el Equipo 9 lo añada
  con el nombre `nodo_fichas` y el parámetro `metodo`. El `nodo_gestos` de `main` publica BOLA fijo y aún no usa
  `metodo`.
- Con `simulacion:=false`, antes de mover el robot, la lista de seguridad y los pasos de `docs/ROBOT_REAL.md` (R4).
- Al cerrar con Ctrl+C salen avisos (`KeyboardInterrupt` en los nodos falsos, `cannot use Destroyable` en el
  orquestador, `move_group … escalating to SIGTERM`). Son del apagado y no afectan.

## Lo que hay que saber

- **Las fichas no desaparecen.** `fichas_falsas` no sabe qué fichas ha cogido el robot y las sigue publicando todas.
  Con una palabra con letras repetidas (LOBO), el orquestador no debe volver a una ficha que ya ha cogido, o hay que
  poner más fichas de esa letra en `fichas.simulacion`.
- **Las fichas de ejemplo están en `mesa.yaml`**, las mismas que la escena pone en MoveIt. Hay un test que comprueba
  que caen dentro de la bandeja.
- **La escena de MoveIt** no está en `simulacion.launch.py`: la pone el orquestador al arrancar, o se lanza aparte
  con `ros2 run signos_robot escena`. Con `sistema.launch.py` no hay que hacer nada.

## Comprobado (30-11, en el contenedor `mucsi_26_27_desktop_novnc`)

- `colcon build` y `colcon test` de `signos_bringup`: 11 tests, 0 fallos (los de la lógica y los linters de ament).
- `fichas_falsas`: las 4 fichas de `mesa.yaml` (B, O, L, A) en `/signos/fichas` a 2 Hz.
- `gestos_falsos` por teclado (`b`, `ol`, `a`, Intro) y con `palabra:=LOBO`: otro nodo recibe cada palabra parcial
  y la terminada.
- `simulacion.launch.py launch_rviz:=false palabra:=BOLA`: MoveIt arranca ("You can start planning now!"), no muere
  ningún proceso y los dos nodos publican. El único `[ERROR]` es el aviso de MoveIt de que no hay sensor 3D para el
  octomap, que no afecta.

## Comprobado (03-12, Keltse, contenedor `desktop` en Windows): orquestador con BOLA

- **Funciona** el ciclo completo de la máquina de estados con los nodos falsos: recibe la palabra, va a home, espera
  una detección posterior, coge la **B** y la deja en el hueco 0, vuelve a home, coge la **O** y la deja en el hueco 1.
- **Falla al subir después de soltar la O** (`No se ha podido subir (¿fuera de alcance o choca con algo?)`) y el
  orquestador pasa a `ERROR`, como debe. En el hueco 0 no pasa.
- **Causa probable** (C2, `coger_dejar.dejar()`): para soltar, la pinza se abre a `pinza.anchura_abierta` = 40 mm,
  es decir, cada dedo a 20 mm del centro de la ficha. Con la letra derecha los dedos se abren a lo largo de la fila
  de huecos, y el borde de la ficha del hueco anterior está a 30 − 9 = **21 mm** (`palabra.separacion` = 30 mm,
  ficha de 18 mm). El dedo se mete en la ficha de al lado: MoveIt empieza en colisión y no planifica la subida.
  Con el robot real el dedo la empujaría.
- **Arreglo propuesto:** una apertura propia para soltar, menor que la de coger (p. ej. `pinza.anchura_soltar: 26.0`,
  18 mm de ficha + 4 mm por lado) y usarla en `dejar()`. Pendiente de comprobar.

## Comprobado (04-12, Keltse): BOLA entera con el orquestador

Con el orquestador que espera a la palabra terminada y la zona de la palabra nueva (enfrente de la bandeja):

| `separacion` | `anchura_soltar` | Resultado |
|---|---|---|
| 35 mm | 26 mm | Falla al subir en el hueco 0: el dedo toca la ficha que acaba de soltar |
| 35 mm | 32 mm | Hueco 0 bien; falla al subir en el hueco 1: el dedo toca la ficha vecina |
| **40 mm** | **32 mm** | **BOLA colocada entera**, sin choques |

El modelo de colisión de los dedos es más grueso que lo que da la anchura: hacen falta unos 7 mm entre el dedo y la
ficha que se suelta, y más de 10 mm con la vecina. Con los huecos a 35 mm no hay ninguna apertura que valga para las
dos cosas. Con 40 mm, el último hueco queda en (0.065, 0.25), a 26 cm de la base.

## Comprobado (06-12, Ane): `sistema.launch.py`

- `palabra:=BOLA`: BOLA colocada entera con un solo comando, en unos 2 min 15 s (unos 30 s por letra).
- **Fallo al arrancar, arreglado:** algunas veces el orquestador acababa en `ERROR` justo después de `Voy a home`.
  `move_group` responde antes de que el robot active `scaled_joint_trajectory_controller`, y el primer movimiento
  fallaba. Ahora el orquestador espera a que ese controlador esté activo (`Esperando a que el robot active…`).
  Después del arreglo, 3 de 3 ejecuciones seguidas con BOLA colocada.
- `gestos:=clasico` y `gestos:=dl` lanzan `nodo_gestos`; `fichas:=clasico|dl` falla porque falta `nodo_fichas`; un
  valor mal escrito (`gestos:=clasica`) da error con los valores válidos.
- `simulacion:=false` fuera del laboratorio: lanza `robot_205`, no puede conectar con `10.172.21.205` y el
  orquestador se queda esperando sin mover nada. Falta probarlo con el robot real (R4).
