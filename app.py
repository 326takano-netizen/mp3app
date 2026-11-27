from __future__ import annotations

import queue
import shutil
import subprocess
import threading
from pathlib import Path
from tkinter import END, filedialog, messagebox, ttk
import tkinter as tk


APP_NAME = "かんたん MP3 変換"
AUDIO_FILETYPES = [
    ("音声・動画ファイル", "*.aac *.aif *.aiff *.alac *.ape *.flac *.m4a *.m4b *.mka *.mkv *.mov *.mp4 *.mpeg *.mpg *.ogg *.opus *.wav *.webm *.wma *.wmv *.3gp *.avi"),
    ("すべてのファイル", "*.*"),
]
BITRATES = ("128", "160", "192", "224", "256", "320")


class Mp3ConverterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("900x590")
        self.root.minsize(720, 480)

        self.items: list[Path] = []
        self.events: queue.Queue[tuple] = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.current_process: subprocess.Popen | None = None
        self.busy = False

        self.output_dir = tk.StringVar()
        self.bitrate = tk.StringVar(value="192")
        self.status_text = tk.StringVar(value="変換するファイルを追加してください。")
        self.progress_text = tk.StringVar(value="")

        self._build_ui()
        self.root.after(100, self._poll_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)

        heading = ttk.Label(outer, text=APP_NAME, font=("Yu Gothic UI", 19, "bold"))
        heading.pack(anchor="w")
        ttk.Label(
            outer,
            text="音声・動画ファイルを選び、PC内のフォルダへMP3として保存します。",
        ).pack(anchor="w", pady=(3, 14))

        file_frame = ttk.LabelFrame(outer, text="変換するファイル", padding=10)
        file_frame.pack(fill="both", expand=True)

        buttons = ttk.Frame(file_frame)
        buttons.pack(fill="x", pady=(0, 8))
        self.add_button = ttk.Button(buttons, text="ファイルを追加", command=self._add_files)
        self.add_button.pack(side="left")
        self.remove_button = ttk.Button(buttons, text="選択項目を削除", command=self._remove_selected)
        self.remove_button.pack(side="left", padx=(8, 0))
        self.clear_button = ttk.Button(buttons, text="一覧をクリア", command=self._clear_files)
        self.clear_button.pack(side="left", padx=(8, 0))

        columns = ("name", "status")
        self.tree = ttk.Treeview(file_frame, columns=columns, show="headings", selectmode="extended")
        self.tree.heading("name", text="ファイル")
        self.tree.heading("status", text="状態")
        self.tree.column("name", width=600, anchor="w")
        self.tree.column("status", width=130, anchor="center")
        scrollbar = ttk.Scrollbar(file_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        options = ttk.LabelFrame(outer, text="変換設定", padding=10)
        options.pack(fill="x", pady=(12, 0))
        ttk.Label(options, text="保存先").grid(row=0, column=0, sticky="w")
        self.output_entry = ttk.Entry(options, textvariable=self.output_dir)
        self.output_entry.grid(row=0, column=1, sticky="ew", padx=8)
        self.output_button = ttk.Button(options, text="フォルダを選択", command=self._choose_output)
        self.output_button.grid(row=0, column=2)
        ttk.Label(options, text="音質").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.bitrate_box = ttk.Combobox(
            options, textvariable=self.bitrate, values=BITRATES, width=8, state="readonly"
        )
        self.bitrate_box.grid(row=1, column=1, sticky="w", padx=8, pady=(10, 0))
        ttk.Label(options, text="kbps").grid(row=1, column=2, sticky="w", pady=(10, 0))
        options.columnconfigure(1, weight=1)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x", pady=(12, 0))
        self.progress = ttk.Progressbar(bottom, mode="determinate", maximum=1, value=0)
        self.progress.pack(fill="x")
        line = ttk.Frame(bottom)
        line.pack(fill="x", pady=(7, 0))
        ttk.Label(line, textvariable=self.status_text).pack(side="left", fill="x", expand=True)
        ttk.Label(line, textvariable=self.progress_text).pack(side="right", padx=(8, 0))
        self.convert_button = ttk.Button(line, text="変換開始", command=self._start_conversion)
        self.convert_button.pack(side="right", padx=(8, 0))
        self.cancel_button = ttk.Button(line, text="キャンセル", command=self._cancel_conversion, state="disabled")
        self.cancel_button.pack(side="right")

    def _add_files(self) -> None:
        selected = filedialog.askopenfilenames(title="変換するファイルを選択", filetypes=AUDIO_FILETYPES)
        known = {str(path).casefold() for path in self.items}
        for name in selected:
            path = Path(name)
            if str(path).casefold() not in known:
                self.items.append(path)
                self.tree.insert("", END, iid=str(len(self.items) - 1), values=(path.name, "待機中"))
                known.add(str(path).casefold())
        self._refresh_idle_status()

    def _choose_output(self) -> None:
        folder = filedialog.askdirectory(title="MP3の保存先を選択", mustexist=True)
        if folder:
            self.output_dir.set(folder)

    def _remove_selected(self) -> None:
        if self.busy:
            return
        selected_indexes = sorted((int(iid) for iid in self.tree.selection()), reverse=True)
        for index in selected_indexes:
            if 0 <= index < len(self.items):
                del self.items[index]
        self._rebuild_tree()
        self._refresh_idle_status()

    def _clear_files(self) -> None:
        if self.busy:
            return
        self.items.clear()
        self._rebuild_tree()
        self.progress.configure(maximum=1, value=0)
        self.progress_text.set("")
        self._refresh_idle_status()

    def _rebuild_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, path in enumerate(self.items):
            self.tree.insert("", END, iid=str(index), values=(path.name, "待機中"))

    def _find_ffmpeg(self) -> str | None:
        app_dir = Path(__file__).resolve().parent
        candidates = (
            app_dir / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe",
            app_dir / "tools" / "ffmpeg" / "bin" / "ffmpeg",
            app_dir / "ffmpeg.exe",
        )
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return shutil.which("ffmpeg")

    def _start_conversion(self) -> None:
        if self.busy:
            return
        if not self.items:
            messagebox.showinfo(APP_NAME, "先に変換するファイルを追加してください。")
            return
        destination = Path(self.output_dir.get()).expanduser() if self.output_dir.get().strip() else None
        if destination is None or not destination.is_dir():
            messagebox.showinfo(APP_NAME, "MP3の保存先フォルダを選択してください。")
            return
        ffmpeg = self._find_ffmpeg()
        if ffmpeg is None:
            messagebox.showerror(
                APP_NAME,
                "FFmpegが見つかりません。READMEの手順に従ってFFmpegを配置するか、PATHを設定してください。",
            )
            return

        self.cancel_event.clear()
        self.busy = True
        self._set_controls_enabled(False)
        self.cancel_button.configure(state="normal")
        self.convert_button.configure(state="disabled")
        self.progress.configure(maximum=len(self.items), value=0)
        self.progress_text.set(f"0 / {len(self.items)}")
        self.status_text.set("変換を準備しています…")
        self.worker = threading.Thread(
            target=self._convert_worker,
            args=(ffmpeg, destination, self.bitrate.get()),
            daemon=True,
        )
        self.worker.start()

    def _convert_worker(self, ffmpeg: str, destination: Path, bitrate: str) -> None:
        total = len(self.items)
        succeeded = 0
        failed = 0
        cancelled = False
        for index, source in enumerate(list(self.items)):
            if self.cancel_event.is_set():
                cancelled = True
                break
            self.events.put(("item", index, "変換中"))
            if not source.is_file():
                self.events.put(("item", index, "ファイルなし"))
                failed += 1
                self.events.put(("progress", index + 1, total))
                continue
            output = self._output_path(source, destination)
            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-y",
                "-i",
                str(source),
                "-vn",
                "-codec:a",
                "libmp3lame",
                "-b:a",
                f"{bitrate}k",
                "-map_metadata",
                "0",
                str(output),
            ]
            try:
                process = subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self.current_process = process
                while True:
                    try:
                        stderr = process.communicate(timeout=0.2)[1]
                        break
                    except subprocess.TimeoutExpired:
                        if self.cancel_event.is_set():
                            process.terminate()
                            try:
                                stderr = process.communicate(timeout=3)[1]
                            except subprocess.TimeoutExpired:
                                process.kill()
                                stderr = process.communicate()[1]
                            cancelled = True
                            break
                self.current_process = None
                if cancelled:
                    if output.exists():
                        output.unlink(missing_ok=True)
                    self.events.put(("item", index, "キャンセル"))
                    break
                if process.returncode == 0 and output.exists() and output.stat().st_size > 0:
                    succeeded += 1
                    self.events.put(("item", index, "完了"))
                else:
                    failed += 1
                    details = stderr.decode("utf-8", errors="replace").strip() if stderr else ""
                    if output.exists():
                        output.unlink(missing_ok=True)
                    self.events.put(("item", index, "失敗"))
                    if details:
                        self.events.put(("error", source.name, details[-1200:]))
            except (OSError, Exception) as error:
                self.current_process = None
                failed += 1
                self.events.put(("item", index, "失敗"))
                self.events.put(("error", source.name, str(error)))
            self.events.put(("progress", index + 1, total))
        self.events.put(("finished", succeeded, failed, cancelled))

    @staticmethod
    def _output_path(source: Path, destination: Path) -> Path:
        stem = source.stem if source.suffix.casefold() != ".mp3" else f"{source.stem}_converted"
        candidate = destination / f"{stem}.mp3"
        suffix = 1
        while candidate.exists():
            candidate = destination / f"{stem} ({suffix}).mp3"
            suffix += 1
        return candidate

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "item":
                    _, index, status = event
                    if self.tree.exists(str(index)):
                        path = self.items[index]
                        self.tree.item(str(index), values=(path.name, status))
                    self.status_text.set(f"{self.items[index].name}: {status}")
                elif kind == "progress":
                    _, current, total = event
                    self.progress.configure(maximum=max(total, 1), value=current)
                    self.progress_text.set(f"{current} / {total}")
                elif kind == "error":
                    _, filename, details = event
                    self.status_text.set(f"{filename} の変換に失敗しました。")
                    self.root.after(0, lambda name=filename, detail=details: messagebox.showerror(
                        "変換エラー", f"{name} を変換できませんでした。\n\n{detail}"
                    ))
                elif kind == "finished":
                    _, succeeded, failed, cancelled = event
                    self.busy = False
                    self.current_process = None
                    self._set_controls_enabled(True)
                    self.cancel_button.configure(state="disabled")
                    self.convert_button.configure(state="normal")
                    if cancelled:
                        self.status_text.set(f"キャンセルしました。完了 {succeeded} 件、失敗 {failed} 件")
                    else:
                        self.status_text.set(f"変換が終わりました。完了 {succeeded} 件、失敗 {failed} 件")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def _cancel_conversion(self) -> None:
        self.cancel_event.set()
        self.cancel_button.configure(state="disabled")
        self.status_text.set("キャンセルしています…")

    def _set_controls_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for widget in (self.add_button, self.remove_button, self.clear_button, self.output_entry,
                       self.output_button, self.bitrate_box):
            widget.configure(state=state)

    def _refresh_idle_status(self) -> None:
        if not self.busy:
            count = len(self.items)
            self.status_text.set(f"{count} 件のファイルを選択中です。" if count else "変換するファイルを追加してください。")

    def _on_close(self) -> None:
        if self.busy:
            if not messagebox.askyesno(APP_NAME, "変換をキャンセルして終了しますか？"):
                return
            self.cancel_event.set()
            process = self.current_process
            if process is not None and process.poll() is None:
                process.terminate()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    Mp3ConverterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

