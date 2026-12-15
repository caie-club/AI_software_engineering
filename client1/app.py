"""客户端 1：离线 Tkinter 桌面应用。"""
from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageTk

from qrtrans.excel_io import read_workbook
from qrtrans.protocol import QrTransferError, encode_frames
from qrtrans.qrcode_gen import export_frames, generate_frame_images

PLAY_INTERVAL_MS = 800
DISPLAY_SIZE = 480


class Client1App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("客户端1 - 二维码传数据（离线教学演示）")
        self.root.option_add("*Font", ("Microsoft YaHei UI", 10))

        self.model: dict | None = None
        self.frames: list[str] = []
        self.images: list[Image.Image] = []
        self.display_photos: list[ImageTk.PhotoImage] = []
        self.current_index = 0
        self.playing = False
        self._after_id: str | None = None

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        top = tk.Frame(self.root)
        top.pack(fill="x", padx=12, pady=(12, 6))

        self.select_button = tk.Button(top, text="选择 Excel 文件", command=self.choose_file)
        self.select_button.pack(side="left")

        self.info_var = tk.StringVar(value="尚未加载 Excel 文件")
        self.info_label = tk.Label(
            top,
            textvariable=self.info_var,
            justify="left",
            anchor="w",
            wraplength=560,
        )
        self.info_label.pack(side="left", padx=(12, 0), fill="x", expand=True)

        display_frame = tk.Frame(
            self.root,
            width=DISPLAY_SIZE,
            height=DISPLAY_SIZE,
            bg="#ffffff",
            relief="sunken",
            borderwidth=1,
        )
        display_frame.pack(padx=12, pady=6)
        display_frame.pack_propagate(False)
        self.qr_label = tk.Label(
            display_frame,
            text="尚未加载 Excel 文件",
            bg="#ffffff",
            justify="center",
        )
        self.qr_label.pack(fill="both", expand=True)

        controls = tk.Frame(self.root)
        controls.pack(padx=12, pady=6)
        self.first_button = tk.Button(controls, text="第一帧", command=self.show_first, state="disabled")
        self.first_button.pack(side="left", padx=3)
        self.prev_button = tk.Button(controls, text="上一帧", command=self.show_prev, state="disabled")
        self.prev_button.pack(side="left", padx=3)
        self.play_button = tk.Button(controls, text="播放", command=self.toggle_play, state="disabled")
        self.play_button.pack(side="left", padx=3)
        self.next_button = tk.Button(controls, text="下一帧", command=self.show_next, state="disabled")
        self.next_button.pack(side="left", padx=3)

        self.frame_var = tk.StringVar(value=f"第 0 / 0 帧")
        self.frame_label = tk.Label(self.root, textvariable=self.frame_var)
        self.frame_label.pack(pady=(0, 6))

        bottom = tk.Frame(self.root)
        bottom.pack(fill="x", padx=12, pady=(0, 12))
        self.export_button = tk.Button(
            bottom,
            text="导出全部二维码图片",
            command=self.export_all,
            state="disabled",
        )
        self.export_button.pack(side="left")

        self.status_var = tk.StringVar(value="请选择 .xlsx 文件以开始。")
        self.status_label = tk.Label(
            self.root,
            textvariable=self.status_var,
            justify="left",
            anchor="w",
            wraplength=560,
        )
        self.status_label.pack(fill="x", padx=12, pady=(0, 10))

    def _set_controls_state(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for button in (
            self.first_button,
            self.prev_button,
            self.play_button,
            self.next_button,
            self.export_button,
        ):
            button.configure(state=state)

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择 Excel 文件",
            filetypes=[("Excel 文件", "*.xlsx")],
        )
        if not path:
            return
        self.load_file(path)

    def load_file(self, path: str | Path) -> bool:
        path = Path(path)
        try:
            model = read_workbook(path)
            frames = encode_frames(model)
            images = generate_frame_images(frames)
            display_photos = [
                ImageTk.PhotoImage(
                    image.resize((DISPLAY_SIZE, DISPLAY_SIZE), Image.Resampling.NEAREST)
                )
                for image in images
            ]
        except QrTransferError as exc:
            self._show_error("读取失败", exc.message)
            self.status_var.set(f"加载失败：{exc.message}")
            return False
        except Exception:
            message = "读取 Excel 文件时发生未预期的错误，请检查文件后重试。"
            self._show_error("读取失败", message)
            self.status_var.set(f"加载失败：{message}")
            return False

        self.stop_playback()
        self.model = model
        self.frames = frames
        self.images = images
        self.display_photos = display_photos
        self.current_index = 0

        headers = model["headers"]
        info = (
            f"文件：{path.name}\n"
            f"工作表：{model['sheet_name']}\n"
            f"数据：{len(model['rows'])} 行 × {len(headers)} 列\n"
            f"表头：{'、'.join(headers)}\n"
            f"总帧数：{len(frames)}"
        )
        self.info_var.set(info)
        self._set_controls_state(True)
        self._update_display()
        self.status_var.set(f"已加载 {path.name}，共 {len(frames)} 帧二维码。")
        return True

    def _update_display(self) -> None:
        total = len(self.frames)
        if total == 0:
            self.qr_label.configure(image="", text="尚未加载 Excel 文件")
            self.frame_var.set("第 0 / 0 帧")
            return
        self.qr_label.configure(image=self.display_photos[self.current_index], text="")
        self.frame_var.set(f"第 {self.current_index + 1} / {total} 帧")

    def show_first(self) -> None:
        if not self.frames:
            return
        self.current_index = 0
        self._update_display()

    def show_prev(self) -> None:
        if not self.frames:
            return
        if self.current_index > 0:
            self.current_index -= 1
        self._update_display()

    def show_next(self) -> None:
        if not self.frames:
            return
        if self.current_index < len(self.frames) - 1:
            self.current_index += 1
        self._update_display()

    def toggle_play(self) -> None:
        if not self.frames:
            return
        if self.playing:
            self.stop_playback()
        else:
            self.playing = True
            self.play_button.configure(text="暂停")
            self._schedule_next()

    def _schedule_next(self) -> None:
        self._after_id = self.root.after(PLAY_INTERVAL_MS, self._tick)

    def _tick(self) -> None:
        self._after_id = None
        if not self.playing or not self.frames:
            return
        self.current_index = (self.current_index + 1) % len(self.frames)
        self._update_display()
        self._schedule_next()

    def stop_playback(self) -> None:
        self.playing = False
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                self._after_id = None
            self._after_id = None
        if hasattr(self, "play_button"):
            self.play_button.configure(text="播放")

    def export_all(self) -> None:
        if not self.frames:
            return
        directory = filedialog.askdirectory(parent=self.root, title="选择导出基础目录")
        if not directory:
            self.status_var.set("已取消导出。")
            return
        try:
            target, count = export_frames(self.frames, directory)
        except QrTransferError as exc:
            self._show_error("导出失败", exc.message)
            self.status_var.set(f"导出失败：{exc.message}")
            return
        except Exception:
            message = "导出二维码图片时发生未预期的错误。"
            self._show_error("导出失败", message)
            self.status_var.set(f"导出失败：{message}")
            return
        message = f"已导出 {count} 张二维码图片到：{target}"
        self.status_var.set(message)
        messagebox.showinfo("导出完成", message, parent=self.root)

    def _show_error(self, title: str, message: str) -> None:
        messagebox.showerror(title, message, parent=self.root)

    def _on_close(self) -> None:
        self.stop_playback()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    Client1App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
