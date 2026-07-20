"""Tkinter dashboard for the market scanner.

Architecture:
- Main thread: Tk mainloop (this UI).
- Background thread: asyncio event loop running the scanner.
- Scanner posts events into a thread-safe queue; UI drains it every 200ms.

Events:
  ("status", {"phase": str, "tickers": int, "last_poll": str, "next_poll": str})
  ("log",    {"level": str, "line": str})
  ("alert",  {"ticker", "time", "close", "pct_move", "rvol", "zscore", "range_atr", "direction", "reasons"})
"""
from __future__ import annotations

import logging
import queue
import tkinter as tk
from tkinter import ttk
from datetime import datetime

BG = "#0d1117"
PANEL = "#161b22"
BORDER = "#30363d"
FG = "#c9d1d9"
FG_DIM = "#8b949e"
GREEN = "#3fb950"
RED = "#f85149"
YELLOW = "#d29922"
ACCENT = "#58a6ff"
MONO = ("Consolas", 10)
MONO_BOLD = ("Consolas", 10, "bold")
HEAD_FONT = ("Segoe UI", 11, "bold")
TITLE_FONT = ("Segoe UI", 14, "bold")


class ScannerUI:
    def __init__(self):
        self.events: queue.Queue = queue.Queue()
        self.alerts: list[dict] = []
        # (ticker, time) -> tree item id, so contract lookups can update the row.
        self._alert_rows: dict[tuple[str, str], str] = {}

        self.root = tk.Tk()
        self.root.title("Moon Spike")
        self.root.geometry("1180x720")
        self.root.configure(bg=BG)
        self.root.minsize(800, 500)

        self._configure_style()
        self._build()
        self._stopping = False
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(200, self._drain_events)

    def _configure_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Treeview",
            background=PANEL, foreground=FG, fieldbackground=PANEL,
            rowheight=24, font=MONO, bordercolor=BORDER, borderwidth=0)
        style.configure("Treeview.Heading",
            background=BORDER, foreground=FG, font=MONO_BOLD, relief="flat")
        style.map("Treeview.Heading", background=[("active", BORDER)])
        style.map("Treeview",
            background=[("selected", "#1f6feb")],
            foreground=[("selected", "white")])

        style.configure("TButton",
            background=PANEL, foreground=FG, borderwidth=1,
            font=("Segoe UI", 10), padding=(12, 6))
        style.map("TButton",
            background=[("active", BORDER)],
            foreground=[("active", FG)])

    def _build(self):
        # ── Header ───────────────────────────────────────────
        header = tk.Frame(self.root, bg=BG)
        header.pack(fill="x", padx=16, pady=(14, 8))

        tk.Label(header, text="🌙  MOON SPIKE",
            bg=BG, fg=FG, font=TITLE_FONT).pack(side="left")
        self.quit_btn = ttk.Button(header, text="Stop", command=self._on_close)
        self.quit_btn.pack(side="right")

        # ── Status panel ─────────────────────────────────────
        status = tk.Frame(self.root, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        status.pack(fill="x", padx=16, pady=(0, 12))

        self._status_dot = tk.Canvas(status, width=14, height=14, bg=PANEL, highlightthickness=0)
        self._status_dot.pack(side="left", padx=(14, 8), pady=12)
        self._dot_id = self._status_dot.create_oval(2, 2, 12, 12, fill=YELLOW, outline="")

        self.status_var = tk.StringVar(value="Starting…")
        tk.Label(status, textvariable=self.status_var, bg=PANEL, fg=FG, font=MONO_BOLD).pack(
            side="left", pady=12)

        # right-side metrics
        right = tk.Frame(status, bg=PANEL)
        right.pack(side="right", padx=14, pady=8)

        self.tickers_var = tk.StringVar(value="Tickers: —")
        self.last_poll_var = tk.StringVar(value="Last poll: —")
        self.alerts_count_var = tk.StringVar(value="Alerts today: 0")

        for var in (self.tickers_var, self.last_poll_var, self.alerts_count_var):
            tk.Label(right, textvariable=var, bg=PANEL, fg=FG_DIM, font=MONO).pack(
                side="left", padx=10)

        # ── Alerts table ─────────────────────────────────────
        alerts_frame = tk.Frame(self.root, bg=BG)
        alerts_frame.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        tk.Label(alerts_frame, text="LIVE ALERTS",
            bg=BG, fg=ACCENT, font=HEAD_FONT, anchor="w").pack(fill="x", pady=(0, 6))

        cols = ("time", "ticker", "dir", "type", "bias", "contract", "price", "pct", "day", "rvol", "z", "range", "reasons")
        col_widths = (56, 60, 30, 62, 54, 132, 70, 60, 60, 50, 44, 50, 132)
        col_labels = ("Time", "Ticker", "▲▼", "Type", "Bias", "Contract", "Price", "% Bar", "Day %", "RVOL", "Z", "Range", "Why")

        self.tree = ttk.Treeview(alerts_frame, columns=cols, show="headings", height=12)
        for c, w, lbl in zip(cols, col_widths, col_labels):
            self.tree.heading(c, text=lbl)
            self.tree.column(c, width=w, anchor="w" if c in ("reasons", "ticker") else "e")

        self.tree.tag_configure("up", foreground=GREEN)
        self.tree.tag_configure("down", foreground=RED)
        self.tree.tag_configure("neutral", foreground=YELLOW)
        self.tree.tag_configure("combo", foreground="#e7b73c", font=MONO_BOLD)

        scroll = ttk.Scrollbar(alerts_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._empty_row = self.tree.insert("", "end",
            values=("", "", "", "", "", "", "", "", "", "", "", "", "  waiting for first spike…"),
            tags=())

        # ── Log panel ────────────────────────────────────────
        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill="both", expand=False, padx=16, pady=(0, 14))

        tk.Label(log_frame, text="LOG",
            bg=BG, fg=ACCENT, font=HEAD_FONT, anchor="w").pack(fill="x", pady=(0, 6))

        log_container = tk.Frame(log_frame, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        log_container.pack(fill="both", expand=True)

        self.log = tk.Text(log_container, height=10, bg=PANEL, fg=FG_DIM,
            font=MONO, bd=0, relief="flat", padx=10, pady=8,
            insertbackground=FG, selectbackground=BORDER, state="disabled",
            wrap="none")
        log_scroll = ttk.Scrollbar(log_container, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=log_scroll.set)
        self.log.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        self.log.tag_configure("warn", foreground=YELLOW)
        self.log.tag_configure("err", foreground=RED)
        self.log.tag_configure("info", foreground=FG_DIM)

    # ── Thread-safe event entry point ──────────────────────
    def post_event(self, kind: str, **data) -> None:
        """Called from the scanner thread."""
        try:
            self.events.put_nowait((kind, data))
        except Exception:
            pass

    def _drain_events(self):
        try:
            for _ in range(500):
                kind, data = self.events.get_nowait()
                self._handle(kind, data)
        except queue.Empty:
            pass
        if not self._stopping:
            self.root.after(150, self._drain_events)

    def _handle(self, kind: str, data: dict):
        if kind == "status":
            self._set_status(data)
        elif kind == "log":
            self._append_log(data)
        elif kind == "alert":
            self._append_alert(data)
        elif kind == "contract":
            self._set_contract(data)
        elif kind == "uoa":
            self._append_uoa(data)
        elif kind == "combo":
            self._append_combo(data)

    def _set_status(self, d):
        phase = d.get("phase", "")
        color = {"running": GREEN, "polling": GREEN, "sleeping": YELLOW,
                 "starting": YELLOW, "error": RED, "stopped": RED}.get(phase, FG)
        self._status_dot.itemconfig(self._dot_id, fill=color)
        if "text" in d:
            self.status_var.set(d["text"])
        if "tickers" in d:
            self.tickers_var.set(f"Tickers: {d['tickers']}")
        if "last_poll" in d:
            self.last_poll_var.set(f"Last poll: {d['last_poll']}")

    def _append_log(self, d):
        line = d.get("line", "")
        tag = d.get("level", "info")
        if tag.upper() == "WARNING":
            tag = "warn"
        elif tag.upper() in ("ERROR", "CRITICAL"):
            tag = "err"
        else:
            tag = "info"
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n", tag)
        # Cap log size
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > 800:
            self.log.delete("1.0", "200.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _append_alert(self, d):
        # Remove placeholder if first real alert
        if self._empty_row and self.tree.exists(self._empty_row):
            try:
                self.tree.delete(self._empty_row)
                self._empty_row = None
            except tk.TclError:
                pass

        direction = d.get("direction", "up")
        arrow = {"up": "▲", "down": "▼", "neutral": "◆"}.get(direction, "◆")
        tag = direction if direction in ("up", "down", "neutral") else "neutral"

        bias = d.get("bias", "neutral")
        bias_label = {
            "continuation": "CONT",
            "exhaustion":   "⚠ EXH",
            "reversal":     "REV",
            "neutral":      "—",
        }.get(bias, "—")

        alert_type = d.get("alert_type", "grind")
        type_label = {"pop": "⚡ POP", "grind": "▰ GRIND"}.get(alert_type, alert_type)

        # Contract column starts blank — filled in by a later "contract" event
        # if Tradier is enabled and the alert is directional/non-exhaustion.
        contract_pending = (
            d.get("direction") in ("up", "down") and d.get("bias") != "exhaustion"
        )
        contract_cell = "…" if contract_pending else ""

        values = (
            d.get("time", ""),
            d.get("ticker", ""),
            arrow,
            type_label,
            bias_label,
            contract_cell,
            f"${d.get('close', 0):.2f}",
            f"{d.get('pct_move', 0) * 100:+.2f}%",
            f"{d.get('day_pct', 0) * 100:+.2f}%",
            f"{d.get('rvol', 0):.1f}x",
            f"{d.get('zscore', 0):.1f}",
            f"{d.get('range_atr', 0):.1f}x",
            d.get("reasons", ""),
        )
        item = self.tree.insert("", 0, values=values, tags=(tag,))
        self._alert_rows[(d.get("ticker", ""), d.get("time", ""))] = item
        self.alerts.append(d)
        self.alerts_count_var.set(f"Alerts today: {len(self.alerts)}")

    def _set_contract(self, d):
        key = (d.get("ticker", ""), d.get("time", ""))
        item = self._alert_rows.get(key)
        if item and self.tree.exists(item):
            self.tree.set(item, "contract", d.get("contract", ""))

    def _append_uoa(self, d):
        # Remove placeholder if present
        if self._empty_row and self.tree.exists(self._empty_row):
            try:
                self.tree.delete(self._empty_row)
                self._empty_row = None
            except tk.TclError:
                pass

        direction = d.get("direction", "up")
        arrow = "▲" if direction == "up" else "▼"
        tag = "up" if direction == "up" else "down"

        premium = d.get("premium", 0)
        prem_str = (f"${premium/1_000_000:.1f}M" if premium >= 1_000_000
                    else f"${premium/1_000:.0f}K")
        side = "CALLS" if direction == "up" else "PUTS"
        otm = d.get("otm_pct", 0)
        tier = {"near": "NEAR", "directional": "DIRECTIONAL", "aggressive": "AGGRESSIVE 🔥"}.get(
            d.get("conviction", ""), "")
        if otm:
            otm_str = f"{otm*100:.1f}% OTM · {tier} · "
        else:
            otm_str = ""
        sent = d.get("sentiment_pct", 0.5) * 100
        sent_str = f" · chain {sent:.0f}% bull" if sent >= 50 else f" · chain {100-sent:.0f}% bear"
        why = (f"{otm_str}{d.get('volume', 0):,} vol / {d.get('open_interest', 0):,} OI "
               f"({d.get('vol_oi_ratio', 0):.1f}x) · {prem_str} · {side}{sent_str}")

        # UOA rows reuse the table: Type cell = wave glyph, Contract + stock price
        # filled, other numeric columns blank, stats in the Why column.
        now = datetime.now().strftime("%H:%M")
        spot = d.get("underlying", 0)
        price_cell = f"${spot:.2f}" if spot else ""
        values = (
            now,
            d.get("ticker", ""),
            arrow,
            "🌊",
            "—",
            d.get("contract", ""),
            price_cell,
            "", "", "", "", "",
            why,
        )
        self.tree.insert("", 0, values=values, tags=(tag,))
        self.alerts.append(d)
        self.alerts_count_var.set(f"Alerts today: {len(self.alerts)}")

    def _append_combo(self, d):
        if self._empty_row and self.tree.exists(self._empty_row):
            try:
                self.tree.delete(self._empty_row)
                self._empty_row = None
            except tk.TclError:
                pass

        direction = d.get("direction", "up")
        arrow = "▲" if direction == "up" else "▼"
        premium = d.get("premium", 0)
        prem_str = (f"${premium/1_000_000:.1f}M" if premium >= 1_000_000
                    else f"${premium/1_000:.0f}K")
        why = (f"DOUBLE SIGNAL · spike {d.get('pct_move', 0)*100:+.2f}% "
               f"+ {prem_str} flow ({d.get('vol_oi_ratio', 0):.1f}x)")
        now = datetime.now().strftime("%H:%M")
        values = (
            now,
            d.get("ticker", ""),
            arrow,
            "🌟 DBL",
            "—",
            d.get("contract", ""),
            "", "", "", "", "", "",
            why,
        )
        self.tree.insert("", 0, values=values, tags=("combo",))
        self.alerts.append(d)
        self.alerts_count_var.set(f"Alerts today: {len(self.alerts)}")

    def _on_close(self):
        self._stopping = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()


class UILogHandler(logging.Handler):
    """Pipes Python logging messages into the UI's log panel."""

    def __init__(self, ui: ScannerUI):
        super().__init__()
        self.ui = ui
        self.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.ui.post_event("log", line=self.format(record), level=record.levelname)
        except Exception:
            pass
