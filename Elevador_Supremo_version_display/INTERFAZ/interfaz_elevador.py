# -*- coding: utf-8 -*-
"""
ELEVADOR SUPREMO — INTERFAZ RESPONSIVA EN VIVO (PIC18F4550 + UART 9600 bps)
Diseno limpio estilo Simulador, adaptable desde ventanas compactas junto a Proteus
(440x480) hasta pantalla completa:
  - Torre animada de 3 elevadores y N pisos (4..20) con apertura/cierre suave de puertas.
  - Aros por peticion con degradado de tonalidad (1a peticion = tono fuerte -> posteriores = tono suave)
    y aros concentricos si confluyen en un mismo piso.
  - Panel lateral/inferior responsivo con 3 pestanas limpias sin ruido visual:
      1) Colas y Flujo   : carriles activos E1/E2/E3 + flujo en vivo (+ENCOLAR / -DESENCOLAR).
      2) Algoritmo LOOK  : etapas activas, comparacion de costos E1/E2/E3 y regla actual.
      3) Conexion/Control: enlace UART 9600 bps, LCD espejo, botones de prueba y log serial.

Ejecutar:
    python interfaz_elevador.py
"""
from collections import deque
from dataclasses import dataclass, field
import random
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

try:
    import serial
    import serial.tools.list_ports
    HAS_SERIAL = True
except ImportError:
    HAS_SERIAL = False


# ===================== PALETA PERSONALIZADA (MODO NOCHE / MODO DIA) =====================
# Paleta base: ["#0a0908", "#49111c", "#f2f4f3", "#a9927d", "#5e503f"]
THEMES = {
    "night": {
        "bg_root":     "#1b1714",   # Carbon calido medio (menos negro)
        "bg_header":   "#5c1826",   # Vino borgoña luminoso
        "bg_panel":    "#241f1b",   # Panel cafe-carbon claro
        "bg_card":     "#2e2823",   # Tarjeta bronce oscuro
        "bg_canvas":   "#1f1b17",   # Fondo torre legible
        "bg_shaft":    "#2a241f",   # Interior de pozo bien distinguible
        "bg_log":      "#181411",   # Consola
        "border":      "#7a6855",   # Borde bronce visible
        "grid":        "#b8a18c",   # Trazado de pisos (arena luminosa)
        "grid_shaft":  "#73624f",   # Trazado dentro de pozos
        "floor_alt":   "#25201c",   # Banda alternada por piso
        "cable":       "#b8a18c",
        "txt_main":    "#f2f4f3",   # Marfil brillante
        "txt_title":   "#d6c0ab",   # Arena clara muy legible
        "txt_sub":     "#cbb59f",
        "txt_soft":    "#ebe5df",
        "txt_dim":     "#a6937f",
        "txt_header":  "#f2f4f3",
        "btn_bg":      "#6b5c49",   # Botones bronce medio
        "btn_hover":   "#82705a",
        "btn_blue":    "#6e2030",   # Acento vino bien visible
        "btn_blue_hi": "#8a2b3e",
        "btn_green":   "#2a7d4d",
        "btn_red":     "#91242e",
        "btn_emg":     "#c7242c",
        "btn_amber":   "#a6682e",
        "cab_body":    "#f2f4f3",
        "cab_door":    "#b8a18c",
        "cab_door_bd": "#5e503f",
        "cab_lit":     "#ffe89e",
        "cab_border":  "#d6c0ab",
        "cab_txt":     "#0a0908",
        "lane_bg":     "#29231e",
        "lane_pill":   "#362e28",
        "lane_next":   "#6e2030",
        "stage_act":   "#6e2030",
        "bar_bg":      "#29231e",
        "bar_fill":    "#b8a18c",
        "green":       "#3be07e",
        "yellow":      "#ffd43b",
        "red":         "#ff5c5c",
        "cyan":        "#5cd6ff",
        "orange":      "#ffbc36",
    },
    "day": {
        "bg_root":     "#f5f1ec",   # Crema pastel muy suave
        "bg_header":   "#7a3b47",   # Vino rosado pastel
        "bg_panel":    "#faf8f5",   # Marfil luminoso
        "bg_card":     "#f2ece4",   # Arena pastel
        "bg_canvas":   "#fcfbf9",   # Blanco calido pastel
        "bg_shaft":    "#efe8df",   # Pozo beige pastel
        "bg_log":      "#ffffff",   # Consola blanca limpia
        "border":      "#d1c1b0",   # Taupe pastel
        "grid":        "#b59f89",   # Trazado de pisos pastel nitido
        "grid_shaft":  "#d4c5b5",   # Trazado pastel dentro de pozos
        "floor_alt":   "#f5f0e9",   # Banda alternada pastel
        "cable":       "#8a7764",
        "txt_main":    "#2b2420",   # Carbon calido suave
        "txt_title":   "#7a3b47",   # Vino pastel
        "txt_sub":     "#7a6a5a",   # Cafe suave
        "txt_soft":    "#3d332c",
        "txt_dim":     "#9c8b79",
        "txt_header":  "#faf8f5",
        "btn_bg":      "#8a7764",   # Bronce pastel
        "btn_hover":   "#a18d79",
        "btn_blue":    "#7a3b47",   # Vino pastel
        "btn_blue_hi": "#944c5a",
        "btn_green":   "#4e8f6b",   # Verde salvia pastel
        "btn_red":     "#b3525b",   # Coral vino pastel
        "btn_emg":     "#c94a53",   # Rojo emergencia pastel
        "btn_amber":   "#c2844c",   # Durazno ambar pastel
        "cab_body":    "#faf8f5",
        "cab_door":    "#c7b5a3",
        "cab_door_bd": "#8a7764",
        "cab_lit":     "#ffeb99",
        "cab_border":  "#7a3b47",
        "cab_txt":     "#2b2420",
        "lane_bg":     "#efe8df",
        "lane_pill":   "#faf8f5",
        "lane_next":   "#7a3b47",
        "stage_act":   "#7a3b47",
        "bar_bg":      "#e8dfd4",
        "bar_fill":    "#a9927d",
        "green":       "#3b8c5c",
        "yellow":      "#c49321",
        "red":         "#c44550",
        "cyan":        "#2d8ca8",
        "orange":      "#c97a2b",
    },
}

PAL = dict(THEMES["night"])


def ring_tone(kind: str, rank: int, total: int):
    """
    Devuelve (color_aro, color_halo, grosor) segun orden de peticion.
    rank=0 -> tono mas fuerte y vivo; conforme aumenta rank va bajando la tonalidad.
    """
    denom = max(5, total - 1)
    t = min(1.0, max(0.0, rank / float(denom)))
    if kind in ("U", "D"):
        # Naranja vivo (#ff8c00) -> Ambar suave (#85643c)
        r = int(255 + (133 - 255) * t)
        g = int(142 + (100 - 142) * t)
        b = int(0   + (60  - 0)   * t)
    else:
        # Cian vivo (#00e5ff) -> Azul acero suave (#4a7c91)
        r = int(0   + (74  - 0)   * t)
        g = int(232 + (124 - 232) * t)
        b = int(255 + (145 - 255) * t)

    col = f"#{r:02x}{g:02x}{b:02x}"
    halo = f"#{int(r * 0.42):02x}{int(g * 0.42):02x}{int(b * 0.42):02x}"
    width = round(max(1.4, 3.0 - 1.4 * t), 2)
    return col, halo, width


@dataclass
class RequestItem:
    req_id: int
    elev: int       # 0, 1, 2
    floor: int      # 1..20
    kind: str       # "U", "D", "C"
    ts: float = field(default_factory=time.time)


@dataclass
class SimElevator:
    idx: int
    floor: int
    pos: float = 1.0
    target: int = 0
    pickup_stops: dict = field(default_factory=dict)
    dest_stops: set = field(default_factory=set)
    state: str = "I"          # I, U, D, W, O, E
    prev_state: str = "I"
    move_dir: str = ""        # "U", "D", ""
    door_timer: int = 0
    boarding_timer: int = 0
    boarding_count: int = 0
    door_open_pct: float = 0.0

    def __post_init__(self):
        self.pos = float(self.floor)

    @property
    def all_stops(self) -> set:
        return set(self.pickup_stops.keys()) | self.dest_stops

    @property
    def has_stops(self) -> bool:
        return bool(self.pickup_stops or self.dest_stops)


class InterfazElevadorApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Elevador Supremo — Monitor en Vivo (PIC18F4550)")
        self.root.geometry("980x660")
        self.root.minsize(440, 480)
        self.root.configure(bg=PAL["bg_root"])

        # Conexion y modo
        self.theme_name = "night"
        self._theme_widgets = []
        self.ser = None
        self.connected = False
        self.mode_var = tk.StringVar(value="SIMULACION")
        self.port_var = tk.StringVar(value="")
        self.baud_var = tk.StringVar(value="9600")
        self.num_floors = tk.IntVar(value=12)

        # Cola serializada UART y debounce de cambio de pisos
        self.tx_queue = deque()
        self.rx_buffer = ""
        self._rx_frames_count = 0
        self._pending_n_value = None
        self._pending_n_until = 0.0
        self._pic_synced_n = False
        self._user_editing_n = False
        self._n_debounce_id = None
        self._last_confirmed_n = 12

        # Layout responsivo ("horizontal" o "vertical")
        self._layout_orient = None

        # Estado visual compartido
        self.floors = [1, 6, 12]
        self.pos = [1.0, 6.0, 12.0]
        self.states = ["I", "I", "I"]
        self.targets = [0, 0, 0]
        self.door_open_pct = [0.0, 0.0, 0.0]
        self.door_target_pct = [0.0, 0.0, 0.0]
        self.emergency = False
        self.buzzer_active = False
        self.blink_on = True
        self._blink_counter = 0

        # LCD espejo y pantalla de bienvenida (Homero 2 s)
        self.lcd_line1_txt = "1:01  2:06  3:12"
        self.lcd_line2_txt = "Listo (LOOK 3E) "
        self._pic_lcd2_txt = ""
        self.last_status_msg = "Listo (LOOK 3E)"
        self._splash_until = time.time() + 2.4
        self._splash_visible = False

        # Seguimiento ordenado de peticiones (aros graduados + flujo) y pasajeros pixel-art (max 13/elev)
        self.req_seq = 0
        self.active_requests: list[RequestItem] = []
        self.cab_passengers: list[list[dict]] = [[], [], []]
        self._pax_variant_seq = 0
        self._cap_alert_until = 0.0
        self._cap_alert_text = ""
        self.total_enqueued = 0
        self.total_dequeued = 0 
        self.lane_flash = [("", 0.0), ("", 0.0), ("", 0.0)]

        # Visualizador del algoritmo LOOK
        self.algo_stage = 0
        self.algo_stage_until = 0.0
        self.last_dispatch = {
            "floor": None,
            "dir": "",
            "chosen": None,
            "costs": [0.0, 0.0, 0.0],
            "reasons": ["Libre", "Libre", "Libre"],
            "summary": "Sin llamadas aún",
        }

        # Motor local de simulacion y estado del teclado 4x4
        self.sim_elevs = [SimElevator(1, 1), SimElevator(2, 6), SimElevator(3, 12)]
        self.sim_wait_queue: list[int] = []
        self.sim_active_idx = 0
        self.kp_mode = 0          # 0=normal/destino | 1=A (Sel.Piso) | 2=espera SUBIR/BAJAR
        self.kp_buf = ""
        self.kp_floor = 0
        self._port_map: dict[str, str] = {}

        # Firmas para redibujado eficiente
        self._last_bld_sig = None
        self._last_queue_sig = None
        self._last_algo_sig = None

        self._configure_styles()
        self._build_ui()
        self._refresh_ports()
        self._sync_spinbox_limits()
        self._log_uart("Modo simulación listo. Elige puerto COM para conectar.")
        self._log_flow("info", "Sistema listo (12 pisos · 3 elevadores).")
        self._apply_responsive_layout(980, 660)
        self._draw_all_initial()
        self._tick()

    def _configure_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "Sim.TCombobox",
            fieldbackground=PAL["bg_log"],
            background=PAL["btn_bg"],
            foreground=PAL["txt_main"],
            bordercolor=PAL["border"],
            arrowcolor=PAL["txt_title"],
        )
        style.configure(
            "Clean.TNotebook",
            background=PAL["bg_panel"],
            borderwidth=0,
            tabmargins=[2, 4, 2, 0],
        )
        style.configure(
            "Clean.TNotebook.Tab",
            background=PAL["bg_card"],
            foreground=PAL["txt_sub"],
            padding=[10, 5],
            font=("Segoe UI", 8, "bold"),
            borderwidth=0,
        )
        style.map(
            "Clean.TNotebook.Tab",
            background=[("selected", PAL["btn_blue"]), ("active", PAL["btn_bg"])],
            foreground=[("selected", "#ffffff"), ("active", PAL["txt_main"])],
        )

    # ===================== CONSTRUCCION DE INTERFAZ LIMPIA =====================
    def _build_ui(self):
        # -------- BARRA SUPERIOR MINIMALISTA Y RESPONSIVA --------
        self.top_bar = tk.Frame(
            self.root, bg=PAL["bg_header"], height=46,
            highlightbackground=PAL["border"], highlightthickness=1
        )
        self.top_bar.pack(fill="x", side="top")
        self.top_bar.pack_propagate(False)

        self.lbl_title = tk.Label(
            self.top_bar, text="▲▼ ELEVADOR SUPREMO", font=("Segoe UI", 12, "bold"),
            fg=PAL["txt_header"], bg=PAL["bg_header"]
        )
        self.lbl_title.pack(side="left", padx=(12, 6))

        # Controles compactos a la derecha
        ctrl = tk.Frame(self.top_bar, bg=PAL["bg_header"])
        ctrl.pack(side="right", padx=8)

        self.btn_theme = tk.Button(
            ctrl, text="☀ Día", command=self._toggle_theme,
            bg=PAL["btn_bg"], fg="#f2f4f3", activebackground=PAL["btn_hover"],
            activeforeground="#fff", relief="flat", font=("Segoe UI", 8, "bold"),
            padx=7, pady=3, cursor="hand2"
        )
        self.btn_theme.pack(side="right", padx=(4, 0))

        tk.Button(
            ctrl, text="↻", command=self._reset_system, width=3,
            bg=PAL["btn_bg"], fg="#f2f4f3", activebackground=PAL["btn_hover"],
            activeforeground="#fff", relief="flat", font=("Segoe UI", 11, "bold"),
            pady=0, cursor="hand2"
        ).pack(side="right", padx=(4, 0))

        self.lbl_conn_pill = tk.Label(
            ctrl, text="● SIM", font=("Consolas", 8, "bold"),
            fg=PAL["yellow"], bg="#2b2216", padx=7, pady=3, cursor="hand2"
        )
        self.lbl_conn_pill.pack(side="right", padx=(6, 0))
        self.lbl_conn_pill.bind("<Button-1>", lambda _e: self.notebook.select(3))

        # Control unico de pisos (N = 4..20)
        tk.Button(
            ctrl, text="+", command=lambda: self._step_floors(1), width=2,
            bg=PAL["btn_bg"], fg="#f2f4f3", relief="flat", font=("Segoe UI", 9, "bold"),
            cursor="hand2"
        ).pack(side="right")
        self.lbl_n_top = tk.Label(
            ctrl, text="12", font=("Consolas", 10, "bold"), fg="#f2f4f3", bg="#0a0908",
            width=3, highlightbackground=PAL["border"], highlightthickness=1
        )
        self.lbl_n_top.pack(side="right", padx=2)
        tk.Button(
            ctrl, text="−", command=lambda: self._step_floors(-1), width=2,
            bg=PAL["btn_bg"], fg="#f2f4f3", relief="flat", font=("Segoe UI", 9, "bold"),
            cursor="hand2"
        ).pack(side="right")
        self.lbl_pisos_txt = tk.Label(
            ctrl, text="Pisos:", font=("Segoe UI", 8, "bold"),
            fg="#f2f4f3", bg=PAL["bg_header"]
        )
        self.lbl_pisos_txt.pack(side="right", padx=(0, 4))

        # -------- CONTENEDOR PRINCIPAL RESPONSIVO (HORIZONTAL / VERTICAL) --------
        self.body = tk.Frame(self.root, bg=PAL["bg_root"])
        self.body.pack(fill="both", expand=True, padx=6, pady=6)

        self.paned = tk.PanedWindow(
            self.body, orient="horizontal", bg=PAL["bg_root"],
            sashwidth=6, sashrelief="flat", bd=0
        )
        self.paned.pack(fill="both", expand=True)

        # ======== ZONA PRINCIPAL: TORRE DE ELEVADORES (PROTAGONISTA) ========
        self.tower_frame = tk.Frame(
            self.paned, bg=PAL["bg_panel"],
            highlightbackground=PAL["border"], highlightthickness=1
        )

        self.lbl_emg_banner = tk.Label(
            self.tower_frame, text="", font=("Consolas", 8, "bold"),
            fg=PAL["red"], bg=PAL["bg_panel"]
        )
        self.lbl_emg_banner.pack(anchor="e", padx=10, pady=(4, 0))

        self.lbl_cap_alert = tk.Label(
            self.tower_frame, text="", font=("Segoe UI", 8, "bold"),
            fg="#ffffff", bg="#b81d24", padx=8, pady=4, wraplength=460, justify="center"
        )

        self.bld_canvas = tk.Canvas(self.tower_frame, bg=PAL["bg_canvas"], highlightthickness=0)
        self.bld_canvas.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.bld_canvas.bind("<Configure>", lambda _e: self._draw_building())

        self.legend_canvas = tk.Canvas(
            self.tower_frame, height=28, bg=PAL["bg_card"], highlightthickness=0
        )
        self.legend_canvas.pack(fill="x", padx=8, pady=(0, 6))
        self.legend_canvas.bind("<Configure>", lambda _e: self._draw_legend())

        # ======== ZONA SECUNDARIA: PANEL CON 3 PESTAÑAS LIMPIAS ========
        self.side_frame = tk.Frame(
            self.paned, bg=PAL["bg_panel"],
            highlightbackground=PAL["border"], highlightthickness=1
        )

        self.notebook = ttk.Notebook(self.side_frame, style="Clean.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=4, pady=4)

        # ---- PESTAÑA 1: COLAS ----
        tab_q = tk.Frame(self.notebook, bg=PAL["bg_panel"])
        self.notebook.add(tab_q, text=" Colas ")

        kpi = tk.Frame(tab_q, bg=PAL["bg_card"], padx=6, pady=5,
                       highlightbackground=PAL["border"], highlightthickness=1)
        kpi.pack(fill="x", padx=6, pady=(6, 6))
        self.lbl_kpi_enq = tk.Label(kpi, text="Encoladas: 0", font=("Consolas", 8, "bold"),
                                    fg=PAL["cyan"], bg=PAL["bg_card"])
        self.lbl_kpi_enq.pack(side="left", expand=True)
        self.lbl_kpi_act = tk.Label(kpi, text="Activas: 0", font=("Consolas", 8, "bold"),
                                    fg=PAL["orange"], bg=PAL["bg_card"])
        self.lbl_kpi_act.pack(side="left", expand=True)
        self.lbl_kpi_deq = tk.Label(kpi, text="Atendidas: 0", font=("Consolas", 8, "bold"),
                                    fg=PAL["green"], bg=PAL["bg_card"])
        self.lbl_kpi_deq.pack(side="left", expand=True)

        self.queue_canvas = tk.Canvas(
            tab_q, height=116, bg=PAL["bg_canvas"],
            highlightbackground=PAL["border"], highlightthickness=1
        )
        self.queue_canvas.pack(fill="x", padx=6, pady=(0, 6))
        self.queue_canvas.bind("<Configure>", lambda _e: self._draw_queue_lanes())

        flow_wrap = tk.Frame(tab_q, bg=PAL["bg_log"],
                             highlightbackground=PAL["border"], highlightthickness=1)
        flow_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.flow_text = tk.Text(
            flow_wrap, bg=PAL["bg_log"], fg=PAL["txt_soft"], font=("Consolas", 8),
            relief="flat", state="disabled", wrap="word", padx=6, pady=4
        )
        flow_sb = ttk.Scrollbar(flow_wrap, orient="vertical", command=self.flow_text.yview)
        self.flow_text.configure(yscrollcommand=flow_sb.set)
        self.flow_text.pack(side="left", fill="both", expand=True)
        flow_sb.pack(side="right", fill="y")

        self.flow_text.tag_configure("enq_hall", foreground="#ffb300")
        self.flow_text.tag_configure("enq_cab",  foreground="#38e8ff")
        self.flow_text.tag_configure("deq",      foreground="#22ee44")
        self.flow_text.tag_configure("prune",    foreground="#ff6b6b")
        self.flow_text.tag_configure("emg",      foreground="#ff3b30")
        self.flow_text.tag_configure("info",     foreground="#9eb2d6")

        # ---- PESTAÑA 2: LOOK ----
        tab_a = tk.Frame(self.notebook, bg=PAL["bg_panel"])
        self.notebook.add(tab_a, text=" LOOK ")

        tk.Label(tab_a, text="ETAPA", font=("Segoe UI", 8, "bold"),
                 fg=PAL["txt_sub"], bg=PAL["bg_panel"]).pack(anchor="w", padx=8, pady=(8, 3))
        self.algo_stage_canvas = tk.Canvas(
            tab_a, height=46, bg=PAL["bg_canvas"],
            highlightbackground=PAL["border"], highlightthickness=1
        )
        self.algo_stage_canvas.pack(fill="x", padx=6, pady=(0, 8))
        self.algo_stage_canvas.bind("<Configure>", lambda _e: self._draw_algo_panel())

        tk.Label(tab_a, text="COSTO POR ELEVADOR", font=("Segoe UI", 8, "bold"),
                 fg=PAL["txt_sub"], bg=PAL["bg_panel"]).pack(anchor="w", padx=8, pady=(0, 3))
        self.algo_cost_canvas = tk.Canvas(
            tab_a, height=112, bg=PAL["bg_canvas"],
            highlightbackground=PAL["border"], highlightthickness=1
        )
        self.algo_cost_canvas.pack(fill="x", padx=6, pady=(0, 8))
        self.algo_cost_canvas.bind("<Configure>", lambda _e: self._draw_algo_panel())

        tk.Label(tab_a, text="ESTADO ACTUAL", font=("Segoe UI", 8, "bold"),
                 fg=PAL["txt_sub"], bg=PAL["bg_panel"]).pack(anchor="w", padx=8, pady=(0, 3))
        rules_wrap = tk.Frame(tab_a, bg=PAL["bg_log"],
                              highlightbackground=PAL["border"], highlightthickness=1)
        rules_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.algo_rules_box = tk.Text(
            rules_wrap, bg=PAL["bg_log"], fg=PAL["txt_soft"], font=("Consolas", 8),
            relief="flat", state="disabled", wrap="word", padx=8, pady=6
        )
        self.algo_rules_box.pack(fill="both", expand=True)
        self.algo_rules_box.tag_configure("e_hdr", foreground="#9ec1ff")
        self.algo_rules_box.tag_configure("e_act", foreground="#4cc9f0")
        self.algo_rules_box.tag_configure("e_open", foreground="#ffd000")
        self.algo_rules_box.tag_configure("e_idle", foreground="#8fa3c7")

        # ---- PESTAÑA 3: TECLADO ----
        tab_c_outer = tk.Frame(self.notebook, bg=PAL["bg_panel"])
        self.notebook.add(tab_c_outer, text=" Teclado ")

        self.ctl_canvas = tk.Canvas(tab_c_outer, bg=PAL["bg_panel"], highlightthickness=0, bd=0)
        self.ctl_scroll = ttk.Scrollbar(tab_c_outer, orient="vertical", command=self.ctl_canvas.yview)
        self.ctl_canvas.configure(yscrollcommand=self.ctl_scroll.set)
        self.ctl_canvas.pack(side="left", fill="both", expand=True)

        tab_c = tk.Frame(self.ctl_canvas, bg=PAL["bg_panel"])
        self._ctl_win_id = self.ctl_canvas.create_window((0, 0), window=tab_c, anchor="nw")

        def _sync_ctl_scroll(_e=None):
            self.ctl_canvas.configure(scrollregion=self.ctl_canvas.bbox("all"))
            if tab_c.winfo_reqheight() > self.ctl_canvas.winfo_height() + 2:
                if not self.ctl_scroll.winfo_ismapped():
                    self.ctl_scroll.pack(side="right", fill="y")
            elif self.ctl_scroll.winfo_ismapped():
                self.ctl_scroll.pack_forget()

        tab_c.bind("<Configure>", _sync_ctl_scroll)
        self.ctl_canvas.bind(
            "<Configure>",
            lambda e: (self.ctl_canvas.itemconfig(self._ctl_win_id, width=e.width), _sync_ctl_scroll())
        )

        # Tarjeta: LCD Espejo 16x2 (con bienvenida pixel-art Homero)
        c_lcd = self._make_card(tab_c, "PANTALLA LCD")
        self.lcd_scr = tk.Frame(c_lcd, bg="#9be04a", padx=8, pady=5,
                                highlightbackground="#1f6f3d", highlightthickness=2)
        self.lcd_scr.pack(fill="x")
        self.lcd_splash_cv = tk.Canvas(self.lcd_scr, height=44, bg="#9be04a", highlightthickness=0)
        self.lbl_lcd1 = tk.Label(self.lcd_scr, text=self.lcd_line1_txt, font=("Consolas", 11, "bold"),
                                 fg="#152b07", bg="#9be04a", anchor="w")
        self.lbl_lcd2 = tk.Label(self.lcd_scr, text=self.lcd_line2_txt, font=("Consolas", 11, "bold"),
                                 fg="#152b07", bg="#9be04a", anchor="w")
        self.lbl_lcd1.pack(fill="x")
        self.lbl_lcd2.pack(fill="x")
        self._draw_lcd_homer_splash()

        # Tarjeta: Botones de pasillo + Teclado 4x4
        c_kp = self._make_card(tab_c, "CONTROL")

        row_phys = tk.Frame(c_kp, bg=PAL["bg_card"])
        row_phys.pack(fill="x", pady=(0, 6))
        tk.Button(
            row_phys, text="▲ SUBIR", command=lambda: self._press_hall_btn("U"),
            bg=PAL["btn_green"], fg="#fff", activebackground="#278a53", activeforeground="#fff",
            font=("Segoe UI", 8, "bold"), relief="flat", pady=6, cursor="hand2"
        ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        tk.Button(
            row_phys, text="▼ BAJAR", command=lambda: self._press_hall_btn("D"),
            bg=PAL["btn_red"], fg="#fff", activebackground="#ba3435", activeforeground="#fff",
            font=("Segoe UI", 8, "bold"), relief="flat", pady=6, cursor="hand2"
        ).pack(side="left", expand=True, fill="x")

        kp_grid = tk.Frame(c_kp, bg=PAL["bg_card"])
        kp_grid.pack(fill="x", pady=(0, 4))
        kp_layout = [
            [("1", "1", PAL["btn_bg"]), ("2", "2", PAL["btn_bg"]), ("3", "3", PAL["btn_bg"]), ("A\nPiso",   "A", PAL["btn_blue"])],
            [("4", "4", PAL["btn_bg"]), ("5", "5", PAL["btn_bg"]), ("6", "6", PAL["btn_bg"]), ("B\nAbrir",  "B", PAL["btn_blue"])],
            [("7", "7", PAL["btn_bg"]), ("8", "8", PAL["btn_bg"]), ("9", "9", PAL["btn_bg"]), ("C\nCerrar", "C", PAL["btn_blue"])],
            [("*\nParo", "*", PAL["btn_emg"]), ("0", "0", PAL["btn_bg"]), ("#\nOK", "#", PAL["btn_green"]), ("D\nBorrar", "D", PAL["btn_amber"])],
        ]
        for r_idx, row_keys in enumerate(kp_layout):
            kp_grid.rowconfigure(r_idx, weight=1)
            for c_idx, (lbl, key_val, bg_col) in enumerate(row_keys):
                kp_grid.columnconfigure(c_idx, weight=1, uniform="kp")
                tk.Button(
                    kp_grid, text=lbl, command=lambda k=key_val: self._send_key(k),
                    bg=bg_col, fg="#ffffff", activebackground=PAL["btn_hover"], activeforeground="#fff",
                    font=("Segoe UI", 8, "bold"), relief="flat", height=2, cursor="hand2"
                ).grid(row=r_idx, column=c_idx, sticky="nsew", padx=2, pady=2)

        tk.Label(
            c_kp, text="A → piso → # → SUBIR/BAJAR",
            font=("Segoe UI", 7), fg=PAL["txt_sub"], bg=PAL["bg_card"]
        ).pack(anchor="center", pady=(3, 0))

        # Boton de rafaga: agrega +5 peticiones aleatorias cada clic
        c_burst = tk.Frame(
            tab_c, bg=PAL["bg_card"], padx=8, pady=7,
            highlightbackground=PAL["border"], highlightthickness=1
        )
        c_burst.pack(fill="x", padx=6, pady=(6, 6))
        tk.Button(
            c_burst, text="⚡ +5 peticiones aleatorias", command=self._burst_test,
            bg="#3b2f63", fg="#e6dcff", activebackground="#52418a", activeforeground="#fff",
            font=("Segoe UI", 8, "bold"), relief="flat", pady=5, cursor="hand2"
        ).pack(fill="x")

        # ---- PESTAÑA 4: CONEXION ----
        tab_p_outer = tk.Frame(self.notebook, bg=PAL["bg_panel"])
        self.notebook.add(tab_p_outer, text=" Conexión ")

        self.pic_canvas = tk.Canvas(tab_p_outer, bg=PAL["bg_panel"], highlightthickness=0, bd=0)
        self.pic_scroll = ttk.Scrollbar(tab_p_outer, orient="vertical", command=self.pic_canvas.yview)
        self.pic_canvas.configure(yscrollcommand=self.pic_scroll.set)
        self.pic_canvas.pack(side="left", fill="both", expand=True)

        tab_p = tk.Frame(self.pic_canvas, bg=PAL["bg_panel"])
        self._pic_win_id = self.pic_canvas.create_window((0, 0), window=tab_p, anchor="nw")

        def _sync_pic_scroll(_e=None):
            self.pic_canvas.configure(scrollregion=self.pic_canvas.bbox("all"))
            if tab_p.winfo_reqheight() > self.pic_canvas.winfo_height() + 2:
                if not self.pic_scroll.winfo_ismapped():
                    self.pic_scroll.pack(side="right", fill="y")
            elif self.pic_scroll.winfo_ismapped():
                self.pic_scroll.pack_forget()

        tab_p.bind("<Configure>", _sync_pic_scroll)
        self.pic_canvas.bind(
            "<Configure>",
            lambda e: (self.pic_canvas.itemconfig(self._pic_win_id, width=e.width), _sync_pic_scroll())
        )

        # Tarjeta: Enlace UART
        c_uart = self._make_card(tab_p, "CONEXIÓN PIC (9600 bps)")

        self.lbl_conn_banner = tk.Label(
            c_uart, text="● Simulación local",
            font=("Segoe UI", 8, "bold"), fg=PAL["yellow"], bg="#242112",
            padx=8, pady=5, anchor="w"
        )
        self.lbl_conn_banner.pack(fill="x", pady=(0, 8))

        tk.Label(c_uart, text="Puerto COM:",
                 font=("Segoe UI", 8), fg=PAL["txt_soft"], bg=PAL["bg_card"]).pack(anchor="w", pady=(0, 3))

        row_p = tk.Frame(c_uart, bg=PAL["bg_card"])
        row_p.pack(fill="x", pady=(0, 8))
        self.cb_port = ttk.Combobox(row_p, textvariable=self.port_var, state="readonly",
                                    width=22, style="Sim.TCombobox")
        self.cb_port.pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Button(
            row_p, text="↻", command=self._refresh_ports, width=3,
            bg=PAL["btn_bg"], fg="#fff", activebackground=PAL["btn_hover"], activeforeground="#fff",
            relief="flat", font=("Segoe UI", 10, "bold"), pady=0, cursor="hand2"
        ).pack(side="right")

        self.btn_connect = tk.Button(
            c_uart, text="CONECTAR", command=self._toggle_connect,
            bg=PAL["btn_green"], fg="#fff", activebackground="#278a53", activeforeground="#fff",
            font=("Segoe UI", 9, "bold"), relief="flat", pady=6, cursor="hand2"
        )
        self.btn_connect.pack(fill="x", pady=(0, 5))

        tk.Button(
            c_uart, text="Modo Simulación", command=self._use_sim_mode,
            bg=PAL["btn_bg"], fg=PAL["txt_soft"], activebackground=PAL["btn_hover"], activeforeground="#fff",
            font=("Segoe UI", 8), relief="flat", pady=4, cursor="hand2"
        ).pack(fill="x")

        if not HAS_SERIAL:
            warn = tk.Frame(c_uart, bg=PAL["bg_log"], highlightbackground=PAL["border"], highlightthickness=1)
            warn.pack(fill="x", pady=(6, 0))
            tk.Label(warn, text="Falta pyserial", font=("Segoe UI", 8),
                     fg=PAL["orange"], bg=PAL["bg_log"]).pack(side="left", padx=6, pady=3)
            tk.Button(warn, text="Instalar", command=self._install_pyserial,
                      bg=PAL["bg_log"], fg=PAL["cyan"], relief="flat",
                      font=("Segoe UI", 8, "bold", "underline"), cursor="hand2").pack(side="right", padx=6)

        # Tarjeta: Referencia minima de pines
        c_help = self._make_card(tab_p, "PINES")
        help_txt = (
            "CH340:  RXD→25 · TXD→26 · GND→GND · 5V↔VCC\n"
            "Proteus: COMPIM COM1 ↔ aquí COM2"
        )
        tk.Label(
            c_help, text=help_txt, font=("Consolas", 8), fg=PAL["txt_soft"],
            bg=PAL["bg_card"], justify="left", anchor="w"
        ).pack(fill="x")

        # Tarjeta: Log UART compacto
        c_log = self._make_card(tab_p, "REGISTRO")
        self.uart_log = tk.Text(
            c_log, bg=PAL["bg_log"], fg=PAL["txt_soft"], font=("Consolas", 8),
            relief="flat", state="disabled", height=6, wrap="word"
        )
        self.uart_log.pack(fill="x")

        self.root.bind("<Configure>", self._on_root_resize)

    def _make_card(self, parent, title: str):
        outer = tk.Frame(
            parent, bg=PAL["bg_card"], padx=8, pady=7,
            highlightbackground=PAL["border"], highlightthickness=1
        )
        outer.pack(fill="x", padx=6, pady=(6, 0))
        tk.Label(outer, text=title, font=("Segoe UI", 8, "bold"),
                 fg=PAL["txt_title"], bg=PAL["bg_card"]).pack(anchor="w", pady=(0, 5))
        return outer

    def _on_root_resize(self, event):
        if event.widget is not self.root:
            return
        self._apply_responsive_layout(event.width, event.height)

    def _apply_responsive_layout(self, w: int, h: int):
        # Adaptar titulo y etiquetas de la barra superior en ventanas angostas
        if w < 540:
            self.lbl_title.configure(text="▲▼ ELEVADOR", font=("Segoe UI", 10, "bold"))
            if self.lbl_pisos_txt.winfo_ismapped():
                self.lbl_pisos_txt.pack_forget()
        elif w < 760:
            self.lbl_title.configure(text="▲▼ ELEVADOR SUPREMO", font=("Segoe UI", 11, "bold"))
            if not self.lbl_pisos_txt.winfo_ismapped():
                self.lbl_pisos_txt.pack(side="right", padx=(0, 4))
        else:
            self.lbl_title.configure(text="▲▼ ELEVADOR SUPREMO", font=("Segoe UI", 12, "bold"))
            if not self.lbl_pisos_txt.winfo_ismapped():
                self.lbl_pisos_txt.pack(side="right", padx=(0, 4))

        # Cambiar automaticamente entre vista Lado-a-Lado (>=760px) y Arriba/Abajo (<760px)
        target_orient = "horizontal" if w >= 760 else "vertical"
        if target_orient != self._layout_orient:
            self._layout_orient = target_orient
            for pane in list(self.paned.panes()):
                self.paned.forget(pane)
            self.paned.configure(orient=target_orient)
            if target_orient == "horizontal":
                side_w = max(310, min(420, int(w * 0.40)))
                self.paned.add(self.tower_frame, minsize=280, stretch="always")
                self.paned.add(self.side_frame, minsize=290, width=side_w, stretch="never")
            else:
                side_h = max(190, min(260, int(h * 0.40)))
                self.paned.add(self.tower_frame, minsize=220, stretch="always")
                self.paned.add(self.side_frame, minsize=175, height=side_h, stretch="never")
            self._invalidate_views()

    def _toggle_theme(self):
        self.theme_name = "day" if self.theme_name == "night" else "night"
        PAL.clear()
        PAL.update(THEMES[self.theme_name])
        self.btn_theme.configure(text="🌙 Noche" if self.theme_name == "day" else "☀ Día")
        self._apply_theme()

    def _apply_theme(self):
        old_other = THEMES["day" if self.theme_name == "night" else "night"]
        # Map exact old palette colors to new palette colors
        cmap = {old_other[k].lower(): PAL[k] for k in PAL if k in old_other}

        self._configure_styles()
        self.root.configure(bg=PAL["bg_root"])
        self.top_bar.configure(bg=PAL["bg_header"], highlightbackground=PAL["border"])
        self.lbl_title.configure(bg=PAL["bg_header"], fg=PAL["txt_header"])
        self.lbl_pisos_txt.configure(bg=PAL["bg_header"], fg=PAL["txt_header"])
        for ch in self.top_bar.winfo_children():
            if isinstance(ch, tk.Frame):
                ch.configure(bg=PAL["bg_header"])
                for sub in ch.winfo_children():
                    if isinstance(sub, tk.Button):
                        sub.configure(bg=PAL["btn_bg"], activebackground=PAL["btn_hover"])

        def _recolor(widget):
            if widget in (self.top_bar, self.lbl_title, self.lbl_pisos_txt, self.lbl_n_top, self.lbl_conn_pill):
                return
            cls = widget.winfo_class()
            # Keep LCD screen green
            try:
                cur_bg = str(widget.cget("bg")).lower()
            except Exception:
                cur_bg = ""
            if cur_bg in ("#9be04a", "#1f6f3d"):
                return

            opts = ("bg", "highlightbackground", "troughcolor", "buttonbackground") if cls == "Button" else ("bg", "fg", "highlightbackground", "troughcolor", "buttonbackground")
            for opt in opts:
                try:
                    val = str(widget.cget(opt)).lower()
                    if val in cmap:
                        widget.configure(**{opt: cmap[val]})
                except Exception:
                    pass
            if cls == "Button":
                try:
                    widget.configure(fg="#f2f4f3")
                except Exception:
                    pass
            if cls == "Text":
                try:
                    widget.configure(bg=PAL["bg_log"], fg=PAL["txt_soft"], insertbackground=PAL["txt_main"])
                except Exception:
                    pass
            elif cls == "Spinbox":
                try:
                    widget.configure(bg=PAL["bg_log"], fg=PAL["txt_main"], buttonbackground=PAL["border"])
                except Exception:
                    pass

            for ch in widget.winfo_children():
                _recolor(ch)

        for child in self.root.winfo_children():
            if child is not self.top_bar:
                _recolor(child)

        # Update text tags for crisp readability in both Day and Night
        is_day = (self.theme_name == "day")
        self.flow_text.tag_configure("enq_hall", foreground="#b56200" if is_day else "#ffb300")
        self.flow_text.tag_configure("enq_cab",  foreground="#007ea7" if is_day else "#38e8ff")
        self.flow_text.tag_configure("deq",      foreground="#1a8a47" if is_day else "#2ecc71")
        self.flow_text.tag_configure("prune",    foreground="#c0222b" if is_day else "#ff6b6b")
        self.flow_text.tag_configure("emg",      foreground="#b81d24" if is_day else "#ff4d4d")
        self.flow_text.tag_configure("info",     foreground="#5e503f" if is_day else "#a9927d")

        self.algo_rules_box.tag_configure("e_hdr",  foreground="#49111c" if is_day else "#a9927d")
        self.algo_rules_box.tag_configure("e_act",  foreground="#007ea7" if is_day else "#4cc9f0")
        self.algo_rules_box.tag_configure("e_open", foreground="#b56200" if is_day else "#f1c40f")
        self.algo_rules_box.tag_configure("e_idle", foreground="#5e503f" if is_day else "#a9927d")

        if self.connected:
            self.lbl_conn_banner.configure(fg=PAL["green"], bg="#dff2e6" if is_day else "#13361e")
        else:
            self.lbl_conn_banner.configure(fg=PAL["txt_title"], bg="#e6ded4" if is_day else "#241d15")

        self._invalidate_views()
        self._draw_all_initial()

    def _draw_lcd_homer_splash(self):
        c = self.lcd_splash_cv
        c.delete("all")
        homer = [
            "....#####......",
            "...#.#.#.#.....",
            "...#######.....",
            "..#.......#....",
            ".#.........#...",
            ".#.........#...",
            ".###.###...#...",
            "#...#...#..###.",
            "#.#.#.#.#..#..#",
            "#.##....#..###.",
            ".#######....#..",
            ".#.......#.##..",
            "#.........#.#..",
            "########..#.#..",
            ".##......#..#..",
            "...######...#..",
        ]
        px = 2.4
        ox, oy = 24, 3
        for r, row in enumerate(homer):
            ry = oy + r * px + (2 if r >= 8 else 0)
            for col_i, ch in enumerate(row):
                if ch == "#":
                    rx = ox + col_i * px + (col_i // 5) * 3
                    c.create_rectangle(rx, ry, rx + px - 0.3, ry + px - 0.3, fill="#152b07", outline="")
        c.create_text(82, 13, text="ELEVADOR", fill="#152b07", font=("Consolas", 11, "bold"), anchor="w")
        c.create_text(82, 33, text="SUPREMO!", fill="#152b07", font=("Consolas", 11, "bold"), anchor="w")

    def _draw_all_initial(self):
        self._draw_building()
        self._draw_legend()
        self._draw_queue_lanes()
        self._draw_algo_panel()

    # ===================== LOGS Y REGISTRO DE PETICIONES =====================
    def _log_uart(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.uart_log.configure(state="normal")
        self.uart_log.insert("1.0", f"[{ts}] {msg}\n")
        if int(self.uart_log.index("end-1c").split(".")[0]) > 180:
            self.uart_log.delete("160.0", "end")
        self.uart_log.configure(state="disabled")

    def _log_flow(self, tag: str, msg: str):
        ts = time.strftime("%H:%M:%S")
        self.flow_text.configure(state="normal")
        self.flow_text.insert("1.0", f"[{ts}] {msg}\n", (tag,))
        if int(self.flow_text.index("end-1c").split(".")[0]) > 220:
            self.flow_text.delete("200.0", "end")
        self.flow_text.configure(state="disabled")

    def _set_algo_stage(self, stage: int, hold_sec: float = 2.0):
        self.algo_stage = stage
        self.algo_stage_until = time.time() + hold_sec
        self._last_algo_sig = None

    def _elev_pax_count(self, elev: int) -> int:
        return sum(1 for p in self.cab_passengers[elev] if p["exit_at"] is None)

    def _show_capacity_alert(self, elev: int):
        msg = f"⚠ E{elev + 1} excedió la capacidad máxima (13 personas). Hasta que se desocupe podrá subir otro pasajero."
        self._cap_alert_text = msg
        self._cap_alert_until = time.time() + 5.0
        self.last_status_msg = f"E{elev + 1} LLENO (13/13)"
        self._log_flow("emg", msg)
        self._log_uart(f"! E{elev + 1} lleno (13/13): espera a que baje un pasajero.")
        self._invalidate_views()

    def _add_passenger(self, elev: int, floor: int) -> bool:
        if self._elev_pax_count(elev) >= 13:
            self._show_capacity_alert(elev)
            return False
        var = self._pax_variant_seq % 4
        self._pax_variant_seq += 1
        self.cab_passengers[elev].append({"floor": floor, "variant": var, "exit_at": None})
        return True

    def _register_enqueue(self, elev: int, floor: int, kind: str) -> RequestItem:
        for r in self.active_requests:
            if r.elev == elev and r.floor == floor and r.kind == kind:
                if kind == "C":
                    self._add_passenger(elev, floor)
                    self._invalidate_views()
                return r
        if kind == "C":
            if not self._add_passenger(elev, floor):
                return RequestItem(req_id=0, elev=elev, floor=floor, kind=kind)
        self.req_seq += 1
        item = RequestItem(req_id=self.req_seq, elev=elev, floor=floor, kind=kind)
        self.active_requests.append(item)
        self.total_enqueued += 1
        self.lane_flash[elev] = ("+ENC", time.time() + 1.3)

        kind_txt = "▲" if kind == "U" else ("▼" if kind == "D" else "●")
        tag = "enq_hall" if kind in ("U", "D") else "enq_cab"
        self._log_flow(tag, f"+ #{item.req_id} P{floor:02d} {kind_txt} → E{elev + 1}")
        self._set_algo_stage(3, 1.8)
        self._invalidate_views()
        return item

    def _register_dequeue(self, elev: int, floor: int, kind: str, detail: str = ""):
        removed = []
        kept = []
        for r in self.active_requests:
            if r.elev == elev and r.floor == floor and (kind == "*" or r.kind == kind):
                removed.append(r)
            else:
                kept.append(r)
        self.active_requests = kept

        if removed:
            if kind in ("C", "*"):
                now_t = time.time()
                for p in self.cab_passengers[elev]:
                    if p["floor"] == floor and p["exit_at"] is None:
                        p["exit_at"] = now_t + 1.0
            self.total_dequeued += len(removed)
            self.lane_flash[elev] = ("-DES", time.time() + 1.3)
            ids = ",".join(f"#{r.req_id}" for r in removed)
            self._log_flow("deq", f"✓ {ids} P{floor:02d} atendida (E{elev + 1})")
            self._set_algo_stage(5, 2.0)
            self._invalidate_views()

    def _prune_requests_above(self, n: int) -> int:
        kept, removed = [], []
        for r in self.active_requests:
            (kept if r.floor <= n else removed).append(r)
        self.active_requests = kept
        for e_i in range(3):
            self.cab_passengers[e_i] = [p for p in self.cab_passengers[e_i] if p["floor"] <= n]
        if removed:
            pisos = ", ".join(f"P{r.floor:02d}" for r in removed)
            self._log_flow("prune", f"✕ PODAR (N={n}): eliminadas {pisos}")
            self._invalidate_views()
        return len(removed)

    def _format_elev_queue(self, elev: int) -> str:
        ordered = self._ordered_requests_for_elev(elev)
        return " → ".join(f"P{r.floor:02d}" for r in ordered) if ordered else "vacía"

    def _ordered_requests_for_elev(self, elev: int) -> list[RequestItem]:
        items = [r for r in self.active_requests if r.elev == elev]
        if not items:
            return []
        cur = self.pos[elev]
        st = self.states[elev]
        tgt = self.targets[elev]

        if st == "U":
            ahead = sorted([r for r in items if r.floor >= cur - 0.1], key=lambda r: (r.floor, r.req_id))
            behind = sorted([r for r in items if r.floor < cur - 0.1], key=lambda r: (-r.floor, r.req_id))
            ordered = ahead + behind
        elif st == "D":
            ahead = sorted([r for r in items if r.floor <= cur + 0.1], key=lambda r: (-r.floor, r.req_id))
            behind = sorted([r for r in items if r.floor > cur + 0.1], key=lambda r: (r.floor, r.req_id))
            ordered = ahead + behind
        else:
            ordered = sorted(items, key=lambda r: (abs(r.floor - cur), r.req_id))

        if tgt > 0:
            pri = [r for r in ordered if r.floor == tgt]
            rest = [r for r in ordered if r.floor != tgt]
            ordered = pri + rest
        return ordered

    def _invalidate_views(self):
        self._last_bld_sig = None
        self._last_queue_sig = None
        self._last_algo_sig = None

    # ===================== CONTROL DE PISOS Y CONEXION UART =====================
    def _sync_spinbox_limits(self):
        n = self.num_floors.get()
        self.lbl_n_top.configure(text=f"{n:02d}")

    def _elevators_busy(self) -> bool:
        if self.emergency:
            return True
        if self.connected and self.ser is not None:
            return any(s != "I" for s in self.states) or bool(self.active_requests)
        return any(e.state != "I" or e.has_stops for e in self.sim_elevs)

    def _show_floors_busy_error(self, source: str = "UI"):
        msg = (
            "No se puede cambiar el numero de pisos mientras los elevadores estan en ejecucion.\n"
            "Espera a que todos los elevadores esten detenidos (LIBRE) y sin peticiones activas."
        )
        self.last_status_msg = "ERR:Elev activo!"
        self._log_flow("emg", f"ERROR ({source}): No se puede cambiar pisos con elevadores en ejecucion.")
        if self.connected and self.ser is not None:
            self._log_uart(f"ERR ({source}) -> Cambio de pisos rechazado: elevadores en ejecucion.")
        self._invalidate_views()
        messagebox.showerror("Elevadores en ejecucion", msg)

    def _step_floors(self, delta: int):
        if self._elevators_busy():
            if self._n_debounce_id is not None:
                self.root.after_cancel(self._n_debounce_id)
                self._n_debounce_id = None
            self._user_editing_n = False
            self._pending_n_value = None
            self.num_floors.set(self._last_confirmed_n)
            self._sync_spinbox_limits()
            self._show_floors_busy_error("UI")
            return

        n = max(4, min(99, self.num_floors.get() + delta))
        self.num_floors.set(n)
        self._sync_spinbox_limits()
        if self.connected and self.ser is not None:
            # Debounce de 260 ms para no saturar UART si el usuario presiona varias veces seguidas
            self._user_editing_n = True
            self._clamp_visual_state(n)
            self._invalidate_views()
            if self._n_debounce_id is not None:
                self.root.after_cancel(self._n_debounce_id)
            self._n_debounce_id = self.root.after(260, self._apply_floors)
        else:
            self._apply_floors()

    def _clamp_visual_state(self, n: int):
        for i in range(3):
            if self.floors[i] > n:
                self.floors[i] = n
            if self.pos[i] > n:
                self.pos[i] = float(n)
            if self.targets[i] > n:
                self.targets[i] = 0

    def _apply_floors(self):
        self._n_debounce_id = None
        if self._elevators_busy():
            self._user_editing_n = False
            self._pending_n_value = None
            self.num_floors.set(self._last_confirmed_n)
            self._sync_spinbox_limits()
            self._show_floors_busy_error("UI")
            return

        n = max(4, min(99, self.num_floors.get()))
        self.num_floors.set(n)
        self._sync_spinbox_limits()

        if self.connected and self.ser is not None:
            self._pending_n_value = n
            self._pending_n_until = time.time() + 2.8
            self._clamp_visual_state(n)
            self._queue_tx(f"N:{n:02d}\n")
            self._log_uart(f"TX -> N:{n:02d} ({n} pisos enviados al PIC18F4550).")
            self._log_flow("info", f"Pisos enviados al PIC: N = {n}.")
        else:
            self._apply_floors_sim(n)
        self._invalidate_views()

    def _apply_floors_sim(self, n: int):
        pruned = self._prune_requests_above(n)
        for e in self.sim_elevs:
            if e.floor > n:
                e.floor = n
                e.pos = float(n)
            if e.pos > n:
                e.pos = float(n)
            e.pickup_stops = {f: dirs for f, dirs in e.pickup_stops.items() if f <= n}
            e.dest_stops = {f for f in e.dest_stops if f <= n}
            if e.target > n:
                e.target = 0
            if e.state in ("U", "D"):
                self._sim_recompute_target(e)
            elif e.state == "W" and e.boarding_count > 0 and not e.has_stops:
                e.boarding_count = 0
                e.boarding_timer = 0
        self._last_confirmed_n = n
        self._sync_from_sim()
        self.last_status_msg = f"NEW PISOS = {n:02d}"
        self._log_flow("info", f"Edificio ajustado a N = {n} pisos" + (f" ({pruned} podadas)." if pruned else "."))

    def _queue_tx(self, text: str):
        if not self.connected or self.ser is None:
            return
        self.tx_queue.append(text.encode("ascii"))

    def _pump_tx(self):
        if not self.connected or self.ser is None or not self.tx_queue:
            return
        cmd = self.tx_queue.popleft()
        try:
            self.ser.write(cmd)
            self.ser.flush()
        except Exception as ex:
            self._log_uart(f"Error TX serial: {ex}")
            self._disconnect()

    def _refresh_ports(self):
        self._port_map.clear()
        if not HAS_SERIAL:
            self.cb_port["values"] = ["(Sin pyserial)"]
            self.port_var.set("(Sin pyserial)")
            return
        raw_ports = list(serial.tools.list_ports.comports())
        if not raw_ports:
            self.cb_port["values"] = ["Sin puertos COM detectados"]
            self.port_var.set("Sin puertos COM detectados")
            return

        labels = []
        preferred = None
        for p in raw_ports:
            desc = (p.description or "").replace(f"({p.device})", "").strip()
            short_desc = desc[:28] + ("…" if len(desc) > 28 else "") if desc else "Puerto Serial"
            lbl = f"{p.device} — {short_desc}"
            self._port_map[lbl] = p.device
            labels.append(lbl)
            up = desc.upper()
            if preferred is None and any(k in up for k in ("CH340", "CH341", "CP210", "FTDI", "USB-SERIAL", "UART")):
                preferred = lbl

        self.cb_port["values"] = labels
        if preferred is not None and not self.connected:
            self.port_var.set(preferred)
        elif self.port_var.get() not in labels:
            self.port_var.set(labels[0])

    def _install_pyserial(self):
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pyserial"])
            messagebox.showinfo("pyserial instalado", "pyserial instalado correctamente. Reinicia la ventana.")
        except Exception as ex:
            messagebox.showerror("Error", f"No se pudo instalar pyserial:\n{ex}")

    def _use_sim_mode(self):
        if self.connected:
            self._disconnect()
        self.mode_var.set("SIMULACION")
        self._set_conn_pill("● SIM", PAL["yellow"], "#2b2714")
        self.lbl_conn_banner.configure(
            text="● Simulación local",
            fg=PAL["yellow"], bg="#242112"
        )
        self._log_uart("Modo simulación activo.")

    def _set_conn_pill(self, text: str, fg: str, bg: str):
        self.lbl_conn_pill.configure(text=text, fg=fg, bg=bg)

    def _toggle_connect(self):
        if self.connected:
            self._disconnect()
            return
        if not HAS_SERIAL:
            messagebox.showwarning("Falta pyserial", "Instala pyserial primero o usa el modo Simulación.")
            return
        sel = self.port_var.get()
        port = self._port_map.get(sel, sel.split("—")[0].strip())
        if not port or "Sin " in port:
            messagebox.showinfo("Puerto COM", "Conecta tu módulo CH340 (o Proteus) y pulsa 'Actualizar'.")
            return
        try:
            self.ser = serial.Serial(port, int(self.baud_var.get()), timeout=0, write_timeout=0.15)
            self.connected = True
            self.mode_var.set("PIC UART (COM)")
            self.rx_buffer = ""
            self._rx_frames_count = 0
            self.tx_queue.clear()
            self._pic_synced_n = False
            self._pending_n_value = None
            self._user_editing_n = False
            self.kp_mode = 0
            self.kp_buf = ""
            self.kp_floor = 0
            self._pic_lcd2_txt = ""
            self.active_requests.clear()
            self.cab_passengers = [[], [], []]
            self.btn_connect.configure(text=f"DESCONECTAR ({port})", bg=PAL["btn_red"], activebackground="#ba3435")
            self._set_conn_pill(f"● {port}", PAL["green"], "#13361e")
            self.lbl_conn_banner.configure(
                text=f"● Conectado ({port} · 9600 bps)",
                fg=PAL["green"], bg="#13361e"
            )
            self._log_uart(f"Conectado a {port}.")
            self._log_flow("info", f"Conectado por {port}.")
        except Exception as ex:
            messagebox.showerror("Error de conexión", f"No se pudo abrir {port}:\n{ex}")

    def _disconnect(self):
        try:
            if self.ser is not None:
                self.ser.close()
        except Exception:
            pass
        self.ser = None
        self.connected = False
        self.tx_queue.clear()
        self.btn_connect.configure(text="CONECTAR", bg=PAL["btn_green"], activebackground="#278a53")
        self._set_conn_pill("● SIM", PAL["yellow"], "#2b2714")
        self.lbl_conn_banner.configure(
            text="● Simulación local",
            fg=PAL["yellow"], bg="#242112"
        )
        self._log_uart("Desconectado.")

    # ===================== COMANDOS DE USUARIO Y TECLADO 4x4 =====================
    def _press_hall_btn(self, dir_c: str):
        if self.connected:
            self._queue_tx(f"H:{dir_c}\n")
            self._log_uart(f"TX -> H:{dir_c} (botón {'SUBIR' if dir_c == 'U' else 'BAJAR'})")
            self._set_algo_stage(1, 1.5)
            return
        if self.emergency:
            return
        if self.kp_mode == 2 and self.kp_floor > 0:
            fl = self.kp_floor
            self.kp_floor = 0
            self.kp_mode = 0
            self._sim_hall_call(fl, dir_c)
        else:
            self.last_status_msg = "Primero pulsa A!"
            self._sync_from_sim()

    def _send_hall_call(self, dir_c: str):
        n = self.num_floors.get()
        try:
            fl = int(self.quick_floor_var.get())
        except Exception:
            fl = 1
        fl = max(1, min(n, fl))
        self.quick_floor_var.set(fl)

        if self.connected:
            self._queue_tx(f"C:{fl:02d},{dir_c}\n")
            self._log_uart(f"TX -> C:{fl:02d},{dir_c}")
            self._set_algo_stage(1, 1.5)
        else:
            self.mode_var.set("SIMULACION")
            self._sim_hall_call(fl, dir_c)

    def _send_cabin_dest(self):
        n = self.num_floors.get()
        try:
            fl = int(self.dest_floor_var.get())
        except Exception:
            fl = 1
        fl = max(1, min(n, fl))
        self.dest_floor_var.set(fl)

        if self.connected:
            target_e = next((i for i in range(3) if self.states[i] == "W"), 0)
            if self._elev_pax_count(target_e) >= 13:
                self._show_capacity_alert(target_e)
                return
            self._queue_tx(f"D:{target_e + 1},{fl:02d}\n")
            self._log_uart(f"TX -> D:{target_e + 1},{fl:02d}")
            self._set_algo_stage(3, 1.5)
        else:
            self.mode_var.set("SIMULACION")
            self._sim_cabin_dest(fl)

    def _send_key(self, key: str):
        if self.connected:
            self._queue_tx(f"K:{key}\n")
            self._log_uart(f"TX -> K:{key}")
            return

        self.mode_var.set("SIMULACION")
        if key == "*":
            self.kp_mode = 0
            self.kp_buf = ""
            self.kp_floor = 0
            self._sim_toggle_emergency()
            return
        if self.emergency:
            return

        n = self.num_floors.get()
        w_e = self._sim_current_waiting()

        if key == "A":
            self.kp_mode = 1
            self.kp_buf = ""
            self.kp_floor = 0
        elif key.isdigit():
            if self.kp_mode == 1 or (self.kp_mode == 0 and w_e is not None):
                self.kp_buf = key if len(self.kp_buf) >= 2 else (self.kp_buf + key)
                if self.kp_mode == 0 and w_e is not None:
                    w_e.boarding_timer = 135 if w_e.boarding_count > 0 else 300
            elif self.kp_mode == 2:
                self.last_status_msg = f"P{self.kp_floor:02d}: SUBIR/BAJAR"
            else:
                self.last_status_msg = "Presiona A: Piso"
        elif key == "#":
            num = int(self.kp_buf) if self.kp_buf else 0
            self.kp_buf = ""
            if self.kp_mode == 1:
                if num < 1 or num > n:
                    self.kp_mode = 0
                    self.last_status_msg = "ERROR:No existe!"
                else:
                    self.kp_floor = num
                    self.kp_mode = 2
                    self.last_status_msg = f"P{num:02d}: SUBIR/BAJAR"
            elif self.kp_mode == 0 and w_e is not None:
                if num < 1 or num > n:
                    self.last_status_msg = "ERROR:No existe!"
                else:
                    self._sim_cabin_dest(num)
        elif key == "B":
            self._sim_open_door()
        elif key == "C":
            self.kp_buf = ""
            self._sim_close_door()
        elif key == "D":
            if self.kp_buf:
                self.kp_buf = self.kp_buf[:-1]
            elif self.kp_mode == 2:
                self.kp_floor = 0
                self.kp_mode = 1
            elif self.kp_mode == 1:
                self.kp_mode = 0
                self.last_status_msg = "Entrada borrada"
        self._sync_from_sim()

    def _burst_test(self):
        n = self.num_floors.get()
        if self.emergency:
            self._log_flow("emg", "! Emergencia activa: desactiva (*) primero.")
            return
        active_pairs = {(r.floor, r.kind) for r in self.active_requests if r.kind in ("U", "D")}
        active_floors = {r.floor for r in self.active_requests if r.kind in ("U", "D")}

        # Prioriza pisos libres primero; si ya hay muchos ocupados, agrega direcciones distintas
        free_floors = [f for f in range(1, n + 1) if f not in active_floors]
        random.shuffle(free_floors)
        chosen: list[tuple[int, str]] = []
        for fl in free_floors:
            if len(chosen) >= 5:
                break
            d = "U" if fl == 1 else ("D" if fl == n else random.choice(("U", "D")))
            chosen.append((fl, d))

        if len(chosen) < 5:
            extra_pairs = []
            for fl in range(1, n + 1):
                dirs = ("U",) if fl == 1 else (("D",) if fl == n else ("U", "D"))
                for d in dirs:
                    if (fl, d) not in active_pairs and (fl, d) not in chosen:
                        extra_pairs.append((fl, d))
            random.shuffle(extra_pairs)
            chosen.extend(extra_pairs[: 5 - len(chosen)])

        if not chosen:
            self._log_flow("info", "⚡ Todos los pisos ya tienen peticiones activas.")
            return

        etq = ", ".join(f"P{f:02d}{'▲' if d == 'U' else '▼'}" for f, d in chosen)
        self._log_flow("info", f"⚡ +{len(chosen)} aleatorias: {etq}")
        for idx, (fl, d) in enumerate(chosen):
            self.root.after(idx * 150, lambda f=fl, dr=d: self._dispatch_burst_item(f, dr))

    def _dispatch_burst_item(self, fl: int, dr: str):
        if self.connected:
            self._queue_tx(f"C:{fl:02d},{dr}\n")
        else:
            self._sim_hall_call(fl, dr)

    def _reset_system(self):
        self.active_requests.clear()
        self.cab_passengers = [[], [], []]
        self.req_seq = 0
        self.total_enqueued = 0
        self.total_dequeued = 0
        self.emergency = False
        self.buzzer_active = False
        self.last_dispatch = {
            "floor": None,
            "dir": "",
            "chosen": None,
            "costs": [0.0, 0.0, 0.0],
            "reasons": ["En reposo", "En reposo", "En reposo"],
            "summary": "Sistema reiniciado. En espera de peticiones...",
        }
        self._set_algo_stage(0, 0.0)

        if self.connected:
            self._queue_tx("R\n")
            self._log_uart("TX -> R (reinicio)")
        else:
            n = self.num_floors.get()
            starts = [1, max(1, n // 2), n]
            self.sim_elevs = [SimElevator(i + 1, starts[i]) for i in range(3)]
            self.sim_wait_queue.clear()
            self.sim_active_idx = 0
            self.last_status_msg = "Listo (LOOK 3E)"
            self._sync_from_sim()

        self._log_flow("info", "↻ Sistema reiniciado.")
        self._splash_until = time.time() + 2.2
        self._invalidate_views()

    # ===================== LECTURA Y PARSEO UART DEL PIC =====================
    def _poll_serial(self):
        if not self.connected or self.ser is None:
            return
        try:
            waiting = self.ser.in_waiting
            if waiting > 0:
                chunk = self.ser.read(waiting).decode("ascii", errors="ignore")
                self.rx_buffer += chunk
                while "\n" in self.rx_buffer:
                    line, self.rx_buffer = self.rx_buffer.split("\n", 1)
                    line = line.strip()
                    if line:
                        self._parse_uart_line(line)
        except Exception as ex:
            self._log_uart(f"Desconexión serial: {ex}")
            self._disconnect()

    def _parse_uart_line(self, line: str):
        if line.startswith("S,") or line.startswith("E,"):
            self._rx_frames_count += 1
            if self._rx_frames_count == 1:
                self._log_uart(f"RX <- Enlace activo ({self.ser.port})")
                if self.connected and self.ser is not None:
                    self.lbl_conn_banner.configure(
                        text=f"● Enlazado ({self.ser.port} · RX activo)",
                        fg=PAL["green"], bg="#dff2e6" if self.theme_name == "day" else "#13361e"
                    )
        if line.startswith("S,"):
            self._parse_state_frame(line)
        elif line.startswith("E,"):
            self._parse_event_frame(line)
        elif line.startswith("L,"):
            self._pic_lcd2_txt = line[2:18].ljust(16)
            self.lcd_line2_txt = self._pic_lcd2_txt

    def _parse_event_frame(self, line: str):
        parts = line.split(",")
        if len(parts) < 2:
            return
        ev = parts[1]
        try:
            if ev == "DSP" and len(parts) >= 8:
                fl = int(parts[2])
                dr = parts[3]
                chosen = int(parts[4])
                costs = [int(parts[5]) / 10.0, int(parts[6]) / 10.0, int(parts[7]) / 10.0]
                reasons = [self._describe_cost_reason(i, fl, dr) for i in range(3)]
                dir_lbl = "SUBIR ▲" if dr == "U" else "BAJAR ▼"
                self.last_dispatch = {
                    "floor": fl,
                    "dir": dr,
                    "chosen": chosen,
                    "costs": costs,
                    "reasons": reasons,
                    "summary": f"P{fl:02d} ({dir_lbl}) → E{chosen + 1} (costo {costs[chosen]:.1f})",
                }
                self._set_algo_stage(2, 2.2)
            elif ev == "ENQ" and len(parts) >= 5:
                e, fl, tp = int(parts[2]), int(parts[3]), parts[4]
                if 0 <= e <= 2 and 1 <= fl <= self.num_floors.get():
                    self._register_enqueue(e, fl, tp)
            elif ev == "DEQ" and len(parts) >= 5:
                e, fl, tp = int(parts[2]), int(parts[3]), parts[4]
                detail = "Puerta abierta (aborda)" if tp in ("U", "D") else "Puerta abierta (baja)"
                if 0 <= e <= 2:
                    self._register_dequeue(e, fl, tp, detail)
            elif ev == "CFG" and len(parts) >= 4:
                n, pruned = int(parts[2]), int(parts[3])
                if 4 <= n <= 99:
                    self._last_confirmed_n = n
                    self.num_floors.set(n)
                    self._sync_spinbox_limits()
                    self._pending_n_value = None
                    self._user_editing_n = False
                    self._pic_synced_n = True
                    self._clamp_visual_state(n)
                    self._prune_requests_above(n)
                    self._log_uart(f"RX <- PIC confirmó N={n} (podadas={pruned}).")
            elif ev == "ERR" and len(parts) >= 3 and parts[2].strip() == "CFG":
                self._pending_n_value = None
                self._user_editing_n = False
                self.num_floors.set(self._last_confirmed_n)
                self._sync_spinbox_limits()
                self._show_floors_busy_error("PIC18F4550")
            elif ev == "EMG" and len(parts) >= 3:
                act = (parts[2] == "1")
                self.emergency = act
                self._log_flow("emg", "! EMERGENCIA activada." if act else "✓ Emergencia desactivada.")
            elif ev == "BL" and len(parts) >= 3:
                self.blink_on = (parts[2].strip() == "1")
            elif ev == "RST":
                self.active_requests.clear()
                self._log_flow("info", "PIC reiniciado.")
        except ValueError:
            pass
        self._invalidate_views()

    def _parse_state_frame(self, line: str):
        parts = line.split(",")
        if len(parts) < 5:
            return
        try:
            if len(parts) >= 6:
                pic_n = int(parts[5].strip())
                if 4 <= pic_n <= 99:
                    now = time.time()
                    if self._pending_n_value is not None:
                        if pic_n == self._pending_n_value:
                            self._last_confirmed_n = pic_n
                            self._pending_n_value = None
                            self._user_editing_n = False
                            self._pic_synced_n = True
                        elif now > self._pending_n_until:
                            self._last_confirmed_n = pic_n
                            self._pending_n_value = None
                            self._user_editing_n = False
                    elif not self._user_editing_n and (not self._pic_synced_n or pic_n != self.num_floors.get()):
                        self._last_confirmed_n = pic_n
                        self._pic_synced_n = True
                        self.num_floors.set(pic_n)
                        self._sync_spinbox_limits()
                        self._prune_requests_above(pic_n)

            n_active = self.num_floors.get()
            for i in range(3):
                tok = parts[1 + i].strip()
                fl = int(tok[:2])
                st = tok[2] if len(tok) >= 3 else "I"
                self.floors[i] = max(1, min(n_active, fl))
                self.states[i] = st
                if len(tok) >= 6:
                    tgt = int(tok[3:5])
                    door_lvl = int(tok[5])
                    self.targets[i] = tgt if 1 <= tgt <= n_active else 0
                    self.door_target_pct[i] = max(0.0, min(1.0, door_lvl / 9.0))
                else:
                    self.door_target_pct[i] = 1.0 if st in ("W", "O") else 0.0

            self.emergency = (parts[4].strip() == "1")
            if len(parts) >= 12:
                self._reconcile_stop_masks(parts[6:12], n_active)
            if len(parts) >= 13:
                self.blink_on = (parts[12].strip() == "1")

            if self.emergency:
                self.lcd_line1_txt = "!! EMERGENCIA !!"
                self.lcd_line2_txt = "Pulsa * reanudar"
            else:
                d_ch = [self._dir_char_for(i) for i in range(3)]
                self.lcd_line1_txt = f"1:{self.floors[0]:02d}{d_ch[0]} 2:{self.floors[1]:02d}{d_ch[1]} 3:{self.floors[2]:02d}{d_ch[2]}"
                if self._pic_lcd2_txt:
                    self.lcd_line2_txt = self._pic_lcd2_txt
                else:
                    w_idx = next((i for i in range(3) if self.states[i] == "W"), -1)
                    if w_idx >= 0:
                        cnt = sum(1 for r in self.active_requests if r.elev == w_idx and r.kind == "C")
                        self.lcd_line2_txt = f"E{w_idx + 1} Abierto Q:{cnt:02d}"
                    else:
                        self.lcd_line2_txt = f"PIC Vivo Q:{len(self.active_requests):02d}   "
        except ValueError:
            pass

    def _reconcile_stop_masks(self, hex_tokens: list[str], n_active: int):
        expected_pairs = set()
        for e in range(3):
            pk_mask = int(hex_tokens[e * 2], 16)
            ds_mask = int(hex_tokens[e * 2 + 1], 16)
            for f in range(1, n_active + 1):
                bit = 1 << (f - 1)
                if pk_mask & bit:
                    expected_pairs.add((e, f, "PK"))
                    if not any(r.elev == e and r.floor == f and r.kind in ("U", "D") for r in self.active_requests):
                        self._register_enqueue(e, f, "U" if f <= n_active // 2 else "D")
                if ds_mask & bit:
                    expected_pairs.add((e, f, "DS"))
                    if not any(r.elev == e and r.floor == f and r.kind == "C" for r in self.active_requests):
                        self._register_enqueue(e, f, "C")

        for r in list(self.active_requests):
            if r.floor > 20:
                continue
            cat = "PK" if r.kind in ("U", "D") else "DS"
            if (r.elev, r.floor, cat) not in expected_pairs:
                self._register_dequeue(r.elev, r.floor, r.kind, "sync PIC")

    # ===================== MOTOR LOCAL DE SIMULACION (LOOK) =====================
    def _sim_current_waiting(self):
        while self.sim_wait_queue:
            idx = self.sim_wait_queue[0]
            if self.sim_elevs[idx].state == "W":
                return self.sim_elevs[idx]
            self.sim_wait_queue.pop(0)
        return None

    def _sim_recompute_target(self, e: SimElevator):
        stops = e.all_stops
        if not stops:
            e.target = 0
            e.move_dir = ""
            if e.state in ("U", "D"):
                e.state = "I"
            return

        max_s, min_s = max(stops), min(stops)
        if e.floor in stops and abs(e.pos - e.floor) < 0.08:
            p_here = e.pickup_stops.get(e.floor, set())
            serve_now = (
                e.move_dir == ""
                or e.floor in e.dest_stops
                or (e.move_dir == "U" and ("U" in p_here or max_s == e.floor))
                or (e.move_dir == "D" and ("D" in p_here or min_s == e.floor))
            )
            if serve_now:
                e.target = e.floor
                return
        if e.move_dir == "U":
            ahead = [
                f for f in stops
                if f >= e.pos - 0.02 and (f in e.dest_stops or "U" in e.pickup_stops.get(f, set()) or f == max_s)
            ]
            if ahead:
                e.target = min(ahead)
                e.state = "U"
            else:
                e.move_dir = "D"
                e.state = "D"
                below = [
                    f for f in stops
                    if f <= e.pos + 0.02 and (f in e.dest_stops or "D" in e.pickup_stops.get(f, set()) or f == min_s)
                ]
                e.target = max(below) if below else max_s
        elif e.move_dir == "D":
            ahead = [
                f for f in stops
                if f <= e.pos + 0.02 and (f in e.dest_stops or "D" in e.pickup_stops.get(f, set()) or f == min_s)
            ]
            if ahead:
                e.target = max(ahead)
                e.state = "D"
            else:
                e.move_dir = "U"
                e.state = "U"
                above = [
                    f for f in stops
                    if f >= e.pos - 0.02 and (f in e.dest_stops or "U" in e.pickup_stops.get(f, set()) or f == max_s)
                ]
                e.target = min(above) if above else min_s
        else:
            e.target = min(stops, key=lambda f: abs(f - e.pos))
            if e.target > e.pos:
                e.move_dir = "U"
                e.state = "U"
            elif e.target < e.pos:
                e.move_dir = "D"
                e.state = "D"
            else:
                e.state = "U" if e.move_dir != "D" else "D"

    def _sim_dispatch_cost(self, e: SimElevator, user_floor: int, req_dir: str) -> tuple[float, str]:
        stops = e.all_stops
        load = len(stops)
        if e.state == "I":
            return abs(e.pos - user_floor), f"Libre P{e.floor:02d}"
        if e.state in ("U", "D"):
            if e.move_dir == "U":
                far = max(stops) if stops else e.pos
                if req_dir == "U" and user_floor >= e.pos + 0.15:
                    inter = sum(1 for f in stops if e.pos < f < user_floor)
                    return (user_floor - e.pos) + 0.5 * inter, f"De paso ▲ ({inter} int.)"
                inter = sum(1 for f in stops if f >= e.pos)
                return max(0.0, far - e.pos) + abs(far - user_floor) + 0.8 * inter + 1.0, f"Sube a P{int(far):02d} y baja"
            if e.move_dir == "D":
                far = min(stops) if stops else e.pos
                if req_dir == "D" and user_floor <= e.pos - 0.15:
                    inter = sum(1 for f in stops if user_floor < f < e.pos)
                    return (e.pos - user_floor) + 0.5 * inter, f"De paso ▼ ({inter} int.)"
                inter = sum(1 for f in stops if f <= e.pos)
                return max(0.0, e.pos - far) + abs(user_floor - far) + 0.8 * inter + 1.0, f"Baja a P{int(far):02d} y sube"
        if e.state == "O":
            if e.floor == user_floor:
                return 0.4, f"Abierto en P{user_floor:02d}"
            return abs(e.pos - user_floor) + 1.8 + 0.8 * load, f"Descenso (carga={load})"
        if e.state == "W":
            if e.floor == user_floor:
                return 0.6, f"Abordando P{user_floor:02d}"
            return abs(e.pos - user_floor) + 3.8 + 1.0 * load, f"Espera (carga={load})"
        return 99.0, "No disponible"

    def _describe_cost_reason(self, elev: int, fl: int, dr: str) -> str:
        st, cur = self.states[elev], self.floors[elev]
        load = sum(1 for r in self.active_requests if r.elev == elev)
        if st == "I":
            return f"Libre P{cur:02d}"
        if st == "U":
            return f"De paso ▲ (q={load})" if (dr == "U" and fl > cur) else f"Subiendo (q={load})"
        if st == "D":
            return f"De paso ▼ (q={load})" if (dr == "D" and fl < cur) else f"Bajando (q={load})"
        if st == "W":
            return f"Abordando P{cur:02d}"
        if st == "O":
            return f"Descenso P{cur:02d}"
        return "Emergencia"

    def _sim_hall_call(self, user_floor: int, req_dir: str):
        if self.emergency:
            self._log_flow("emg", "! Bloqueado por emergencia.")
            return
        self._set_algo_stage(2, 2.2)

        scored = [self._sim_dispatch_cost(e, user_floor, req_dir) for e in self.sim_elevs]
        costs = [c for c, _ in scored]
        reasons = [r for _, r in scored]
        chosen_idx = min(range(3), key=lambda i: costs[i])

        for i, e in enumerate(self.sim_elevs):
            if req_dir in e.pickup_stops.get(user_floor, set()):
                chosen_idx = i
                reasons[i] = "Ya asignado"
                break

        chosen = self.sim_elevs[chosen_idx]
        self.sim_active_idx = chosen_idx
        dir_lbl = "SUBIR ▲" if req_dir == "U" else "BAJAR ▼"
        self.last_dispatch = {
            "floor": user_floor,
            "dir": req_dir,
            "chosen": chosen_idx,
            "costs": costs,
            "reasons": reasons,
            "summary": f"P{user_floor:02d} ({dir_lbl}) → E{chosen_idx + 1} (costo {costs[chosen_idx]:.1f})",
        }

        if chosen.floor == user_floor and chosen.state in ("I", "O", "W"):
            chosen.state = "W"
            chosen.door_timer = 0
            chosen.boarding_timer = 300
            chosen.boarding_count = 0
            if chosen_idx not in self.sim_wait_queue:
                self.sim_wait_queue.append(chosen_idx)
            self.last_status_msg = f"E{chosen.idx} P{user_floor:02d} Abierto"
            self._log_flow("deq", f"● E{chosen.idx} ya en P{user_floor:02d} → Puerta ABIERTA.")
            self._set_algo_stage(5, 2.0)
        else:
            chosen.pickup_stops.setdefault(user_floor, set()).add(req_dir)
            self._register_enqueue(chosen_idx, user_floor, req_dir)
            if chosen.state == "I":
                chosen.state = "U" if user_floor >= chosen.pos else "D"
                chosen.move_dir = chosen.state
            if chosen.state in ("U", "D"):
                self._sim_recompute_target(chosen)
            self.last_status_msg = f"E{chosen.idx}->P{user_floor:02d} ({dir_lbl[:3]})"
            self._set_algo_stage(4, 2.0)

        self._sync_from_sim()
        self._invalidate_views()

    def _sim_cabin_dest(self, dest: int):
        if self.emergency:
            return
        e = self._sim_current_waiting() or self.sim_elevs[self.sim_active_idx]
        if self._elev_pax_count(e.idx - 1) >= 13:
            self._show_capacity_alert(e.idx - 1)
            self._sync_from_sim()
            return
        if dest == e.floor:
            self.last_status_msg = f"Ya en Piso {dest:02d}!"
            return

        e.dest_stops.add(dest)
        self._register_enqueue(e.idx - 1, dest, "C")
        if e.state == "W":
            e.boarding_count += 1
            e.boarding_timer = 110
        elif e.state == "I":
            e.state = "U" if dest > e.pos else "D"
            e.move_dir = e.state
            self._sim_recompute_target(e)
        elif e.state in ("U", "D"):
            self._sim_recompute_target(e)

        self.last_status_msg = f"E{e.idx} +P{dest:02d} en cola"
        self._set_algo_stage(4, 1.8)
        self._sync_from_sim()
        self._invalidate_views()

    def _sim_open_door(self):
        if self.emergency:
            return
        e = self._sim_current_waiting() or self.sim_elevs[self.sim_active_idx]
        if e.state in ("I", "O", "W"):
            if e.state in ("I", "O"):
                e.state = "O"
                e.door_timer = 65
            elif e.state == "W":
                e.boarding_timer = 110 if e.boarding_count > 0 else 300
            self.last_status_msg = f"E{e.idx} Puerta ABIER."
            self._sync_from_sim()

    def _sim_close_door(self):
        if self.emergency:
            return
        e = self._sim_current_waiting() or self.sim_elevs[self.sim_active_idx]
        if e.state in ("W", "O"):
            if (e.idx - 1) in self.sim_wait_queue:
                self.sim_wait_queue.remove(e.idx - 1)
            e.door_timer = 0
            e.boarding_timer = 0
            e.boarding_count = 0
            if e.has_stops:
                e.state = "U" if e.move_dir != "D" else "D"
                self._sim_recompute_target(e)
                self.last_status_msg = f"E{e.idx}->Dest P{e.target:02d}"
            else:
                e.state = "I"
                e.move_dir = ""
                e.target = 0
                self.last_status_msg = f"E{e.idx} Puerta CERRA."
            self._sync_from_sim()

    def _sim_toggle_emergency(self):
        self.emergency = not self.emergency
        if self.emergency:
            self.buzzer_active = True
            for e in self.sim_elevs:
                e.prev_state = e.state
                e.state = "E"
            self._log_flow("emg", "! EMERGENCIA activada.")
        else:
            self.buzzer_active = False
            for e in self.sim_elevs:
                e.state = e.prev_state if e.prev_state != "E" else "I"
            self.last_status_msg = "Sistema normal"
            self._log_flow("info", "✓ Emergencia desactivada.")
        self._sync_from_sim()

    def _sim_step(self):
        if self.emergency:
            return
        self.buzzer_active = False
        step = 0.022

        for e in self.sim_elevs:
            idx = e.idx - 1
            if e.state == "O":
                e.door_timer -= 1
                e.door_open_pct = 1.0 if e.door_timer > 14 else max(0.0, e.door_timer / 14.0)
                if e.door_timer <= 0:
                    e.door_open_pct = 0.0
                    if e.has_stops:
                        e.state = "U" if e.move_dir != "D" else "D"
                        self._sim_recompute_target(e)
                    else:
                        e.state = "I"
                        e.move_dir = ""
                        e.target = 0
                continue

            if e.state == "W":
                if e.boarding_timer > 0:
                    e.boarding_timer -= 1
                    if e.boarding_timer > 14:
                        e.door_open_pct = min(1.0, e.door_open_pct + 0.08)
                    else:
                        e.door_open_pct = max(0.0, e.boarding_timer / 14.0)
                    if e.boarding_timer <= 0:
                        was_active = (self._sim_current_waiting() is e)
                        if idx in self.sim_wait_queue:
                            self.sim_wait_queue.remove(idx)
                        if was_active and self.kp_mode == 0:
                            self.kp_buf = ""
                        e.boarding_count = 0
                        e.door_open_pct = 0.0
                        if e.has_stops:
                            e.state = "U" if e.move_dir != "D" else "D"
                            self._sim_recompute_target(e)
                            self.last_status_msg = f"E{e.idx}->Dest P{e.target:02d}"
                        else:
                            e.state = "I"
                            e.move_dir = ""
                            e.target = 0
                            self.last_status_msg = f"E{e.idx} Puerta CERRA."
                else:
                    e.door_open_pct = min(1.0, e.door_open_pct + 0.08)
                continue

            if e.state in ("U", "D"):
                e.door_open_pct = max(0.0, e.door_open_pct - 0.1)
                if e.target == 0:
                    self._sim_recompute_target(e)
                if e.target == 0:
                    continue

                dest = e.target
                if abs(e.pos - dest) <= step:
                    e.pos = float(dest)
                    e.floor = dest
                    e.target = 0
                    self.sim_active_idx = idx
                    self.buzzer_active = True

                    all_s = e.all_stops
                    has_above = any(f > dest for f in all_s)
                    has_below = any(f < dest for f in all_s)

                    had_dest = dest in e.dest_stops
                    e.dest_stops.discard(dest)
                    if had_dest:
                        self._register_dequeue(idx, dest, "C", "pasajero baja")

                    p_dirs = e.pickup_stops.get(dest, set())
                    had_pickup = False
                    if e.move_dir == "U":
                        if "U" in p_dirs:
                            p_dirs.discard("U")
                            had_pickup = True
                            self._register_dequeue(idx, dest, "U", "aborda ▲")
                        if not has_above and "D" in p_dirs:
                            p_dirs.discard("D")
                            had_pickup = True
                            e.move_dir = "D"
                            self._register_dequeue(idx, dest, "D", "giro LOOK ▼")
                    elif e.move_dir == "D":
                        if "D" in p_dirs:
                            p_dirs.discard("D")
                            had_pickup = True
                            self._register_dequeue(idx, dest, "D", "aborda ▼")
                        if not has_below and "U" in p_dirs:
                            p_dirs.discard("U")
                            had_pickup = True
                            e.move_dir = "U"
                            self._register_dequeue(idx, dest, "U", "giro LOOK ▲")
                    else:
                        for d_rem in list(p_dirs):
                            p_dirs.discard(d_rem)
                            had_pickup = True
                            e.move_dir = d_rem
                            self._register_dequeue(idx, dest, d_rem, "aborda")

                    # Seguro anti-bucle: si llego sin consumir nada, atender lo pendiente en este piso
                    if not had_dest and not had_pickup and p_dirs:
                        for d_rem in list(p_dirs):
                            p_dirs.discard(d_rem)
                            had_pickup = True
                            e.move_dir = d_rem
                            self._register_dequeue(idx, dest, d_rem, "aborda")

                    if not p_dirs and dest in e.pickup_stops:
                        e.pickup_stops.pop(dest, None)

                    if had_pickup:
                        e.state = "W"
                        e.boarding_count = 0
                        e.boarding_timer = 300
                        if idx not in self.sim_wait_queue:
                            self.sim_wait_queue.append(idx)
                        self.last_status_msg = f"E{e.idx} P{dest:02d} Abierto"
                    else:
                        e.state = "O"
                        e.door_timer = 65
                        self.last_status_msg = f"E{e.idx} llego P{dest:02d}"
                elif dest > e.pos:
                    e.move_dir = "U"
                    e.state = "U"
                    e.pos += step
                    e.floor = int(round(e.pos))
                else:
                    e.move_dir = "D"
                    e.state = "D"
                    e.pos -= step
                    e.floor = int(round(e.pos))
            else:
                e.door_open_pct = max(0.0, e.door_open_pct - 0.1)

        self._sync_from_sim()

    def _sync_from_sim(self):
        for i, e in enumerate(self.sim_elevs):
            self.floors[i] = e.floor
            self.pos[i] = e.pos
            self.states[i] = "E" if self.emergency else e.state
            self.targets[i] = e.target
            self.door_target_pct[i] = 1.0 if (e.state in ("W", "O") and e.door_open_pct >= 0.99) else e.door_open_pct

        if self.emergency:
            self.lcd_line1_txt = "!! EMERGENCIA !!"
            self.lcd_line2_txt = "Pulsa * reanudar"
        else:
            d_ch = [self._dir_char_for(i) for i in range(3)]
            self.lcd_line1_txt = f"1:{self.floors[0]:02d}{d_ch[0]} 2:{self.floors[1]:02d}{d_ch[1]} 3:{self.floors[2]:02d}{d_ch[2]}"
            w_e = self._sim_current_waiting()
            if self.kp_mode == 1:
                b = self.kp_buf.ljust(2, "_")
                self.lcd_line2_txt = f"Sel.Piso:{b} #=OK"
            elif self.kp_mode == 2:
                self.lcd_line2_txt = f"P{self.kp_floor:02d}: SUBIR/BAJAR"
            elif w_e is not None:
                if self.kp_buf:
                    b = self.kp_buf.ljust(2, "_")
                    self.lcd_line2_txt = f"E{w_e.idx} Dest:{b} #=OK"
                elif w_e.boarding_count > 0:
                    secs = max(1, int((w_e.boarding_timer * 33) / 1000) + 1)
                    self.lcd_line2_txt = f"E{w_e.idx} Q:{len(w_e.dest_stops):02d} {secs}s C=Ir"
                else:
                    self.lcd_line2_txt = f"E{w_e.idx} Dest:__ #=OK"
            else:
                self.lcd_line2_txt = self.last_status_msg[:16]

    def _dir_char_for(self, i: int) -> str:
        st = self.states[i]
        return "!" if st == "E" else ("^" if st == "U" else ("v" if st == "D" else ("O" if st in ("W", "O") else " ")))

    # ===================== BUCLE PRINCIPAL (30 FPS) =====================
    def _tick(self):
        if not self.connected:
            self._blink_counter += 1
            if self._blink_counter >= 10:
                self._blink_counter = 0
                self.blink_on = not self.blink_on

        if self.connected:
            self._pump_tx()
            self._poll_serial()
            for i in range(3):
                diff = self.floors[i] - self.pos[i]
                if abs(diff) < 0.015:
                    self.pos[i] = float(self.floors[i])
                else:
                    step = diff * 0.14
                    if abs(step) < 0.018:
                        step = 0.018 if diff > 0 else -0.018
                    self.pos[i] += step
        else:
            self._sim_step()

        # Animacion suave de apertura y cierre de puertas
        for i in range(3):
            dd = self.door_target_pct[i] - self.door_open_pct[i]
            if abs(dd) <= 0.07:
                self.door_open_pct[i] = self.door_target_pct[i]
            else:
                self.door_open_pct[i] += 0.075 if dd > 0 else -0.075

        now = time.time()
        # Retirar pasajeros 1.0 s despues de llegar y abrir puerta
        for e_i in range(3):
            if self.cab_passengers[e_i]:
                self.cab_passengers[e_i] = [
                    p for p in self.cab_passengers[e_i]
                    if p["exit_at"] is None or now < p["exit_at"]
                ]
        if self.algo_stage != 0 and now > self.algo_stage_until:
            self.algo_stage = 4 if any(s in ("U", "D") for s in self.states) else (
                5 if any(s in ("W", "O") for s in self.states) else 0
            )

        if now < self._splash_until:
            if not self._splash_visible:
                self._splash_visible = True
                self.lbl_lcd1.pack_forget()
                self.lbl_lcd2.pack_forget()
                self.lcd_splash_cv.pack(fill="x")
        else:
            if self._splash_visible:
                self._splash_visible = False
                self.lcd_splash_cv.pack_forget()
                self.lbl_lcd1.pack(fill="x")
                self.lbl_lcd2.pack(fill="x")
            self.lbl_lcd1.configure(text=self.lcd_line1_txt[:16].ljust(16))
            self.lbl_lcd2.configure(text=self.lcd_line2_txt[:16].ljust(16))
        self.lbl_emg_banner.configure(text="!! EMERGENCIA !!" if self.emergency else "")
        if now < self._cap_alert_until and self._cap_alert_text:
            self.lbl_cap_alert.configure(text=self._cap_alert_text)
            if not self.lbl_cap_alert.winfo_ismapped():
                self.lbl_cap_alert.pack(fill="x", padx=8, pady=(0, 4), before=self.bld_canvas)
        elif self.lbl_cap_alert.winfo_ismapped():
            self.lbl_cap_alert.pack_forget()
        self.lbl_kpi_enq.configure(text=f"Encoladas: {self.total_enqueued}")
        self.lbl_kpi_act.configure(text=f"Activas: {len(self.active_requests)}")
        self.lbl_kpi_deq.configure(text=f"Atendidas: {self.total_dequeued}")

        req_sig = tuple((r.req_id, r.elev, r.floor, r.kind) for r in self.active_requests)
        pax_sig = tuple(tuple((p["floor"], p["variant"], p["exit_at"] is not None) for p in lst) for lst in self.cab_passengers)
        bld_sig = (
            tuple(round(p, 2) for p in self.pos),
            tuple(self.floors),
            tuple(self.states),
            tuple(self.targets),
            tuple(round(d, 2) for d in self.door_open_pct),
            req_sig,
            pax_sig,
            self.emergency,
            self.blink_on if (self.emergency or any(s in ("W", "O") for s in self.states)) else False,
            self.num_floors.get(),
            self.bld_canvas.winfo_width(),
            self.bld_canvas.winfo_height(),
        )
        if bld_sig != self._last_bld_sig:
            self._last_bld_sig = bld_sig
            self._draw_building()

        flash_sig = tuple((lbl if now < exp else "") for lbl, exp in self.lane_flash)
        queue_sig = (req_sig, tuple(self.targets), tuple(self.states), flash_sig, self.queue_canvas.winfo_width())
        if queue_sig != self._last_queue_sig:
            self._last_queue_sig = queue_sig
            self._draw_queue_lanes()

        algo_sig = (
            self.algo_stage,
            self.last_dispatch["summary"],
            tuple(self.floors),
            tuple(self.states),
            tuple(self.targets),
            len(self.active_requests),
            self.algo_stage_canvas.winfo_width(),
        )
        if algo_sig != self._last_algo_sig:
            self._last_algo_sig = algo_sig
            self._draw_algo_panel()

        self.root.after(33, self._tick)

    # ===================== RENDERIZADO VISUAL LIMPIO =====================
    def _draw_legend(self):
        c = self.legend_canvas
        c.delete("all")
        w = max(240, c.winfo_width())
        h = max(24, c.winfo_height())
        ym = h / 2.0

        x = 12
        col_u, _, _ = ring_tone("U", 0, 4)
        c.create_oval(x - 4.5, ym - 4.5, x + 4.5, ym + 4.5, outline=col_u, width=2.2)
        c.create_text(x + 9, ym, text="Pasillo", fill=PAL["txt_sub"], font=("Segoe UI", 8, "bold"), anchor="w")

        x += 72
        col_c, _, _ = ring_tone("C", 0, 4)
        c.create_oval(x - 4.5, ym - 4.5, x + 4.5, ym + 4.5, outline=col_c, width=2.2)
        c.create_text(x + 9, ym, text="Destino", fill=PAL["txt_sub"], font=("Segoe UI", 8, "bold"), anchor="w")

        if w >= 310:
            x += 76
            c.create_rectangle(x - 6, ym - 4.5, x + 6, ym + 4.5, fill=PAL["cab_lit"], outline=PAL["yellow"], width=1.2)
            c.create_text(x + 11, ym, text="Puerta abierta", fill=PAL["txt_sub"], font=("Segoe UI", 8, "bold"), anchor="w")

    def _draw_building(self):
        c = self.bld_canvas
        c.delete("all")
        w = max(200, c.winfo_width())
        h = max(120, c.winfo_height())
        n = self.num_floors.get()

        compact = w < 380
        ml = 36 if compact else 48
        mr = 10 if compact else 16
        mt = 40
        mb = 12

        usable_h = max(90.0, h - mt - mb)
        fh = usable_h / n
        avail_w = max(140.0, w - ml - mr)
        min_gap = 8 if compact else 14
        shaft_w = min(156.0, max(48.0, (avail_w - 4 * min_gap) / 3.0))
        gap = max(6.0, (avail_w - 3 * shaft_w) / 4.0)

        sorted_reqs = sorted(self.active_requests, key=lambda r: r.req_id)
        total_reqs = len(sorted_reqs)
        rank_by_id = {r.req_id: idx for idx, r in enumerate(sorted_reqs)}

        # Bandas alternadas por piso + trazado horizontal nitido en todo el edificio
        floor_font = 7 if (fh < 15 or compact) else 8
        label_step = max(1, int(13.0 / max(1.0, fh) + 0.99))
        for f in range(1, n + 1):
            y_bot = h - mb - (f - 1) * fh
            y_top = y_bot - fh
            if f % 2 == 0 and fh >= 5.0:
                c.create_rectangle(ml - 4, y_top, w - mr, y_bot, fill=PAL["floor_alt"], outline="")
            if fh >= 4.0 or f == 1 or f == n or (f % label_step == 0):
                c.create_line(ml - 6, y_bot, w - mr, y_bot, fill=PAL["grid"], width=1.2 if fh >= 8 else 1.0)
            if f == n:
                c.create_line(ml - 6, y_top, w - mr, y_top, fill=PAL["grid"], width=1.2)
            has_req_f = any(r.floor == f for r in sorted_reqs)
            if has_req_f or f == 1 or f == n or (f % label_step == 0):
                c.create_text(ml - 10, (y_top + y_bot) / 2.0, text=f"P{f:02d}",
                              fill=PAL["orange"] if has_req_f else PAL["txt_sub"],
                              font=("Consolas", floor_font, "bold"), anchor="e")

        st_long = {"I": "LIBRE", "U": "SUBE ▲", "D": "BAJA ▼", "W": "ABIERTO", "O": "LLEGÓ", "E": "EMERG!"}
        st_short = {"I": "LIB", "U": "▲", "D": "▼", "W": "●", "O": "○", "E": "!"}

        for idx in range(3):
            sx = ml + gap + idx * (shaft_w + gap)
            sx2 = sx + shaft_w
            cx = sx + shaft_w / 2.0
            st = "E" if self.emergency else self.states[idx]

            # Pozo limpio con borde de paleta
            c.create_rectangle(sx, mt, sx2, h - mb,
                               fill=PAL["bg_shaft"], outline=PAL["border"], width=1.8)

            # Trazado visible de division de pisos DENTRO de cada pozo
            for f in range(1, n):
                y_div = h - mb - f * fh
                c.create_line(sx + 2, y_div, sx2 - 2, y_div,
                              fill=PAL["grid_shaft"], width=1.2, dash=(4, 3))

            # Encabezado limpio (1 linea de estado + 3 mini LEDs integrados verde/amarillo/rojo)
            st_col = (
                PAL["red"] if st in ("E", "D") else (
                    PAL["yellow"] if st in ("W", "O") else (
                        PAL["green"] if st == "U" else PAL["txt_sub"]
                    )
                )
            )
            lbl_st = st_long[st] if shaft_w >= 104 else st_short[st]
            c.create_text(cx, 12, text=f"E{idx + 1} P{self.floors[idx]:02d} {lbl_st}",
                          fill=st_col, font=("Segoe UI", 8 if shaft_w >= 86 else 7, "bold"), anchor="center")

            # Mini LEDs fisicos integrados (Verde=Sube, Amarillo=Espera, Rojo=Baja/Emerg)
            g_on = (st == "U") and not self.emergency
            y_on = (st in ("W", "O")) and self.blink_on and not self.emergency
            r_on = ((st == "D") and not self.emergency) or (self.emergency and self.blink_on)
            off_g = "#b8cbbd" if self.theme_name == "day" else "#1f2e22"
            off_y = "#d4cbb0" if self.theme_name == "day" else "#332c19"
            off_r = "#d6b8ba" if self.theme_name == "day" else "#381c1f"
            for j, (on, c_on, c_off) in enumerate((
                (g_on, PAL["green"],  off_g),
                (y_on, PAL["yellow"], off_y),
                (r_on, PAL["red"],    off_r),
            )):
                lx = cx + (j - 1) * 14
                c.create_oval(lx - 3.5, 24, lx + 3.5, 31,
                              fill=c_on if on else c_off, outline="")

            # ---- AROS CON DEGRADADO DE TONALIDAD ----
            elev_reqs = self._ordered_requests_for_elev(idx)
            by_floor: dict[int, list[RequestItem]] = {}
            for r in elev_reqs:
                if 1 <= r.floor <= n:
                    by_floor.setdefault(r.floor, []).append(r)

            max_r = max(5.0, min(12.5, fh * 0.40, shaft_w * 0.22))
            for fl, rlist in by_floor.items():
                ty = h - mb - (fl - 0.5) * fh
                rlist_sorted = sorted(rlist, key=lambda r: r.req_id)
                for k, req in enumerate(rlist_sorted):
                    rk = rank_by_id.get(req.req_id, 0)
                    col, halo, wd = ring_tone(req.kind, rk, total_reqs)
                    rad = max(3.5, max_r - k * 2.8)
                    if rk == 0:
                        c.create_oval(cx - rad - 2, ty - rad - 2, cx + rad + 2, ty + rad + 2,
                                      outline=halo, width=1.0)
                    c.create_oval(cx - rad, ty - rad, cx + rad, ty + rad, outline=col, width=wd)

                if shaft_w >= 72:
                    r0 = rlist_sorted[0]
                    col0, _, _ = ring_tone(r0.kind, rank_by_id.get(r0.req_id, 0), total_reqs)
                    c.create_text(cx + max_r + 4, ty, text=f"#{r0.req_id}",
                                  fill=col0, font=("Consolas", 7, "bold"), anchor="w")

            # ---- CABINA CON PUERTAS DESLIZANTES ANIMADAS ----
            cy_bot = h - mb - (self.pos[idx] - 1.0) * fh
            cy_top = cy_bot - fh
            pad_x = max(5.0, shaft_w * 0.11)
            pad_y = max(1.5, fh * 0.08)
            cab_h = max(16.0, fh - 2 * pad_y)
            cab_mid = (cy_top + cy_bot) / 2.0
            cab_y1 = max(mt + 2.0, cab_mid - cab_h / 2.0)
            cab_y2 = min(h - mb - 2.0, cab_y1 + cab_h)
            cab_x1, cab_x2 = sx + pad_x, sx2 - pad_x
            cab_w = cab_x2 - cab_x1

            # Cable
            c.create_line(cx, mt, cx, cab_y1, fill=PAL["cable"], width=1.6)

            # Cuerpo de cabina
            border = (
                PAL["red"] if st == "E" else (
                    PAL["yellow"] if st in ("W", "O") else PAL["cab_border"]
                )
            )
            c.create_rectangle(cab_x1, cab_y1, cab_x2, cab_y2,
                               fill=PAL["cab_body"], outline=border, width=1.8)

            # Puertas solidas deslizantes: cuando cierra cubre a los pasajeros; al abrir los revela
            dp = self.door_open_pct[idx]
            pax_list = self.cab_passengers[idx]
            inner_w = max(6.0, cab_w - 6.0)
            open_w = inner_w * 0.84 * dp
            if open_w > 1.5:
                c.create_rectangle(cx - open_w / 2.0, cab_y1 + 2.5, cx + open_w / 2.0, cab_y2 - 2.5,
                                   fill=PAL["cab_lit"], outline="")

                # Dibujar pasajeros pixel-art DENTRO de la cabina (detras de las hojas de puerta)
                if pax_list:
                    vis_pax = pax_list[:13]
                    n_vis = len(vis_pax)
                    usable_h = max(10.0, cab_h - 5.0)
                    full_open_w = inner_w * 0.84
                    if n_vis <= 6:
                        max_w_each = (full_open_w - 4.0) / max(1, n_vis)
                        spr_h = max(8.0, min(usable_h, max_w_each * (13.0 / 7.0), 32.0))
                        spr_w = spr_h * (7.0 / 13.0)
                        spacing = min(spr_w + 2.5, (full_open_w - 4.0) / max(1, n_vis))
                        start_x = cx - spacing * (n_vis - 1) / 2.0
                        for pk_i, p_obj in enumerate(vis_pax):
                            self._draw_passenger_sprite(c, start_x + pk_i * spacing, cab_y2 - 2.5, spr_h, p_obj["variant"])
                    else:
                        back_row = vis_pax[:7]
                        front_row = vis_pax[7:]
                        cols_max = max(len(back_row), len(front_row))
                        max_w_each = (full_open_w - 4.0) / max(1, cols_max)
                        spr_h = max(7.0, min(usable_h * 0.72, max_w_each * (13.0 / 7.0), 22.0))
                        spr_w = spr_h * (7.0 / 13.0)
                        y_front = cab_y2 - 2.5
                        y_back = max(cab_y1 + 2.5 + spr_h, y_front - usable_h * 0.28)
                        for row_pax, ry in ((back_row, y_back), (front_row, y_front)):
                            cnt_r = len(row_pax)
                            sp_r = min(spr_w + 1.5, (full_open_w - 4.0) / max(1, cnt_r))
                            sx_r = cx - sp_r * (cnt_r - 1) / 2.0
                            for pk_i, p_obj in enumerate(row_pax):
                                self._draw_passenger_sprite(c, sx_r + pk_i * sp_r, ry, spr_h, p_obj["variant"])

            # Hojas solidas de puerta ENCIMA (se cierran por completo al viajar)
            door_w = max(2.5, (inner_w - open_w) / 2.0)
            c.create_rectangle(cab_x1 + 3, cab_y1 + 2.5, cab_x1 + 3 + door_w, cab_y2 - 2.5,
                               fill=PAL["cab_door"], outline=PAL["cab_door_bd"], width=1)
            c.create_rectangle(cab_x2 - 3 - door_w, cab_y1 + 2.5, cab_x2 - 3, cab_y2 - 2.5,
                               fill=PAL["cab_door"], outline=PAL["cab_door_bd"], width=1)

            if open_w > 6.0 and pax_list:
                c.create_text(cab_x1 + 5, cab_y1 + 8, text=f"E{idx + 1}",
                              fill=PAL["cab_txt"], font=("Segoe UI", 6, "bold"), anchor="w")
                if len(pax_list) > 13:
                    c.create_text(cab_x2 - 4, cab_y1 + 8, text=f"+{len(pax_list) - 13}",
                                  fill=PAL["btn_blue"], font=("Consolas", 6, "bold"), anchor="e")
            else:
                lbl_sz = max(7, int(min(10, cab_h * 0.36)))
                c.create_text(cx, (cab_y1 + cab_y2) / 2.0, text=f"E{idx + 1}",
                              fill=PAL["cab_txt"], font=("Segoe UI", lbl_sz, "bold"), anchor="center")

    def _draw_passenger_sprite(self, c: tk.Canvas, cx: float, y_bot: float, height: float, variant: int):
        """Dibuja uno de los 4 pixel arts de pasajero (7x13) escalado limpiamente."""
        # Paletas exactas de los 4 personajes adjuntos
        sprites = [
            # 0: Rubio con traje negro, camisa azul claro y corbata cafe
            (
                {
                    "H": "#d8aa6e", "S": "#f7c2b0", "K": "#111111", "R": "#ee8d8d",
                    "B": "#5ea7f5", "T": "#5e2b0d", "C": "#111111", "P": "#111111",
                },
                [
                    ".HHHHH.",
                    ".HHHHH.",
                    ".SHKHS.",
                    ".RSSSR.",
                    ".BBTBB.",
                    "CCTTTCC",
                    "CCCCCCC",
                    "CCCCCCC",
                    "BCCCCCB",
                    "S.PPP.S",
                    "..P.P..",
                    "..P.P..",
                    ".PP.PP.",
                ],
            ),
            # 1: Cabello cafe oscuro, camisa azul y corbata cafe
            (
                {
                    "H": "#4a250a", "S": "#f7c2b0", "K": "#111111", "R": "#ee8d8d",
                    "B": "#5ea7f5", "T": "#6b310e", "P": "#111111",
                },
                [
                    ".HHHHH.",
                    ".HHHHH.",
                    ".SHKHS.",
                    ".RSSSR.",
                    ".BBTBB.",
                    "BBBTBBB",
                    "BBBTBBB",
                    "BBBBBBB",
                    "BBBBBBB",
                    "S.PPP.S",
                    "..P.P..",
                    "..P.P..",
                    ".PP.PP.",
                ],
            ),
            # 2: Rubio, camisa azul y corbata cafe
            (
                {
                    "H": "#d8aa6e", "S": "#f7c2b0", "K": "#111111", "R": "#ee8d8d",
                    "B": "#5ea7f5", "T": "#6b310e", "P": "#111111",
                },
                [
                    ".HHHHH.",
                    ".HHHHH.",
                    ".SHKHS.",
                    ".RSSSR.",
                    ".BBTBB.",
                    "BBBTBBB",
                    "BBBTBBB",
                    "BBBBBBB",
                    "BBBBBBB",
                    "S.PPP.S",
                    "..P.P..",
                    "..P.P..",
                    ".PP.PP.",
                ],
            ),
            # 3: Cabello rojo vino, vestido cafe oliva con cinturon negro
            (
                {
                    "H": "#7d0c0c", "S": "#f7c2b0", "K": "#111111", "R": "#ee8d8d",
                    "W": "#ffffff", "D": "#5c430d", "E": "#1e1e1e",
                },
                [
                    ".HHHHH.",
                    "HHHHHHH",
                    "HSHKHSH",
                    "HRSSSRH",
                    "..EEE..",
                    ".DDWDD.",
                    "DDDDDDD",
                    "DDDDDDD",
                    "DEEEEED",
                    "SDDDDDS",
                    "..S.S..",
                    "..S.S..",
                    "..D.D..",
                ],
            ),
        ]
        palette, rows = sprites[variant % 4]
        ps = height / 13.0
        x0 = cx - (7.0 * ps) / 2.0
        y0 = y_bot - height
        for r_i, row in enumerate(rows):
            col_i = 0
            while col_i < 7:
                ch = row[col_i]
                if ch == ".":
                    col_i += 1
                    continue
                end_i = col_i + 1
                while end_i < 7 and row[end_i] == ch:
                    end_i += 1
                c.create_rectangle(
                    x0 + col_i * ps, y0 + r_i * ps,
                    x0 + end_i * ps, y0 + (r_i + 1) * ps,
                    fill=palette[ch], outline=""
                )
                col_i = end_i

    def _draw_queue_lanes(self):
        c = self.queue_canvas
        c.delete("all")
        w = max(240, c.winfo_width())
        h = max(106, c.winfo_height())
        row_h = (h - 8) / 3.0

        sorted_all = sorted(self.active_requests, key=lambda r: r.req_id)
        total_reqs = len(sorted_all)
        rank_by_id = {r.req_id: idx for idx, r in enumerate(sorted_all)}
        now = time.time()

        for i in range(3):
            y0 = 4 + i * row_h
            y1 = y0 + row_h - 3
            ym = (y0 + y1) / 2.0
            c.create_rectangle(5, y0, w - 5, y1, fill=PAL["lane_bg"], outline=PAL["border"], width=1)

            st = self.states[i]
            e_col = PAL["green"] if st == "U" else (PAL["red"] if st in ("D", "E") else (PAL["yellow"] if st in ("W", "O") else PAL["txt_sub"]))
            c.create_text(12, ym, text=f"E{i + 1}", fill=e_col, font=("Consolas", 9, "bold"), anchor="w")

            ordered = self._ordered_requests_for_elev(i)
            x = 36
            if not ordered:
                c.create_text(x, ym, text="Libre", fill=PAL["txt_dim"], font=("Consolas", 8), anchor="w")
            else:
                for pos_k, r in enumerate(ordered):
                    if x > w - 68:
                        c.create_text(x, ym, text=f"+{len(ordered) - pos_k}", fill=PAL["txt_sub"],
                                      font=("Consolas", 8, "bold"), anchor="w")
                        break
                    rk = rank_by_id.get(r.req_id, 0)
                    col, _, _ = ring_tone(r.kind, rk, total_reqs)
                    sym = "▲" if r.kind == "U" else ("▼" if r.kind == "D" else "●")
                    is_next = (pos_k == 0 and self.targets[i] == r.floor)
                    txt = f"{'▶' if is_next else ''}#{r.req_id} P{r.floor:02d}{sym}"
                    pw = max(52, len(txt) * 6 + 8)
                    c.create_rectangle(x, y0 + 4, x + pw, y1 - 4,
                                       fill=PAL["lane_next"] if is_next else PAL["lane_pill"],
                                       outline=col, width=1.8 if is_next else 1.2)
                    c.create_text(x + pw / 2.0, ym, text=txt,
                                  fill="#f2f4f3" if is_next else col, font=("Consolas", 7, "bold"))
                    x += pw + 4
                    if pos_k < len(ordered) - 1 and x < w - 72:
                        c.create_text(x + 3, ym, text="→", fill=PAL["txt_dim"], font=("Consolas", 7))
                        x += 9

            fl_lbl, fl_exp = self.lane_flash[i]
            if fl_lbl and now < fl_exp:
                fl_col = PAL["cyan"] if fl_lbl.startswith("+") else PAL["green"]
                c.create_text(w - 10, ym, text=fl_lbl, fill=fl_col, font=("Consolas", 7, "bold"), anchor="e")

    def _draw_algo_panel(self):
        # 1) Etapas activas
        sc = self.algo_stage_canvas
        sc.delete("all")
        w = max(240, sc.winfo_width())
        h = max(40, sc.winfo_height())
        stages = [
            (1, "1.Pedir" if w < 330 else "1.Petición"),
            (2, "2.Costo"),
            (3, "3.Cola" if w < 330 else "3.Encolar"),
            (4, "4.LOOK"),
            (5, "5.Puerta"),
        ]
        n_st = len(stages)
        gap_s = 6
        box_w = (w - 12 - (n_st - 1) * gap_s) / n_st
        ym = h / 2.0
        for idx, (st_id, lbl) in enumerate(stages):
            x0 = 6 + idx * (box_w + gap_s)
            x1 = x0 + box_w
            active = (self.algo_stage == st_id)
            sc.create_rectangle(x0, 7, x1, h - 7,
                                fill=PAL["stage_act"] if active else PAL["lane_bg"],
                                outline=PAL["txt_title"] if active else PAL["border"],
                                width=1.8 if active else 1)
            sc.create_text((x0 + x1) / 2.0, ym, text=lbl,
                           fill="#f2f4f3" if active else PAL["txt_sub"],
                           font=("Segoe UI", 7, "bold"))

        # 2) Comparacion de costos
        cc = self.algo_cost_canvas
        cc.delete("all")
        cw = max(240, cc.winfo_width())
        d = self.last_dispatch
        cc.create_text(8, 12, text=d["summary"],
                       fill=PAL["orange"] if d["chosen"] is not None else PAL["txt_sub"],
                       font=("Consolas", 8, "bold"), anchor="w")

        max_cost = max([1.0] + [c for c in d["costs"] if c < 90])
        for i in range(3):
            y = 30 + i * 26
            cost = d["costs"][i]
            chosen = (d["chosen"] == i)
            cc.create_text(8, y + 6, text=f"E{i + 1}",
                           fill=PAL["green"] if chosen else PAL["txt_soft"],
                           font=("Consolas", 8, "bold"), anchor="w")

            bx0 = 28
            bmax = max(54, cw * 0.36)
            frac = min(1.0, cost / max(4.0, max_cost)) if d["chosen"] is not None else 0.0
            bw = max(4, bmax * frac) if d["chosen"] is not None else 0
            cc.create_rectangle(bx0, y, bx0 + bmax, y + 12, fill=PAL["bar_bg"], outline=PAL["border"])
            if bw > 0:
                cc.create_rectangle(bx0, y, bx0 + bw, y + 12,
                                    fill=PAL["green"] if chosen else PAL["bar_fill"], outline="")

            c_txt = f"{cost:4.1f}p {'★ ' if chosen else ''}{d['reasons'][i]}"
            cc.create_text(bx0 + bmax + 8, y + 6, text=c_txt,
                           fill=PAL["green"] if chosen else PAL["txt_sub"],
                           font=("Consolas", 7, "bold" if chosen else "normal"), anchor="w")

        # 3) Reglas LOOK activas
        tb = self.algo_rules_box
        tb.configure(state="normal")
        tb.delete("1.0", "end")
        for i in range(3):
            st, fl, tgt = self.states[i], self.floors[i], self.targets[i]
            cnt = sum(1 for r in self.active_requests if r.elev == i)
            if st == "E":
                rule, tag = "Emergencia (*)", "e_open"
            elif st == "U":
                rule, tag = f"Subiendo → P{tgt:02d} ({cnt})", "e_act"
            elif st == "D":
                rule, tag = f"Bajando → P{tgt:02d} ({cnt})", "e_act"
            elif st == "W":
                rule, tag = "Puerta abierta (espera destino)", "e_open"
            elif st == "O":
                rule, tag = "Puerta abierta (llegó)", "e_open"
            else:
                rule, tag = "Libre", "e_idle"
            tb.insert("end", f"E{i + 1} [P{fl:02d}] ", ("e_hdr",))
            tb.insert("end", rule + ("\n" if i < 2 else ""), (tag,))
        tb.configure(state="disabled")


if __name__ == "__main__":
    root = tk.Tk()
    app = InterfazElevadorApp(root)
    root.mainloop()
