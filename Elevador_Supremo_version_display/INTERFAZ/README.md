# Guía de Estudio — Interfaz Python, Conexión Serial USB y Sincronización

Esta guía explica cómo funciona [interfaz_elevador.py](file:///d:/UNIVERSIDAD/UNIVERSIDAD/Arq/Elevador_Supremo_version_display/INTERFAZ/interfaz_elevador.py), con énfasis en la **conexión serial USB (CH340G / Proteus)**, la **sincronización en tiempo real con el PIC18F4550**, el manejo de **colas (encolar/desencolar)** y la visualización del **algoritmo LOOK**.

---

## 1. Arquitectura general: ¿Quién decide qué?

El sistema sigue un modelo **Maestro-Monitor**:
- **El PIC18F4550 es el único cerebro:** ejecuta el algoritmo LOOK, calcula costos, mueve los elevadores, controla LEDs, LCD y buzzer.
- **La interfaz Python (`Tkinter` + `pyserial`) es el monitor y control remoto:** envía pulsaciones/comandos al PIC por UART y dibuja en tiempo real exactamente lo que el PIC reporta (a 30 FPS).

```mermaid
flowchart LR
    PIC["PIC18F4550\nRC6 (TX) / RC7 (RX)\n9600 bps 8N1"] <-->|"TTL 5V cruzado\nTX↔RX + GND"| USB["CH340G USB-TTL\n(o COMPIM COM1↔COM2)"]
    USB <-->|"Puerto COM\n(ej. COM6 / COM2)"| PY["interfaz_elevador.py\npyserial no bloqueante\nBucle 30 FPS (_tick)"]
```

---

## 2. Cómo se hizo la conexión Serial USB

### A. Conexión física (Módulo CH340G ↔ PIC18F4550)
El PIC18F4550 no habla USB directamente en este firmware, sino **UART TTL a 5V** (`9600 baudios, 8 bits de datos, sin paridad, 1 bit de parada`). El chip **CH340G** traduce esas señales TTL a un puerto **COM virtual** en Windows:

| Pin en CH340G | Conecta a | Motivo |
| :--- | :--- | :--- |
| **`RXD`** | **Pin 25 (`RC6 / TX`)** del PIC | Lo que transmite el PIC entra al receptor del CH340G. |
| **`TXD`** | **Pin 26 (`RC7 / RX`)** del PIC | Lo que envía la PC entra al receptor del PIC. |
| **`GND`** | **`GND`** de la protoboard | Referencia común de voltaje (sin GND común llegan bytes basura). |
| **Jumper `5V ↔ VCC`** | **Puesto** en el módulo CH340G | Alimenta el conversor lógico a 5V para igualar los niveles TTL del PIC. |

*(En **Proteus**, se reemplaza el CH340G por el componente `COMPIM` en `COM1` unido mediante un par virtual `COM1 ↔ COM2` de VSPD, y la interfaz se conecta a `COM2`.)*

### B. Cómo abre y gestiona el puerto Python (`pyserial`)
1. **Autodetección de puerto (`_refresh_ports`):** usa `serial.tools.list_ports.comports()` para listar los puertos reales de Windows con su descripción y preselecciona automáticamente el primero que contenga `CH340`, `CH341`, `CP210`, `FTDI`, `USB-SERIAL` o `UART`.
2. **Apertura no bloqueante (`_toggle_connect`):**
   ```python
   self.ser = serial.Serial(port, 9600, timeout=0, write_timeout=0.15)
   ```
   El punto clave es **`timeout=0`**: leer del puerto **nunca congela la ventana gráfica**.
3. **Envío ordenado por cola (`tx_queue` + `_pump_tx`):**
   - Cada botón que presionas en la interfaz no escribe directo al puerto, sino que encola el comando ASCII en `self.tx_queue` (`deque`).
   - En cada tick (cada 33 ms), `_pump_tx()` saca un comando de la cola y lo envía (`ser.write(cmd)`), evitando saturar el buffer de recepción del PIC (64 bytes) durante ráfagas como `+5 peticiones aleatorias`.
4. **Recepción por buffer de líneas (`_poll_serial`):**
   - Consulta `self.ser.in_waiting`; si hay bytes disponibles, los lee todos de golpe y los concatena en `self.rx_buffer`.
   - Divide por saltos de línea `\n` (`while "\n" in self.rx_buffer:`) para procesar **únicamente tramas completas**, incluso si un mensaje llegó partido en dos lecturas USB.

---

## 3. Protocolo y Sincronización Bidireccional (lo más importante)

Toda la comunicación son **líneas de texto ASCII terminadas en `\n`**, fáciles de depurar en la pestaña **Conexión → REGISTRO**.

### A. Comandos que la PC envía al PIC (TX)

| Trama | Cuándo se envía | Qué hace el PIC |
| :--- | :--- | :--- |
| `K:X\n` | Al pulsar cualquier tecla del teclado 4×4 (`0-9, A-D, *, #`) | Ejecuta `procesar_tecla(X)` exactamente como si se pulsara en el teclado físico. |
| `H:U\n` / `H:D\n` | Al pulsar `▲ SUBIR` o `▼ BAJAR` | Ejecuta `llamar_pasillo(SUBIENDO/BAJANDO)`. |
| `C:05,U\n` | Botón `⚡ +5 peticiones aleatorias` | Llama directamente al piso `05` en dirección `U` (`llamar_pasillo_piso`). |
| `N:12\n` | Al cambiar el número de pisos (`4..99`) | Ejecuta `cambiar_num_pisos(12)` si todos los elevadores están `LIBRE`. |
| `R\n` | Al pulsar `↻` (reiniciar) | Ejecuta `reiniciar_sistema()` y vuelve a mostrar la bienvenida de Homero. |

### B. Telemetría que el PIC envía a la PC (RX)

| Trama | Frecuencia | Significado |
| :--- | :--- | :--- |
| **`S,...`** | Cada 250 ms y en cada cambio de estado | **Foto completa del sistema** (pisos, estados, objetivos, puertas, emergencia, `N`, máscaras de colas y bit de parpadeo LED). |
| **`E,DSP,fl,dir,e,c0,c1,c2`** | Al llegar llamada de pasillo | Reporta el piso, dirección, elevador ganador `e` y los 3 costos calculados por LOOK (`÷ 10.0`). |
| **`E,ENQ,e,fl,tipo`** | Al encolar una parada | Agrega la petición (`U`, `D` o `C`) a la cola visual del elevador `e`. |
| **`E,DEQ,e,fl,tipo`** | Al llegar y atender una parada | Retira la petición de la cola visual (y si es `C`, programa la salida del pasajero 1 s después). |
| **`E,BL,0` / `E,BL,1`** | En cada cambio de parpadeo (350 ms) | Sincroniza en vivo el encendido/apagado de los LEDs amarillos y rojos con el PIC físico. |
| **`E,CFG,n,0`** / **`E,ERR,CFG`** | Al cambiar `N` | Confirma nuevo número de pisos o notifica rechazo porque hay elevadores activos. |
| **`E,EMG,1` / `E,EMG,0`** | Al pulsar `*` | Activa o desactiva el estado de emergencia en la interfaz. |
| **`E,RST`** | Al reiniciar el PIC | Limpia las peticiones activas en la interfaz. |
| **`L,<16 chars>`** | Al cambiar la línea 2 del LCD y cada 250 ms | Espeja **exactamente** el texto del display físico 16×2 en la pestaña **Teclado**. |

### Desglose de una trama `S,...` real
```text
S, 05W009, 06U100, 12I000, 0, 12, 00000,007FE, 00200,00000, 00000,00000, 1
│  ││││││                  │  │   └────────────── 6 máscaras HEX ──────┘  └─ BL (parpadeo LEDs: 1=ON, 0=OFF)
│  │││││└─ Puerta (0..9)   │  └─ Num. pisos N (04..99)
│  │││└┴── Objetivo (00)   └──── Emergencia (0=Normal, 1=Emergencia)
│  ││└──── Estado (I=Libre, U=Sube, D=Baja, W=Espera dest, O=Llegó, E=Emerg)
│  └┴───── Piso actual (05)
```

### C. Los 4 mecanismos que garantizan sincronización perfecta

1. **Autocorrección por máscaras hexadecimales (`_reconcile_stop_masks`):**  
   Cada trama `S,...` incluye 6 números hexadecimales de 5 dígitos (`PK0,DS0, PK1,DS1, PK2,DS2`, 20 bits cada uno = pisos 1..20). Si alguna vez se perdiera un evento `E,ENQ` o `E,DEQ` por ruido en el cable USB, la interfaz compara su lista `active_requests` contra las máscaras reales del PIC y **agrega o quita automáticamente** lo que falte o sobre.
2. **LEDs 100% sincronizados con el hardware (`E,BL` + `BL`):**  
   La interfaz **no inventa su propio parpadeo**. Cada vez que el PIC invierte su variable `parpadeo` (cada 350 ms mientras hay puerta abierta o emergencia), envía `E,BL,1` o `E,BL,0` y además incluye `BL` al final de `S,...`. Así los mini-LEDs en pantalla parpadean al mismo tiempo que los LEDs de la protoboard.
3. **Cambio seguro de número de pisos `N` (Debounce + `_pending_n_value`):**  
   Al pulsar `+` o `−`, Python espera **260 ms** (`after(260, _apply_floors)`) antes de mandar `N:XX` para no saturar el UART si haces varios clics rápidos. Mientras espera confirmación del PIC (`E,CFG` o `S,...`), guarda `_pending_n_value` para que una trama `S,...` vieja que ya venía en camino no devuelva el contador al valor anterior.
4. **Animación suave a 30 FPS sobre datos discretos (`_tick`):**  
   El PIC reporta pisos enteros (`1 → 2 → 3`) cada 2 segundos. Para que el movimiento se vea fluido en pantalla, `_tick()` corre cada **33 ms** e interpola suavemente `self.pos[i]` hacia `self.floors[i]` y `self.door_open_pct[i]` hacia `self.door_target_pct[i]`.

---

## 4. Colas, Encolar, Desencolar y LOOK en la Interfaz

### A. Cómo representa la interfaz las colas
Cada petición pendiente se guarda como un objeto `RequestItem(req_id, elev, floor, kind)` dentro de `self.active_requests`:
- `req_id`: número consecutivo (`#1, #2, #3...`) que indica antigüedad.
- `elev`: elevador asignado (`0, 1, 2`).
- `floor`: piso (`1..99`).
- `kind`: `"U"` (pasillo subir), `"D"` (pasillo bajar) o `"C"` (destino de cabina).

### B. Encolar (`_register_enqueue`) y Desencolar (`_register_dequeue`)
- **Al recibir `E,ENQ` → `_register_enqueue()`:**
  1. Evita duplicar la misma petición `(elev, floor, kind)`.
  2. Si `kind == "C"` (alguien entró y marcó destino), llama a `_add_passenger()` para agregar uno de los **5 personajes Simpson** (`Marge, Homero, Bart, Lisa, Maggie`) dentro de la cabina. Si ya hay **13 pasajeros**, bloquea el ingreso y muestra la alerta roja de capacidad máxima durante 5 segundos.
  3. Incrementa `total_enqueued`, activa el destello `+ENC` en la pestaña **Colas**, registra el evento en el log de flujo y dibuja el **aro de color** en el pozo (naranja = pasillo, cian = destino; el color se degrada con `ring_tone()` según antigüedad).
- **Al recibir `E,DEQ` → `_register_dequeue()`:**
  1. Retira la petición de `self.active_requests`.
  2. Si `kind == "C"`, marca `exit_at = now + 1.0` a los pasajeros de ese piso para que **se vean al abrir la puerta sólida y desaparezcan 1 segundo después**.
  3. Incrementa `total_dequeued` y muestra `-DES` en la pestaña **Colas**.

### C. Visualización del Algoritmo LOOK (`_ordered_requests_for_elev` y `_draw_algo_panel`)
- **Ordenamiento LOOK en la pestaña Colas (`_ordered_requests_for_elev`):**  
  No muestra las peticiones por orden de llegada, sino en el **orden real en que LOOK las visitará**:
  - Si el elevador sube (`"U"`): primero los pisos `>= pos` en orden ascendente, luego los pisos `< pos` en orden descendente.
  - Si el elevador baja (`"D"`): primero los pisos `<= pos` en orden descendente, luego los pisos `> pos` en orden ascendente.
  - Coloca siempre primero el piso `target` actual marcado con `▶`.
- **Pestaña LOOK (`_draw_algo_panel`):**
  1. **Etapa activa (1 a 5):** ilumina en tiempo real `1.Petición → 2.Costo → 3.Encolar → 4.LOOK → 5.Puerta`.
  2. **Comparación de costos:** grafica las 3 barras de costo recibidas de `E,DSP` y resalta en verde (`★`) el elevador elegido por el PIC.
  3. **Estado actual:** resume piso, dirección, objetivo y tamaño de cola de `E1`, `E2` y `E3`.

---

## 5. Preguntas típicas de evaluación (guía rápida)

1. **¿Por qué la interfaz no se congela al leer el puerto USB?**  
   Porque `pyserial` se abre con `timeout=0` y se lee dentro del bucle periódico `_tick()` de Tkinter cada 33 ms usando `in_waiting` y un `rx_buffer` que ensambla líneas completas hasta `\n`.
2. **¿Qué pasa si se pierde un paquete serial entre el PIC y la PC?**  
   Cada 250 ms el PIC envía la trama completa `S,...` con las máscaras hexadecimales de todas las paradas activas. `_reconcile_stop_masks()` compara esas máscaras con `active_requests` y resincroniza la interfaz automáticamente.
3. **¿Cómo saben exactamente que un pasajero entró al elevador para dibujarlo?**  
   Una llamada de pasillo (`U`/`D`) solo indica que alguien llamó afuera. El personaje Simpson únicamente se agrega cuando se recibe `kind == "C"` (destino marcado dentro de la cabina), se oculta detrás de las puertas sólidas mientras viaja, y desaparece 1 segundo después de recibir `E,DEQ` al llegar a su piso.
4. **¿Qué ocurre si el usuario desconecta el cable USB o no ha conectado el PIC?**  
   `_poll_serial()` y `_pump_tx()` capturan la excepción de `pyserial`, cierran el puerto limpiamente en `_disconnect()`, cambian la pastilla superior a `● SIN PIC` y bloquean envíos hasta volver a conectar.
