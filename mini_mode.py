"""
迷你模式模块 v7
- 168x54 无边框置顶小窗口 (Canvas 自绘: 圆角边框 + 阶段色竖条 + 文字标签)
- 鼠标拖动移动位置 / 双击恢复主窗口 / 右键菜单操作
"""
import tkinter as tk
from theme import Theme
from timer_engine import Phase

FONT = "Segoe UI"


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
        self.win.configure(bg=Theme.card_border)

        # 初始位置：屏幕右上角
        sw = self.win.winfo_screenwidth()
        self.win.geometry(f"168x54+{sw - 188}+20")

        self.canvas = tk.Canvas(self.win, width=168, height=54,
                                bg=Theme.card_border, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)

        # 拖动绑定
        for widget in (self.win, self.canvas):
            widget.bind("<ButtonPress-1>", self._on_drag_start)
            widget.bind("<B1-Motion>", self._on_drag_motion)
            widget.bind("<Double-Button-1>", lambda e: self.hide())
            widget.bind("<ButtonPress-3>", self._on_right_click)

        self._phase_text = ""
        self._phase_color = Theme.fg
        self._time_text = "25:00"
        self._draw()

    def _draw(self):
        T = Theme
        c = self.canvas
        c.delete("all")
        w, h = 168, 54
        # 圆角卡片底
        from rounded_widgets import round_rect
        round_rect(c, 0.5, 0.5, w - 0.5, h - 0.5, 12,
                   fill=T.card, outline=T.card_border)
        # 左侧阶段色竖条
        color = self._phase_color
        round_rect(c, 7, 12, 11, h - 12, 2, fill=color, outline="")
        # 阶段文字标签
        c.create_text(20, h / 2 - 9, text=self._phase_text, anchor="w",
                      font=(FONT, 8, "bold"), fill=color)
        # 剩余时间
        c.create_text(20, h / 2 + 8, text=self._time_text, anchor="w",
                      font=("Consolas", 15, "bold"), fill=T.fg)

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

        T = Theme
        mm = remaining // 60
        ss = remaining % 60
        self._time_text = f"{mm:02d}:{ss:02d}"

        if phase == Phase.FOCUS:
            self._phase_text, self._phase_color = "专注中", T.pomo
        elif phase in (Phase.SHORT_REST, Phase.LONG_REST):
            self._phase_text, self._phase_color = "休息中", T.brk
        elif phase == Phase.PAUSED:
            self._phase_text, self._phase_color = "已暂停", T.PAUSE
        elif phase == Phase.ALERTING:
            self._phase_text, self._phase_color = "时间到", T.warn
        else:
            self._phase_text, self._phase_color = "待开始", T.subtle

        self._draw()

    def _on_drag_start(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag_motion(self, event):
        if self.win and self.win.winfo_exists():
            x = self.win.winfo_x() + event.x - self._drag_x
            y = self.win.winfo_y() + event.y - self._drag_y
            self.win.geometry(f"+{x}+{y}")

    def _on_right_click(self, event):
        T = Theme
        menu = tk.Menu(self.win, tearoff=0, bg=T.card, fg=T.fg,
                       borderwidth=0, activebackground=T.btn_active,
                       activeforeground=T.fg)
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
