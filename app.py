"""Options Chain Spotter - reads the options chain on your screen, highlights the top-scoring
contract by YOUR rules, and shows how many contracts today's sizing allows. Refreshes every second.

Run:  run.bat   (or  .venv\\Scripts\\python app.py)
"""
import ctypes
import datetime as dt
import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox

# Make Tk use real pixels so overlay coordinates match the screenshot coordinates.
def _make_dpi_aware():
    u = ctypes.windll.user32
    try:  # Windows 10 1703+: per-monitor v2 for the process and this thread
        u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            u.SetProcessDPIAware()
        except Exception:
            pass


_make_dpi_aware()

from chain_parser import parse_chain
from scoring import DEFAULT_SETTINGS, Ranker

import sys as _sys
# as a packaged .exe, keep settings.json next to the .exe (not in the temporary unpack folder)
APP_DIR = Path(_sys.executable).resolve().parent if getattr(_sys, "frozen", False) else Path(__file__).resolve().parent
SETTINGS_FILE = APP_DIR / "settings.json"
user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT = 0x80000, 0x20
WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80, 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x11
KEY = "#010101"  # transparent colour key for the overlay (near-black so text edges blend cleanly)


def virtual_screen():
    """All monitors, in real pixels (same coordinates the screenshots use)."""
    try:
        import mss
        with mss.MSS() if hasattr(mss, "MSS") else mss.mss() as s:
            m = s.monitors[0]
            return m["left"], m["top"], m["width"], m["height"]
    except Exception:
        return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))


def top_hwnd(win):
    return user32.GetParent(win.winfo_id()) or win.winfo_id()


def exclude_from_capture(win):
    """Keep our own windows out of the screenshots we OCR (Windows 10 2004+)."""
    import sys
    if "--debug-capture" in sys.argv:  # lets screenshots include the overlay (for testing)
        return
    try:
        user32.SetWindowDisplayAffinity(top_hwnd(win), WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            s.update(json.loads(SETTINGS_FILE.read_text()))
        except Exception:
            pass
    return s


def save_settings(s):
    SETTINGS_FILE.write_text(json.dumps(s, indent=2))


# --------------------------------------------------------------------------- region picker
class RegionPicker(tk.Toplevel):
    def __init__(self, master, on_done):
        super().__init__(master)
        self.on_done = on_done
        x, y, w, h = virtual_screen()
        self.vx, self.vy = x, y
        self.overrideredirect(True)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.30)
        self.configure(bg="black", cursor="crosshair")
        self.c = tk.Canvas(self, bg="black", highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.c.create_text(w // 2, 60, fill="white", font=("Segoe UI", 20, "bold"),
                           text="Drag a box around the options chain (include the header row).  Esc = cancel")
        self.start = None
        self.rect = None
        self.c.bind("<ButtonPress-1>", self.press)
        self.c.bind("<B1-Motion>", self.drag)
        self.c.bind("<ButtonRelease-1>", self.release)
        self.bind("<Escape>", lambda e: self.destroy())
        self.focus_force()

    def press(self, e):
        self.start = (e.x, e.y)
        self.rect = self.c.create_rectangle(e.x, e.y, e.x, e.y, outline="#00ff66", width=3)

    def drag(self, e):
        if self.rect:
            self.c.coords(self.rect, *self.start, e.x, e.y)

    def release(self, e):
        if not self.start:
            return
        x1, y1 = self.start
        l, t = min(x1, e.x), min(y1, e.y)
        w, h = abs(e.x - x1), abs(e.y - y1)
        self.destroy()
        if w > 40 and h > 30:
            self.on_done((l + self.vx, t + self.vy, w, h))


# --------------------------------------------------------------------------- overlay
class Overlay(tk.Toplevel):
    """Full-screen, transparent, click-through, always-on-top highlight layer."""

    def __init__(self, master):
        super().__init__(master)
        self.title("OCS overlay")
        x, y, w, h = virtual_screen()
        self.vx, self.vy = x, y
        self.overrideredirect(True)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.configure(bg=KEY)
        self.attributes("-transparentcolor", KEY)
        self.attributes("-topmost", True)
        self.c = tk.Canvas(self, bg=KEY, highlightthickness=0)
        self.c.pack(fill="both", expand=True)
        self.update_idletasks()
        hwnd = top_hwnd(self)
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                              style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        exclude_from_capture(self)

    def draw(self, region, best, runners, status):
        c = self.c
        c.delete("all")
        ox, oy = self.vx, self.vy
        if region:
            l, t, w, h = region
            c.create_rectangle(l - ox, t - oy, l + w - ox, t + h - oy, outline="#3a7bd5", width=1, dash=(4, 4))
        for r in runners:
            x1, y1, x2, y2 = r.bbox
            c.create_rectangle(x1 - ox - 4, y1 - oy - 3, x2 - ox + 4, y2 - oy + 3, outline="#f5a623", width=1)
        if best:
            x1, y1, x2, y2 = best.bbox
            x1, y1, x2, y2 = x1 - ox - 6, y1 - oy - 4, x2 - ox + 6, y2 - oy + 4
            # green box = clean pick, yellow box = pick has "!" warnings
            cols = ("#ffcc00", "#d4a600") if best.flags else ("#00ff66", "#00c94f")
            for i, col in enumerate(cols):
                c.create_rectangle(x1 - i * 2, y1 - i * 2, x2 + i * 2, y2 + i * 2, outline=col, width=3)
        if not best and region and status:
            # nothing qualifies: say why, in grey, in the same strip
            tx, ty = region[0] - ox + 10, region[1] - oy - 8
            c.create_text(tx + 1, ty + 1, anchor="sw", text=status, fill="#000000", font=("Segoe UI", 12, "bold"))
            c.create_text(tx, ty, anchor="sw", text=status, fill="#b0b0b0", font=("Segoe UI", 12, "bold"))
        if best and region:
            # one line of text in the strip just ABOVE the selected chain area
            n = best.contracts
            parts = [(f"{n} contract{'s' if n != 1 else ''}", "#ffffff"),
                     (f"SL -${best.risk_dollars:,.0f}", "#ff4d4d"),
                     (f"TP +${best.reward_dollars:,.0f}", "#33dd77")]
            big = ("Segoe UI", 15, "bold")
            small = ("Segoe UI", 11, "bold")
            if best.flags:
                parts.append(("!", "#ffcc00"))
                parts.append(("  ·  ".join(best.flags), "#ffcc00", small))
            tx = region[0] - ox + 10
            ty = region[1] - oy - 8
            for part in parts:
                text, color = part[0], part[1]
                font = part[2] if len(part) > 2 else big
                c.create_text(tx + 1, ty + 1, anchor="sw", text=text, fill="#000000", font=font)  # shadow
                tid = c.create_text(tx, ty, anchor="sw", text=text, fill=color, font=font)
                tx = c.bbox(tid)[2] + (10 if text == "!" else 26)


# --------------------------------------------------------------------------- worker
class Worker(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self.running = threading.Event()
        self.out = queue.Queue(maxsize=2)

    def run(self):
        from ocr_engine import ScreenOCR  # create in this thread (mss/WinRT are thread-bound)
        ocr = None
        ranker = Ranker()
        while True:
            if not self.running.is_set() or not self.app.settings.get("region"):
                time.sleep(0.1)
                continue
            t0 = time.time()
            s = dict(self.app.settings)
            try:
                if ocr is None or ocr.scale != s["ocr_scale"]:
                    ocr = ScreenOCR(scale=float(s["ocr_scale"]))
                words = ocr.read_region(s["region"])
                side_hint = {"calls": "call", "puts": "put"}.get(s["side"], "any")
                contracts, info = parse_chain(words, side_hint=side_hint)
                ranked = ranker.rank(contracts, s, info.get("underlying")) if info["ok"] else []
                result = {"ranked": ranked, "info": info, "n": len(contracts), "ms": (time.time() - t0) * 1000}
            except Exception as e:
                result = {"ranked": [], "info": {"ok": False, "msg": f"Error: {e}"}, "n": 0, "ms": 0}
            try:
                self.out.put_nowait(result)
            except queue.Full:
                pass
            time.sleep(max(0.05, float(s["interval_s"]) - (time.time() - t0)))


# --------------------------------------------------------------------------- control panel
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Options Chain Spotter")
        try:
            self.iconbitmap(str(Path(getattr(_sys, "_MEIPASS", APP_DIR)) / "app_icon.ico"))
        except Exception:
            pass
        self.attributes("-topmost", True)
        self.settings = load_settings()
        self.vars = {}
        self._build()
        self.overlay = Overlay(self)
        exclude_from_capture(self)
        self.worker = Worker(self)
        self.worker.start()
        self.after(200, self._poll)
        self.after(300, self._daily_check)
        self.protocol("WM_DELETE_WINDOW", self._quit)

    # ---- UI construction
    def _field(self, parent, key, label, row, col=0, width=8):
        ttk.Label(parent, text=label).grid(row=row, column=col, sticky="w", padx=4, pady=1)
        v = tk.StringVar(value=str(self.settings[key]))
        ttk.Entry(parent, textvariable=v, width=width).grid(row=row, column=col + 1, sticky="w", padx=4)
        self.vars[key] = v

    def _build(self):
        pad = {"padx": 6, "pady": 4, "sticky": "nsew"}
        top = ttk.Frame(self)
        top.grid(row=0, column=0, columnspan=2, **pad)
        ttk.Button(top, text="1. Select chain area", command=self.pick_region).pack(side="left", padx=2)
        self.run_btn = ttk.Button(top, text="2. Start", command=self.toggle)
        self.run_btn.pack(side="left", padx=2)
        ttk.Button(top, text="Apply settings", command=self.apply).pack(side="left", padx=2)
        ttk.Label(top, text="Refresh (s)").pack(side="left", padx=(10, 2))
        self.vars["interval_s"] = tk.StringVar(value=str(self.settings["interval_s"]))
        ttk.Entry(top, textvariable=self.vars["interval_s"], width=5).pack(side="left")

        # sizing
        sz = ttk.LabelFrame(self, text="Today's sizing")
        sz.grid(row=1, column=0, **pad)
        self._field(sz, "sizing_dollars", "Sizing $", 0)
        self._field(sz, "stop_pct", "Stop loss %", 1)
        self._field(sz, "tp_pct", "Take profit %", 2)
        ttk.Label(sz, text="Contracts = Sizing $ / (ask x 100)\nEntry = ask (market buy fills at ask)",
                  foreground="#777").grid(row=3, column=0, columnspan=2, sticky="w", padx=4, pady=(6, 0))

        # scoring + filters
        sc = ttk.LabelFrame(self, text="\"Best moving\" = weights & filters")
        sc.grid(row=1, column=1, **pad)
        self._field(sc, "w_live_momentum", "Weight: live % speed (main)", 0)
        self._field(sc, "momentum_window_s", "  speed window (s)", 1)
        ttk.Label(sc, text="  speed direction").grid(row=2, column=0, sticky="w", padx=4)
        self.vars["momentum_dir"] = tk.StringVar(value=self.settings["momentum_dir"])
        ttk.Combobox(sc, textvariable=self.vars["momentum_dir"], values=["up", "either"], width=6,
                     state="readonly").grid(row=2, column=1, sticky="w", padx=4)
        self._field(sc, "w_responsiveness", "Weight: % per $1 stock move", 3)
        self._field(sc, "w_volume", "Weight: volume", 4)
        self._field(sc, "w_spread", "Weight: tight spread", 5)
        self._field(sc, "w_pct_change", "Weight: day % change", 6)
        self._field(sc, "w_vol_oi", "Weight: volume / OI", 7)
        ttk.Label(sc, text="Side").grid(row=8, column=0, sticky="w", padx=4)
        self.vars["side"] = tk.StringVar(value=self.settings["side"])
        ttk.Combobox(sc, textvariable=self.vars["side"], values=["both", "calls", "puts"], width=6,
                     state="readonly").grid(row=8, column=1, sticky="w", padx=4)
        self._field(sc, "min_volume", "Min volume", 9)
        self._field(sc, "max_spread_pct", "Max spread %", 10)
        self._field(sc, "min_premium", "Min premium $", 11)
        self._field(sc, "max_premium", "Max premium $ (0=any)", 12)
        self._field(sc, "min_abs_delta", "Min |delta| (OTM)", 13)
        self._field(sc, "max_abs_delta", "Max |delta| (ATM)", 14)

        wn = ttk.LabelFrame(self, text="\"!\" warnings")
        wn.grid(row=1, column=2, **pad)
        self._field(wn, "tp_move_target", "Stock $ move that\nshould reach TP", 0)
        self._field(wn, "lag_ratio", "Lagging if < this x\nexpected move", 1)
        self._field(wn, "warn_volume", "Low volume below", 2)
        self._field(wn, "flag_penalty", "Score penalty\nper warning", 3)
        self._field(wn, "ocr_scale", "OCR zoom (1-3)", 4)

        # results
        res = ttk.LabelFrame(self, text="Top contracts")
        res.grid(row=2, column=0, columnspan=3, **pad)
        cols = ("contract", "qty", "price", "cost", "sl", "tp", "risk", "reward", "score", "move", "per1",
                "warn", "why")
        heads = {"qty": "Qty", "price": "Entry (ask)", "sl": "Stop", "tp": "Target", "risk": "Risk $",
                 "reward": "Reward $", "move": "Live move", "per1": "% per $1", "warn": "! Warnings",
                 "why": "Sizing math"}
        self.tree = ttk.Treeview(res, columns=cols, show="headings", height=5)
        self.tree.tag_configure("warn", foreground="#b9770e")
        for c, w in zip(cols, (65, 35, 75, 65, 50, 55, 55, 65, 45, 70, 65, 300, 230)):
            self.tree.heading(c, text=heads.get(c, c.title()))
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Select the chain area, then press Start.")
        ttk.Label(self, textvariable=self.status, foreground="#555").grid(row=3, column=0, columnspan=3,
                                                                         sticky="w", padx=8)
        ttk.Label(self, text="Screen-reading tool using your own rules. Not financial advice; "
                             "always verify the contract and price in your broker before trading.",
                  foreground="#999", wraplength=900).grid(row=4, column=0, columnspan=3, sticky="w", padx=8, pady=(0, 6))

    # ---- actions
    def apply(self, quiet=False):
        try:
            for k, v in self.vars.items():
                cur = DEFAULT_SETTINGS[k]
                raw = v.get().strip()
                self.settings[k] = raw if isinstance(cur, str) else (int(float(raw)) if isinstance(cur, int) and not isinstance(cur, bool) else float(raw))
            self.settings["sizing_date"] = dt.date.today().isoformat()
            save_settings(self.settings)
            if not quiet:
                self.status.set("Settings applied and saved.")
            return True
        except ValueError as e:
            messagebox.showerror("Invalid setting", f"Please enter numbers only.\n{e}")
            return False

    def pick_region(self):
        def done(region):
            self.settings["region"] = list(region)
            save_settings(self.settings)
            self.status.set(f"Chain area set: {region[2]}x{region[3]} at ({region[0]},{region[1]}). Press Start.")
            self.overlay.draw(region, None, [], "chain area")
        self.overlay.c.delete("all")
        RegionPicker(self, done)

    def toggle(self):
        if self.worker.running.is_set():
            self.worker.running.clear()
            self.run_btn.config(text="2. Start")
            self.overlay.c.delete("all")
            self.status.set("Stopped.")
            return
        if not self.settings.get("region"):
            messagebox.showinfo("Select area", "First select the area of your screen showing the options chain.")
            return
        if self.apply(quiet=True):
            self.worker.running.set()
            self.run_btn.config(text="Stop")
            self.status.set("Running...")

    def _daily_check(self):
        if self.settings.get("sizing_date") != dt.date.today().isoformat():
            messagebox.showinfo("Today's sizing", "New trading day: review 'Today's sizing', then press "
                                                  "Apply settings (or Start) to confirm it.")

    def _poll(self):
        try:
            while True:
                r = self.worker.out.get_nowait()
                self._show(r)
        except queue.Empty:
            pass
        self.after(50, self._poll)

    def _show(self, r):
        if not self.worker.running.is_set():
            return
        ranked = r["ranked"]
        info = r["info"]
        best = ranked[0] if ranked else None
        stamp = time.strftime("%H:%M:%S")
        if not info["ok"]:
            msg = info["msg"]
        elif not ranked:
            msg = f"{r['n']} contracts read, none pass your filters"
        else:
            msg = f"{r['n']} contracts read, {len(ranked)} pass filters"
        if info.get("ok"):
            if info.get("underlying"):
                msg += f"  |  {info.get('symbol')} {info['underlying']:.2f}"
            else:
                msg += "  |  stock price not seen (keep the 'SPY: 721.14' ITM line inside the area for lag check)"
        if info.get("missing"):
            msg += "  |  add columns for better picks: " + ", ".join(info["missing"])
        self.status.set(f"[{stamp}] {msg}  ({r['ms']:.0f} ms)")
        if not info["ok"]:
            note = "Chain not found - reselect the area (include the Strike / Bid / Ask header row)"
        elif not ranked:
            note = (f"{r['n']} contracts read - none pass your filters "
                    f"(delta {self.settings['min_abs_delta']}-{self.settings['max_abs_delta']}, "
                    f"min ${self.settings['min_premium']}, spread <= {self.settings['max_spread_pct']}%)")
        else:
            note = ""
        self.overlay.draw(self.settings["region"], best, ranked[1:3], note)
        self.tree.delete(*self.tree.get_children())
        for c in ranked[:5]:
            pct = c.get("pct_change")
            self.tree.insert("", "end", tags=("warn",) if c.flags else (), values=(
                c.label(), c.contracts, f"{c.premium:.2f}", f"${c.contracts * c.premium * 100:,.0f}",
                f"{c.stop_price:.2f}", f"{c.tp_price:.2f}", f"-${c.risk_dollars:,.0f}",
                f"+${c.reward_dollars:,.0f}", f"{c.score:.0f}",
                f"{c.live_move:+.1f}%" if c.live_move is not None else "-",
                f"{c.pct_per_dollar:.0f}%" if c.pct_per_dollar is not None else "-",
                ("! " + " · ".join(c.flags)) if c.flags else "ok", c.size_why))

    def _quit(self):
        try:
            self.apply(quiet=True)
        finally:
            self.destroy()


if __name__ == "__main__":
    import sys
    app = App()
    if "--autostart" in sys.argv and app.settings.get("region"):
        app.after(800, app.toggle)
    app.mainloop()
