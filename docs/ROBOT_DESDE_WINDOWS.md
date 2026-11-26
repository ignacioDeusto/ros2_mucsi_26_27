# Robot real desde un portátil con Windows

El entorno está pensado para el PC Linux del laboratorio (`network_mode: host`). En Windows hay que
hacer que WSL se comporte como ese PC: **Docker Engine dentro de Ubuntu (WSL)** y **WSL en modo espejo**.
No usar Docker Desktop para el robot real: su proxy de red añade retrasos y el robot para el programa
(ver "Por qué" al final).

Para demos y pruebas importantes, mejor el PC Linux del laboratorio.

## Instalación (una vez)

1. **Docker Desktop fuera de WSL**: Settings → Resources → WSL integration → desmarcar la distro de
   Ubuntu → Apply. Cerrar Docker Desktop (y quitar "Start Docker Desktop when you sign in").
2. **Modo espejo**: crear `%USERPROFILE%\.wslconfig` con
   ```ini
   [wsl2]
   networkingMode=mirrored
   ```
   y ejecutar `wsl --shutdown`. Comprobar dentro de Ubuntu con `ip -4 addr` que aparece la misma IP
   que en Windows (`ipconfig`).
3. **Docker Engine en Ubuntu** (desde Ubuntu):
   ```bash
   sudo apt install docker.io docker-compose-v2 docker-buildx
   sudo usermod -aG docker $USER      # cerrar y abrir la terminal
   ```
   Si quedaron enlaces de Docker Desktop: `sudo find /usr/local/lib/docker/cli-plugins -lname '*docker-desktop*' -delete`
   (`docker compose version` debe decir `2.x ... ubuntu`).
4. **Firewall de Hyper-V** (en modo espejo filtra lo que entra a WSL). PowerShell **como administrador**:
   ```powershell
   New-NetFirewallHyperVRule -Name "UR-driver" -DisplayName "Driver UR (robot -> WSL)" -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol TCP -LocalPorts 50004,50030-50062
   ```
5. **Imagen** (desde Ubuntu, en la carpeta del repo): `touch ~/.Xauthority` y `./lab.sh iniciar --lab`.
   La primera vez construye la imagen (20–30 min).

## Uso en el laboratorio

1. Cable Ethernet al switch del robot (IP por DHCP, `10.172.21.x`).
2. Desde Ubuntu, en la carpeta del repo:
   ```bash
   ./lab.sh iniciar --lab
   ./lab.sh robot 205
   ```
3. En la consola del robot: programa External Control, Host IP = IP del portátil (`ip -4 addr` en
   Ubuntu), puerto `50051` (203: 50031, 204: 50041, 205: 50051, 206: 50061). Play.
4. En otra terminal: `./lab.sh terminal` y lanzar el script. Solo `ros_workspace/` está montado en el
   contenedor; para un ejemplo de fuera: `docker cp ejemplos/control_robot.py proyecto-grupo-2-local_laboratorio-1:/tmp/`
   y luego `python3 /tmp/control_robot.py`.

## Comandos para las primeras pruebas (escena y coger/soltar)

Todo desde Ubuntu (WSL), en la carpeta del repo. Cada bloque `ros2`/`python3` va dentro del contenedor
(`./lab.sh terminal`), y en cada terminal nueva hay que hacer antes:
```bash
cd /home/laboratorio/ros_workspace && source install/setup.bash
```

**Preparar** (cada vez que se cambie código o `mesa.yaml`, porque el script lee el `mesa.yaml` instalado):
```bash
./lab.sh iniciar --lab
./lab.sh compilar
```

**Simulación**:
1. Terminal 1: `./lab.sh sim 205` (se abre RViz).
2. Terminal 2 (`./lab.sh terminal`):
   ```bash
   ros2 run signos_robot escena                                  # opcional: solo ver la escena en RViz
   python3 pruebas/prueba_coger_soltar.py --sim                  # coge la B y la deja en el hueco 0
   python3 pruebas/prueba_coger_soltar.py --sim --letra A --hueco 1
   ```
   El script carga la escena él mismo y, en cada ejecución, vuelve a poner las fichas en la bandeja.

**Robot real** (siempre con alguien en la seta de emergencia):
1. Terminal 1: `./lab.sh robot 205`.
2. En la consola del robot: External Control → Play (ver "Uso en el laboratorio").
3. Terminal 2 (`./lab.sh terminal`):
   ```bash
   python3 pruebas/prueba_coger_soltar.py --en-aire             # ensayo 5 cm por encima de la mesa
   python3 pruebas/prueba_coger_soltar.py --letra B --hueco 0   # de verdad
   ```
   Cuando la pinza se para encima de la posición que dice `mesa.yaml`, se coloca la ficha debajo y se
   pulsa Enter. Si se cierra por encima o por debajo de la ficha, se ajusta `mesa.z` en `mesa.yaml` y se compila.
   Si el robot da `CONTROL_FAILED`, el programa External Control se ha parado: volver a darle a Play.

**Tests** (sin ROS lanzado):
```bash
cd /home/laboratorio/ros_workspace/src/signos_robot && python3 -m pytest -q
```

## Por qué

- El driver de UR es un bucle de 500 Hz: el robot espera un comando del PC cada 2 ms y, si pasan más
  de `robot_receive_timeout` sin recibirlo, para el programa (sin error en la consola del PC).
- Con Docker Desktop el motor vive en otra VM y `network_mode: host` es la red de esa VM. "Enable host
  networking" reenvía los puertos con un programa en Windows que a veces retrasa paquetes más de
  200 ms → cortes a mitad de movimiento. Además el driver detecta la IP interna (192.168.65.x) y el
  robot no puede conectarse de vuelta.
- Con Docker Engine en WSL + modo espejo, el contenedor usa directamente la IP del portátil y el
  kernel reenvía los paquetes. Probado con el robot 205 y el timeout por defecto (0.04 s):
  `control_robot.py` completo sin cortes.
- Si algún día se corta a mitad de movimiento, se puede añadir `robot_receive_timeout="0.2"` (máximo
  del driver) a la llamada `ur_ros2_control` de `urdf/ur3e_rg2_comun.urdf.xacro`.
