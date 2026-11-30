# Simulación con nodos falsos

Para desarrollar el robot sin cámaras ni visión: el robot 205 simulado (MoveIt, RViz y la pinza) y dos nodos
falsos que publican lo mismo que publicarán `signos_gestos` y `signos_fichas`. Está en `signos_bringup`. Es el
paso 1 de la integración con robótica de [`PLAN_FICHAS.md`](PLAN_FICHAS.md).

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

## Lo que hay que saber

- **Las fichas no desaparecen.** `fichas_falsas` no sabe qué fichas ha cogido el robot y las sigue publicando todas.
  Con una palabra con letras repetidas (LOBO), el orquestador no debe volver a una ficha que ya ha cogido, o hay que
  poner más fichas de esa letra en `fichas.simulacion`.
- **Las fichas de ejemplo están en `mesa.yaml`**, las mismas que la escena pone en MoveIt. Hay un test que comprueba
  que caen dentro de la bandeja.
- **La escena de MoveIt** (`ros2 run signos_robot escena`) todavía no está en el launch: se añade cuando se fusione
  `robot-escena-simulacion`. Hasta entonces, se lanza aparte desde esa rama.
- `mesa.yaml` es el mismo fichero que en `robot-escena-simulacion`, así que al juntar las dos ramas no hay conflicto.

## Comprobado (30-11, en el contenedor `mucsi_26_27_desktop_novnc`)

- `colcon build` y `colcon test` de `signos_bringup`: 11 tests, 0 fallos (los de la lógica y los linters de ament).
- `fichas_falsas`: las 4 fichas de `mesa.yaml` (B, O, L, A) en `/signos/fichas` a 2 Hz.
- `gestos_falsos` por teclado (`b`, `ol`, `a`, Intro) y con `palabra:=LOBO`: otro nodo recibe cada palabra parcial
  y la terminada.
- `simulacion.launch.py launch_rviz:=false palabra:=BOLA`: MoveIt arranca ("You can start planning now!"), no muere
  ningún proceso y los dos nodos publican. El único `[ERROR]` es el aviso de MoveIt de que no hay sensor 3D para el
  octomap, que no afecta.
