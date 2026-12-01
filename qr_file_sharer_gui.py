#!/usr/bin/env python3
"""
QR Code File Sharer – GUI
"""

from functools import partial
from queue import Empty, SimpleQueue
import threading
import tkinter as tk
import ipaddress
import sys
from http.server import ThreadingHTTPServer
from qr_file_sharer import FileHandler, get_local_ip
from pathlib import Path
from tkinter import filedialog, messagebox
from urllib.parse import quote, urlsplit
from urllib.request import urlopen
from datetime import datetime

import customtkinter as ctk
import qrcode
from PIL import Image, ImageDraw
import pyperclip

try:
    from tkinterdnd2 import COPY, DND_FILES, TkinterDnD
except Exception:
    COPY = "copy"
    DND_FILES = None
    TkinterDnD = None

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG          = "#101116"
SIDEBAR     = "#151923"
CONTENT     = "#0f1117"
CARD        = "#202638"
CARD_HOVER  = "#283149"
BORDER      = "#30384e"
BORDER_LIT  = "#5c78b8"
ACCENT      = "#6ea8fe"
ACCENT_DIM  = "#4a7ed8"
SECONDARY   = "#2d3650"
SECONDARY_HOVER = "#394767"
STOP_BG     = "#d84f5f"
STOP_HOVER  = "#b83d4c"
SUCCESS     = "#3ecf8e"
DANGER      = "#f06060"
WARNING     = "#f5a623"
TEXT_HI     = "#ffffff"
TEXT_MED    = "#e6ecf8"
TEXT_LO     = "#b8c5df"
FONT_MONO   = "Consolas"
APP_NAME    = "QR File Sharer"
APP_VER     = "1.0.7"
WIN_W, WIN_H = 1120, 820
SIDEBAR_W    = 420

def resource_path(name: str) -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / name
    return Path(__file__).resolve().parent / name

def get_public_ip() -> str:
    for endpoint in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            with urlopen(endpoint, timeout=8) as resp:
                ip = resp.read().decode("utf-8", errors="replace").strip()
            ipaddress.IPv4Address(ip)
            return ip
        except Exception:
            pass
    raise RuntimeError("Öffentliche IP konnte nicht ermittelt werden.")

def fmt_size(b: int) -> str:
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} TB"

def ext_icon(ext: str) -> str:
    return {
        ".apk": "📱", ".exe": "⚙️",  ".msi": "⚙️",
        ".pdf": "📕", ".zip": "🗜️",  ".rar": "🗜️", ".7z": "🗜️",
        ".mp4": "🎬", ".mov": "🎬",  ".avi": "🎬",
        ".mp3": "🎵", ".wav": "🎵",  ".flac": "🎵",
        ".jpg": "🖼️", ".jpeg": "🖼️", ".png": "🖼️", ".gif": "🖼️",
        ".py":  "🐍", ".js":  "📜",  ".html": "🌐", ".csv": "📊",
    }.get(ext, "📄")

def make_qr_pil(url: str) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=8, border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0d0f14", back_color="#f5f6fa").convert("RGBA")
    return img

def make_placeholder_pil(px: int = 260) -> Image.Image:
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    r = 18
    color = (58, 66, 96, 200)
    draw.rounded_rectangle([0, 0, px - 1, px - 1], radius=r, outline=color, width=2)
    sq = 36
    pad = 20
    corners = [(pad, pad), (px - pad - sq, pad), (pad, px - pad - sq)]
    for cx, cy in corners:
        draw.rounded_rectangle([cx, cy, cx + sq, cy + sq], radius=5, outline=color, width=2)
        draw.rounded_rectangle([cx + 8, cy + 8, cx + sq - 8, cy + sq - 8], radius=2, fill=color)
    dot_color = (58, 66, 96, 100)
    for row in range(7):
        for col in range(7):
            x = 115 + col * 10
            y = 115 + row * 10
            draw.ellipse([x, y, x + 3, y + 3], fill=dot_color)
    return img

class StatusBadge(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color=CARD, corner_radius=20,
                         border_width=1, border_color=BORDER, height=34, **kw)
        self._dot = ctk.CTkLabel(self, text="●", font=ctk.CTkFont(size=11),
                                  text_color=TEXT_LO, fg_color="transparent")
        self._dot.pack(side="left", padx=(12, 5))
        self._lbl = ctk.CTkLabel(self, text="Offline", font=ctk.CTkFont(size=13, weight="bold"),
                                  text_color=TEXT_MED, fg_color="transparent")
        self._lbl.pack(side="left", padx=(0, 14))

    def set(self, text: str, color: str):
        self._dot.configure(text_color=color)
        self._lbl.configure(text=text, text_color=color)

class SectionLabel(ctk.CTkLabel):
    def __init__(self, parent, text: str, **kw):
        kw.setdefault("font", ctk.CTkFont(size=12, weight="bold"))
        kw.setdefault("text_color", TEXT_LO)
        kw.setdefault("anchor", "w")
        super().__init__(parent, text=text.upper(), **kw)

class Divider(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        super().__init__(parent, height=1, fg_color=BORDER, **kw)

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VER}")
        self.geometry(f"{WIN_W}x{WIN_H}")
        self.minsize(980, 720)
        self.configure(fg_color=BG)
        self._set_window_icon()

        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{WIN_W}x{WIN_H}+{(sw - WIN_W)//2}+{(sh - WIN_H)//2}")

        self.server      = None
        self.srv_thread  = None
        self.cur_file: Path | None = None
        self._qr_img_ref = None
        self._events = SimpleQueue()
        self._qr_pil = None
        self._log_lines: list[str] = []
        self._log_window = None
        self._log_popup_text = None
        self._dnd_enabled = False
        self._dnd_targets = []
        self._closing = False

        self._build()
        self._enable_file_drop()
        self.after(80, self._poll_events)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _set_window_icon(self):
        icon_path = resource_path("qr_file_sharer_icon.ico")
        if icon_path.exists():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

    def _build(self):
        self.grid_columnconfigure(0, weight=0, minsize=SIDEBAR_W)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_content()

    def _enable_file_drop(self):
        if TkinterDnD is None or DND_FILES is None:
            self._log_write("Drag-and-drop ist nicht verfuegbar: tkinterdnd2 fehlt.")
            return

        try:
            TkinterDnD._require(self)
        except Exception as exc:
            self._log_write(f"Drag-and-drop konnte nicht geladen werden: {exc}")
            return

        targets = [self, self._sb, self._sb_content]
        targets.extend(self._iter_widgets(self._drop))
        for widget in targets:
            self._register_drop_target(widget)

        self._dnd_enabled = True

    def _iter_widgets(self, widget):
        yield widget
        for child in widget.winfo_children():
            yield from self._iter_widgets(child)

    def _register_drop_target(self, widget):
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<DropEnter>>", self._on_file_drop_enter, add="+")
            widget.dnd_bind("<<DropLeave>>", self._on_file_drop_leave, add="+")
            widget.dnd_bind("<<Drop>>", self._on_file_drop, add="+")
            self._dnd_targets.append(widget)
        except Exception:
            pass

    def _disable_file_drop(self):
        if not self._dnd_enabled:
            return

        for widget in reversed(self._dnd_targets):
            try:
                if widget.winfo_exists():
                    widget.drop_target_unregister()
            except Exception:
                pass
        self._dnd_targets.clear()
        self._dnd_enabled = False

    def _on_file_drop_enter(self, event=None):
        if self._share_kind.get() == 'Datei teilen' and not self._closing:
            self._drop.configure(border_color=ACCENT, fg_color=CARD_HOVER)
        return COPY

    def _on_file_drop_leave(self, event=None):
        if not self._closing:
            self._drop_leave()
        return COPY

    def _on_file_drop(self, event):
        if self._share_kind.get() != 'Datei teilen' or self._closing:
            return COPY

        selected = None
        for item in self.tk.splitlist(event.data):
            path = Path(item)
            if path.is_file():
                selected = path
                break

        if selected:
            self._set_file(str(selected))
        else:
            messagebox.showwarning("Hinweis", "Bitte eine Datei in das Fenster ziehen, keinen Ordner.")

        self._drop_leave()
        return COPY

    def _build_sidebar(self):
        self._sb = ctk.CTkFrame(self, fg_color=SIDEBAR, corner_radius=0)
        self._sb.grid(row=0, column=0, sticky="nsew")
        self._sb.grid_rowconfigure(4, weight=1)
        self._sb.grid_columnconfigure(0, weight=1)
        sb = self._sb

        brand = ctk.CTkFrame(sb, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 0))

        logo_row = ctk.CTkFrame(brand, fg_color="transparent")
        logo_row.pack(fill="x")

        ctk.CTkLabel(logo_row, text="◈", font=ctk.CTkFont(size=23),
                     text_color=ACCENT, fg_color="transparent").pack(side="left", padx=(0, 8))
        ctk.CTkLabel(logo_row, text="QR File Sharer",
                     font=ctk.CTkFont(size=20, weight="bold"),
                     text_color=TEXT_HI, fg_color="transparent").pack(side="left")

        ctk.CTkLabel(brand, text="Direkt teilen ohne Cloud-Upload",
                     font=ctk.CTkFont(size=13),
                     text_color=TEXT_LO, anchor="w").pack(fill="x", pady=(2, 0))

        Divider(sb).grid(row=1, column=0, sticky="ew", padx=24, pady=18)

        panel = ctk.CTkFrame(sb, fg_color="transparent")
        panel.grid(row=2, column=0, sticky="ew", padx=24)
        panel.grid_columnconfigure(0, weight=1)

        self._share_kind = ctk.StringVar(value="Datei teilen")
        selector = ctk.CTkSegmentedButton(panel, values=["Datei teilen", "Weblink teilen"],
                                          variable=self._share_kind, command=self._switch_kind)
        selector.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self._web_panel = ctk.CTkFrame(panel, fg_color="transparent")
        self._web_panel.grid(row=1, column=0, sticky="ew")
        self._web_panel.grid_columnconfigure(0, weight=1)
        SectionLabel(self._web_panel, "Webadresse").grid(row=0, column=0, sticky="w")
        self._web_var = tk.StringVar()
        self._web_entry = ctk.CTkEntry(self._web_panel, textvariable=self._web_var, height=40)
        self._web_entry.grid(row=1, column=0, sticky="ew", pady=(4, 12))
        self._web_entry.bind("<Return>", lambda event: self._generate_web())
        self._web_var.trace_add("write", lambda *_: self._web_edited())
        ctk.CTkButton(self._web_panel, text="QR-Code erzeugen", command=self._generate_web,
                      height=44).grid(row=2, column=0, sticky="ew")
        self._web_panel.grid_remove()
        self._file_panel = ctk.CTkFrame(panel, fg_color="transparent")
        self._file_panel.grid(row=1, column=0, sticky="ew")
        panel = self._file_panel
        panel.grid_columnconfigure(0, weight=1)

        self._drop = ctk.CTkFrame(panel, fg_color=CARD, corner_radius=14,
                                   border_width=2, border_color=BORDER,
                                   height=94, cursor="hand2")
        self._drop.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        self._drop.grid_propagate(False)

        drop_inner = ctk.CTkFrame(self._drop, fg_color="transparent")
        drop_inner.place(relx=0.5, rely=0.5, anchor="center")

        self._drop_icon_lbl = ctk.CTkLabel(drop_inner, text="📂",
                                            font=ctk.CTkFont(size=32))
        self._drop_icon_lbl.pack(side="left", padx=(0, 14))

        drop_txt = ctk.CTkFrame(drop_inner, fg_color="transparent")
        drop_txt.pack(side="left")
        self._drop_main_lbl = ctk.CTkLabel(drop_txt, text="Datei auswählen",
                                            font=ctk.CTkFont(size=17, weight="bold"),
                                            text_color=TEXT_MED, anchor="w")
        self._drop_main_lbl.pack(anchor="w")
        ctk.CTkLabel(drop_txt, text="klicken oder Datei hineinziehen",
                     font=ctk.CTkFont(size=13), text_color=TEXT_LO,
                     anchor="w").pack(anchor="w")

        self._bind_drop_clicks(self._drop)
        self._drop.bind("<Enter>", lambda e: self._drop.configure(border_color=BORDER_LIT, fg_color=CARD_HOVER))
        self._drop.bind("<Leave>", self._drop_leave)

        self._file_card = ctk.CTkFrame(panel, fg_color=CARD, corner_radius=12,
                                        border_width=1, border_color=BORDER)
        self._file_card.grid(row=2, column=0, sticky="ew", pady=(0, 16))

        fc_inner = ctk.CTkFrame(self._file_card, fg_color="transparent")
        fc_inner.pack(fill="x", padx=14, pady=12)

        self._file_icon = ctk.CTkLabel(fc_inner, text="📄", font=ctk.CTkFont(size=30))
        self._file_icon.pack(side="left", padx=(0, 10))

        fc_txt = ctk.CTkFrame(fc_inner, fg_color="transparent")
        fc_txt.pack(side="left", fill="x", expand=True)

        self._file_name = ctk.CTkLabel(fc_txt, text="Keine Datei",
                                        font=ctk.CTkFont(size=15, weight="bold"),
                                        text_color=TEXT_MED, anchor="w", wraplength=260)
        self._file_name.pack(anchor="w")
        self._file_size = ctk.CTkLabel(fc_txt, text="–", font=ctk.CTkFont(size=13),
                                        text_color=TEXT_LO, anchor="w")
        self._file_size.pack(anchor="w")

        # Mode selection
        SectionLabel(panel, "Modus").grid(row=3, column=0, sticky="w", pady=(0, 6))

        mode_var = ctk.StringVar(value="local")

        local_btn = ctk.CTkRadioButton(panel, text="WLAN / lokale IP", variable=mode_var,
                                        value="local", fg_color=ACCENT, border_color=BORDER,
                                        font=ctk.CTkFont(size=14), text_color=TEXT_MED,
                                        command=self._on_mode_change)
        local_btn.grid(row=4, column=0, sticky="w", pady=(0, 4))

        online_btn = ctk.CTkRadioButton(panel, text="Internet / öffentliche IP", variable=mode_var,
                                         value="online", fg_color=ACCENT, border_color=BORDER,
                                         font=ctk.CTkFont(size=14), text_color=TEXT_MED,
                                         command=self._on_mode_change)
        online_btn.grid(row=5, column=0, sticky="w", pady=(0, 6))

        self._mode_hint = ctk.CTkLabel(
            panel,
            text="Für Geräte im selben WLAN.",
            font=ctk.CTkFont(size=13),
            text_color=TEXT_LO,
            anchor="w",
            wraplength=330,
        )
        self._mode_hint.grid(row=6, column=0, sticky="ew", pady=(0, 16))

        self._mode_var = mode_var

        # Port row (only for local mode)
        self._port_row = ctk.CTkFrame(panel, fg_color="transparent")
        self._port_row.grid(row=7, column=0, sticky="ew", pady=(0, 16))
        self._port_row.grid_columnconfigure(1, weight=1)

        SectionLabel(self._port_row, "Port").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self._port_var = ctk.StringVar()
        self._port_entry = ctk.CTkEntry(self._port_row, textvariable=self._port_var,
                     placeholder_text="automatisch",
                     width=150, height=38, corner_radius=8,
                     fg_color=CARD, border_color=BORDER,
                     font=ctk.CTkFont(size=14, family=FONT_MONO),
                     text_color=TEXT_HI)
        self._port_entry.grid(row=0, column=1, sticky="w")

        # Action buttons
        btn_row = ctk.CTkFrame(panel, fg_color="transparent")
        btn_row.grid(row=8, column=0, sticky="ew", pady=(0, 6))
        btn_row.grid_columnconfigure(0, weight=1)
        btn_row.grid_columnconfigure(1, weight=1)

        self._start_btn = ctk.CTkButton(
            btn_row, text="▶  Starten",
            font=ctk.CTkFont(size=15, weight="bold"),
            height=50, corner_radius=12,
            fg_color=ACCENT, hover_color=ACCENT_DIM,
            text_color="#ffffff",
            text_color_disabled="#dbe7ff",
            state="disabled", command=self._start_server,
        )
        self._start_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self._stop_btn = ctk.CTkButton(
            btn_row, text="■  Stoppen",
            font=ctk.CTkFont(size=15, weight="bold"),
            height=50, corner_radius=12,
            fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT_HI,
            text_color_disabled="#aeb8cc",
            state="disabled", command=self._stop_server,
        )
        self._stop_btn.grid(row=0, column=1, sticky="ew")

        self._badge = StatusBadge(panel)
        self._badge.grid(row=9, column=0, sticky="w", pady=(8, 0))

        log_frame = ctk.CTkFrame(sb, fg_color="transparent")
        log_frame.grid(row=4, column=0, sticky="sew", padx=24, pady=(18, 20))
        log_frame.grid_columnconfigure(0, weight=1)

        SectionLabel(log_frame, "Server-Log").grid(row=0, column=0, sticky="w", pady=(0, 6))
        self._open_log_btn = ctk.CTkButton(
            log_frame, text="Server-Log öffnen",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=42, corner_radius=10,
            fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT_HI, command=self._open_log_window,
        )
        self._open_log_btn.grid(row=1, column=0, sticky="ew")

    def _build_content(self):
        self._sb_content = ctk.CTkFrame(self, fg_color=CONTENT, corner_radius=0)
        self._sb_content.grid(row=0, column=1, sticky="nsew")
        self._sb_content.grid_rowconfigure(0, weight=1)
        self._sb_content.grid_columnconfigure(0, weight=1)
        ct = self._sb_content

        inner = ctk.CTkFrame(ct, fg_color="transparent")
        inner.grid(row=0, column=0, sticky="nsew", padx=32, pady=32)
        inner.grid_rowconfigure(1, weight=1)
        inner.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(inner, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", pady=(0, 20))

        ctk.CTkLabel(hdr, text="QR-Code",
                     font=ctk.CTkFont(size=19, weight="bold"),
                     text_color=TEXT_HI, anchor="w").pack(side="left")

        self._scan_hint = ctk.CTkLabel(hdr, text="Mit Handy scannen →",
                                        font=ctk.CTkFont(size=13),
                                        text_color=TEXT_LO, anchor="e")
        self._scan_hint.pack(side="right")

        self._qr_card = ctk.CTkFrame(inner, fg_color=CARD, corner_radius=16,
                                border_width=1, border_color=BORDER)
        self._qr_card.grid(row=1, column=0, sticky="nsew")
        self._qr_card.grid_rowconfigure(0, weight=1)
        self._qr_card.grid_columnconfigure(0, weight=1)
        qr_card = self._qr_card

        self._qr_inner = ctk.CTkFrame(qr_card, fg_color="transparent")
        self._qr_inner.grid(row=0, column=0, sticky="nsew")

        ph_pil = make_placeholder_pil(320)
        self._ph_img = ctk.CTkImage(light_image=ph_pil, dark_image=ph_pil, size=(320, 320))
        self._ph_lbl = ctk.CTkLabel(self._qr_inner, image=self._ph_img, text="")
        self._ph_lbl.pack(pady=(24, 8))
        self._ph_hint = ctk.CTkLabel(self._qr_inner, text="Starte den Server, um den QR-Code zu erzeugen.",
                     font=ctk.CTkFont(size=14), text_color=TEXT_LO)
        self._ph_hint.pack(pady=(0, 24))

        self._qr_outer = ctk.CTkFrame(qr_card, fg_color="transparent")
        self._qr_outer.grid(row=0, column=0, sticky="nsew")
        self._qr_outer.grid_rowconfigure(0, weight=1)
        self._qr_outer.grid_columnconfigure(0, weight=1)
        self._qr_outer.grid_remove()

        qr_img_frame = ctk.CTkFrame(self._qr_outer, fg_color="#f5f6fa", corner_radius=12)
        qr_img_frame.grid(row=0, column=0, padx=32, pady=24, sticky="")

        self._qr_lbl = ctk.CTkLabel(qr_img_frame, text="")
        self._qr_lbl.pack(padx=16, pady=16)

        url_strip = ctk.CTkFrame(qr_card, fg_color="#0d0f14", corner_radius=0, height=64)
        url_strip.grid(row=1, column=0, sticky="ew")
        url_strip.grid_propagate(False)
        url_strip.grid_columnconfigure(0, weight=1)

        url_inner = ctk.CTkFrame(url_strip, fg_color="transparent")
        url_inner.grid(row=0, column=0, sticky="ew", padx=16, pady=10)
        url_inner.grid_columnconfigure(0, weight=1)

        self._url_var = ctk.StringVar()
        self._url_entry = ctk.CTkEntry(
            url_inner, textvariable=self._url_var,
            state="readonly", height=40, corner_radius=8,
            font=ctk.CTkFont(size=13, family=FONT_MONO),
            fg_color=CARD, border_color=BORDER,
            text_color=TEXT_MED,
            placeholder_text="URL erscheint hier …",
        )
        self._url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self._copy_btn = ctk.CTkButton(
            url_inner, text="📋", width=44, height=40, corner_radius=10,
            fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT_HI, command=self._copy_url,
        )
        self._copy_btn.grid(row=0, column=1)

        self._save_btn = ctk.CTkButton(url_inner, text="PNG speichern", width=104, height=40,
                                       command=self._save_qr, state="disabled")
        self._save_btn.grid(row=0, column=2, padx=(8, 0))

    def _switch_kind(self, kind):
        self._stop_server()
        if kind == "Weblink teilen":
            self._file_panel.grid_remove()
            self._web_panel.grid()
            self._web_entry.focus_set()
            self._ph_hint.configure(text="Gib eine Webadresse ein und erzeuge den QR-Code.")
        else:
            self._web_panel.grid_remove()
            self._file_panel.grid()
            self._ph_hint.configure(text="Starte den Server, um den QR-Code zu erzeugen.")

    def _web_edited(self):
        if self._qr_pil and self._web_var.get().strip() != self._url_var.get():
            self._stop_server()

    def _generate_web(self):
        url = self._web_entry.get().strip()
        try:
            parts = urlsplit(url)
            if (parts.scheme not in ("http", "https") or not parts.hostname
                    or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url)
                    or chr(92) in url):
                raise ValueError
            _ = parts.port
        except ValueError:
            self._stop_server()
            messagebox.showwarning("Ungültige Webadresse", "Gib eine vollständige HTTP- oder HTTPS-Adresse ein.")
            return
        try:
            self._show_qr(url)
        except (qrcode.exceptions.DataOverflowError, ValueError):
            self._stop_server()
            messagebox.showwarning("Webadresse zu lang", "Diese Adresse passt nicht in einen QR-Code.")

    def _show_qr(self, url):
        image = make_qr_pil(url)
        preview = image.resize((320, 320), Image.Resampling.NEAREST)
        self._qr_img_ref = ctk.CTkImage(light_image=preview, dark_image=preview, size=(320, 320))
        self._qr_lbl.configure(image=self._qr_img_ref)
        self._qr_pil = image
        self._qr_inner.grid_remove()
        self._qr_outer.grid()
        self._url_var.set(url)
        self._save_btn.configure(state="normal")
        self._scan_hint.configure(text="Mit Handy scannen →", text_color=SUCCESS)

    def _save_qr(self):
        if self._qr_pil is None:
            return
        path = filedialog.asksaveasfilename(title="QR-Code speichern", defaultextension=".png",
                                            filetypes=[("PNG-Bild", "*.png")], initialfile="QR-Code.png")
        if path:
            try:
                self._qr_pil.save(path, format="PNG")
            except OSError as exc:
                messagebox.showerror("Speichern fehlgeschlagen", str(exc))

    def _on_mode_change(self):
        if self.server:
            self._stop_server()
        mode = self._mode_var.get()
        if mode == "online":
            self._mode_hint.configure(
                text="Keine Datei wird hochgeladen. Der QR nutzt deine öffentliche IP; Portweiterleitung im Router muss passen."
            )
            self._port_entry.configure(placeholder_text="8000 empfohlen")
        else:
            self._mode_hint.configure(text="Für Geräte im selben WLAN.")
            self._port_entry.configure(placeholder_text="automatisch")

    def _bind_drop_clicks(self, widget):
        widget.bind("<Button-1>", self._browse_file, add="+")
        try:
            widget.configure(cursor="hand2")
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._bind_drop_clicks(child)

    def _browse_file(self, event=None):
        path = filedialog.askopenfilename(title="Datei auswählen")
        if path:
            self._set_file(path)
        return "break"

    def _set_file(self, path: str):
        p = Path(path)
        try:
            size = p.stat().st_size
        except OSError as exc:
            messagebox.showerror("Datei nicht verfügbar", str(exc))
            return
        self.cur_file = p
        if self.server or self._url_var.get():
            self._stop_server()

        icon = ext_icon(p.suffix.lower())
        self._file_icon.configure(text=icon)
        self._file_name.configure(text=p.name, text_color=TEXT_HI)
        self._file_size.configure(text=fmt_size(size))
        self._drop.configure(border_color=SUCCESS)
        self._drop_icon_lbl.configure(text=icon)
        self._drop_main_lbl.configure(text=p.name, text_color=SUCCESS)
        self._start_btn.configure(state="normal")
        self._badge.set("Bereit", WARNING)

    def _drop_leave(self, event=None):
        border = SUCCESS if self.cur_file else BORDER
        self._drop.configure(border_color=border, fg_color=CARD)

    def _copy_url(self):
        url = self._url_var.get()
        if not url:
            return
        try:
            pyperclip.copy(url)
        except Exception:
            self.clipboard_clear()
            self.clipboard_append(url)
        self._copy_btn.configure(text="✓", fg_color=SUCCESS, text_color="#ffffff", border_color=SUCCESS)
        self.after(1800, lambda: self._copy_btn.configure(text="📋", fg_color=SECONDARY,
                                                           text_color=TEXT_HI, border_color=BORDER))

    def _clear_log(self):
        self._log_lines.clear()
        self._refresh_log_popup()
        self._update_log_button()

    def _log_write(self, msg: str):
        self._log_lines.append(msg)
        self._refresh_log_popup()
        self._update_log_button()

    def _log_text(self) -> str:
        return "\n".join(self._log_lines)

    def _update_log_button(self):
        count = len(self._log_lines)
        suffix = f" ({count})" if count else ""
        self._open_log_btn.configure(text=f"Server-Log öffnen{suffix}")

    def _refresh_log_popup(self):
        if not self._log_popup_text:
            return
        self._log_popup_text.configure(state="normal")
        self._log_popup_text.delete("0.0", "end")
        self._log_popup_text.insert("end", self._log_text())
        self._log_popup_text.see("end")
        self._log_popup_text.configure(state="disabled")

    def _open_log_window(self):
        if self._log_window and self._log_window.winfo_exists():
            self._log_window.focus()
            self._log_window.lift()
            self._refresh_log_popup()
            return

        win = ctk.CTkToplevel(self)
        win.title("Server-Log")
        win.geometry("760x460")
        win.minsize(560, 320)
        win.configure(fg_color=BG)
        win.grid_columnconfigure(0, weight=1)
        win.grid_rowconfigure(1, weight=1)
        self._log_window = win

        header = ctk.CTkFrame(win, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header, text="Server-Log",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=TEXT_HI, anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            header, text="kopieren", width=82, height=30,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT_HI, command=self._copy_log,
        ).grid(row=0, column=1, padx=(8, 0))

        ctk.CTkButton(
            header, text="leeren", width=72, height=30,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
            border_width=1, border_color=BORDER,
            text_color=TEXT_HI, command=self._clear_log,
        ).grid(row=0, column=2, padx=(8, 0))

        self._log_popup_text = ctk.CTkTextbox(
            win,
            font=ctk.CTkFont(size=13, family=FONT_MONO),
            fg_color=CARD, border_color=BORDER, border_width=1,
            corner_radius=8, text_color=TEXT_MED, wrap="word",
        )
        self._log_popup_text.grid(row=1, column=0, sticky="nsew", padx=18, pady=(0, 18))
        self._refresh_log_popup()

        def on_close():
            self._log_popup_text = None
            self._log_window = None
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", on_close)

    def _copy_log(self):
        text = self._log_text()
        if not text:
            return
        try:
            pyperclip.copy(text)
        except Exception:
            self.clipboard_clear()
            self.clipboard_append(text)

    def _start_server(self):
        if self.server:
            return
        if not self.cur_file or not self.cur_file.is_file():
            messagebox.showwarning("Hinweis", "Bitte eine vorhandene Datei auswählen.")
            return
        mode = self._mode_var.get()
        port_s = self._port_var.get().strip()

        try:
            port = int(port_s) if port_s else (8000 if mode == "online" else 0)
            if not 0 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror("Ungültiger Port", "Bitte eine Zahl zwischen 0 und 65535 eingeben.")
            return

        factory = partial(FileHandler, file_path=self.cur_file,
                          log_cb=lambda line: self._events.put(("log", line)))
        try:
            self.server = ThreadingHTTPServer(("0.0.0.0", port), factory)
        except OSError as exc:
            messagebox.showerror("Serverstart fehlgeschlagen", str(exc))
            return

        self._start_btn.configure(state="disabled")
        self._stop_btn.configure(state="normal")
        if mode == "online":
            self._badge.set("Ermittle öffentliche IP", WARNING)
            threading.Thread(target=self._lookup_ip, args=(self.server,), daemon=True).start()
        else:
            self._finish_share(get_local_ip())

    def _lookup_ip(self, server):
        try:
            result = get_public_ip()
        except RuntimeError as exc:
            result = exc
        self._events.put(("ip", (server, result)))

    def _poll_events(self):
        if self._closing:
            return
        for _ in range(64):
            try:
                kind, data = self._events.get_nowait()
            except Empty:
                break
            if kind == "log":
                self._log_write(data)
            else:
                server, result = data
                if server is self.server:
                    if isinstance(result, Exception):
                        self._stop_server()
                        messagebox.showerror("IP nicht gefunden", str(result))
                    else:
                        self._finish_share(result)
        self.after(80, self._poll_events)

    def _finish_share(self, ip):
        real_port = self.server.server_port
        url = f"http://{ip}:{real_port}/{quote(self.cur_file.name)}"
        try:
            size = self.cur_file.stat().st_size
            self._show_qr(url)
        except Exception as exc:
            self._stop_server()
            messagebox.showerror("Freigabe fehlgeschlagen", str(exc))
            return
        prefix = "WLAN" if self._mode_var.get() == "local" else "Internet"
        self._badge.set(f"{prefix}  {ip}:{real_port}", SUCCESS)
        self._start_btn.configure(state="disabled")
        self._stop_btn.configure(state="normal",
                                  fg_color=STOP_BG, hover_color=STOP_HOVER,
                                  border_color=STOP_BG, text_color="#ffffff")
        self._drop.configure(border_color=SUCCESS)

        self._log_write(f"  URL   {url}")
        self._log_write(f"  Datei {self.cur_file.name}  ({fmt_size(size)})")
        self._log_write("  Warte auf Verbindungen …\n")

        if self.server:
            self.srv_thread = threading.Thread(target=self.server.serve_forever, args=(0.1,), daemon=True)
            self.srv_thread.start()

    def _stop_server(self, update_ui: bool = True):
        was_sharing = self.server is not None
        if self.server:
            try:
                if self.srv_thread and self.srv_thread.is_alive():
                    self.server.shutdown()
            except Exception:
                pass
            try:
                self.server.server_close()
            except Exception:
                pass
            self.server = None

        if self.srv_thread and self.srv_thread.is_alive():
            self.srv_thread.join(timeout=1.5)
        self.srv_thread = None

        if not update_ui:
            return

        try:
            self._qr_outer.grid_remove()
            self._qr_inner.grid()

            self._qr_pil = None
            self._save_btn.configure(state="disabled")
            self._url_var.set("")
            self._badge.set("Offline", TEXT_LO)
            self._scan_hint.configure(text="Mit Handy scannen ->", text_color=TEXT_LO)
            self._start_btn.configure(state="normal" if self.cur_file else "disabled")
            self._stop_btn.configure(state="disabled",
                                      fg_color=SECONDARY, hover_color=SECONDARY_HOVER,
                                      border_color=BORDER, text_color=TEXT_HI)
            if was_sharing:
                self._log_write(f"[{datetime.now().strftime('%H:%M:%S')}]  Server gestoppt\n")
        except tk.TclError:
            pass

    def _on_close(self):
        if self._closing:
            return

        self._closing = True
        self.protocol("WM_DELETE_WINDOW", lambda: None)
        self._disable_file_drop()
        self._stop_server(update_ui=False)

        try:
            if self._log_window and self._log_window.winfo_exists():
                self._log_window.destroy()
        except tk.TclError:
            pass

        self.after(50, self.destroy)

if __name__ == "__main__":
    App().mainloop()
