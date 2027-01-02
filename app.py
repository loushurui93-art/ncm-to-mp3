import ctypes
import os
import queue
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font, messagebox, ttk

from tkinterdnd2 import DND_FILES, TkinterDnD

from key_store import KeyStoreError, LocalKeyStore
from ncm_converter import OUTPUT_FORMATS, SUPPORTED_EXTENSIONS, convert_to_audio

BG = "#101614"
PANEL = "#17201D"
PANEL_ALT = "#1D2925"
BORDER = "#2D3B36"
TEXT = "#F1F5EF"
MUTED = "#94A69E"
ACCENT = "#B7F3CE"
ACCENT_DARK = "#173C2A"
DANGER = "#F2A49C"


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


class ConverterApp(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("声纹 · 音频格式转换")
        self.geometry("920x680")
        self.minsize(800, 610)
        self.configure(bg=BG)
        self.events = queue.Queue()
        self.paths = {}
        self.details = {}
        self.running = False
        self.next_id = 1
        self.output_dir = tk.StringVar(value=str(Path.home() / "Music" / "音频输出"))
        self.output_format = tk.StringVar(value="MP3")
        self.key_store = LocalKeyStore()
        self.status_text = tk.StringVar(value="添加音乐即可转换，QQ 加密文件将自动获取密钥")
        self.progress_text = tk.StringVar(value="等待任务")
        self._set_icon()
        self._configure_styles()
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._poll_events)
        self._center_window()

    def _set_icon(self):
        icon = resource_path("app.ico")
        if icon.exists():
            try:
                self.iconbitmap(str(icon))
            except tk.TclError:
                pass

    def _center_window(self):
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = max(0, (self.winfo_screenwidth() - width) // 2)
        y = max(0, (self.winfo_screenheight() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _configure_styles(self):
        default_font = font.nametofont("TkDefaultFont")
        default_font.configure(family="Microsoft YaHei UI", size=10)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=BG)
        style.configure(
            "TButton",
            background=PANEL_ALT,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=PANEL_ALT,
            darkcolor=PANEL_ALT,
            padding=(16, 10),
            font=("Microsoft YaHei UI", 10),
            relief="flat",
        )
        style.map(
            "TButton",
            background=[("active", "#2A3A34"), ("disabled", "#19211E")],
            foreground=[("disabled", "#65756E")],
        )
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground=ACCENT_DARK,
            bordercolor=ACCENT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            padding=(22, 11),
            font=("Microsoft YaHei UI", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#D0F9DF"), ("disabled", "#34473D")],
            foreground=[("disabled", "#75877D")],
        )
        style.configure(
            "Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            bordercolor=BORDER,
            borderwidth=1,
            rowheight=38,
            font=("Microsoft YaHei UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background=PANEL_ALT,
            foreground=MUTED,
            bordercolor=BORDER,
            relief="flat",
            padding=(10, 9),
            font=("Microsoft YaHei UI", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", "#294437")],
            foreground=[("selected", ACCENT)],
        )
        style.configure(
            "TEntry",
            fieldbackground=PANEL,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            insertcolor=TEXT,
            padding=9,
        )
        style.configure(
            "TCombobox",
            fieldbackground=PANEL,
            background=PANEL_ALT,
            foreground=TEXT,
            arrowcolor=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=7,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL), ("disabled", "#19211E")],
            foreground=[("readonly", TEXT), ("disabled", "#65756E")],
        )
        style.configure(
            "Mint.Horizontal.TProgressbar",
            troughcolor=PANEL_ALT,
            background=ACCENT,
            bordercolor=BG,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=5,
        )
        style.configure("TScrollbar", background=PANEL_ALT, troughcolor=PANEL, bordercolor=PANEL)

    def _build_ui(self):
        container = tk.Frame(self, bg=BG, padx=30, pady=24)
        container.pack(fill="both", expand=True)

        header = tk.Frame(container, bg=BG)
        header.pack(fill="x")
        brand = tk.Frame(header, bg=BG)
        brand.pack(side="left")
        tk.Label(
            brand,
            text="声 纹",
            bg=BG,
            fg=TEXT,
            font=("Microsoft YaHei UI", 22, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="NCM / QMC / AUDIO  →  MP3 / FLAC / OGG / WAV",
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(3, 0))
        privacy = tk.Label(
            header,
            text="●  本地转换 · 自动取钥 · 文件不上传",
            bg=PANEL_ALT,
            fg=ACCENT,
            padx=13,
            pady=7,
            font=("Microsoft YaHei UI", 9),
        )
        privacy.pack(side="right", anchor="n", pady=4)

        self.drop_area = tk.Frame(
            container,
            bg=PANEL,
            highlightbackground=BORDER,
            highlightthickness=1,
            height=116,
            cursor="hand2",
        )
        self.drop_area.pack(fill="x", pady=(24, 18))
        self.drop_area.pack_propagate(False)
        self.drop_area.bind("<Button-1>", lambda _event: self._add_files())
        self.drop_area.bind("<Enter>", lambda _event: self.drop_area.configure(highlightbackground=ACCENT))
        self.drop_area.bind("<Leave>", lambda _event: self.drop_area.configure(highlightbackground=BORDER))
        self.drop_area.drop_target_register(DND_FILES)
        self.drop_area.dnd_bind("<<Drop>>", self._on_drop)
        drop_content = tk.Frame(self.drop_area, bg=PANEL)
        drop_content.pack(expand=True)
        drop_content.bind("<Button-1>", lambda _event: self._add_files())
        drop_title = tk.Label(
            drop_content,
            text="把音乐文件拖到这里",
            bg=PANEL,
            fg=TEXT,
            font=("Microsoft YaHei UI", 15, "bold"),
        )
        drop_title.pack()
        drop_title.bind("<Button-1>", lambda _event: self._add_files())
        drop_hint = tk.Label(
            drop_content,
            text="NCM / QQ音乐加密自动取钥 / FLAC / WAV / M4A / OGG  ·  支持批量转换",
            bg=PANEL,
            fg=MUTED,
            font=("Microsoft YaHei UI", 9),
        )
        drop_hint.pack(pady=(7, 0))
        drop_hint.bind("<Button-1>", lambda _event: self._add_files())
        for widget in (drop_content, drop_title, drop_hint):
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", self._on_drop)

        toolbar = tk.Frame(container, bg=BG)
        toolbar.pack(fill="x", pady=(0, 12))
        self.add_button = ttk.Button(toolbar, text="添加文件", command=self._add_files)
        self.add_button.pack(side="left")
        self.folder_button = ttk.Button(toolbar, text="添加文件夹", command=self._add_folder)
        self.folder_button.pack(side="left", padx=(8, 0))
        self.clear_button = ttk.Button(toolbar, text="清空列表", command=self._clear_files)
        self.clear_button.pack(side="left", padx=(8, 0))
        self.count_label = tk.Label(toolbar, text="0 个文件", bg=BG, fg=MUTED)
        self.count_label.pack(side="right")

        list_frame = tk.Frame(container, bg=PANEL)
        list_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(list_frame, columns=("name", "status"), show="headings")
        self.tree.heading("name", text="  文件")
        self.tree.heading("status", text="状态")
        self.tree.column("name", width=565, minwidth=300, stretch=True)
        self.tree.column("status", width=230, minwidth=190, stretch=False, anchor="center")
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._show_detail)
        self.tree.tag_configure("failed", foreground=DANGER)
        self.tree.tag_configure("done", foreground=ACCENT)

        output_frame = tk.Frame(container, bg=BG)
        output_frame.pack(fill="x", pady=(18, 0))
        tk.Label(output_frame, text="保存到", bg=BG, fg=MUTED).pack(side="left")
        self.output_entry = ttk.Entry(output_frame, textvariable=self.output_dir)
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(12, 8))
        self.browse_button = ttk.Button(output_frame, text="更改目录", command=self._choose_output)
        self.browse_button.pack(side="left")

        action_frame = tk.Frame(container, bg=BG)
        action_frame.pack(fill="x", pady=(15, 0))
        self.open_button = ttk.Button(action_frame, text="打开输出目录", command=self._open_output)
        self.open_button.pack(side="left")
        self.keys_button = ttk.Button(action_frame, text="本地密钥库", command=self._show_key_store)
        self.keys_button.pack(side="left", padx=(8, 0))
        self.start_button = ttk.Button(
            action_frame,
            text="开始转换",
            style="Accent.TButton",
            command=self._start_conversion,
            state="disabled",
        )
        self.start_button.pack(side="right")
        self.format_box = ttk.Combobox(
            action_frame,
            textvariable=self.output_format,
            values=[item.upper() for item in OUTPUT_FORMATS],
            state="readonly",
            width=7,
        )
        self.format_box.pack(side="right", padx=(8, 10))
        tk.Label(action_frame, text="输出格式", bg=BG, fg=MUTED).pack(side="right")

        progress_frame = tk.Frame(container, bg=BG)
        progress_frame.pack(fill="x", pady=(18, 0))
        progress_header = tk.Frame(progress_frame, bg=BG)
        progress_header.pack(fill="x")
        tk.Label(
            progress_header,
            textvariable=self.status_text,
            bg=BG,
            fg=MUTED,
            anchor="w",
        ).pack(side="left")
        tk.Label(
            progress_header,
            textvariable=self.progress_text,
            bg=BG,
            fg=ACCENT,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right")
        self.progress = ttk.Progressbar(
            progress_frame,
            style="Mint.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
        )
        self.progress.pack(fill="x", pady=(9, 0))

        list_frame.pack_forget()
        output_frame.pack_forget()
        action_frame.pack_forget()
        progress_frame.pack_forget()
        progress_frame.pack(side="bottom", fill="x", pady=(18, 0))
        action_frame.pack(side="bottom", fill="x", pady=(15, 0))
        output_frame.pack(side="bottom", fill="x", pady=(18, 0))
        list_frame.pack(fill="both", expand=True)

    def _add_files(self):
        if self.running:
            return
        patterns = " ".join(f"*{extension}" for extension in sorted(SUPPORTED_EXTENSIONS))
        filenames = filedialog.askopenfilenames(
            title="选择要转换的音乐",
            filetypes=[
                ("所有支持的格式", patterns),
                ("普通音频", "*.flac *.wav *.m4a *.ogg"),
                ("网易云 NCM", "*.ncm"),
                ("QQ 音乐加密音频", "*.mflac *.mflac0 *.mgg *.mgg0 *.mgg1 *.qmc* *.tkm"),
                ("所有文件", "*.*"),
            ],
        )
        self._add_paths(Path(name) for name in filenames)

    def _scan_folder(self, folder):
        return (
            path for path in Path(folder).rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
        )

    def _add_folder(self):
        if self.running:
            return
        folder = filedialog.askdirectory(title="选择包含音乐文件的文件夹")
        if folder:
            self._add_paths(self._scan_folder(folder))

    def _on_drop(self, event):
        if self.running:
            return
        dropped = [Path(name) for name in self.tk.splitlist(event.data)]
        paths = []
        for path in dropped:
            if path.is_dir():
                paths.extend(self._scan_folder(path))
            else:
                paths.append(path)
        self._add_paths(paths)
        self.drop_area.configure(highlightbackground=BORDER)

    def _add_paths(self, paths):
        if self.running:
            return
        existing = {os.path.normcase(str(path)).lower() for path in self.paths.values()}
        added = 0
        ignored = 0
        for path in paths:
            path = path.resolve()
            normalized = os.path.normcase(str(path)).lower()
            if path.suffix.lower() not in SUPPORTED_EXTENSIONS or not path.is_file():
                ignored += 1
                continue
            if normalized in existing:
                continue
            item = str(self.next_id)
            self.next_id += 1
            self.paths[item] = path
            self.tree.insert("", "end", iid=item, values=(path.name, "等待转换"))
            existing.add(normalized)
            added += 1
        self._update_count()
        if added:
            self.status_text.set(f"已添加 {added} 个文件，可以开始转换")
        elif ignored:
            self.status_text.set("没有找到可添加的受支持音乐文件")

    def _clear_files(self):
        if self.running:
            return
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.paths.clear()
        self.details.clear()
        self.progress.configure(value=0)
        self.progress_text.set("等待任务")
        self.status_text.set("添加音乐即可转换，QQ 加密文件将自动获取密钥")
        self._update_count()

    def _update_count(self):
        count = len(self.paths)
        self.count_label.configure(text=f"{count} 个文件")
        self.start_button.configure(state="normal" if count and not self.running else "disabled")

    def _show_key_store(self):
        try:
            count = self.key_store.count()
        except KeyStoreError as exc:
            messagebox.showerror("本地密钥库", str(exc), parent=self)
            return
        messagebox.showinfo(
            "本地密钥库",
            f"已保存 {count} 条文件密钥。\n\n"
            "成功解密的 MusicEx 文件会把 EKey 保存在这里；同一文件的副本再次转换时可直接使用。"
            "Windows 使用当前用户的 DPAPI 加密密钥，不保存 QQ 登录凭据。\n\n"
            f"保存位置：\n{self.key_store.path}",
            parent=self,
        )

    def _choose_output(self):
        if self.running:
            return
        folder = filedialog.askdirectory(title="选择音频保存目录", initialdir=self.output_dir.get())
        if folder:
            self.output_dir.set(folder)

    def _open_output(self):
        folder = Path(self.output_dir.get()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except OSError as exc:
            messagebox.showerror("无法打开目录", str(exc), parent=self)

    def _start_conversion(self):
        if self.running or not self.paths:
            return
        output = Path(self.output_dir.get()).expanduser()
        if not str(output).strip():
            messagebox.showwarning("请选择保存目录", "请先选择音频的保存目录。", parent=self)
            return
        tasks = [(item, path) for item, path in self.paths.items()]
        self.running = True
        self.progress.configure(value=0)
        self.progress_text.set(f"0 / {len(tasks)}")
        self.status_text.set("正在准备转换…")
        for item, _path in tasks:
            self.tree.set(item, "status", "等待中")
            self.tree.item(item, tags=())
        self._set_controls("disabled")
        from qq_ekey import EKeyFetcher

        ekey_fetcher = EKeyFetcher()
        output_format = self.output_format.get().lower()
        worker = threading.Thread(
            target=self._worker,
            args=(tasks, output, ekey_fetcher, output_format),
            daemon=True,
        )
        worker.start()

    def _set_controls(self, state):
        for widget in (
            self.add_button,
            self.folder_button,
            self.clear_button,
            self.browse_button,
            self.keys_button,
            self.start_button,
        ):
            widget.configure(state=state)
        self.output_entry.configure(state=state)
        self.format_box.configure(state="disabled" if state == "disabled" else "readonly")

    def _worker(self, tasks, output, ekey_fetcher, output_format):
        succeeded = 0
        failed = 0
        for index, (item, path) in enumerate(tasks, start=1):
            self.events.put(("row", item, "转换中…", ""))
            self.events.put(("working", index, len(tasks), path.name))
            try:
                result = convert_to_audio(
                    path,
                    output,
                    output_format=output_format,
                    ekey_fetcher=ekey_fetcher,
                    key_store=self.key_store,
                )
                succeeded += 1
                details = [result.output_format.upper()]
                if result.bitrate:
                    details.append(f"{result.bitrate} kbps")
                if not result.transcoded:
                    details.append("未重编码")
                label = f"已完成 · {' · '.join(details)}"
                self.events.put(("success", item, label, result.output))
            except Exception as exc:
                failed += 1
                self.events.put(("failure", item, "转换失败", str(exc)))
            self.events.put(("progress", index, len(tasks)))
        self.events.put(("done", succeeded, failed))

    def _poll_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind in {"row", "success", "failure"}:
                    _kind, item, label, detail = event
                    self.tree.set(item, "status", label)
                    self.details[item] = detail
                    if kind == "success":
                        self.tree.item(item, tags=("done",))
                    elif kind == "failure":
                        self.tree.item(item, tags=("failed",))
                elif kind == "working":
                    _kind, index, total, name = event
                    self.status_text.set(f"正在转换：{name}")
                    self.progress_text.set(f"{index - 1} / {total}")
                elif kind == "progress":
                    _kind, index, total = event
                    self.progress.configure(value=index * 100 / total)
                    self.progress_text.set(f"{index} / {total}")
                elif kind == "done":
                    _kind, succeeded, failed = event
                    self.running = False
                    self._set_controls("normal")
                    self.output_entry.configure(state="normal")
                    self._update_count()
                    if failed:
                        self.status_text.set(f"完成 {succeeded} 个，失败 {failed} 个 · 双击失败项查看原因")
                    else:
                        self.status_text.set(f"全部完成：{succeeded} 个音频文件已保存")
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _show_detail(self, _event):
        selected = self.tree.selection()
        if not selected:
            return
        item = selected[0]
        detail = self.details.get(item, "")
        if not detail:
            return
        if self.tree.set(item, "status") == "转换失败":
            messagebox.showerror("转换失败", detail, parent=self)
        else:
            messagebox.showinfo("输出文件", detail, parent=self)

    def _on_close(self):
        if self.running and not messagebox.askyesno(
            "转换仍在进行", "现在退出会中止未完成的任务，确定退出吗？", parent=self
        ):
            return
        self.destroy()


def main():
    if len(sys.argv) > 1:
        from ncm_converter import main as cli_main

        cli_main()
        return
    if os.name == "nt":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    app = ConverterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
