"""Independent STM32F103 controller console for DGUS UART displays."""
import codecs
import json
import locale
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from opendgus.formats.cfg import SUPPORTED_BAUDS
from .controller_port import Controller, encode_raw, ports
from .export import export_c

BG, PANEL, TEXT, MUTED = "#0b1220", "#162235", "#edf5ff", "#a6bad1"
BLUE, GREEN, AMBER = "#38c4ff", "#61efb5", "#ffc26b"


LANGUAGES = {"zh-CN": "简体中文", "en": "English", "ro": "Română", "ru": "Русский"}
PREFERENCE = Path(os.getenv("APPDATA") or Path.home() / ".config") / "OpenDGUS_Device" / "language.txt"


def preferred_language():
    try:
        preference = PREFERENCE if PREFERENCE.exists() else PREFERENCE.parents[1] / "OpenDGUS_Buds" / "language.txt"
        saved = preference.read_text(encoding="utf8").strip()
        if saved in LANGUAGES:
            return saved
    except (OSError, UnicodeError):
        pass
    lang = os.getenv("OPENDGUS_DEVICE_LANG") or locale.getlocale()[0] or "en"
    lang = lang.lower()
    if lang.startswith("ru"):
        return "ru"
    return "zh-CN" if lang.startswith(("zh", "chinese")) else "ro" if lang.startswith(("ro", "romanian")) else "en"


def translations(code=None):
    code = code or preferred_language()
    source = Path(__file__).resolve()
    directory = source.parent / "locales"
    if not directory.exists():
        directory = source.parents[2] / "app/src/locales"
    strings = json.loads((directory / f"{code}.json").read_text(encoding="utf-8"))
    return {**strings["stm32"], "clear": strings["run"]["clearLog"]}


class Console:
    def __init__(self, root, code=""):
        self.root = root
        self.auto = bool(code)
        self.controller = None
        self.next_poll = 0
        self.language = preferred_language()
        self.labels = t = translations(self.language)
        icons = Path(__file__).parent
        if not (icons / "device.png").exists():
            icons = icons.parents[1] / "packaging/icons"
        root.iconphoto(True, tk.PhotoImage(master=root, file=str(icons / "device.png")))
        if os.name == "nt":
            root.iconbitmap(default=str(icons / "device.ico"))
        root.title(f"OpenDGUS_Device  {__version__}  ·  {t['title']}")
        root.configure(bg=BG)
        # Reserve space for longer captions when Windows scales the UI fonts.
        scale = max(1.0, root.winfo_fpixels("1i") / 96)
        available_w = root.winfo_screenwidth() - 32
        available_h = root.winfo_screenheight() - 96
        min_w = min(available_w, round(940 * scale))
        min_h = min(available_h, round(650 * scale))
        root.minsize(min_w, min_h)
        root.geometry(f"{min(available_w, round(1050 * scale))}x{min(available_h, round(740 * scale))}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), padding=5)
        style.configure("TButton", background="#273b56", foreground=TEXT, borderwidth=0, padding=(13, 7))
        style.map("TButton", background=[("active", "#38536e")], foreground=[("disabled", MUTED)])
        style.configure("Primary.TButton", background=BLUE, foreground=BG)
        style.map("Primary.TButton", background=[("active", "#92dcff"), ("disabled", "#273b56")])
        style.configure("TCheckbutton", background=PANEL, foreground=TEXT)
        style.map("TCheckbutton", background=[("active", PANEL)])
        style.configure("TEntry", fieldbackground=BG, foreground=TEXT, insertcolor=TEXT)
        style.configure("TCombobox", fieldbackground=BG, foreground=TEXT, background="#273b56", arrowcolor=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", BG)], foreground=[("readonly", TEXT)])
        root.option_add("*TCombobox*Listbox.background", BG)
        root.option_add("*TCombobox*Listbox.foreground", TEXT)

        def row(parent, bg=PANEL, **opts):
            frame = tk.Frame(parent, bg=bg)
            frame.pack(fill="x", **opts)
            return frame

        def card():
            return row(root, padx=16, pady=5)

        self.captions = {}

        def caption(key):
            value = tk.StringVar(root, t[key])
            self.captions[key] = value
            return value

        def label(parent, text="", color=MUTED, **opts):
            widget = tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w", **opts)
            widget.pack(side="left", padx=6, pady=5)
            return widget

        def field(widget, expand=False):
            widget.pack(side="left", padx=4, pady=4, expand=expand, fill="x" if expand else "none")
            return widget

        header = row(root, BG, padx=15, pady=(10, 4))
        label(header, "OpenDGUS_Device", BLUE, font=("Segoe UI", 17, "bold"))
        label(header, "STM32F103C8    /    USART1  ⇄  DGUS UART2")
        self.status = label(header, t["offline"], AMBER)
        self.export_button = ttk.Button(header, textvariable=caption("export"), command=self.export, style="Primary.TButton")
        self.export_button.pack(side="right", padx=4)
        self.languages = ttk.Combobox(header, state="readonly", width=10, values=list(LANGUAGES.values()))
        self.languages.set(LANGUAGES[self.language])
        self.languages.pack(side="right", padx=6)
        self.languages.bind("<<ComboboxSelected>>", self.switch_language)
        self.title = label(row(root, BG, padx=15), t["intro"], TEXT)
        connection = card()
        label(row(connection, padx=8, pady=(5, 0)), textvariable=caption("linkTitle"), color=BLUE, font=("Segoe UI", 10, "bold"))
        bar = row(connection, padx=7, pady=(6, 0))
        self.mode = field(ttk.Combobox(bar, values=(t["physical"], t["paired"]), width=24, state="readonly"))
        self.mode.current(int(self.auto))
        self.mode.bind("<<ComboboxSelected>>", lambda _: self.choose_mode())
        self.port = field(ttk.Combobox(bar, width=12, state="readonly"), True)
        self.refresh = field(ttk.Button(bar, textvariable=caption("refresh"), command=self.refresh_ports))
        label(bar, textvariable=caption("baud"))
        self.baud = field(ttk.Combobox(bar, values=SUPPORTED_BAUDS, width=8, state="readonly"))
        self.baud.set("115200")
        self.crc = tk.BooleanVar(root)
        self.check = field(ttk.Checkbutton(bar, text="CRC16", variable=self.crc))
        self.toggle = field(ttk.Button(bar, text=t["connect"], command=self.toggle_link, style="Primary.TButton"))
        self.message = label(row(connection, padx=7), "", AMBER, justify="left")
        self.message.master.bind("<Configure>", lambda e: self.message.configure(wraplength=max(100, e.width - 12)))

        panel = card()
        status = row(panel, padx=8, pady=4)
        label(status, textvariable=caption("vpTitle"), color=BLUE, font=("Segoe UI", 10, "bold"))
        self.led = label(status, "●  PC13", MUTED, font=("Segoe UI", 11, "bold"))
        self.stats = label(status, "ACK 0   RX 0")
        self.last = label(status, "—", BLUE, font=("Consolas", 12, "bold"))
        controls = row(panel, padx=8)
        label(controls, textvariable=caption("variable"))
        self.variable = field(ttk.Combobox(controls, state="readonly"), True)
        self.variable.bind("<<ComboboxSelected>>", lambda _: self.select_variable())
        label(controls, textvariable=caption("pageNumber"))
        self.page = field(ttk.Combobox(controls, width=15))
        self.jump = field(ttk.Button(controls, textvariable=caption("jump"), command=self.jump_page))

        commands = row(panel, padx=8)
        label(commands, "VP (HEX)")
        self.address = tk.StringVar(root, value="0x5000")
        field(ttk.Entry(commands, textvariable=self.address, width=10))
        self.width = field(ttk.Combobox(commands, values=(t["bits16"], t["bits32"]), width=8, state="readonly"))
        self.width.current(0)
        label(commands, textvariable=caption("value"))
        self.value = tk.StringVar(root, value="1")
        field(ttk.Entry(commands, textvariable=self.value, width=13), True)
        self.write = field(ttk.Button(commands, textvariable=caption("write"), style="Primary.TButton", command=lambda: self.send(True)))
        self.read = field(ttk.Button(commands, textvariable=caption("read"), command=self.send))
        self.poll = tk.BooleanVar(root)
        self.repeat = field(ttk.Checkbutton(row(panel, padx=8, pady=(0, 6)), textvariable=caption("poll"), variable=self.poll))
        self.address.trace_add("write", self.sync_type)

        terminal = card()
        options = row(terminal, padx=8)
        label(options, textvariable=caption("terminal"), color=BLUE, font=("Segoe UI", 10, "bold"))
        self.encoding = field(ttk.Combobox(options, width=9, state="readonly",
                                           values=("HEX", "UTF-8", "GB2312", "ASCII")))
        self.encoding.current(0)
        self.encoding.bind("<<ComboboxSelected>>", self.reset_decoder)
        self.suffix = field(ttk.Combobox(options, width=14, state="readonly",
                                         values=(t["noSuffix"], "CR", "LF", "CRLF")))
        self.suffix.current(0)
        self.raw_rx = tk.BooleanVar(root)
        field(ttk.Checkbutton(options, textvariable=caption("rawRx"), variable=self.raw_rx, command=self.change_rx))
        label(options, textvariable=caption("rawHint"))
        line = row(terminal, padx=8, pady=(0, 4))
        self.command = field(ttk.Combobox(line, width=40), True)
        self.command.bind("<Return>", lambda _: self.transmit())
        self.transmit_button = field(ttk.Button(line, textvariable=caption("transmit"), style="Primary.TButton",
                                                command=self.transmit))
        self.reset_decoder()
        monitor = row(root, BG, padx=14)
        label(monitor, textvariable=caption("monitor"), color=BLUE, font=("Segoe UI", 10, "bold"))
        label(monitor, textvariable=caption("directions"))
        ttk.Button(monitor, textvariable=caption("clear"), command=self.clear).pack(side="right")
        self.log = tk.Text(root, bg="#080e19", fg=TEXT, font=("Consolas", 10), wrap="char",
                           relief="flat", state="disabled", height=6, padx=10, pady=8)
        self.log.pack(fill="both", expand=True, padx=16, pady=(5, 14))
        for name, color in dict(TX=BLUE, RX=GREEN, UP=AMBER, ERR="#ff8692").items():
            self.log.tag_configure(name, foreground=color)
        self.choose_mode()
        self.set_connected(False)
        if self.auto:
            self.port.set(code)
            root.after_idle(self.toggle_link)
        root.after(15, self.tick)

    def show_message(self, key="", detail=""):
        self.message_key, self.message_detail = key, detail
        self.message.configure(text=f"{self.labels.get(key, '')} {detail}".strip())

    def update_connection_labels(self):
        t = self.labels
        connected = self.controller is not None
        self.status.configure(text=t["online" if connected else "offline"], fg=GREEN if connected else AMBER)
        self.toggle.configure(text=t["disconnect" if connected else "connect"])
        if connected:
            info = self.controller.info
            crc = t["crcOn" if info["crc"] else "crcOff"]
            self.title.configure(text=f"{info['project']}    ·    {info['baud']}   8N1    ·    CRC16 {crc}")
        else:
            self.title.configure(text=t["intro"])

    def switch_language(self, event=None):
        self.language = list(LANGUAGES)[self.languages.current()]
        self.labels = t = translations(self.language)
        self.root.title(f"OpenDGUS_Device  {__version__}  ·  {t['title']}")
        # Keep the connection, project data, user input and logs intact.
        for key, caption in self.captions.items():
            caption.set(t[key])
        self.update_connection_labels()
        self.show_message(self.message_key, self.message_detail)
        for combo, values in (
            (self.mode, (t["physical"], t["paired"])),
            (self.width, (t["bits16"], t["bits32"])),
            (self.suffix, (t["noSuffix"], "CR", "LF", "CRLF")),
            (self.variable, (t["manual"], *self.variable["values"][1:])),
        ):
            index = combo.current()
            combo.configure(values=values)
            if index >= 0:
                combo.current(index)
        try:
            PREFERENCE.parent.mkdir(parents=True, exist_ok=True)
            PREFERENCE.write_text(self.language, encoding="utf8")
        except OSError:
            self.show_message("langError")

    def reset_decoder(self, event=None):
        encoding = self.encoding.get()
        self.decoder = None if encoding == "HEX" else codecs.getincrementaldecoder(encoding)("replace")

    def change_rx(self):
        self.reset_decoder()
        if self.raw_rx.get():
            self.poll.set(False)

    def transmit(self):
        if not self.controller:
            return
        text = self.command.get()
        try:
            raw = encode_raw(text, self.encoding.get(), ("", "\r", "\n", "\r\n")[self.suffix.current()])
            self.controller.send_raw(raw)
        except ValueError:
            self.show_message("rawInvalid")
            return
        except OSError as exc:
            self.disconnect("lost", str(exc))
            return
        if not self.raw_rx.get():
            self.raw_rx.set(True)
            self.change_rx()
        self.show_message()
        self.record("TX", raw)
        history = [item for item in self.command["values"] if item != text]
        self.command.configure(values=[text, *history[:19]])

    def export(self):
        t = self.labels
        folder = filedialog.askdirectory(parent=self.root, title=t["exportFolder"], mustexist=True)
        if not folder:
            return
        try:
            variables = self.controller.info["variables"] if self.controller else []
            path = export_c(folder, int(self.baud.get()), self.crc.get(), variables, self.address.get(),
                            16 * (self.width.current() + 1), self.value.get())
        except (ValueError, OSError) as exc:
            reason = t["invalid"] if isinstance(exc, ValueError) else f"{t['exportFailed']}\n{exc}"
            messagebox.showerror(t["export"], reason, parent=self.root)
            return
        messagebox.showinfo(t["exported"], str(path), parent=self.root)

    def refresh_ports(self):
        devices = ports()
        self.port.configure(values=list(devices))
        if self.port.get() not in devices:
            self.port.set("")
        self.show_message("selectPort" if devices else "noPorts")

    def choose_mode(self):
        self.port.set("")
        self.port.configure(values=[])
        virtual = self.mode.current() == 1
        self.port.configure(state="normal" if virtual else "readonly")
        for widget in (self.refresh, self.check, self.baud):
            widget.configure(state="disabled" if virtual else "readonly" if widget == self.baud else "normal")
        if virtual:
            self.show_message("code")
        else:
            self.refresh_ports()

    def set_connected(self, connected):
        t = self.labels
        self.update_connection_labels()
        self.mode.configure(state="disabled" if connected else "readonly")
        for widget in (self.write, self.read, self.repeat, self.jump, self.transmit_button):
            widget.configure(state="normal" if connected else "disabled")
        self.variable.configure(state="readonly" if connected else "disabled")
        if connected:
            for widget in (self.port, self.baud, self.check, self.refresh):
                widget.configure(state="disabled")
        else:
            self.poll.set(False)
            self.led.configure(fg=MUTED)
            self.stats.configure(text="ACK 0    RX 0    ERR 0")
            self.last.configure(text="—")
            self.reset_decoder()
            self.variable.configure(values=[t["manual"]])
            self.variable.current(0)
            self.page.configure(values=[])
            self.page.set("0")
            self.width.configure(state="readonly")

    def toggle_link(self):
        if self.controller:
            self.disconnect()
            return
        try:
            if self.mode.current() == 1:
                self.controller = Controller.pair(self.port.get())
                self.port.set("127.0.0.1")
            else:
                self.controller = Controller.physical(self.port.get(), int(self.baud.get()), self.crc.get())
        except (ValueError, OSError, KeyError) as exc:
            if self.mode.current() == 1:
                self.show_message("pairFailed")
            elif isinstance(exc, ValueError):
                self.show_message("selectPort")
            else:
                self.show_message("portFailed", str(exc))
            if self.auto:
                self.root.after(2000, self.close)
            return
        info = self.controller.info
        self.set_connected(True)
        self.clear()
        self.baud.set(str(info["baud"]))
        self.crc.set(info["crc"])
        self.show_message("" if info["upload"] else "noUpload")
        self.variable.configure(values=[self.labels["manual"]] + [
            f"{v['name']}   0x{v['vp']:04X}   {v['type']}" for v in info["variables"]])
        self.variable.current(1 if info["variables"] else 0)
        self.select_variable()
        pages = [f"{p['id']}  {p['name']}" for p in info["pages"]]
        self.page.configure(values=pages)
        self.page.set(pages[0] if pages else "0")
        self.update_state()

    def select_variable(self):
        index = self.variable.current()
        if index > 0:
            vp = self.controller.info["variables"][index - 1]["vp"]
            self.address.set(f"0x{vp:04X}")
        else:
            self.address.set("0x5000" if not self.controller.variables else "")

    def sync_type(self, *_):
        self.poll.set(False)
        if not self.controller:
            return
        try:
            vp = int(self.address.get(), 16)
        except ValueError:
            vp = -1
        mapping = self.controller.variables
        self.variable.current(list(mapping).index(vp) + 1 if vp in mapping else 0)
        self.width.configure(state="disabled" if vp in mapping else "readonly")
        if vp in mapping:
            self.width.current(int(mapping[vp]["type"].endswith("32")))

    def jump_page(self):
        try:
            n = int(self.page.get().split()[0])
            if not 0 <= n <= 65535:
                raise ValueError
        except (ValueError, IndexError):
            self.show_message("invalidPage")
            return
        self.send(page=n)

    def send(self, write=False, page=None):
        if not self.controller:
            return
        try:
            if page is not None:
                raw = self.controller.send("0084", 32, hex(0x5a010000 + page))
            else:
                raw = self.controller.send(self.address.get(), 16 * (self.width.current() + 1),
                                           self.value.get() if write else None)
            if self.raw_rx.get():
                self.raw_rx.set(False)
                self.reset_decoder()
            self.record("TX", raw)
            self.show_message("" if self.controller.info["upload"] else "noUpload")
        except ValueError:
            self.poll.set(False)
            self.show_message("invalid")
        except OSError as exc:
            self.disconnect("lost", str(exc))

    def clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def record(self, direction, raw):
        self.log.configure(state="normal")
        value = raw.hex(" ").upper()
        if direction == "RX" and self.raw_rx.get() and self.decoder:
            value += "   " + repr(self.decoder.decode(raw))
        self.log.insert("1.0", f"{time.strftime('%H:%M:%S')}   {direction:<4} {value}\n", direction)
        self.log.delete("301.0", "end")
        self.log.configure(state="disabled")

    def update_state(self):
        state = self.controller.board.state()
        self.led.configure(fg=GREEN if state["led"] else MUTED)
        self.stats.configure(text=f"ACK {state['ack']}    RX {state['received']}    ERR {self.controller.errors}")
        vp, value = state["vp"], state["value"]
        var = self.controller.variables.get(vp, {})
        kind = var.get("type", "")
        if kind.startswith("int") and value >= 1 << (int(kind[3:]) - 1):
            value -= 1 << int(kind[3:])
        self.last.configure(text=f"{var.get('name', '')}  0x{vp:04X} = {value}" if state["received"] else "—")

    def tick(self):
        if self.controller:
            try:
                frames = self.controller.receive(raw_mode=self.raw_rx.get())
                for direction, raw in frames:
                    self.record(direction, raw)
                if frames:
                    self.update_state()
                if self.poll.get() and time.monotonic() >= self.next_poll:
                    self.next_poll = time.monotonic() + 0.5
                    self.send()
            except (OSError, EOFError) as exc:
                self.disconnect("lost", str(exc))
        if self.root.winfo_exists():
            self.root.after(15 if self.controller else 150, self.tick)

    def disconnect(self, message="", detail=""):
        if self.controller:
            self.controller.close()
            self.controller = None
        if self.auto:
            self.root.after_idle(self.close)
            return
        self.set_connected(False)
        self.choose_mode()
        if message:
            self.show_message(message, detail)

    def close(self):
        if self.controller:
            self.controller.close()
        self.root.destroy()


def main():
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("org.opendgus.device")
    root = tk.Tk()
    Console(root, os.environ.pop("OPENDGUS_DEVICE_PAIR", ""))
    root.mainloop()


if __name__ == "__main__":
    main()
