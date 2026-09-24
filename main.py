"""
StudyOnTime - 专注时间提醒助手 v7
主程序入口 + GUI 界面

v7 界面重构:
  - 全新双主题 (Midnight Ink / Cloud Paper), 显式 _refresh_theme 原地换肤
  - 主界面重构: 图标标题栏 / 任务卡 / 计时主卡(阶段 pill + 渐变圆环) /
    计划 chips / 底部统计栏
  - 矢量图标替代 emoji (IconButton / draw_icon)
  - 原生控件替换: OptionMenu→DropdownButton, Checkbutton→ToggleSwitch,
    Spinbox→NumberStepper, tk.Button→RoundedButton
  - 空闲时圆环只显示轨道(不再误显示满弧), 删除时间文字呼吸动画
  - 快捷键: Space 开始/暂停, S 停止, K 跳过, M 迷你模式, T 切主题
  - DPI 感知 (高分屏清晰)

历史功能: 基于时间戳的精准计时 / 任务意图标签 / 统计图表 / 系统托盘 /
环境音 / 迷你模式 / 崩溃恢复 / 开机自启
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
import os
import time
import winreg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from theme import Theme, set_theme, mix, lighten, darken
from icon_loader import get_photo, icon_path
from rounded_widgets import attach_tooltip
from rounded_widgets import (RoundedFrame, RoundedButton, IconButton,
                             ToggleSwitch, NumberStepper, DropdownButton,
                             draw_icon, round_rect)
from window_effects import apply_rounded
from config import Config
from timer_engine import TimerEngine, Phase, STATUS_FILE
from notifier import Notifier
from stats import Stats
from visual_effects import VisualEffect
from stats_view import StatsView
from ambient_sound import AmbientPlayer, ensure_ambient_sounds, list_ambient_sounds
from system_tray import SystemTray
from mini_mode import MiniMode

APP_NAME = "StudyOnTime"
AUTO_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

FONT = "Segoe UI"


class StudyOnTimeApp:
    def __init__(self, root):
        self.root = root
        self.config = Config()
        self.stats = Stats()
        self.notifier = Notifier(self.config)
        self.ambient = AmbientPlayer()
        self.engine = TimerEngine(
            self.config,
            on_tick=self._on_tick,
            on_phase_change=self._on_phase_change,
            on_complete=self._on_complete,
            on_phase_end=self._on_phase_end,
        )
        self.alert_popup = None
        self._minimized = False
        self.visual = VisualEffect(self)
        self.notifier.set_visual_effect(self.visual)
        self.tray = SystemTray(self)
        self.mini = MiniMode(self)
        self.stats_view = None
        self._in_tray = False
        self._last_dots = 0

        set_theme(self.config.get("dark_theme", False))

        self._setup_window()
        self._build_ui()
        self._bind_hotkeys()
        self._update_display_idle()

        # 检查崩溃恢复
        self._check_recovery()

    # ─────────── 窗口设置 ───────────
    def _setup_window(self):
        self.root.title("StudyOnTime 专注时间助手")
        self._set_window_icon(self.root)
        self.root.geometry("520x760")
        self.root.minsize(500, 720)
        self.root.configure(bg=Theme.bg)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # 无边框窗口: 去系统标题栏, 用自绘头部(见 _build_header)
        # 先 withdraw → overrideredirect → deiconify, 确保任务栏图标保留
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.after(0, self.root.deiconify)
        # overrideredirect 会让 Tk 加 WS_EX_TOOLWINDOW(任务栏不显示图标),
        # map 之后强制改成 WS_EX_APPWINDOW 恢复任务栏图标
        self.root.after(30, self._fix_taskbar_style)

        # 窗口圆角（Win11 DWM 原生 / Win10 区域裁剪回退）
        def _apply_corner():
            mode = apply_rounded(self.root, radius=14)
            print(f"[窗口圆角] 模式: {mode}")
        self.root.after(50, _apply_corner)

    # ─────────── 主题注册工具 ───────────
    def _reg(self, widget, role=None, on_card=False):
        """注册需要跟随主题换肤的普通 tk 控件。
        role: 文字色角色 (fg/subtle/accent/pomo/brk/warn), None=不改文字色
        on_card: True=背景用卡片色, False=背景用页面底色"""
        lst = self._card_items if on_card else self._page_items
        lst.append((widget, role))
        return widget

    @staticmethod
    def _static_icon(parent, name, size, color, bg=None):
        """只读矢量图标 (小 Canvas)"""
        try:
            cbg = bg or parent["bg"]
        except (tk.TclError, TypeError, KeyError):
            cbg = Theme.bg
        c = tk.Canvas(parent, width=size, height=size, bg=cbg,
                      highlightthickness=0, bd=0)
        draw_icon(c, name, size / 2, size / 2, size * 0.62, color, bg=cbg)
        return c

    # ─────────── UI 构建 ───────────
    def _build_ui(self):
        T = Theme
        self._page_items = []   # [(widget, fg_role)] 页面底色上的控件
        self._card_items = []   # [(widget, fg_role)] 卡片底色上的控件
        self._chips = {}        # 计划名 -> RoundedButton

        self._build_header()
        self._build_task_card()
        self._build_timer_card()
        self._build_plan_chips()
        self._build_stats_bar()
        self._setup_styles()

    # ---- 标题栏 ----
    def _build_header(self):
        T = Theme
        header = tk.Frame(self.root, bg=T.bg)
        header.pack(fill="x", padx=20, pady=(14, 8))
        self._reg(header)

        # 无边框窗口: 头部即标题栏 —— 绑定拖动
        self._make_draggable(header)
        for w in header.winfo_children():
            pass  # 子控件单独绑(见下)

        logo = tk.Label(header, bg=T.bg, bd=0)
        photo = get_photo(32, master=header)
        if photo:
            logo.configure(image=photo, width=32, height=32)
            logo.image = photo
        else:
            dot = tk.Canvas(header, width=12, height=12, bg=T.bg,
                            highlightthickness=0, bd=0)
            dot.create_oval(1, 1, 11, 11, fill=T.accent, outline="")
            logo = dot
        logo.pack(side="left", pady=(2, 0))
        self._reg(logo)
        self._logo_dot = logo

        self._reg(tk.Label(header, text="StudyOnTime", font=(FONT, 15, "bold"),
                           bg=T.bg, fg=T.fg), "fg").pack(side="left", padx=(8, 6))

        btns = tk.Frame(header, bg=T.bg)
        btns.pack(side="right")
        self._reg(btns)

        # 无边框窗口控制钮: 关闭 / 最小化在最右(视觉从右往左:
        # 关闭 | 最小化 ‖ 设置 | 迷你 | 统计 | 主题)
        self.close_btn = IconButton(btns, "close", command=self._on_close,
                                    size=34, icon_size=14,
                                    fg=T.subtle, hover_bg="#e5484d", hover_fg="#ffffff",
                                    tooltip="关闭")
        self.close_btn.pack(side="right", padx=(2, 0))
        self.mini_btn = IconButton(btns, "minimize", command=self._minimize_window,
                                   size=34, icon_size=14,
                                   fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                                   tooltip="最小化")
        self.mini_btn.pack(side="right", padx=2)
        self._ctrl_btns = (self.close_btn, self.mini_btn)

        dark = self.config.get("dark_theme", False)
        self.gear_btn = IconButton(btns, "gear", command=self._open_settings,
                                   fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                                   tooltip="设置")
        self.gear_btn.pack(side="right", padx=2)
        self.pip_btn = IconButton(btns, "pip", command=self._enter_mini_mode,
                                  fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                                  tooltip="迷你模式")
        self.pip_btn.pack(side="right", padx=2)
        self.stats_btn = IconButton(btns, "chart", command=self._open_stats,
                                    fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                                    tooltip="专注统计")
        self.stats_btn.pack(side="right", padx=2)
        self.theme_btn = IconButton(btns, "sun" if dark else "moon",
                                    command=self._toggle_theme,
                                    fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                                    tooltip="深色/浅色主题")
        self.theme_btn.pack(side="right", padx=2)
        self._header_icon_btns = [self.theme_btn, self.stats_btn,
                                  self.pip_btn, self.gear_btn,
                                  self.mini_btn, self.close_btn]

        # 拖动: logo / 标题文字也作为拖动热区(按钮除外)
        self._make_draggable(self._logo_dot)
        for w in header.winfo_children():
            if isinstance(w, tk.Label):
                self._make_draggable(w)

    # ---- 任务输入卡 ----
    def _build_task_card(self):
        T = Theme
        self.task_frame = RoundedFrame(self.root, bg=T.card, outline=T.card_border,
                                       radius=12, padx=2, pady=2)
        self.task_frame.pack(fill="x", padx=20, pady=(0, 8))

        self._task_icon = self._static_icon(self.task_frame.inner, "edit", 22, T.subtle)
        self._task_icon.pack(side="left", padx=(12, 6))

        self.task_var = tk.StringVar()
        self.task_entry = tk.Entry(self.task_frame.inner, textvariable=self.task_var,
                                   font=(FONT, 10), bg=T.card, fg=T.fg,
                                   bd=0, insertbackground=T.fg, relief="flat")
        self.task_entry.pack(side="left", fill="x", expand=True, ipady=6,
                             padx=(0, 12))
        self._set_task_placeholder()
        self.task_entry.bind("<FocusIn>", self._on_task_focus_in)
        self.task_entry.bind("<FocusOut>", self._on_task_focus_out)

    # ---- 计时主卡 ----
    def _build_timer_card(self):
        T = Theme
        self.card = RoundedFrame(self.root, bg=T.card, outline=T.card_border,
                                 radius=18, anchor="center")
        self.card.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        inner = self.card.inner

        # 阶段 pill + 轮次
        top_row = tk.Frame(inner, bg=T.card)
        top_row.pack(fill="x", padx=16, pady=(14, 0))
        self._reg(top_row, on_card=True)

        self._pill_canvas = tk.Canvas(top_row, width=110, height=24, bg=T.card,
                                      highlightthickness=0, bd=0)
        self._pill_canvas.pack(side="left")
        self._reg(self._pill_canvas, on_card=True)

        self.cycle_label = tk.Label(top_row, text="", font=(FONT, 9),
                                    bg=T.card, fg=T.subtle)
        self.cycle_label.pack(side="right")
        self._reg(self.cycle_label, "subtle", on_card=True)

        # 圆环
        ring_size = 250
        self._ring_size = ring_size
        self._ring_canvas = tk.Canvas(inner, width=ring_size, height=ring_size,
                                      bg=T.card, highlightthickness=0, bd=0)
        self._ring_canvas.pack(pady=(6, 0))
        self._reg(self._ring_canvas, on_card=True)

        # 会话进度点 (Canvas 小圆点)
        self.dots_canvas = tk.Canvas(inner, width=10, height=14, bg=T.card,
                                     highlightthickness=0, bd=0)
        self.dots_canvas.pack(pady=(2, 2))
        self._reg(self.dots_canvas, on_card=True)

        # 控制行: 回退 | 主按钮 | 跳过 | 停止
        ctl = tk.Frame(inner, bg=T.card)
        ctl.pack(pady=(4, 16))
        self._reg(ctl, on_card=True)

        self.rewind_btn = IconButton(ctl, "rewind", command=self._rewind, size=36,
                                     icon_size=17, fg=T.subtle,
                                     hover_bg=T.btn_active, hover_fg=T.fg,
                                     tooltip="回退5分钟")
        self.rewind_btn.pack(side="left", padx=(0, 12), pady=18)

        btn_size = 72
        self._main_btn_size = btn_size
        self._main_btn_canvas = tk.Canvas(ctl, width=btn_size, height=btn_size,
                                          bg=T.card, highlightthickness=0, bd=0,
                                          cursor="hand2")
        self._main_btn_canvas.pack(side="left")
        self._reg(self._main_btn_canvas, on_card=True)
        self._main_btn_icon = "play"
        self._main_btn_canvas.bind("<Button-1>", lambda e: self._toggle_start())
        self._main_btn_canvas.bind("<Enter>", lambda e: self._draw_main_btn(hover=True))
        self._main_btn_canvas.bind("<Leave>", lambda e: self._draw_main_btn(hover=False))
        self._main_btn_tip = attach_tooltip(self._main_btn_canvas, "开始专注")

        self.skip_btn = IconButton(ctl, "skip", command=self._skip, size=36,
                                   icon_size=17, fg=T.subtle,
                                   hover_bg=T.btn_active, hover_fg=T.fg,
                                     tooltip="跳过当前阶段")
        self.skip_btn.pack(side="left", padx=(12, 0), pady=18)

        self.stop_btn = IconButton(ctl, "stop", command=self._stop, size=36,
                                   icon_size=17, fg=T.subtle,
                                   hover_bg=T.btn_active, hover_fg=T.fg,
                                     tooltip="停止本次专注")
        self.stop_btn.pack(side="left", padx=(12, 0), pady=18)
        self._card_icon_btns = [self.rewind_btn, self.skip_btn, self.stop_btn]

    # ---- 计划 chips ----
    def _build_plan_chips(self):
        T = Theme
        row = tk.Frame(self.root, bg=T.bg)
        row.pack(fill="x", padx=20, pady=(0, 8))
        self._reg(row)
        self._chips_row = row
        self._rebuild_plan_chips()

    def _rebuild_plan_chips(self):
        """重建计划 chips (计划在设置里增删后调用)"""
        for w in self._chips_row.winfo_children():
            w.destroy()
        self._chips.clear()
        T = Theme
        for p in self.config.plans:
            name = p["name"]
            chip = RoundedButton(self._chips_row, text=name, font=(FONT, 9),
                                 bg=T.card, fg=T.fg, hover=T.btn_active,
                                 outline=T.card_border, radius=12,
                                 padx=12, pady=5,
                                 command=lambda n=name: self._on_plan_chip(n))
            chip.pack(side="left", padx=(0, 6))
            self._chips[name] = chip
        self._refresh_plan_chips()

    def _refresh_plan_chips(self):
        """按当前配置高亮匹配的计划 chip"""
        T = Theme
        active = self._match_active_plan()
        for name, chip in self._chips.items():
            if name == active:
                chip.set_colors(bg=T.accent_tint, fg=T.accent,
                                hover=T.accent_tint, outline=T.accent)
            else:
                chip.set_colors(bg=T.card, fg=T.fg, hover=T.btn_active,
                                outline=T.card_border)

    def _match_active_plan(self):
        keys = ("focus_time", "short_rest", "long_rest",
                "long_rest_interval", "total_cycles")
        for p in self.config.plans:
            if all(self.config.get(k) == p.get(k) for k in keys):
                return p["name"]
        return None

    def _on_plan_chip(self, name):
        plan = self.config.get_plan(name)
        if plan:
            self._apply_plan_to_config(plan)
            self._refresh_plan_chips()
            if not self.engine.is_running:
                self._update_display_idle()

    # ---- 底部统计栏 ----
    def _build_stats_bar(self):
        T = Theme
        bar = RoundedFrame(self.root, bg=T.card, outline=T.card_border, radius=14,
                           padx=2, pady=2)
        bar.pack(fill="x", padx=20, pady=(0, 14))
        self.stats_bar = bar
        inner = bar.inner

        # 左侧: 火焰 + 连续打卡 | 今日统计 (点击打开统计窗口)
        left = tk.Frame(inner, bg=T.card, cursor="hand2")
        left.pack(side="left", padx=(12, 0), pady=8)
        self._reg(left, on_card=True)

        self._flame_icon = self._static_icon(left, "flame", 20, T.pomo)
        self._flame_icon.pack(side="left")

        self.stat_streak = tk.Label(left, text="", font=(FONT, 10, "bold"),
                                    bg=T.card, fg=T.fg, cursor="hand2")
        self.stat_streak.pack(side="left", padx=(4, 10))
        self._reg(self.stat_streak, "fg", on_card=True)

        self.stat_today = tk.Label(left, text="", font=(FONT, 9),
                                   bg=T.card, fg=T.subtle, cursor="hand2")
        self.stat_today.pack(side="left")
        self._reg(self.stat_today, "subtle", on_card=True)

        for w in (left, self._flame_icon, self.stat_streak, self.stat_today):
            w.bind("<Button-1>", lambda e: self._open_stats())

        # 右侧: 环境音下拉
        music_icon = self._static_icon(inner, "music", 20, T.subtle)
        music_icon.pack(side="left", padx=(0, 2))
        self._music_icon = music_icon

        ambient_choices = ["关闭"] + [name for _, name in list_ambient_sounds()]
        self.ambient_dropdown = DropdownButton(
            inner, ambient_choices, current="关闭",
            command=self._on_ambient_change, theme=Theme, font=(FONT, 9))
        self.ambient_dropdown.pack(side="right", padx=(0, 10), pady=6)

        self._refresh_stats()

    def _setup_styles(self):
        T = Theme
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Custom.Horizontal.TProgressbar", thickness=6,
                        troughcolor=T.grid, background=T.accent,
                        bordercolor=T.card, lightcolor=T.accent, darkcolor=T.accent)
        style.configure("Treeview", background=T.card, foreground=T.fg,
                        fieldbackground=T.card, borderwidth=0)
        style.configure("Treeview.Heading", background=T.btn,
                        foreground=T.fg, borderwidth=0)
        style.map("Treeview", background=[("selected", T.accent)])

    # ─────────── 窗口图标 ───────────
    def _set_window_icon(self, win):
        """给 Toplevel/主窗 设置应用图标（任务栏/Alt-Tab/标题栏）"""
        try:
            photo = get_photo(256, master=win)
            if photo:
                win.iconphoto(True, photo)   # True=后续窗口默认继承
        except Exception:
            pass
        # Windows 下再设 iconbitmap (ICO 原生, 任务栏/进程管理器最稳)
        try:
            import os
            ico = icon_path("StudyOnTime.ico")
            if os.path.exists(ico):
                win.iconbitmap(ico)
        except Exception:
            pass

    # ─────────── 无边框窗口 ───────────
    def _fix_taskbar_style(self):
        """overrideredirect 窗口默认被加 WS_EX_TOOLWINDOW(不进任务栏),
        改为 WS_EX_APPWINDOW 恢复任务栏图标显示"""
        try:
            import ctypes
            from ctypes import wintypes
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            if not hwnd:
                return
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            # 触发任务栏刷新
            user32.ShowWindow(hwnd, 0)   # SW_HIDE
            user32.ShowWindow(hwnd, 8)   # SW_SHOWNA
        except Exception:
            pass

    # ─────────── 无边框窗口 ───────────
    def _make_draggable(self, widget):
        """无边框窗口拖动: 在控件上按住左键拖动整个窗口"""
        widget.bind("<ButtonPress-1>", self._on_drag_start, add="+")
        widget.bind("<B1-Motion>", self._on_drag_motion, add="+")

    def _on_drag_start(self, event):
        self._drag_x = event.x
        self._drag_y = event.y

    def _on_drag_motion(self, event):
        dx = event.x - self._drag_x
        dy = event.y - self._drag_y
        x = self.root.winfo_x() + dx
        y = self.root.winfo_y() + dy
        self.root.geometry(f"+{x}+{y}")

    def _minimize_window(self):
        """无边框窗口的最小化: withdraw + 托盘仍在, 任务栏点 exe/托盘恢复"""
        self.root.withdraw()
        self._minimized = True

    def restore_from_taskbar(self):
        self.root.deiconify()
        self._minimized = False

    # ─────────── 主题切换 ───────────
    def _toggle_theme(self):
        dark = not self.config.get("dark_theme", False)
        self.config.set("dark_theme", dark)
        set_theme(dark)
        self._refresh_theme()
        # 已打开的设置/统计窗口同步刷新表格颜色
        sw_obj = getattr(self, "settings_win", None)
        if sw_obj and sw_obj.win.winfo_exists():
            sw_obj.refresh_theme()
        stat_ref = getattr(self, "stats_win_ref", None)
        if stat_ref and stat_ref.winfo_exists():
            sv = getattr(stat_ref, "_stats_view", None)
            if sv:
                sv.refresh_theme()

    def _refresh_theme(self):
        """显式原地换肤: 重设所有已注册控件颜色并重绘自绘组件"""
        T = Theme
        self.root.configure(bg=T.bg)
        for w, role in self._page_items:
            try:
                w.configure(bg=T.bg)
                if role:
                    w.configure(fg=getattr(T, role))
            except tk.TclError:
                pass
        for w, role in self._card_items:
            try:
                w.configure(bg=T.card)
                if role:
                    w.configure(fg=getattr(T, role))
            except tk.TclError:
                pass

        # 圆角卡片
        for rf in (self.task_frame, self.card, self.stats_bar):
            rf.set_colors(bg=T.card, outline=T.card_border, container_bg=T.bg)

        # 图标按钮
        for b in self._header_icon_btns:
            b.set_colors(fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                         container_bg=T.bg)
        for b in self._card_icon_btns:
            b.set_colors(fg=T.subtle, hover_bg=T.btn_active, hover_fg=T.fg,
                         container_bg=T.card)
        self.theme_btn.set_icon("sun" if T.name == "dark" else "moon")

        # 静态图标重绘
        # logo 图标随主题无需变色（PNG 自带渐变）
        self._redraw_static_icon(self._task_icon, "edit", T.subtle)
        self._redraw_static_icon(self._flame_icon, "flame", T.pomo)
        self._redraw_static_icon(self._music_icon, "music", T.subtle)

        # 任务输入框
        self.task_entry.configure(bg=T.card, insertbackground=T.fg)
        cur = self.task_var.get()
        if cur == self._TASK_PLACEHOLDER:
            self.task_entry.configure(fg=T.subtle)
        else:
            self.task_entry.configure(fg=T.fg)

        # 下拉
        self.ambient_dropdown.set_colors(bg=T.btn, fg=T.fg, hover=T.btn_active,
                                         border=T.card_border, container_bg=T.card)

        # chips / ttk 样式
        self._refresh_plan_chips()
        self._setup_styles()

        # 重绘计时区
        if self.engine.phase == Phase.IDLE:
            self._update_display_idle()
        else:
            self._update_phase_display(self.engine.phase, self.engine.cycle,
                                       self.engine.total_cycles)
            self._draw_ring(self.engine.get_progress(),
                            self._ring_color(self.engine.phase))
            self._draw_main_btn()

    @staticmethod
    def _redraw_static_icon(canvas, name, color):
        canvas.delete("all")
        canvas.configure(bg=canvas.master["bg"])
        s = canvas.winfo_reqwidth() or int(canvas.cget("width"))
        draw_icon(canvas, name, s / 2, s / 2, s * 0.62, color,
                  bg=canvas.cget("bg"))

    # ─────────── 任务输入框占位符 ───────────
    _TASK_PLACEHOLDER = "今天要做什么？用 # 加标签"

    def _set_task_placeholder(self):
        self.task_entry.insert(0, self._TASK_PLACEHOLDER)
        self.task_entry.config(fg=Theme.subtle)

    # ─────────── 阶段 pill ───────────
    def _set_phase_pill(self, text, color=None, tint=None):
        """绘制圆角阶段标签: 淡底 + 阶段色文字"""
        T = Theme
        c = self._pill_canvas
        c.delete("all")
        if not text:
            c.configure(width=1)
            return
        import tkinter.font as tkfont
        f = tkfont.Font(font=(FONT, 9, "bold"))
        w = f.measure(text) + 26
        c.configure(width=w, height=24)
        bg = tint if tint else T.btn
        fg = color if color else T.subtle
        round_rect(c, 1, 1, w - 1, 23, 11, fill=bg, outline="")
        c.create_text(w / 2, 12, text=text, font=(FONT, 9, "bold"), fill=fg)

    # ─────────── 圆环进度条 ───────────
    def _draw_ring(self, progress=0.0, color=None, show_arc=True):
        """绘制圆环: 背景轨道 + 渐变弧 + 发光端点 (从顶部顺时针消耗)"""
        T = Theme
        c = self._ring_canvas
        c.delete("ring")   # 只清弧层, 中心文本保留
        size = self._ring_size
        cx = cy = size // 2
        radius = size // 2 - 24
        width = 12

        # 中心文本只创建一次（后续 itemconfig 原地更新, 不被重画抹掉）
        if not getattr(self, "_time_text", None) or not c.find_withtag("center"):
            self._time_text = c.create_text(cx, cy - 12, text="25:00",
                                            font=("Consolas", 40, "bold"),
                                            fill=T.fg, tags=("center",))
            self._endtime_text = c.create_text(cx, cy + 40, text="",
                                               font=(FONT, 9), fill=T.subtle,
                                               tags=("center",))
            self._overtime_text = c.create_text(cx, cy + 62, text="",
                                                font=(FONT, 9, "bold"), fill=T.warn,
                                                tags=("center",))

        # 背景轨道
        c.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                      outline=T.grid, width=width, tags=("ring",))

        remaining_ratio = max(0.0, min(1.0, 1.0 - progress))
        col = color or T.accent
        if show_arc and remaining_ratio > 0.004:
            # 渐变弧: 分段插值, 从弧尾(暗)到顶部(亮)
            segs = 24
            extent_total = remaining_ratio * 360
            seg_extent = extent_total / segs
            for i in range(segs):
                t = i / (segs - 1)
                seg_color = mix(col, lighten(col, 0.45), t)
                c.create_arc(cx - radius, cy - radius,
                             cx + radius, cy + radius,
                             start=90 - i * seg_extent,
                             extent=-(seg_extent + 1.5),
                             style="arc", outline=seg_color, width=width,
                             tags=("ring",))
            # 发光端点 (消耗边界)
            import math as _m
            end_angle = _m.radians(90 - extent_total)
            ex = cx + radius * _m.cos(end_angle)
            ey = cy - radius * _m.sin(end_angle)
            dot_r = width // 2 + 1
            c.create_oval(ex - dot_r - 3, ey - dot_r - 3,
                          ex + dot_r + 3, ey + dot_r + 3,
                          fill=mix(col, T.card, 0.55), outline="", tags=("ring",))
            c.create_oval(ex - dot_r, ey - dot_r,
                          ex + dot_r, ey + dot_r,
                          fill=lighten(col, 0.2), outline="", tags=("ring",))

    def _ring_color(self, phase):
        T = Theme
        if phase == Phase.FOCUS:
            return T.pomo
        if phase in (Phase.SHORT_REST, Phase.LONG_REST):
            return T.brk
        if phase == Phase.PAUSED:
            return T.PAUSE
        if phase == Phase.ALERTING:
            return T.warn
        return T.grid

    # ─────────── 圆形主按钮 ───────────
    def _draw_main_btn(self, hover=False):
        T = Theme
        c = self._main_btn_canvas
        if not c.winfo_exists():
            return
        c.delete("all")
        s = self._main_btn_size
        cx, cy = s // 2, s // 2
        r = s // 2 - 3
        phase = self.engine.phase
        base = T.brk if phase in (Phase.SHORT_REST, Phase.LONG_REST) else T.pomo
        if hover:
            # 光环
            for i, alpha in enumerate((0.10, 0.18, 0.28)):
                gr = r + 6 - i * 2
                c.create_oval(cx - gr, cy - gr, cx + gr, cy + gr,
                              fill=mix(T.card, lighten(base, 0.35), alpha + 0.25),
                              outline="")
        # 底部暗边 + 主体 + 高光
        c.create_oval(cx - r, cy - r + 3, cx + r, cy + r + 3,
                      fill=darken(base, 0.35), outline="")
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=base, outline="")
        c.create_oval(cx - r * 0.45, cy - r * 0.75,
                      cx + r * 0.45, cy - r * 0.15,
                      fill=mix(base, "#ffffff", 0.22), outline="")
        draw_icon(c, self._main_btn_icon, cx, cy, 26, "#ffffff", wd=3.2, bg=base)

    # ─────────── 会话进度点 ───────────
    def _draw_dots(self, current):
        T = Theme
        self._last_dots = current
        c = self.dots_canvas
        c.delete("all")
        total = min(self.config.get("total_cycles", 8), 16)
        d, gap, big = 8, 6, 11
        w = total * d + (total - 1) * gap + 4
        c.configure(width=w, height=16)
        cy = 8
        running = self.engine.is_running or self.engine.is_paused
        for i in range(total):
            x = 2 + i * (d + gap)
            if i == current and running:
                # 当前轮: 大点 + 光环
                r = big / 2
                ccx = x + d / 2
                c.create_oval(ccx - r - 2, cy - r - 2, ccx + r + 2, cy + r + 2,
                              fill=mix(T.pomo, T.card, 0.7), outline="")
                c.create_oval(ccx - r, cy - r, ccx + r, cy + r,
                              fill=T.pomo, outline="")
            elif i < current:
                c.create_oval(x, cy - d / 2, x + d, cy + d / 2,
                              fill=T.pomo, outline="")
            else:
                c.create_oval(x, cy - d / 2, x + d, cy + d / 2,
                              fill=T.grid, outline="")

    # ─────────── 任务输入框事件 ───────────
    def _on_task_focus_in(self, event):
        if self.task_var.get() == self._TASK_PLACEHOLDER:
            self.task_entry.delete(0, "end")
            self.task_entry.config(fg=Theme.fg)

    def _on_task_focus_out(self, event):
        if not self.task_var.get().strip():
            self._set_task_placeholder()

    def _get_task_info(self):
        """从输入框提取任务名和标签"""
        text = self.task_var.get().strip()
        if not text or text == self._TASK_PLACEHOLDER:
            return "", []
        tags = []
        parts = text.split("#")
        task_name = parts[0].strip()
        for tag_part in parts[1:]:
            tag = tag_part.strip()
            if tag:
                tags.append(tag)
        return task_name, tags

    # ─────────── 快捷键 ───────────
    def _bind_hotkeys(self):
        for key in ("<space>", "s", "S", "k", "K", "m", "M", "t", "T"):
            self.root.bind(key, self._on_hotkey)

    def _on_hotkey(self, e):
        # 输入框聚焦时不拦截
        if self.root.focus_get() is self.task_entry:
            return
        k = e.keysym.lower()
        if k == "space":
            self._toggle_start()
        elif k == "s":
            self._stop()
        elif k == "k":
            self._skip()
        elif k == "m":
            self._enter_mini_mode()
        elif k == "t":
            self._toggle_theme()

    # ─────────── 计时引擎回调 ───────────
    def _on_tick(self, remaining, total, phase):
        self.root.after(0, lambda: self._update_timer(remaining, total, phase))

    def _on_phase_change(self, phase, cycle, total_cycles):
        self.root.after(0, lambda: self._update_phase_display(phase, cycle, total_cycles))

    def _on_phase_end(self, finished_phase, next_phase, cycle, total_cycles):
        self.root.after(0, lambda: self._handle_phase_end(finished_phase, next_phase, cycle, total_cycles))

    def _on_complete(self):
        self.root.after(0, self._handle_complete)

    # ─────────── 阶段结束处理 ───────────
    def _handle_phase_end(self, finished_phase, next_phase, cycle, total_cycles):
        if finished_phase == Phase.FOCUS:
            # 记录完成专注（自然完成=completed）
            elapsed_min = self.engine.get_elapsed_seconds() // 60
            if elapsed_min < 1:
                elapsed_min = self.config.get("focus_time", 25)
            task_name, tags = self._get_task_info()
            self.stats.record_focus(elapsed_min, task_name, tags, completed=True)
            self._refresh_stats()
            self.notifier.notify_focus_end(cycle + 1, total_cycles)
            # 停止环境音
            self.ambient.stop()
            self._show_alert_popup("专注结束", self._focus_end_msg(cycle + 1, total_cycles),
                                   "focus", next_phase)
        else:
            rest_min = self.config.get("long_rest", 15) if finished_phase == Phase.LONG_REST else self.config.get("short_rest", 5)
            self.stats.record_rest(rest_min, "long" if finished_phase == Phase.LONG_REST else "short")
            self._refresh_stats()
            next_cycle = cycle + 1
            self.notifier.notify_rest_end(cycle, total_cycles)
            self._show_alert_popup("休息结束", self._rest_end_msg(next_cycle, total_cycles),
                                   "rest", next_phase)

    def _focus_end_msg(self, cycle, total):
        return f"第 {cycle}/{total} 轮专注完成\n该休息了，站起来活动一下"

    def _rest_end_msg(self, next_cycle, total):
        return f"休息结束\n准备开始第 {next_cycle}/{total} 轮专注"

    # ─────────── 提醒弹窗 ───────────
    def _show_alert_popup(self, title, message, alert_type, next_phase=None):
        if not self.config.get("notify_popup", True):
            return
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()

        T = Theme
        popup = tk.Toplevel(self.root)
        popup.title("提醒")
        popup.configure(bg=T.bg)
        popup.geometry("400x180")
        popup.attributes("-topmost", True)
        self._set_window_icon(popup)
        # 不设置 transient：主窗最小化（迷你模式）时 transient 弹窗会被连带隐藏
        popup.resizable(False, False)

        popup.update_idletasks()
        sw, sh = popup.winfo_screenwidth(), popup.winfo_screenheight()
        popup.geometry(f"+{(sw - 400) // 2}+{(sh - 180) // 2}")
        try:
            apply_rounded(popup, radius=14)
        except Exception:
            pass

        card = RoundedFrame(popup, bg=T.card, outline=T.card_border, radius=16)
        card.pack(fill="both", expand=True, padx=12, pady=12)
        inner = card.inner

        head = tk.Frame(inner, bg=T.card)
        head.pack(fill="x", padx=16, pady=(12, 0))

        color = T.warn if alert_type == "focus" else T.brk
        icon = "coffee" if alert_type == "focus" else "target"
        ic = self._static_icon(head, icon, 26, color)
        ic.pack(side="left")
        tk.Label(head, text=title, font=(FONT, 14, "bold"),
                 bg=T.card, fg=T.fg).pack(side="left", padx=(8, 0))
        IconButton(head, "close", command=self._on_alert_close, size=36,
                   icon_size=16, fg=T.subtle, hover_bg=T.btn_active,
                   hover_fg=T.fg).pack(side="right", padx=(6, 0))

        tk.Label(inner, text=message, font=(FONT, 10),
                 bg=T.card, fg=T.subtle, justify="center").pack(fill="x", pady=(8, 12))

        btn_row = tk.Frame(inner, bg=T.card)
        btn_row.pack(fill="x", pady=(0, 12))

        if alert_type == "focus":
            btn1_text, btn1_color = "开始休息", T.brk
        else:
            btn1_text, btn1_color = "开始专注", T.pomo

        RoundedButton(btn_row, text=btn1_text, font=(FONT, 10, "bold"),
                      bg=btn1_color, fg="#ffffff", hover=lighten(btn1_color, 0.12),
                      radius=10, padx=18, pady=8,
                      command=self._on_alert_confirm).pack(side="left", expand=True, padx=4)
        RoundedButton(btn_row, text="停止铃声", font=(FONT, 10),
                      bg=T.btn, fg=T.fg, hover=T.btn_active,
                      radius=10, padx=14, pady=8,
                      command=self._on_alert_stop_sound,
                      tooltip="停止铃声").pack(side="left", expand=True, padx=4)

        self.alert_popup = popup

    def _on_alert_confirm(self):
        self.notifier.stop_alert()
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None
        self._minimized = False
        if self.engine.is_alerting:
            self.engine.confirm_alert()

    def _on_alert_stop_sound(self):
        self.notifier.stop_alert()

    def _on_alert_close(self):
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None
        self._minimized = False

    # ─────────── 显示更新 ───────────
    def _update_timer(self, remaining, total, phase):
        T = Theme
        color = self._ring_color(phase)
        mm = remaining // 60
        ss = remaining % 60
        if phase == Phase.ALERTING:
            self._ring_canvas.itemconfig(self._time_text,
                                         text=f"+{mm:02d}:{ss:02d}", fill=T.warn)
            self._ring_canvas.itemconfig(self._overtime_text, text="已超时，请确认")
            self._draw_ring(1.0, T.warn)
            self._ring_canvas.itemconfig(self._endtime_text, text="")
        else:
            self._ring_canvas.itemconfig(self._time_text,
                                         text=f"{mm:02d}:{ss:02d}", fill=color)
            self._ring_canvas.itemconfig(self._overtime_text, text="")
            progress = (1 - remaining / total) if total > 0 else 0.0
            self._draw_ring(progress, color)
            # 结束时间提示
            end_dt = self.engine.end_time_dt
            if end_dt and phase in (Phase.FOCUS, Phase.SHORT_REST, Phase.LONG_REST):
                self._ring_canvas.itemconfig(
                    self._endtime_text, text=f"预计 {end_dt.strftime('%H:%M')} 结束")
            else:
                self._ring_canvas.itemconfig(self._endtime_text, text="")

        # 同步迷你模式
        self.mini.update_display(remaining, phase)

        # 同步托盘 tooltip
        if self.tray:
            self.tray.update_tooltip(f"{self.engine.get_phase_label()} {mm:02d}:{ss:02d}")

    def _update_phase_display(self, phase, cycle, total_cycles):
        T = Theme
        if phase == Phase.FOCUS:
            self._set_phase_pill("专注中", T.pomo, T.focus_tint)
            self.cycle_label.config(text=f"第 {cycle} / {total_cycles} 轮")
            self._main_btn_icon = "pause"
            self._main_btn_tip.set_text("暂停")
            self._draw_main_btn()
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self.rewind_btn.config(state="normal")
            self._draw_dots(cycle - 1)
            # 专注开始 → 播放环境音
            self._start_ambient_if_set()

        elif phase in (Phase.SHORT_REST, Phase.LONG_REST):
            label = "短休息" if phase == Phase.SHORT_REST else "长休息"
            self._set_phase_pill(label, T.brk, T.rest_tint)
            self.cycle_label.config(text=f"已完成 {cycle} / {total_cycles} 轮")
            self._main_btn_icon = "pause"
            self._main_btn_tip.set_text("暂停")
            self._draw_main_btn()
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self.rewind_btn.config(state="normal")
            self._draw_dots(cycle)
            # 休息开始 → 停止环境音
            self.ambient.stop()

        elif phase == Phase.PAUSED:
            self._set_phase_pill("已暂停", T.PAUSE, T.warn_tint)
            self._main_btn_icon = "play"
            self._main_btn_tip.set_text("继续")
            self._draw_main_btn()
            self.skip_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.rewind_btn.config(state="disabled")
            self.ambient.stop()

        elif phase == Phase.ALERTING:
            self._set_phase_pill("时间到", T.warn, T.warn_tint)
            self._main_btn_icon = "play"
            self._main_btn_tip.set_text("确认进入休息")
            self._draw_main_btn()
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self.rewind_btn.config(state="disabled")

        elif phase == Phase.IDLE:
            self._update_display_idle()

    def _update_display_idle(self):
        T = Theme
        focus_min = self.config.get("focus_time", 25)
        # 空闲: 只画轨道, 不画弧 (避免误读为"已完成")
        self._draw_ring(0.0, show_arc=False)
        self._ring_canvas.itemconfig(self._time_text,
                                     text=f"{focus_min:02d}:00", fill=T.fg)
        self._set_phase_pill("准备开始")
        self.cycle_label.config(text="")
        self._ring_canvas.itemconfig(self._endtime_text, text="")
        self._ring_canvas.itemconfig(self._overtime_text, text="")
        self._main_btn_icon = "play"
        self._main_btn_tip.set_text("开始专注")
        self._draw_main_btn()
        self.skip_btn.config(state="disabled")
        self.stop_btn.config(state="disabled")
        self.rewind_btn.config(state="disabled")
        self._draw_dots(0)

    def _rewind(self):
        """回退 1 分钟"""
        self.engine.rewind(60)

    # ─────────── 环境音 ───────────
    def _on_ambient_change(self, selection):
        if selection == "关闭":
            self.ambient.stop()
        else:
            # 找到 key
            for key, name in list_ambient_sounds():
                if name == selection:
                    if self.engine.phase == Phase.FOCUS:
                        self.ambient.play(key)
                    # 非专注时只记住选择，专注开始时自动播放
                    break

    def _start_ambient_if_set(self):
        selection = self.ambient_dropdown.get()
        if selection and selection != "关闭":
            for key, name in list_ambient_sounds():
                if name == selection:
                    self.ambient.play(key)
                    break

    # ─────────── 迷你模式 ───────────
    def _enter_mini_mode(self):
        # 无边框窗口不能 iconify(override-redirect 冲突), 用 withdraw
        self.root.withdraw()
        self.mini.show()

    # ─────────── 按钮事件 ───────────
    def _toggle_start(self):
        if self.engine.is_alerting:
            self._on_alert_confirm()
        elif self.engine.is_running and not self.engine.is_paused:
            self.engine.pause()
        elif self.engine.is_paused:
            self.engine.resume()
        else:
            task_name, tags = self._get_task_info()
            self.engine.start(task_name, tags)

    def _skip(self):
        # 跳过时记录 abandoned
        if self.engine.phase == Phase.FOCUS:
            elapsed_min = self.engine.get_elapsed_seconds() // 60
            if elapsed_min > 0:
                task_name, tags = self._get_task_info()
                self.stats.record_focus(elapsed_min, task_name, tags, completed=False)
                self._refresh_stats()
        self.notifier.stop_alert()
        self.ambient.stop()
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.engine.skip()

    def _stop(self):
        if messagebox.askyesno("停止", "确定要停止当前专注计划吗？", parent=self.root):
            # 停止时记录 abandoned
            if self.engine.phase == Phase.FOCUS:
                elapsed_min = self.engine.get_elapsed_seconds() // 60
                if elapsed_min > 0:
                    task_name, tags = self._get_task_info()
                    self.stats.record_focus(elapsed_min, task_name, tags, completed=False)
                    self._refresh_stats()
            self.notifier.stop_alert()
            self.ambient.stop()
            if self.alert_popup and self.alert_popup.winfo_exists():
                self.alert_popup.destroy()
            self.engine.stop()

    def _on_preset_select(self, selection):
        """兼容旧接口: 下拉选择计划 (现由 chips 取代)"""
        plan = self.config.get_plan(selection)
        if plan:
            self._apply_plan_to_config(plan)
            self._refresh_plan_chips()
            if not self.engine.is_running:
                self._update_display_idle()

    def _apply_plan_to_config(self, plan):
        keys = ["focus_time", "short_rest", "long_rest", "long_rest_interval",
                "total_cycles", "sound_focus_end", "sound_rest_end", "sound_complete",
                "continuous_alert", "alert_duration"]
        for k in keys:
            if k in plan:
                self.config.set(k, plan[k])

    # ─────────── 统计 ───────────
    def _refresh_stats(self):
        summary = self.stats.get_today_summary()
        streak = self.stats.get_streak()
        self.stat_streak.config(text=f"连续 {streak} 天")
        self.stat_today.config(
            text=f"今日 {summary['focus_count']} 轮 · {summary['focus_minutes']} 分钟")

    # ─────────── 全部完成 ───────────
    def _handle_complete(self):
        self._refresh_stats()
        self.notifier.notify_all_complete()
        messagebox.showinfo("全部完成",
                            "恭喜！你已完成所有专注计划。\n"
                            f"今日专注 {self.stats.get_today_summary()['focus_minutes']} 分钟，"
                            f"完成 {self.stats.get_today_summary()['focus_count']} 轮。",
                            parent=self.root)

    # ─────────── 统计窗口 ───────────
    def _open_stats(self):
        T = Theme
        win = tk.Toplevel(self.root)
        win.title("专注统计")
        win.geometry("520x640")
        win.configure(bg=T.bg)
        win.attributes("-topmost", True)
        win.grab_set()
        win.transient(self.root)

        stats_view = StatsView(win, self.stats, self.root)
        win._stats_view = stats_view   # 供主题切换时刷新
        self.stats_win_ref = win
        stats_view.frame.pack(fill="both", expand=True, padx=8, pady=(8, 0))

        RoundedButton(win, text="关闭", font=(FONT, 10, "bold"),
                      bg=T.accent, fg="#ffffff", hover=lighten(T.accent, 0.12),
                      radius=10, padx=22, pady=7,
                      command=win.destroy).pack(pady=(6, 12))

    # ─────────── 设置窗口 ───────────
    def _open_settings(self):
        self.settings_win = SettingsWindow(self.root, self.config, self)

    # ─────────── 托盘 ───────────
    def _show_from_tray(self):
        if getattr(self, "_minimized", False):
            self._minimized = False
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._in_tray = False

    def _quit_from_tray(self):
        self.tray.stop()
        self.ambient.stop()
        self.notifier.stop_alert()
        self.engine.stop()
        self.root.after(100, self.root.destroy)

    # ─────────── 崩溃恢复 ───────────
    def _check_recovery(self):
        status = TimerEngine.load_status()
        if not status:
            return
        elapsed = time.time() - status.get("timestamp", 0)
        if elapsed > 3600:
            TimerEngine.clear_status()
            return
        phase_str = status.get("phase", "")
        if phase_str in ("focus", "short", "long"):
            reply = messagebox.askyesno(
                "恢复会话",
                f"检测到上次未完成的专注会话（{phase_str}）\n"
                f"已过去 {int(elapsed)} 秒\n\n"
                "是否恢复？"
            )
            if reply:
                self._recover_session(status)
            else:
                TimerEngine.clear_status()

    def _recover_session(self, status):
        phase_str = status.get("phase", "")
        phase_map = {"focus": Phase.FOCUS, "short": Phase.SHORT_REST, "long": Phase.LONG_REST}
        phase = phase_map.get(phase_str, Phase.FOCUS)
        self.engine.phase = phase
        self.engine.cycle = status.get("cycle", 0)
        self.engine.total_cycles = status.get("total_cycles", 8)
        self.engine.total_seconds = status.get("total_seconds", 1500)
        self.engine._start_time = status.get("start_time", time.time())
        self.engine._end_time = status.get("end_time", time.time() + 1500)
        self.engine._paused_total = status.get("paused_total", 0)
        self.engine.task_name = status.get("task_name", "")
        self.engine.tags = status.get("tags", [])
        self.engine._running = True
        self.engine._paused = False
        now = time.time()
        self.engine.remaining = max(0, int(self.engine._end_time - now))
        if self.engine.remaining <= 0:
            # 已超时，进入 ALERTING
            self.engine._on_phase_end()
        else:
            if self.engine.on_phase_change:
                self.engine.on_phase_change(phase, self.engine.cycle, self.engine.total_cycles)
            self.engine._tick()

    # ─────────── 开机自启 ───────────
    @staticmethod
    def set_auto_start(enabled):
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTO_RUN_KEY, 0, winreg.KEY_SET_VALUE)
            if enabled:
                exe = sys.executable
                script = os.path.abspath(__file__)
                if exe.endswith("python.exe"):
                    val = f'"{exe}" "{script}"'
                else:
                    val = f'"{exe}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, val)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
            return True
        except Exception as e:
            print(f"设置开机自启失败: {e}")
            return False

    @staticmethod
    def is_auto_start():
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTO_RUN_KEY, 0, winreg.KEY_READ)
            winreg.QueryValueEx(key, APP_NAME)
            winreg.CloseKey(key)
            return True
        except FileNotFoundError:
            return False
        except Exception:
            return False

    # ─────────── 关闭 ───────────
    def _on_close(self):
        if self.engine.is_running and not self.engine.is_paused:
            reply = messagebox.askyesnocancel(
                "确认退出", "专注计划正在进行中，确定要退出吗？\n\n"
                "选择「是」退出程序\n选择「否」最小化到系统托盘",
                parent=self.root)
            if reply is None:
                return
            elif reply:
                self.ambient.stop()
                self.notifier.stop_alert()
                self.engine.stop()
                self.tray.stop()
                self.root.destroy()
            else:
                self._minimize_to_tray()
        else:
            self.ambient.stop()
            self.notifier.stop_alert()
            self.tray.stop()
            self.root.destroy()

    def _minimize_to_tray(self):
        self._in_tray = True
        self.root.withdraw()


# ═══════════════════ 设置窗口 ═══════════════════
class SettingsWindow:
    def __init__(self, parent, config, app):
        self.config = config
        self.app = app
        T = Theme
        self.win = tk.Toplevel(parent)
        self.win.title("设置")
        self.win.geometry("540x640")
        self.win.minsize(520, 600)
        self.win.configure(bg=T.bg)
        self.win.attributes("-topmost", True)
        self.win.grab_set()
        self.win.transient(parent)

        self.current_page = tk.StringVar(value="time")
        self._tab_btns = {}
        self._build()

    def _build(self):
        T = Theme
        tk.Label(self.win, text="设置", font=(FONT, 15, "bold"),
                 bg=T.bg, fg=T.fg).pack(pady=(16, 10))

        # 分段选项卡
        tab_frame = tk.Frame(self.win, bg=T.bg)
        tab_frame.pack(pady=(0, 10))

        tabs = [("time", "时间"), ("alert", "提醒"), ("sound", "铃声"),
                ("plans", "计划"), ("general", "通用")]
        for key, label in tabs:
            b = RoundedButton(tab_frame, text=label, font=(FONT, 9),
                              bg=T.bg, fg=T.subtle, hover=T.btn_active,
                              radius=9, padx=14, pady=5,
                              command=lambda k=key: self._switch_page(k))
            b.pack(side="left", padx=2)
            self._tab_btns[key] = b

        self.content = tk.Frame(self.win, bg=T.bg)
        self.content.pack(fill="both", expand=True, padx=24)

        RoundedButton(self.win, text="保存设置", font=(FONT, 11, "bold"),
                      bg=T.accent, fg="#ffffff", hover=lighten(T.accent, 0.12),
                      radius=10, padx=28, pady=8,
                      command=self._save_all).pack(pady=(8, 14))

        self._build_time_page()
        self._build_alert_page()
        self._build_sound_page()
        self._build_plans_page()
        self._build_general_page()
        self._switch_page("time")

    def refresh_theme(self):
        """主题切换时刷新表格行颜色"""
        T = Theme
        self.plans_tree.tag_configure("row", foreground=T.fg)
        style = ttk.Style()
        style.configure("Treeview", background=T.card, foreground=T.fg,
                        fieldbackground=T.card, borderwidth=0)
        style.configure("Treeview.Heading", background=T.btn,
                        foreground=T.fg, borderwidth=0)
        self._refresh_plans_tree()

    def _switch_page(self, key):
        T = Theme
        self.current_page.set(key)
        for k, btn in self._tab_btns.items():
            if k == key:
                btn.set_colors(bg=T.card, fg=T.fg, hover=T.card,
                               outline=T.card_border)
            else:
                btn.set_colors(bg=T.bg, fg=T.subtle, hover=T.btn_active,
                               outline="")
        pages = {"time": self.page_time, "alert": self.page_alert,
                 "sound": self.page_sound, "plans": self.page_plans,
                 "general": self.page_general}
        for k, page in pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()

    # ---- 行容器工具 ----
    def _row(self, parent, label_text):
        T = Theme
        row = tk.Frame(parent, bg=T.bg)
        row.pack(fill="x", pady=4)
        tk.Label(row, text=label_text, font=(FONT, 9),
                 bg=T.bg, fg=T.fg).pack(side="left")
        return row

    def _stepper(self, parent, label_text, var, min_val, max_val):
        T = Theme
        row = self._row(parent, label_text)
        st = NumberStepper(row, var, min_val, max_val, bg=T.bg,
                           btn_bg=T.btn, btn_hover=T.btn_active, fg=T.fg)
        st.pack(side="right")
        return st

    def _switch(self, parent, label_text, initial, command=None):
        T = Theme
        row = self._row(parent, label_text)
        sw = ToggleSwitch(row, initial=initial, command=command,
                          on_color=T.accent, off_color=T.btn_active)
        sw.pack(side="right")
        return sw

    def _section(self, parent, text):
        T = Theme
        tk.Label(parent, text=text, font=(FONT, 11, "bold"),
                 bg=T.bg, fg=T.fg).pack(anchor="w", pady=(4, 6))

    # ---- 时间页 ----
    def _build_time_page(self):
        page = tk.Frame(self.content, bg=Theme.bg)
        self.page_time = page
        self._section(page, "时间设置（分钟）")

        self.focus_var = tk.IntVar(value=self.config.get("focus_time", 25))
        self.short_var = tk.IntVar(value=self.config.get("short_rest", 5))
        self.long_var = tk.IntVar(value=self.config.get("long_rest", 15))
        self.interval_var = tk.IntVar(value=self.config.get("long_rest_interval", 4))
        self.cycles_var = tk.IntVar(value=self.config.get("total_cycles", 8))

        self._stepper(page, "专注时间", self.focus_var, 1, 120)
        self._stepper(page, "短休息", self.short_var, 1, 60)
        self._stepper(page, "长休息", self.long_var, 1, 60)
        self._stepper(page, "长休息间隔轮数", self.interval_var, 1, 20)
        self._stepper(page, "总轮数", self.cycles_var, 1, 30)

    # ---- 提醒页 ----
    def _build_alert_page(self):
        page = tk.Frame(self.content, bg=Theme.bg)
        self.page_alert = page
        self._section(page, "提醒方式")

        self.sw_sound = self._switch(page, "声音提醒",
                                     self.config.get("sound_enabled", True))
        self.sw_popup = self._switch(page, "弹窗提醒",
                                     self.config.get("notify_popup", True))
        self.sw_continuous = self._switch(page, "连续铃声提醒",
                                          self.config.get("continuous_alert", True))

        self.alert_dur_var = tk.IntVar(value=self.config.get("alert_duration", 15))
        self._stepper(page, "连续铃声持续秒数", self.alert_dur_var, 3, 120)

        self.alert_interval_var = tk.IntVar(value=self.config.get("alert_interval", 2))
        self._stepper(page, "铃声间隔秒数", self.alert_interval_var, 1, 10)

    # ---- 铃声页 ----
    def _build_sound_page(self):
        T = Theme
        page = tk.Frame(self.content, bg=T.bg)
        self.page_sound = page
        self._section(page, "铃声设置")

        self.sound_selectors_frame = tk.Frame(page, bg=T.bg)
        self.sound_selectors_frame.pack(fill="x")
        self._rebuild_sound_selectors()

        tk.Label(page, text="自定义音乐文件（支持 WAV/MP3/WMA/MID，导入后可在上方选择）",
                 font=(FONT, 8), bg=T.bg, fg=T.subtle,
                 justify="left", wraplength=460).pack(anchor="w", pady=(10, 4))

        RoundedButton(page, text="导入音乐文件", font=(FONT, 9),
                      bg=T.btn, fg=T.fg, hover=T.btn_active, outline=T.card_border,
                      radius=9, padx=12, pady=5,
                      command=self._import_music).pack(anchor="w", pady=(0, 6))

        self.music_listbox = tk.Listbox(page, font=(FONT, 9), bg=T.card, fg=T.fg,
                                        bd=0, height=4, selectbackground=T.accent,
                                        selectforeground="white",
                                        highlightthickness=1,
                                        highlightcolor=T.card_border,
                                        highlightbackground=T.card_border)
        self.music_listbox.pack(fill="x", pady=(0, 6))
        self._refresh_music_list()

        btn_row = tk.Frame(page, bg=T.bg)
        btn_row.pack(fill="x")
        for text, cmd in (("试听", self._preview_music),
                          ("停止", self._stop_preview),
                          ("删除", self._delete_music)):
            RoundedButton(btn_row, text=text, font=(FONT, 9),
                          bg=T.btn, fg=T.fg, hover=T.btn_active,
                          outline=T.card_border, radius=8, padx=12, pady=4,
                          command=cmd).pack(side="left", padx=(0, 6))

        self.preview_status_var = tk.StringVar(value="")
        tk.Label(page, textvariable=self.preview_status_var,
                 font=(FONT, 8), bg=T.bg, fg=T.subtle).pack(anchor="w", pady=(6, 0))

        self.preview_progress = ttk.Progressbar(page, orient="horizontal",
                                                length=380, mode="determinate",
                                                style="Custom.Horizontal.TProgressbar")
        self.preview_progress.pack(fill="x", pady=(4, 5))
        self._preview_timer_id = None

    def _rebuild_sound_selectors(self):
        T = Theme
        for child in self.sound_selectors_frame.winfo_children():
            child.destroy()

        from sound_generator import list_builtin_sounds
        builtin_items = []
        builtin_map = {}
        for fn, display, scene, _ in list_builtin_sounds():
            label = f"{display} [{scene}]"
            builtin_items.append(label)
            builtin_map[label] = fn

        legacy = {"ding": "叮咚(旧)", "bell": "钟声(旧)", "alarm": "闹铃(旧)"}
        for fn, display in legacy.items():
            builtin_items.append(display)
            builtin_map[display] = fn

        music_files = Config.list_music_files()
        all_items = builtin_items + music_files

        def make_resolver(var):
            def resolver(val):
                var.set(builtin_map.get(val, val))
            return resolver

        for label_text, var_name, cfg_key, default_key in [
            ("专注结束铃声", "sf_focus", "sound_focus_end", "ding-dong"),
            ("休息结束铃声", "sf_rest", "sound_rest_end", "morning-bell"),
            ("全部完成铃声", "sf_complete", "sound_complete", "fanfare"),
        ]:
            row = tk.Frame(self.sound_selectors_frame, bg=T.bg)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=label_text, font=(FONT, 9),
                     bg=T.bg, fg=T.fg).pack(side="left")

            current = self.config.get(cfg_key, default_key)
            if not hasattr(self, f"{var_name}_var"):
                setattr(self, f"{var_name}_var", tk.StringVar(value=current))
            var = getattr(self, f"{var_name}_var")
            current_display = self._sound_to_display(var.get(), builtin_map)
            DropdownButton(row, all_items, current=current_display,
                           command=make_resolver(var), theme=Theme,
                           font=(FONT, 9)).pack(side="right")

    @staticmethod
    def _sound_to_display(sound_val, builtin_map):
        for display, fn in builtin_map.items():
            if fn == sound_val:
                return display
        return sound_val

    def _refresh_music_list(self):
        self.music_listbox.delete(0, "end")
        for f in Config.list_music_files():
            self.music_listbox.insert("end", f)

    def _import_music(self):
        filepath = filedialog.askopenfilename(
            title="选择音乐文件",
            filetypes=[("音频文件", "*.wav *.mp3 *.wma *.mid *.midi"), ("所有文件", "*.*")]
        )
        if filepath:
            try:
                name = Config.import_music_file(filepath)
                self._refresh_music_list()
                self._rebuild_sound_selectors()
                messagebox.showinfo("成功", f"已导入：{name}", parent=self.win)
            except Exception as e:
                messagebox.showerror("错误", f"导入失败：{e}", parent=self.win)

    def _preview_music(self):
        sel = self.music_listbox.curselection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个音乐文件", parent=self.win)
            return
        filename = self.music_listbox.get(sel[0])
        path = Config.get_music_path(filename)
        if not os.path.isfile(path):
            messagebox.showerror("错误", f"文件不存在：{path}", parent=self.win)
            return
        ok = self.app.notifier.play_preview(path)
        if ok:
            self.preview_status_var.set(f"▶ 正在播放: {filename}")
            self.preview_progress["value"] = 0
            self.preview_progress["maximum"] = 100
            if self._preview_timer_id:
                self.win.after_cancel(self._preview_timer_id)
            self._preview_timer_id = self.win.after(300, self._poll_preview_progress)

    def _poll_preview_progress(self):
        is_playing, pos_ms, length_ms = self.app.notifier.get_play_status()
        if is_playing and length_ms > 0:
            pct = (pos_ms / length_ms) * 100
            self.preview_progress["value"] = pct
            self._preview_timer_id = self.win.after(200, self._poll_preview_progress)
        else:
            self.preview_progress["value"] = 0
            self.preview_status_var.set("播放结束")
            self._preview_timer_id = None

    def _stop_preview(self):
        if self._preview_timer_id:
            self.win.after_cancel(self._preview_timer_id)
            self._preview_timer_id = None
        self.app.notifier.stop_preview()
        self.preview_progress["value"] = 0
        self.preview_status_var.set("已停止")

    def _delete_music(self):
        sel = self.music_listbox.curselection()
        if not sel:
            messagebox.showwarning("提示", "请先选择要删除的音乐文件", parent=self.win)
            return
        filename = self.music_listbox.get(sel[0])
        if messagebox.askyesno("确认", f"确定删除「{filename}」吗？", parent=self.win):
            path = Config.get_music_path(filename)
            try:
                os.remove(path)
                self._refresh_music_list()
                self._rebuild_sound_selectors()
            except Exception as e:
                messagebox.showerror("错误", f"删除失败：{e}", parent=self.win)

    # ---- 计划页 ----
    def _build_plans_page(self):
        T = Theme
        page = tk.Frame(self.content, bg=T.bg)
        self.page_plans = page
        self._section(page, "专注计划管理")

        list_frame = tk.Frame(page, bg=T.bg)
        list_frame.pack(fill="both", expand=True, pady=(0, 6))

        self.plans_tree = ttk.Treeview(list_frame, columns=("focus", "short", "long", "interval", "cycles"),
                                       show="tree headings", height=6)
        self.plans_tree.heading("#0", text="计划名称")
        self.plans_tree.heading("focus", text="专注")
        self.plans_tree.heading("short", text="短休")
        self.plans_tree.heading("long", text="长休")
        self.plans_tree.heading("interval", text="长休间隔")
        self.plans_tree.heading("cycles", text="总轮数")
        self.plans_tree.column("#0", width=110)
        self.plans_tree.tag_configure("row", foreground=T.fg)
        self.plans_tree.pack(fill="both", expand=True)
        self._refresh_plans_tree()

        btn_row = tk.Frame(page, bg=T.bg)
        btn_row.pack(fill="x", pady=5)

        RoundedButton(btn_row, text="应用此计划", font=(FONT, 9, "bold"),
                      bg=T.accent, fg="#ffffff", hover=lighten(T.accent, 0.12),
                      radius=8, padx=12, pady=5,
                      command=self._apply_selected_plan).pack(side="left", padx=(0, 6))
        for text, cmd in (("编辑", self._edit_plan),
                          ("新建", self._new_plan),
                          ("删除", self._delete_plan)):
            RoundedButton(btn_row, text=text, font=(FONT, 9),
                          bg=T.btn, fg=T.fg, hover=T.btn_active,
                          outline=T.card_border, radius=8, padx=12, pady=5,
                          command=cmd).pack(side="left", padx=(0, 6))

    def _refresh_plans_tree(self):
        for item in self.plans_tree.get_children():
            self.plans_tree.delete(item)
        for p in self.config.plans:
            self.plans_tree.insert("", "end", text=p["name"], tags=("row",), values=(
                p.get("focus_time", ""), p.get("short_rest", ""), p.get("long_rest", ""),
                p.get("long_rest_interval", ""), p.get("total_cycles", "")
            ))

    def _apply_selected_plan(self):
        sel = self.plans_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个计划", parent=self.win)
            return
        name = self.plans_tree.item(sel[0], "text")
        plan = self.config.get_plan(name)
        if plan:
            self.app._apply_plan_to_config(plan)
            self.app._refresh_plan_chips()
            messagebox.showinfo("成功", f"已应用计划「{name}」", parent=self.win)

    def _edit_plan(self):
        sel = self.plans_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个计划", parent=self.win)
            return
        name = self.plans_tree.item(sel[0], "text")
        plan = self.config.get_plan(name)
        if plan:
            PlanEditDialog(self.win, self.config, self, plan)

    def _new_plan(self):
        PlanEditDialog(self.win, self.config, self, None)

    def _delete_plan(self):
        sel = self.plans_tree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先选择一个计划", parent=self.win)
            return
        name = self.plans_tree.item(sel[0], "text")
        if name in ("番茄工作法", "深度工作", "短冲刺", "考试复习"):
            messagebox.showwarning("提示", "内置计划不可删除", parent=self.win)
            return
        if messagebox.askyesno("确认", f"确定删除计划「{name}」吗？", parent=self.win):
            self.config.delete_plan(name)
            self._refresh_plans_tree()

    # ---- 通用页 ----
    def _build_general_page(self):
        T = Theme
        page = tk.Frame(self.content, bg=T.bg)
        self.page_general = page
        self._section(page, "通用设置")

        self.sw_autostart = self._switch(page, "开机自启动",
                                         StudyOnTimeApp.is_auto_start())
        self.sw_dark = self._switch(page, "暗色主题",
                                    self.config.get("dark_theme", False),
                                    command=self._on_theme_toggle)
        self.sw_tray = self._switch(page, "关闭时最小化到托盘",
                                    self.config.get("tray_minimize", True))

        tk.Label(page, text="快捷键：Space 开始/暂停 · S 停止 · K 跳过 · "
                            "M 迷你模式 · T 切换主题",
                 font=(FONT, 8), bg=T.bg, fg=T.subtle,
                 justify="left", wraplength=460).pack(anchor="w", pady=(16, 0))

    def _on_theme_toggle(self, dark):
        """暗色主题开关: 立即生效"""
        self.config.set("dark_theme", dark)
        set_theme(dark)
        self.app._refresh_theme()
        # 已打开的窗口同步刷新（本设置窗 + 统计窗）
        self.refresh_theme()
        stat_ref = getattr(self.app, "stats_win_ref", None)
        if stat_ref and stat_ref.winfo_exists():
            sv = getattr(stat_ref, "_stats_view", None)
            if sv:
                sv.refresh_theme()

    def _save_all(self):
        self.config.set("focus_time", self.focus_var.get())
        self.config.set("short_rest", self.short_var.get())
        self.config.set("long_rest", self.long_var.get())
        self.config.set("long_rest_interval", self.interval_var.get())
        self.config.set("total_cycles", self.cycles_var.get())
        self.config.set("sound_enabled", self.sw_sound.get())
        self.config.set("notify_popup", self.sw_popup.get())
        self.config.set("continuous_alert", self.sw_continuous.get())
        self.config.set("alert_duration", self.alert_dur_var.get())
        self.config.set("alert_interval", self.alert_interval_var.get())
        if hasattr(self, "sf_focus_var"):
            self.config.set("sound_focus_end", self.sf_focus_var.get())
        if hasattr(self, "sf_rest_var"):
            self.config.set("sound_rest_end", self.sf_rest_var.get())
        if hasattr(self, "sf_complete_var"):
            self.config.set("sound_complete", self.sf_complete_var.get())
        self.config.set("tray_minimize", self.sw_tray.get())

        # 开机自启
        StudyOnTimeApp.set_auto_start(self.sw_autostart.get())

        if self.app and not self.app.engine.is_running:
            self.app._update_display_idle()
        if self.app:
            self.app._refresh_plan_chips()
        messagebox.showinfo("成功", "设置已保存", parent=self.win)
        self.win.destroy()


# ═══════════════════ 计划编辑对话框 ═══════════════════
class PlanEditDialog:
    def __init__(self, parent, config, settings_win, plan):
        self.config = config
        self.settings_win = settings_win
        self.editing = plan is not None

        T = Theme
        self.win = tk.Toplevel(parent)
        self.win.title("编辑计划" if self.editing else "新建计划")
        self.win.geometry("420x480")
        self.win.configure(bg=T.bg)
        self.win.attributes("-topmost", True)
        self.win.grab_set()
        self.win.transient(parent)

        p = plan or {}
        self.name_var = tk.StringVar(value=p.get("name", ""))
        self.focus_var = tk.IntVar(value=p.get("focus_time", 25))
        self.short_var = tk.IntVar(value=p.get("short_rest", 5))
        self.long_var = tk.IntVar(value=p.get("long_rest", 15))
        self.interval_var = tk.IntVar(value=p.get("long_rest_interval", 4))
        self.cycles_var = tk.IntVar(value=p.get("total_cycles", 8))
        self.alert_dur_var = tk.IntVar(value=p.get("alert_duration", 15))

        self._build(p)

    def _build(self, p):
        T = Theme
        tk.Label(self.win, text="编辑计划" if self.editing else "新建计划",
                 font=(FONT, 14, "bold"), bg=T.bg, fg=T.fg).pack(pady=(16, 8))

        content = tk.Frame(self.win, bg=T.bg)
        content.pack(fill="both", expand=True, padx=26)

        tk.Label(content, text="计划名称 *", font=(FONT, 9),
                 bg=T.bg, fg=T.fg).pack(anchor="w")
        tk.Entry(content, textvariable=self.name_var, font=(FONT, 10),
                 bg=T.card, fg=T.fg, bd=0, width=30,
                 highlightthickness=1, highlightcolor=T.accent,
                 highlightbackground=T.card_border,
                 insertbackground=T.fg).pack(pady=(3, 10), ipady=4, fill="x")

        tk.Label(content, text="时间设置（分钟）", font=(FONT, 10, "bold"),
                 bg=T.bg, fg=T.fg).pack(anchor="w", pady=(4, 2))
        self._stepper(content, "专注时间", self.focus_var, 1, 120)
        self._stepper(content, "短休息", self.short_var, 1, 60)
        self._stepper(content, "长休息", self.long_var, 1, 60)
        self._stepper(content, "长休息间隔轮数", self.interval_var, 1, 20)
        self._stepper(content, "总轮数", self.cycles_var, 1, 30)

        row = tk.Frame(content, bg=T.bg)
        row.pack(fill="x", pady=4)
        tk.Label(row, text="连续铃声提醒", font=(FONT, 9),
                 bg=T.bg, fg=T.fg).pack(side="left")
        self.sw_continuous = ToggleSwitch(
            row, initial=p.get("continuous_alert", True),
            on_color=T.accent, off_color=T.btn_active)
        self.sw_continuous.pack(side="right")
        self._stepper(content, "连续铃声持续秒数", self.alert_dur_var, 3, 120)

        RoundedButton(self.win, text="保存", font=(FONT, 11, "bold"),
                      bg=T.accent, fg="#ffffff", hover=lighten(T.accent, 0.12),
                      radius=10, padx=26, pady=8,
                      command=self._save).pack(pady=(10, 16))

    def _stepper(self, parent, label_text, var, min_val, max_val):
        T = Theme
        row = tk.Frame(parent, bg=T.bg)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label_text, font=(FONT, 9),
                 bg=T.bg, fg=T.fg).pack(side="left")
        NumberStepper(row, var, min_val, max_val, bg=T.bg,
                      btn_bg=T.btn, btn_hover=T.btn_active, fg=T.fg).pack(side="right")

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("提示", "请输入计划名称", parent=self.win)
            return

        plan = {
            "name": name,
            "focus_time": self.focus_var.get(),
            "short_rest": self.short_var.get(),
            "long_rest": self.long_var.get(),
            "long_rest_interval": self.interval_var.get(),
            "total_cycles": self.cycles_var.get(),
            "continuous_alert": self.sw_continuous.get(),
            "alert_duration": self.alert_dur_var.get(),
        }
        self.config.add_plan(plan)
        self.settings_win._refresh_plans_tree()
        # 主界面 chips 同步
        app = self.settings_win.app
        if app:
            app._rebuild_plan_chips()
        messagebox.showinfo("成功", f"计划「{name}」已保存", parent=self.win)
        self.win.destroy()


# ═══════════════════ 入口 ═══════════════════
def main():
    # DPI 感知（高分屏清晰）
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    # 确保环境音已生成
    ensure_ambient_sounds()

    root = tk.Tk()
    app = StudyOnTimeApp(root)

    # 启动系统托盘
    app.tray.start()

    root.mainloop()


if __name__ == "__main__":
    main()
