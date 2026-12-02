# Guía de Estudio — Firmware MPLAB (`PIC18F4550`)

Esta guía resume **qué hace cada archivo del microcontrolador**, cómo funcionan las **colas (encolar/desencolar)** y el **algoritmo LOOK**, para que puedas explicar y defender el proyecto con seguridad.

---

## 1. ¿Qué contiene esta carpeta?

| Archivo | Función |
| :--- | :--- |
| `config.h` | **Fusibles de configuración** (`#pragma config`) del PIC18F4550: reloj, reset, pines digitales y programación. |
| `LOGIC_TEST.c` | **Todo el firmware del controlador**: LCD 16×2, teclado 4×4, botones de pasillo, 9 LEDs, buzzer pasivo (música navideña + emergencia), algoritmo LOOK y comunicación UART 9600 bps. |
| `Elevador_Supremo.hex` | **Archivo binario compilado** (XC8 v6.20) listo para grabar en el PIC18F4550 con PICkit 3 o cargar en Proteus. |

---

## 2. Entendiendo `config.h` (los fusibles clave)

Los `#pragma config` se graban en la memoria de configuración del PIC **antes** de que corra `main()`. Para tu exposición, basta dominar estos 6:

| Fusible en `config.h` | Valor | ¿Por qué se puso así? |
| :--- | :--- | :--- |
| `FOSC` | `INTOSCIO_EC` | Usa el **oscilador interno** (no requiere cristal externo) y **libera el pin `RA6` (Pin 14)** como salida digital para el LED amarillo de E1. |
| `PBADEN` | `OFF` | Configura `RB0..RB4` como **pines digitales** al encender (por defecto arrancan como analógicos y bloquearían el LCD y los botones). |
| `PWRT` | `ON` | Espera ~65 ms al encender para que el voltaje de 5V se estabilice antes de inicializar el LCD 16×2. |
| `BOR` | `OFF` | Desactiva el *Brown-out Reset* para evitar reinicios accidentales por picos de corriente del buzzer en `RB5`. |
| `WDT` | `OFF` | Desactiva el *Watchdog Timer* para que el PIC no se reinicie solo durante la ejecución. |
| `MCLRE` / `LVP` | `OFF` / `OFF` | Permite operar sin resistencia externa obligatoria en MCLR y evita interferencias en `RB5` (pin del buzzer) al desactivar programación de bajo voltaje. |

---

## 3. Mapa de Pines del PIC18F4550

| Periférico | Pines del PIC18F4550 | Detalle |
| :--- | :--- | :--- |
| **Teclado 4×4** | Filas: `RA0..RA3` · Columnas: `RA4, RA5, RE0, RE1` | Columnas con resistencias pull-up externas de `10 kΩ` a `+5V`. |
| **Botones de pasillo** | `SUBIR` = `RB4` · `BAJAR` = `RB3` | Activos en bajo (`0` al presionar), con pull-up externo de `10 kΩ`. |
| **Buzzer pasivo** | `RB5` (Pin 38) | Onda cuadrada generada por software: **Jingle Bells** cuando hay ≥1 elevador activo, alarma ~833 Hz en emergencia `*`. |
| **LCD 16×2 (modo 4 bits)** | `RS=RD0`, `E=RD1`, `D4=RB0`, `D5=RB1`, `D6=RD4`, `D7=RB2` | Se escribe en dos mitades (nibbles) para ahorrar pines. |
| **9 LEDs (3 por elevador)** | **E1:** V=`RE2`, A=`RA6`, R=`RC0`<br>**E2:** V=`RC2`, A=`RD3`, R=`RD2`<br>**E3:** V=`RD7`, A=`RD6`, R=`RD5` | Verde = Sube · Amarillo = Puerta abierta (parpadea) · Rojo = Baja (o parpadea en emergencia). |
| **UART (9600 bps)** | `TX = RC6` (Pin 25) · `RX = RC7` (Pin 26) | Comunicación bidireccional con la PC (CH340G o Proteus COMPIM). |

---

## 4. Cómo funciona `LOGIC_TEST.c` paso a paso

### A. Arranque en `main()`
1. **Reloj interno a 8 MHz:** `OSCCON = 0x72;` y `while (!OSCCONbits.IOFS);` espera a que el reloj sea estable.
2. **Apagado de periféricos multiplexados:** El PIC18F4550 comparte pines con ADC, comparadores, USB, Timers y CCP. Por eso se ponen `ADCON1 = 0x0F`, `CMCON = 0x07`, `UCON = 0x00`, `T0CON = 0x00`, `CCP1CON = 0x00`, etc., garantizando que todos los pines se comporten como **entradas/salidas digitales puras**.
3. **Configuración de `TRISA..TRISE`** (`0` = salida, `1` = entrada), inicialización del **LCD** (`LCD_Init()`), **UART** (`UART_Init()`) y **pantalla de bienvenida de Homero** (`LCD_Bienvenida()`, que carga 6 caracteres personalizados en la CGRAM `0..5` en cuadrícula 3×2 durante 2 segundos).

### B. El bucle principal de 10 ms (arquitectura no bloqueante)
El PIC **nunca se congela** esperando a un elevador ni a una tecla. Cada vuelta del `while (1)` dura **10 ms** y hace 4 cosas:
1. **Lee el teclado 4×4** (`leer_teclado()`) y los **botones `RB4`/`RB3`** (`leer_boton()`) con antirrebote por software (exige 2 muestras estables = 20 ms + bloqueo temporal para evitar lecturas dobles).
2. **Ejecuta 10 ms de audio + UART:** un ciclo interno de 10 ms dividido en pasos de `50 µs` (`20` pasos/ms) que:
   - Invierte `LATBbits.LATB5` cada `buzz_half` pasos para generar las notas afinadas de **Jingle Bells** (`f = 10000 / buzz_half` Hz) o el tono de emergencia (`833 Hz`).
   - Vacía el buffer de salida UART (`UART_PumpTx()`) y procesa comandos entrantes (`UART_ProcessRx()`) continuamente.
3. **Actualiza toda la lógica** (`actualizar_todo()`):
   - Avanza los temporizadores de movimiento (`T_POR_PISO = 200` → 2.0 s/piso), puerta abierta (`T_ESPERA_IDLE = 1000` → 10 s, `T_ENCOLAR = 450` → 4.5 s, `T_BAJAR_PASAJ = 220` → 2.2 s) y parpadeo (`T_PARPADEO = 35` → 350 ms).
   - Controla la música navideña: suena si **al menos 1 elevador ≠ `LIBRE`** y no hay emergencia; si **todos los elevadores están `LIBRE`** (o entra emergencia `*`), llama a `beep_off()`, apaga el buzzer y **reinicia la canción al inicio** (`mel_idx = 0, mel_t = 0`).
   - Actualiza las 2 líneas del LCD (con caché `prev_l1`/`prev_l2` para no redibujar si el texto no cambió) y los 9 LEDs.
4. **Cada 250 ms (`cont_uart >= 25`):** envía una trama de telemetría completa `S,...` y la línea 2 del LCD `L,...` por UART a la interfaz.

---

## 5. Máquina de estados de cada elevador

Cada uno de los 3 elevadores (`e = 0, 1, 2`) está siempre en uno de 4 estados (más el modo global `emergencia`):

```mermaid
stateDiagram-v2
    [*] --> LIBRE
    LIBRE --> MOVIENDO : Nueva parada en otro piso
    LIBRE --> ESPERA_DEST : Llamada en su mismo piso
    MOVIENDO --> ESPERA_DEST : Llega a llamada de pasillo (U/D)
    MOVIENDO --> LLEGO : Llega solo a destino de cabina (C)
    ESPERA_DEST --> MOVIENDO : Cierra puerta (C o timeout) y hay paradas
    ESPERA_DEST --> LIBRE : Cierra puerta y sin paradas
    LLEGO --> MOVIENDO : Termina 2.2s y hay mas paradas
    LLEGO --> LIBRE : Termina 2.2s y sin paradas
```

---

## 6. Cómo funcionan las Colas (Encolar y Desencolar)

En el PIC existen **dos estructuras de cola** complementarias:

### 1) Cola de paradas por elevador: `paradas[3][100]` (máscara de bits)
En lugar de guardar una lista simple que podría llenarse o duplicarse, cada elevador `e` tiene un arreglo de 100 pisos (`1..99`), donde cada casilla guarda una **máscara de 3 bits**:
- `BIT_UP   = 0x01` → Alguien en ese piso pidió **SUBIR**.
- `BIT_DOWN = 0x02` → Alguien en ese piso pidió **BAJAR**.
- `BIT_DEST = 0x04` → Un pasajero dentro de la cabina eligió ese piso como **DESTINO**.

**¿Por qué usar máscara de bits?**  
Porque en el piso 5 pueden ocurrir **3 cosas a la vez** (alguien quiere bajarse ahí, alguien espera para subir y otro espera para bajar) sin sobreescribirse: `paradas[e][5] = BIT_UP | BIT_DOWN | BIT_DEST = 0x07`.

- **ENCOLAR (agregar a la cola):**
  - **Desde pasillo (`llamar_pasillo_piso`):** activa el bit con OR (`paradas[mejor][fl] |= bit`), despierta al elevador si estaba `LIBRE`, recalcula su objetivo con LOOK y avisa a la PC con `E,ENQ,e,fl,U/D`.
  - **Desde cabina (`encolar_destino_cabina`):** activa `paradas[w][num] |= BIT_DEST`, extiende el tiempo de puerta (`T_ENCOLAR`), recalcula objetivo y avisa a la PC con `E,ENQ,w,num,C`.
- **DESENCOLAR (sacar de la cola al atender):**
  - Ocurre en `atender_llegada(e)` cuando `piso[e] == objetivo[e]`.
  - Si tenía `BIT_DEST`, apaga ese bit (`&= ~BIT_DEST`) y envía `E,DEQ,e,fl,C`.
  - Con `consumir_pickup()` atiende las llamadas de pasillo **que coincidan con la dirección actual** (`BIT_UP` si sube, `BIT_DOWN` si baja), o la opuesta si ya no hay más peticiones adelante (giro LOOK), enviando `E,DEQ,e,fl,U/D`.

### 2) Cola FIFO de cabinas esperando destino: `cola_espera[3]`
Si el Elevador 1 abre puerta para que el usuario escriba su destino y 1 segundo después el Elevador 2 también abre puerta, **¿a cuál elevador se le asignan los números que teclees?**
- `agregar_cola_espera(e)` mete al elevador al final de `cola_espera[3]` (orden **FIFO**: primero en entrar, primero en salir).
- `elev_esperando()` siempre devuelve el elevador en `cola_espera[0]` (el primero que abrió).
- Cuando ese elevador cierra puerta (`quitar_cola_espera(e)`), el teclado pasa automáticamente al siguiente en espera. Así el teclado **nunca salta de cabina** a mitad de una captura.

---

## 7. El Algoritmo LOOK Colectivo

El proyecto implementa **LOOK colectivo con despacho por costo mínimo**, el mismo principio que usan los elevadores reales.

### ¿Qué diferencia a LOOK de otros algoritmos?
- **FIFO puro:** atiende en el orden exacto en que llegaron las llamadas (hace viajes largos innecesarios de ida y vuelta).
- **SCAN (algoritmo del elevador clásico):** recorre siempre hasta el piso 1 y hasta el piso máximo `N`, aunque no haya nadie allí.
- **LOOK (el nuestro):** recorre en su dirección actual atendiendo todas las paradas de paso, pero **mira hacia adelante** y **da la vuelta justo en la última petición real** (`max_p` si sube, `min_p` si baja), sin viajar a pisos vacíos.

### Parte 1: Selección del siguiente piso (`siguiente_objetivo(e)`)
1. Escanea `paradas[e][1..num_pisos]` para encontrar la petición más baja (`min_p`) y la más alta (`max_p`). Si no hay ninguna, el elevador pasa a `LIBRE`.
2. **Si va `SUBIENDO`:**
   - Llama a `buscar_arriba(e, max_p)`: busca el piso más cercano arriba que tenga `BIT_DEST`, `BIT_UP` o que sea `max_p`.
   - Si ya no hay nada arriba, **invierte dirección a `BAJANDO`** y llama a `buscar_abajo(e, min_p)`.
3. **Si va `BAJANDO`:**
   - Exactamente simétrico: primero `buscar_abajo(e, min_p)`; si no hay nada abajo, invierte a `SUBIENDO` y llama a `buscar_arriba(e, max_p)`.
4. **Si estaba `QUIETO`:** elige la parada más cercana a su piso actual y fija la dirección hacia ella.

### Parte 2: ¿Qué elevador atiende cada llamada? (`costo_elevador(e, p_usr, dir)`)
Cuando llega una llamada de pasillo, el PIC evalúa el **costo en décimas de piso** de los 3 elevadores y elige el de **menor costo** (y emite `E,DSP,...` a la PC para graficar la decisión):

| Situación del elevador `e` | Fórmula de costo | Interpretación |
| :--- | :--- | :--- |
| **`LIBRE`** | `|piso - p_usr| × 10` | Solo distancia directa. |
| **`MOVIENDO` en la misma dirección y le queda de paso** | `|p_usr - piso| × 10 + inter × 5` | **Prioridad alta:** lo recoge en el camino con leve penalización por paradas intermedias (`inter`). |
| **`MOVIENDO` en sentido contrario o ya lo pasó** | `|lejano - piso|×10 + |lejano - p_usr|×10 + inter×8 + 10` | Penaliza porque primero debe terminar su recorrido hasta `lejano` y regresar. |
| **`LLEGO` (bajando pasajeros)** | `4` si ya está ahí; si no `dist×10 + 18 + carga×8` | Penaliza el tiempo de puerta + carga actual. |
| **`ESPERA_DEST` (abordando)** | `6` si ya está ahí; si no `dist×10 + 38 + carga×10` | Penaliza más porque está esperando que el usuario elija destino. |

---

## 8. Preguntas típicas de evaluación (guía rápida)

1. **¿Por qué usan interrupción en UART RX (`isr()`)?**  
   Porque si el PIC está dibujando en el LCD o generando un tono en el buzzer, un byte entrante por `RC7` podría perderse. La interrupción `RCIF` lo guarda al instante en un buffer circular de 64 bytes (`rx_ring`) y `UART_ProcessRx()` lo procesa después sin perder comandos.
2. **¿Cómo generan música sin bloquear los elevadores ni el teclado?**  
   El bucle principal corre en pasos de `50 µs` contando `buzz_cnt` hasta `buzz_half` para invertir `RB5`, y entre pasos bombea el UART. Cada 10 ms `actualizar_todo()` cambia la nota según la tabla `MEL_N[]`/`MEL_D[]`. No se usan pausas largas bloqueantes (`__delay_ms(500)`).
3. **¿Por qué `paradas[3][100]` usa bits en vez de solo `0` o `1`?**  
   Para distinguir si en un mismo piso hay una llamada de **subida**, una de **bajada** y/o un **destino de cabina**, y que LOOK solo consuma la dirección correcta al pasar.
4. **¿Qué pasa si intento cambiar el número de pisos mientras un elevador se mueve?**  
   `elevadores_en_ejecucion()` lo detecta, rechaza el cambio, muestra `ERR:Elev activo!` en el LCD y manda `E,ERR,CFG` a la interfaz para evitar estados inconsistentes.
