"""
StudyOnTime - 专注时间提醒助手 v5
主程序入口 + GUI 界面

v5 变更:
  - 基于时间戳的精准计时
  - 任务意图/标签（开始前输入任务名）
  - 统计图表（7天柱状图 + 会话历史表 + 连续打卡）
  - 系统托盘（最小化到托盘 + 右键菜单）
  - 环境音/白噪音（4种内置 + 循环播放）
  - 迷你模式（置顶小窗口）
  - 状态持久化（崩溃恢复）
  - 会话状态区分 completed/abandoned
  - 开机自启
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
import os
import time
import winreg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from theme import Theme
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
        self.visual = VisualEffect(self)
        self.notifier.set_visual_effect(self.visual)
        self.tray = SystemTray(self)
        self.mini = MiniMode(self)
        self.stats_view = None
        self._in_tray = False

        self._setup_window()
        self._build_ui()
        self._update_display_idle()

        # 检查崩溃恢复
        self._check_recovery()

    # ─────────── 窗口设置 ───────────
    def _setup_window(self):
        self.root.title("StudyOnTime 专注时间助手")
        self.root.geometry("500x720")
        self.root.minsize(480, 680)
        self.root.configure(bg=Theme.BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─────────── UI 构建 ───────────
    def _build_ui(self):
        # ── 顶部标题栏 ──
        header = tk.Frame(self.root, bg=Theme.BG, height=50)
        header.pack(fill="x", padx=20, pady=(15, 5))

        tk.Label(header, text="StudyOnTime", font=("Segoe UI", 18, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT_BRIGHT).pack(side="left")
        tk.Label(header, text="专注时间助手 v5", font=("Segoe UI", 10),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left", padx=(8, 0), pady=(6, 0))

        btn_row_top = tk.Frame(header, bg=Theme.BG)
        btn_row_top.pack(side="right")

        tk.Button(btn_row_top, text="📊", font=("Segoe UI", 11),
                  bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0, padx=8, pady=3,
                  cursor="hand2", command=self._open_stats).pack(side="left", padx=2)
        tk.Button(btn_row_top, text="⚙", font=("Segoe UI", 11),
                  bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0, padx=8, pady=3,
                  cursor="hand2", command=self._open_settings).pack(side="left", padx=2)

        # ── 任务输入框 ──
        task_frame = tk.Frame(self.root, bg=Theme.BG)
        task_frame.pack(fill="x", padx=20, pady=(0, 5))

        tk.Label(task_frame, text="📝", font=("Segoe UI", 10),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left", padx=(0, 5))

        self.task_var = tk.StringVar()
        self.task_entry = tk.Entry(task_frame, textvariable=self.task_var,
                                    font=("Segoe UI", 10), bg=Theme.BG_CARD, fg=Theme.TEXT,
                                    bd=0, insertbackground=Theme.TEXT, relief="flat")
        self.task_entry.pack(side="left", fill="x", expand=True, ipady=4)
        self._set_task_placeholder()

        self.task_entry.bind("<FocusIn>", self._on_task_focus_in)
        self.task_entry.bind("<FocusOut>", self._on_task_focus_out)

        # ── 主计时卡片 ──
        card = tk.Frame(self.root, bg=Theme.BG_CARD, relief="flat")
        card.pack(fill="both", expand=True, padx=20, pady=5)

        self.phase_label = tk.Label(card, text="准备开始", font=("Segoe UI", 14, "bold"),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.phase_label.pack(pady=(25, 5))

        self.cycle_label = tk.Label(card, text="", font=("Segoe UI", 10),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.cycle_label.pack(pady=(0, 5))

        # 结束时间提示
        self.endtime_label = tk.Label(card, text="", font=("Segoe UI", 9),
                                      bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.endtime_label.pack(pady=(0, 5))

        self.time_label = tk.Label(card, text="25:00", font=("Segoe UI", 68, "bold"),
                                   bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
        self.time_label.pack(pady=5)

        self.overtime_label = tk.Label(card, text="", font=("Segoe UI", 10),
                                       bg=Theme.BG_CARD, fg=Theme.ACCENT_ALERT)
        self.overtime_label.pack(pady=(0, 5))

        self.progress = ttk.Progressbar(card, length=340, mode="determinate",
                                        style="Custom.Horizontal.TProgressbar")
        self.progress.pack(pady=(5, 10))

        self.start_btn = tk.Button(card, text="开始专注", font=("Segoe UI", 14, "bold"),
                                   bg=Theme.ACCENT, fg="white", bd=0, width=16, height=2,
                                   cursor="hand2", command=self._toggle_start)
        self.start_btn.pack(pady=(0, 8))

        btn_row = tk.Frame(card, bg=Theme.BG_CARD)
        btn_row.pack(pady=(0, 10))

        self.skip_btn = tk.Button(btn_row, text="⏭ 跳过", font=("Segoe UI", 10),
                                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=8, height=1,
                                  cursor="hand2", command=self._skip, state="disabled")
        self.skip_btn.pack(side="left", padx=5)

        self.stop_btn = tk.Button(btn_row, text="⏹ 停止", font=("Segoe UI", 10),
                                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=8, height=1,
                                  cursor="hand2", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=5)

        # ── 环境音 + 迷你模式 ──
        tool_row = tk.Frame(self.root, bg=Theme.BG)
        tool_row.pack(fill="x", padx=20, pady=(0, 5))

        tk.Label(tool_row, text="🔊 环境音:", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")

        ambient_choices = ["关闭"] + [name for _, name in list_ambient_sounds()]
        self.ambient_var = tk.StringVar(value="关闭")
        ttk.OptionMenu(tool_row, self.ambient_var, "关闭", *ambient_choices,
                       command=self._on_ambient_change).pack(side="left", padx=(5, 10))

        tk.Button(tool_row, text="📌 迷你模式", font=("Segoe UI", 9),
                  bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0, padx=8, pady=2,
                  cursor="hand2", command=self._enter_mini_mode).pack(side="right")

        # ── 快捷预设 ──
        preset_frame = tk.Frame(self.root, bg=Theme.BG)
        preset_frame.pack(fill="x", padx=20, pady=(0, 5))

        tk.Label(preset_frame, text="快捷计划:", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")

        plan_names = [p["name"] for p in self.config.plans]
        self.preset_var = tk.StringVar(value=plan_names[0] if plan_names else "")
        if plan_names:
            ttk.OptionMenu(preset_frame, self.preset_var, plan_names[0],
                           *plan_names, command=self._on_preset_select).pack(side="left", padx=(8, 0))

        # ── 今日统计 ──
        self._build_stats_bar()

        tk.Label(self.root, text="保持专注，让时间为你所用 ⏳",
                 font=("Segoe UI", 9), bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="bottom", pady=(0, 8))

        self._setup_styles()

    def _build_stats_bar(self):
        stats_frame = tk.Frame(self.root, bg=Theme.BG_CARD, relief="flat")
        stats_frame.pack(fill="x", padx=20, pady=(5, 10))

        tk.Label(stats_frame, text="今日统计", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(pady=(8, 5))

        summary = self.stats.get_today_summary()
        row = tk.Frame(stats_frame, bg=Theme.BG_CARD)
        row.pack(pady=(0, 10))

        self.stat_focus_count = tk.Label(row, text=str(summary["focus_count"]),
                                         font=("Segoe UI", 20, "bold"), bg=Theme.BG_CARD, fg=Theme.ACCENT)
        self.stat_focus_count.grid(row=0, column=0, padx=25)
        tk.Label(row, text="专注轮次", font=("Segoe UI", 8),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).grid(row=1, column=0, padx=25)

        self.stat_focus_min = tk.Label(row, text=str(summary["focus_minutes"]),
                                       font=("Segoe UI", 20, "bold"), bg=Theme.BG_CARD, fg=Theme.GREEN)
        self.stat_focus_min.grid(row=0, column=1, padx=25)
        tk.Label(row, text="专注分钟", font=("Segoe UI", 8),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).grid(row=1, column=1, padx=25)

        self.stat_streak = tk.Label(row, text=f'🔥{self.stats.get_streak()}',
                                    font=("Segoe UI", 20, "bold"), bg=Theme.BG_CARD, fg=Theme.ACCENT_PAUSE)
        self.stat_streak.grid(row=0, column=2, padx=25)
        tk.Label(row, text="连续打卡", font=("Segoe UI", 8),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).grid(row=1, column=2, padx=25)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Custom.Horizontal.TProgressbar", thickness=8,
                        troughcolor=Theme.PROGRESS_BG, background=Theme.ACCENT,
                        bordercolor=Theme.BG_CARD, lightcolor=Theme.ACCENT, darkcolor=Theme.ACCENT)
        style.configure("TMenubutton", background=Theme.BG_INPUT, foreground=Theme.TEXT,
                        bordercolor=Theme.BG_INPUT, arrowcolor=Theme.TEXT)
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                        fieldbackground=Theme.BG_CARD, borderwidth=0)
        style.configure("Treeview.Heading", background=Theme.BG_INPUT,
                        foreground=Theme.TEXT, borderwidth=0)
        style.map("Treeview", background=[("selected", Theme.ACCENT)])

    # ─────────── 任务输入框占位符 ───────────
    _TASK_PLACEHOLDER = "今天要做什么？（用 # 添加标签，如：写报告 #工作）"

    def _set_task_placeholder(self):
        self.task_entry.insert(0, self._TASK_PLACEHOLDER)
        self.task_entry.config(fg=Theme.TEXT_DIM)

    def _on_task_focus_in(self, event):
        if self.task_var.get() == self._TASK_PLACEHOLDER:
            self.task_entry.delete(0, "end")
            self.task_entry.config(fg=Theme.TEXT)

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
            self._show_alert_popup("专注结束！", self._focus_end_msg(cycle + 1, total_cycles),
                                   "focus", next_phase)
        else:
            rest_min = self.config.get("long_rest", 15) if finished_phase == Phase.LONG_REST else self.config.get("short_rest", 5)
            self.stats.record_rest(rest_min, "long" if finished_phase == Phase.LONG_REST else "short")
            self._refresh_stats()
            next_cycle = cycle + 1
            self.notifier.notify_rest_end(cycle, total_cycles)
            self._show_alert_popup("休息结束！", self._rest_end_msg(next_cycle, total_cycles),
                                   "rest", next_phase)

    def _focus_end_msg(self, cycle, total):
        return f"第 {cycle}/{total} 轮专注完成！\n该休息了，站起来活动一下"

    def _rest_end_msg(self, next_cycle, total):
        return f"休息结束！\n准备开始第 {next_cycle}/{total} 轮专注"

    # ─────────── 提醒弹窗 ───────────
    def _show_alert_popup(self, title, message, alert_type, next_phase=None):
        if not self.config.get("notify_popup", True):
            return
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()

        popup = tk.Toplevel(self.root)
        popup.title("提醒")
        popup.configure(bg=Theme.BG)
        popup.geometry("420x320")
        popup.attributes("-topmost", True)
        popup.overrideredirect(False)

        popup.update_idletasks()
        sw, sh = popup.winfo_screenwidth(), popup.winfo_screenheight()
        popup.geometry(f"+{(sw - 420) // 2}+{(sh - 320) // 2}")

        color = Theme.ACCENT_ALERT if alert_type == "focus" else Theme.ACCENT_REST
        icon = "🎯" if alert_type == "focus" else "☕"

        tk.Label(popup, text=f"{icon} {title}", font=("Segoe UI", 16, "bold"),
                 bg=Theme.BG, fg=color).pack(pady=(25, 10))
        tk.Label(popup, text=message, font=("Segoe UI", 11),
                 bg=Theme.BG, fg=Theme.TEXT, wraplength=380, justify="center").pack(pady=(0, 15))

        btn_row = tk.Frame(popup, bg=Theme.BG)
        btn_row.pack(pady=(0, 20))

        if alert_type == "focus":
            btn1_text = "☕ 开始休息"
            btn1_color = Theme.ACCENT_REST
        else:
            btn1_text = "🎯 开始专注"
            btn1_color = Theme.ACCENT_FOCUS

        tk.Button(btn_row, text=btn1_text, font=("Segoe UI", 11, "bold"),
                  bg=btn1_color, fg="white", bd=0, width=12, height=1, cursor="hand2",
                  command=self._on_alert_confirm).pack(side="left", padx=5)

        tk.Button(btn_row, text="🔇 停止铃声", font=("Segoe UI", 10),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=10, height=1, cursor="hand2",
                  command=self._on_alert_stop_sound).pack(side="left", padx=5)

        tk.Button(btn_row, text="✕ 关闭", font=("Segoe UI", 10),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM, bd=0, width=8, height=1, cursor="hand2",
                  command=self._on_alert_close).pack(side="left", padx=5)

        self.alert_popup = popup
        self.visual.shake_window(popup)

    def _on_alert_confirm(self):
        self.notifier.stop_alert()
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None
        if self.engine.is_alerting:
            self.engine.confirm_alert()

    def _on_alert_stop_sound(self):
        self.notifier.stop_alert()

    def _on_alert_close(self):
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None

    # ─────────── 显示更新 ───────────
    def _update_timer(self, remaining, total, phase):
        if phase == Phase.ALERTING:
            mm = remaining // 60
            ss = remaining % 60
            self.time_label.config(text=f"+{mm:02d}:{ss:02d}", fg=Theme.ACCENT_ALERT)
            self.overtime_label.config(text="⏰ 已超时，请确认")
            self.progress["value"] = 100
            self.endtime_label.config(text="")
        else:
            mm = remaining // 60
            ss = remaining % 60
            self.time_label.config(text=f"{mm:02d}:{ss:02d}")
            self.overtime_label.config(text="")
            if total > 0:
                self.progress["value"] = (1 - remaining / total) * 100
            else:
                self.progress["value"] = 0
            # 更新结束时间提示
            end_dt = self.engine.end_time_dt
            if end_dt and phase in (Phase.FOCUS, Phase.SHORT_REST, Phase.LONG_REST):
                self.endtime_label.config(text=f"预计 {end_dt.strftime('%H:%M')} 结束")
            else:
                self.endtime_label.config(text="")

        # 同步迷你模式
        self.mini.update_display(remaining, phase)

        # 同步托盘 tooltip
        if self.tray:
            self.tray.update_tooltip(f"{self.engine.get_phase_label()} {mm:02d}:{ss:02d}")

    def _update_phase_display(self, phase, cycle, total_cycles):
        if phase == Phase.FOCUS:
            self.phase_label.config(text="专注中", fg=Theme.ACCENT_FOCUS)
            self.cycle_label.config(text=f"第 {cycle} / {total_cycles} 轮")
            self.time_label.config(fg=Theme.TEXT_BRIGHT)
            self.start_btn.config(text="⏸ 暂停", bg=Theme.ACCENT_PAUSE, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self._update_progress_color(Theme.ACCENT_FOCUS)
            # 专注开始 → 播放环境音
            self._start_ambient_if_set()

        elif phase in (Phase.SHORT_REST, Phase.LONG_REST):
            label = "短休息" if phase == Phase.SHORT_REST else "长休息"
            self.phase_label.config(text=label, fg=Theme.ACCENT_REST)
            self.cycle_label.config(text=f"已完成 {cycle} / {total_cycles} 轮")
            self.start_btn.config(text="▶ 继续", bg=Theme.ACCENT_REST, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self._update_progress_color(Theme.ACCENT_REST)
            # 休息开始 → 停止环境音
            self.ambient.stop()

        elif phase == Phase.PAUSED:
            self.phase_label.config(text="已暂停", fg=Theme.ACCENT_PAUSE)
            self.start_btn.config(text="▶ 继续", bg=Theme.ACCENT, state="normal")
            self.skip_btn.config(state="disabled")
            self.stop_btn.config(state="normal")
            self.ambient.stop()

        elif phase == Phase.ALERTING:
            self.phase_label.config(text="⏰ 时间到", fg=Theme.ACCENT_ALERT)
            self.start_btn.config(text="立即继续", bg=Theme.ACCENT_ALERT, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")

        elif phase == Phase.IDLE:
            self._update_display_idle()

    def _update_display_idle(self):
        focus_min = self.config.get("focus_time", 25)
        self.time_label.config(text=f"{focus_min:02d}:00", fg=Theme.TEXT_BRIGHT)
        self.phase_label.config(text="准备开始", fg=Theme.TEXT_DIM)
        self.cycle_label.config(text="")
        self.endtime_label.config(text="")
        self.overtime_label.config(text="")
        self.progress["value"] = 0
        self.start_btn.config(text="开始专注", bg=Theme.ACCENT, state="normal")
        self.skip_btn.config(state="disabled")
        self.stop_btn.config(state="disabled")
        self._update_progress_color(Theme.ACCENT)

    def _update_progress_color(self, color):
        style = ttk.Style()
        style.configure("Custom.Horizontal.TProgressbar",
                        background=color, lightcolor=color, darkcolor=color)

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
                    else:
                        # 非专注时只记住选择，专注开始时自动播放
                        pass
                    break

    def _start_ambient_if_set(self):
        selection = self.ambient_var.get()
        if selection and selection != "关闭":
            for key, name in list_ambient_sounds():
                if name == selection:
                    self.ambient.play(key)
                    break

    # ─────────── 迷你模式 ───────────
    def _enter_mini_mode(self):
        self.root.iconify()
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
        plan = self.config.get_plan(selection)
        if plan:
            self._apply_plan_to_config(plan)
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
        self.stat_focus_count.config(text=str(summary["focus_count"]))
        self.stat_focus_min.config(text=str(summary["focus_minutes"]))
        self.stat_streak.config(text=f'🔥{self.stats.get_streak()}')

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
        win = tk.Toplevel(self.root)
        win.title("专注统计")
        win.geometry("500x620")
        win.configure(bg=Theme.BG)
        win.attributes("-topmost", True)
        win.grab_set()
        win.transient(self.root)

        stats_view = StatsView(win, self.stats, self.root)
        stats_view.frame.pack(fill="both", expand=True)

        tk.Button(win, text="关闭", font=("Segoe UI", 11, "bold"),
                  bg=Theme.ACCENT, fg="white", bd=0, width=10, height=1,
                  cursor="hand2", command=win.destroy).pack(pady=(5, 10))

    # ─────────── 设置窗口 ───────────
    def _open_settings(self):
        SettingsWindow(self.root, self.config, self)

    # ─────────── 托盘 ───────────
    def _show_from_tray(self):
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
                # 恢复计时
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
        self.win = tk.Toplevel(parent)
        self.win.title("设置")
        self.win.geometry("500x620")
        self.win.configure(bg=Theme.BG)
        self.win.attributes("-topmost", True)
        self.win.grab_set()
        self.win.transient(parent)

        self.current_page = tk.StringVar(value="time")
        self._build()

    def _build(self):
        tk.Label(self.win, text="⚙ 设置", font=("Segoe UI", 14, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT_BRIGHT).pack(pady=(15, 5))

        tab_frame = tk.Frame(self.win, bg=Theme.BG)
        tab_frame.pack(fill="x", padx=20, pady=(0, 10))

        tabs = [
            ("time", "⏱ 时间"),
            ("alert", "🔔 提醒"),
            ("sound", "🎵 铃声"),
            ("plans", "📋 计划"),
            ("general", "🔧 通用"),
        ]
        for key, label in tabs:
            btn = tk.Button(tab_frame, text=label, font=("Segoe UI", 9),
                            bg=Theme.BG_CARD if self.current_page.get() == key else Theme.BG_INPUT,
                            fg=Theme.TEXT_BRIGHT if self.current_page.get() == key else Theme.TEXT_DIM,
                            bd=0, padx=10, pady=4, cursor="hand2",
                            command=lambda k=key: self._switch_page(k))
            btn.pack(side="left", padx=2)

        self.tab_buttons = {}
        for i, (key, label) in enumerate(tabs):
            self.tab_buttons[key] = list(tab_frame.winfo_children())[i]

        self.content = tk.Frame(self.win, bg=Theme.BG)
        self.content.pack(fill="both", expand=True, padx=20)

        tk.Button(self.win, text="保存设置", font=("Segoe UI", 12, "bold"),
                  bg=Theme.ACCENT, fg="white", bd=0, width=18, height=2, cursor="hand2",
                  command=self._save_all).pack(pady=(5, 15))

        self._build_time_page()
        self._build_alert_page()
        self._build_sound_page()
        self._build_plans_page()
        self._build_general_page()
        self._switch_page("time")

    def _switch_page(self, key):
        self.current_page.set(key)
        for k, btn in self.tab_buttons.items():
            if k == key:
                btn.config(bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
            else:
                btn.config(bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM)
        pages = {"time": self.page_time, "alert": self.page_alert,
                 "sound": self.page_sound, "plans": self.page_plans,
                 "general": self.page_general}
        for k, page in pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()

    def _build_time_page(self):
        page = tk.Frame(self.content, bg=Theme.BG)
        self.page_time = page

        tk.Label(page, text="时间设置（分钟）", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 8))

        self.focus_var = tk.IntVar(value=self.config.get("focus_time", 25))
        self.short_var = tk.IntVar(value=self.config.get("short_rest", 5))
        self.long_var = tk.IntVar(value=self.config.get("long_rest", 15))
        self.interval_var = tk.IntVar(value=self.config.get("long_rest_interval", 4))
        self.cycles_var = tk.IntVar(value=self.config.get("total_cycles", 8))

        self._spin(page, "专注时间", self.focus_var, 1, 120)
        self._spin(page, "短休息", self.short_var, 1, 60)
        self._spin(page, "长休息", self.long_var, 1, 60)
        self._spin(page, "长休息间隔轮数", self.interval_var, 1, 20)
        self._spin(page, "总轮数", self.cycles_var, 1, 30)

    def _build_alert_page(self):
        page = tk.Frame(self.content, bg=Theme.BG)
        self.page_alert = page

        tk.Label(page, text="提醒方式", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 8))

        self.sound_enabled_var = tk.BooleanVar(value=self.config.get("sound_enabled", True))
        self.popup_var = tk.BooleanVar(value=self.config.get("notify_popup", True))
        self.continuous_var = tk.BooleanVar(value=self.config.get("continuous_alert", True))

        self._check(page, "声音提醒", self.sound_enabled_var)
        self._check(page, "弹窗提醒", self.popup_var)
        self._check(page, "连续铃声提醒", self.continuous_var)

        self.alert_dur_var = tk.IntVar(value=self.config.get("alert_duration", 15))
        self._spin(page, "连续铃声持续秒数", self.alert_dur_var, 3, 120)

        self.alert_interval_var = tk.IntVar(value=self.config.get("alert_interval", 2))
        self._spin(page, "铃声间隔秒数", self.alert_interval_var, 1, 10)

    def _build_sound_page(self):
        page = tk.Frame(self.content, bg=Theme.BG)
        self.page_sound = page

        tk.Label(page, text="铃声设置", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 8))

        self.sound_selectors_frame = tk.Frame(page, bg=Theme.BG)
        self.sound_selectors_frame.pack(fill="x")
        self._rebuild_sound_selectors()

        tk.Label(page, text="自定义音乐文件", font=("Segoe UI", 9, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 2))

        info_frame = tk.Frame(page, bg=Theme.BG_CARD)
        info_frame.pack(fill="x", pady=2)
        tk.Label(info_frame, text="支持 WAV/MP3/WMA/MID\n导入后可在上方下拉选择",
                 font=("Segoe UI", 8), bg=Theme.BG_CARD, fg=Theme.TEXT_DIM,
                 justify="left").pack(anchor="w", padx=8, pady=4)

        tk.Button(page, text="📁 导入音乐文件", font=("Segoe UI", 9),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=10, pady=3, cursor="hand2",
                  command=self._import_music).pack(anchor="w", pady=(2, 5))

        tk.Label(page, text="已导入的音乐:", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(anchor="w")
        self.music_listbox = tk.Listbox(page, font=("Segoe UI", 9), bg=Theme.BG_CARD, fg=Theme.TEXT,
                                        bd=0, height=4, selectbackground=Theme.ACCENT,
                                        selectforeground="white")
        self.music_listbox.pack(fill="x", pady=(2, 5))
        self._refresh_music_list()

        btn_row = tk.Frame(page, bg=Theme.BG)
        btn_row.pack(fill="x")
        tk.Button(btn_row, text="▶ 试听", font=("Segoe UI", 8),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._preview_music).pack(side="left", padx=2)
        tk.Button(btn_row, text="⏹ 停止", font=("Segoe UI", 8),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._stop_preview).pack(side="left", padx=2)
        tk.Button(btn_row, text="🗑 删除", font=("Segoe UI", 8),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._delete_music).pack(side="left", padx=2)

        self.preview_status_var = tk.StringVar(value="")
        tk.Label(page, textvariable=self.preview_status_var,
                 font=("Segoe UI", 8), bg=Theme.BG, fg=Theme.TEXT_DIM).pack(anchor="w", pady=(5, 0))

        self.preview_progress = ttk.Progressbar(page, orient="horizontal",
                                                length=380, mode="determinate")
        self.preview_progress.pack(fill="x", pady=(2, 5))
        self._preview_timer_id = None

    def _rebuild_sound_selectors(self):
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

        def make_resolver(var, default_key):
            def resolver(val):
                if val in builtin_map:
                    var.set(builtin_map[val])
                else:
                    var.set(val)
            return resolver

        for label_text, var_name, default_key in [
            ("专注结束铃声", "sf_focus", "ding-dong"),
            ("休息结束铃声", "sf_rest", "morning-bell"),
            ("全部完成铃声", "sf_complete", "fanfare"),
        ]:
            row = tk.Frame(self.sound_selectors_frame, bg=Theme.BG)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label_text, font=("Segoe UI", 9),
                     bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")

            config_key = f"sound_{label_text[:2]}"
            current = self.config.get(f"sound_{var_name.replace('sf_', '')}_end" if var_name != "sf_complete" else "sound_complete", default_key)
            if not hasattr(self, f"{var_name}_var"):
                setattr(self, f"{var_name}_var", tk.StringVar(value=current))
            var = getattr(self, f"{var_name}_var")
            current_display = self._sound_to_display(var.get(), builtin_map)
            display_var = tk.StringVar(value=current_display)
            ttk.OptionMenu(row, display_var, current_display, *all_items,
                           command=make_resolver(var, default_key)).pack(side="right")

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

    def _build_plans_page(self):
        page = tk.Frame(self.content, bg=Theme.BG)
        self.page_plans = page

        tk.Label(page, text="专注计划管理", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 5))

        list_frame = tk.Frame(page, bg=Theme.BG)
        list_frame.pack(fill="both", expand=True, pady=(0, 5))

        self.plans_tree = ttk.Treeview(list_frame, columns=("focus", "short", "long", "interval", "cycles"),
                                       show="tree headings", height=6)
        self.plans_tree.heading("#0", text="计划名称")
        self.plans_tree.heading("focus", text="专注")
        self.plans_tree.heading("short", text="短休")
        self.plans_tree.heading("long", text="长休")
        self.plans_tree.heading("interval", text="长休间隔")
        self.plans_tree.heading("cycles", text="总轮数")
        self.plans_tree.column("#0", width=120)
        self.plans_tree.pack(fill="both", expand=True)
        self._refresh_plans_tree()

        btn_row = tk.Frame(page, bg=Theme.BG)
        btn_row.pack(fill="x", pady=5)

        tk.Button(btn_row, text="应用此计划", font=("Segoe UI", 9),
                  bg=Theme.ACCENT, fg="white", bd=0, padx=8, cursor="hand2",
                  command=self._apply_selected_plan).pack(side="left", padx=2)
        tk.Button(btn_row, text="编辑", font=("Segoe UI", 9),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._edit_plan).pack(side="left", padx=2)
        tk.Button(btn_row, text="新建", font=("Segoe UI", 9),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._new_plan).pack(side="left", padx=2)
        tk.Button(btn_row, text="删除", font=("Segoe UI", 9),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=8, cursor="hand2",
                  command=self._delete_plan).pack(side="left", padx=2)

    def _refresh_plans_tree(self):
        for item in self.plans_tree.get_children():
            self.plans_tree.delete(item)
        for p in self.config.plans:
            self.plans_tree.insert("", "end", text=p["name"], values=(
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

    def _build_general_page(self):
        page = tk.Frame(self.content, bg=Theme.BG)
        self.page_general = page

        tk.Label(page, text="通用设置", font=("Segoe UI", 11, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 8))

        # 开机自启
        self.autostart_var = tk.BooleanVar(value=StudyOnTimeApp.is_auto_start())
        self._check(page, "开机自启动", self.autostart_var)

        # 托盘最小化
        self.tray_minimize_var = tk.BooleanVar(value=self.config.get("tray_minimize", True))
        self._check(page, "关闭时最小化到托盘", self.tray_minimize_var)

        tk.Label(page, text="💡 v5 新功能：\n"
                            "• 任务意图：在主界面输入框填写任务名\n"
                            "• 标签系统：用 # 添加标签（如 写报告 #工作）\n"
                            "• 统计图表：点击 📊 查看柱状图和历史\n"
                            "• 环境音：专注时播放白噪音辅助专注\n"
                            "• 迷你模式：置顶小窗口显示倒计时\n"
                            "• 崩溃恢复：意外关闭后可恢复上次会话\n"
                            "• 基于时间戳的精准计时（无漂移）",
                 font=("Segoe UI", 8), bg=Theme.BG, fg=Theme.TEXT_DIM,
                 justify="left").pack(anchor="w", pady=(15, 0))

    def _save_all(self):
        self.config.set("focus_time", self.focus_var.get())
        self.config.set("short_rest", self.short_var.get())
        self.config.set("long_rest", self.long_var.get())
        self.config.set("long_rest_interval", self.interval_var.get())
        self.config.set("total_cycles", self.cycles_var.get())
        self.config.set("sound_enabled", self.sound_enabled_var.get())
        self.config.set("notify_popup", self.popup_var.get())
        self.config.set("continuous_alert", self.continuous_var.get())
        self.config.set("alert_duration", self.alert_dur_var.get())
        self.config.set("alert_interval", self.alert_interval_var.get())
        if hasattr(self, "sf_focus_var"):
            self.config.set("sound_focus_end", self.sf_focus_var.get())
        if hasattr(self, "sf_rest_var"):
            self.config.set("sound_rest_end", self.sf_rest_var.get())
        if hasattr(self, "sf_complete_var"):
            self.config.set("sound_complete", self.sf_complete_var.get())
        self.config.set("tray_minimize", self.tray_minimize_var.get())

        # 开机自启
        StudyOnTimeApp.set_auto_start(self.autostart_var.get())

        if self.app and not self.app.engine.is_running:
            self.app._update_display_idle()
        messagebox.showinfo("成功", "设置已保存", parent=self.win)
        self.win.destroy()

    def _spin(self, parent, label_text, var, min_val, max_val):
        row = tk.Frame(parent, bg=Theme.BG)
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label_text, font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT).pack(side="left")
        tk.Spinbox(row, from_=min_val, to=max_val, textvariable=var, width=6,
                   font=("Segoe UI", 10), bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0,
                   insertbackground=Theme.TEXT).pack(side="right")

    def _check(self, parent, label_text, var):
        row = tk.Frame(parent, bg=Theme.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label_text, font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT).pack(side="left")
        tk.Checkbutton(row, variable=var, bg=Theme.BG, bd=0,
                       activebackground=Theme.BG, selectcolor=Theme.BG_INPUT).pack(side="right")


# ═══════════════════ 计划编辑对话框 ═══════════════════
class PlanEditDialog:
    def __init__(self, parent, config, settings_win, plan):
        self.config = config
        self.settings_win = settings_win
        self.editing = plan is not None

        self.win = tk.Toplevel(parent)
        self.win.title("编辑计划" if self.editing else "新建计划")
        self.win.geometry("420x520")
        self.win.configure(bg=Theme.BG)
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
        self.continuous_var = tk.BooleanVar(value=p.get("continuous_alert", True))
        self.alert_dur_var = tk.IntVar(value=p.get("alert_duration", 15))

        self._build()

    def _build(self):
        tk.Label(self.win, text="编辑计划" if self.editing else "新建计划",
                 font=("Segoe UI", 14, "bold"), bg=Theme.BG, fg=Theme.TEXT_BRIGHT).pack(pady=(15, 10))

        content = tk.Frame(self.win, bg=Theme.BG)
        content.pack(fill="both", expand=True, padx=25)

        tk.Label(content, text="计划名称 *", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w")
        tk.Entry(content, textvariable=self.name_var, font=("Segoe UI", 10),
                 bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0, width=30,
                 insertbackground=Theme.TEXT).pack(pady=(2, 8))

        tk.Label(content, text="时间设置（分钟）", font=("Segoe UI", 10, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(5, 3))
        self._spin(content, "专注时间", self.focus_var, 1, 120)
        self._spin(content, "短休息", self.short_var, 1, 60)
        self._spin(content, "长休息", self.long_var, 1, 60)
        self._spin(content, "长休息间隔轮数", self.interval_var, 1, 20)
        self._spin(content, "总轮数", self.cycles_var, 1, 30)

        self._check(content, "连续铃声提醒", self.continuous_var)
        self._spin(content, "连续铃声持续秒数", self.alert_dur_var, 3, 120)

        tk.Button(self.win, text="保存", font=("Segoe UI", 12, "bold"),
                  bg=Theme.ACCENT, fg="white", bd=0, width=15, height=2, cursor="hand2",
                  command=self._save).pack(pady=(10, 15))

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
            "continuous_alert": self.continuous_var.get(),
            "alert_duration": self.alert_dur_var.get(),
        }
        self.config.add_plan(plan)
        self.settings_win._refresh_plans_tree()
        messagebox.showinfo("成功", f"计划「{name}」已保存", parent=self.win)
        self.win.destroy()

    def _spin(self, parent, label_text, var, min_val, max_val):
        row = tk.Frame(parent, bg=Theme.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label_text, font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT).pack(side="left")
        tk.Spinbox(row, from_=min_val, to=max_val, textvariable=var, width=6,
                   font=("Segoe UI", 10), bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0,
                   insertbackground=Theme.TEXT).pack(side="right")

    def _check(self, parent, label_text, var):
        row = tk.Frame(parent, bg=Theme.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text=label_text, font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT).pack(side="left")
        tk.Checkbutton(row, variable=var, bg=Theme.BG, bd=0,
                       activebackground=Theme.BG, selectcolor=Theme.BG_INPUT).pack(side="right")


# ═══════════════════ 入口 ═══════════════════
def main():
    # 确保环境音已生成
    ensure_ambient_sounds()

    root = tk.Tk()
    app = StudyOnTimeApp(root)

    # 启动系统托盘
    app.tray.start()

    root.mainloop()


if __name__ == "__main__":
    main()
