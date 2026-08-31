"""
迷你模式模块 v5
- 140x50 无边框置顶小窗口
- 只显示阶段图标 + 剩余时间
- 鼠标拖动移动位置
- 双击恢复主窗口
- 右键菜单操作
"""
import tkinter as tk
from theme import Theme
from timer_engine import Phase


class MiniMode:
    def __init__(self, app):
        self.app = app
        self.win = None
        self._drag_x = 0
        self._drag_y = 0

    def show(self):
        if self.win and self.win.winfo_exists():
            self.win.lift()
            return

        self.win = tk.Toplevel(self.app.root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg=Theme.BG_CARD)

        # 初始位置：屏幕右上角
        sw = self.win.winfo_screenwidth()
        self.win.geometry(f"150x50+{sw - 170}+20")

        # 内容
        self.icon_label = tk.Label(self.win, text="🎯", font=("Segoe UI", 14),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
        self.icon_label.pack(side="left", padx=(8, 4))

        self.time_label = tk.Label(self.win, text="25:00", font=("Segoe UI", 16, "bold"),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
        self.time_label.pack(side="left", padx=(0, 8))

        # 拖动绑定
        for widget in [self.win, self.icon_label, self.time_label]:
            widget.bind("<ButtonPress-1>", self._on_drag_start)
            widget.bind("<B1-Motion>", self._on_drag_motion)
            widget.bind("<Double-Button-1>", lambda e: self.hide())
            widget.bind("<ButtonPress-3>", self._on_right_click)

    def hide(self):
        if self.win and self.win.winfo_exists():
            self.win.destroy()
            self.win = None
        self.app.root.deiconify()
        self.app.root.lift()

    def update_display(self, remaining, phase):
        """更新迷你窗口显示"""
        if not self.win or not self.win.winfo_exists():
            return

        mm = remaining // 60
        ss = remaining % 60

        if phase == Phase.FOCUS:
            icon = "🎯"
            color = Theme.ACCENT_FOCUS
        elif phase in (Phase.SHORT_REST, Phase.LONG_REST):
            icon = "☕"
            color = Theme.ACCENT_REST
        elif phase == Phase.PAUSED:
            icon = "⏸"
            color = Theme.ACCENT_PAUSE
        elif phase == Phase.ALERTING:
            icon = "⏰"
            color = Theme.ACCENT_ALERT
        else:
            icon = "🎯"
            color = Theme.TEXT_BRIGHT

        self.icon_label.config(text=icon)
        self.time_label.config(text=f"{mm:02d}:{ss:02d}", fg=color)
        self.win.configure(bg=Theme.BG_CARD)

    def _on_drag_start(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag_motion(self, event):
        if self.win and self.win.winfo_exists():
            x = self.win.winfo_x() + event.x - self._drag_x
            y = self.win.winfo_y() + event.y - self._drag_y
            self.win.geometry(f"+{x}+{y}")

    def _on_right_click(self, event):
        menu = tk.Menu(self.win, tearoff=0, bg=Theme.BG_CARD, fg=Theme.TEXT,
                       borderwidth=0, activebackground=Theme.ACCENT,
                       activeforeground="white")
        engine = self.app.engine
        if engine.phase.value == "idle":
            menu.add_command(label="开始专注", command=self.app._toggle_start)
        elif engine.is_alerting:
            menu.add_command(label="确认继续", command=self.app._on_alert_confirm)
        else:
            menu.add_command(label="暂停/继续", command=self.app._toggle_start)
            menu.add_command(label="跳过", command=self.app._skip)
            menu.add_command(label="停止", command=self.app._stop)
        menu.add_separator()
        menu.add_command(label="返回主窗口", command=self.hide)
        menu.tk_popup(event.x_root, event.y_root)
