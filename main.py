"""
StudyOnTime - 专注时间提醒助手 (v3)
主程序入口 + GUI 界面

v3 变更:
  - 删除任务模块（TaskDialog / 任务卡片 UI / current_task 配置）
  - 移除系统通知 Toast，只保留铃声提醒
  - 提醒弹窗增加"休息"按钮，停止铃声只暂停铃声不跳过
  - 新增炫酷视觉特效（边框闪烁 + 时间脉冲 + 全屏光晕 + 弹窗抖动）
  - ALERTING 状态超时计时（不自动跳过，等待用户操作）
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from theme import Theme
from config import Config
from timer_engine import TimerEngine, Phase
from notifier import Notifier
from stats import Stats
from visual_effects import VisualEffect


# ═══════════════════ 主窗口 ═══════════════════
class StudyOnTimeApp:
    def __init__(self, root):
        self.root = root
        self.config = Config()
        self.stats = Stats()
        self.notifier = Notifier(self.config)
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

        self._setup_window()
        self._build_ui()
        self._update_display_idle()

    # ─────────── 窗口设置 ───────────
    def _setup_window(self):
        self.root.title("StudyOnTime 专注时间助手")
        self.root.geometry("480x680")
        self.root.minsize(460, 640)
        self.root.configure(bg=Theme.BG)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ─────────── UI 构建 ───────────
    def _build_ui(self):
        # ── 顶部标题栏 ──
        header = tk.Frame(self.root, bg=Theme.BG, height=50)
        header.pack(fill="x", padx=20, pady=(15, 5))

        tk.Label(header, text="StudyOnTime", font=("Segoe UI", 18, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT_BRIGHT).pack(side="left")
        tk.Label(header, text="专注时间助手", font=("Segoe UI", 10),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left", padx=(8, 0), pady=(6, 0))

        btn_settings = tk.Button(header, text="⚙ 设置", font=("Segoe UI", 9),
                                 bg=Theme.BG_CARD, fg=Theme.TEXT, bd=0, padx=10, pady=3,
                                 cursor="hand2", command=self._open_settings)
        btn_settings.pack(side="right")

        # ── 主计时卡片 ──
        card = tk.Frame(self.root, bg=Theme.BG_CARD, relief="flat")
        card.pack(fill="both", expand=True, padx=20, pady=5)

        self.phase_label = tk.Label(card, text="准备开始", font=("Segoe UI", 14, "bold"),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.phase_label.pack(pady=(30, 5))

        self.cycle_label = tk.Label(card, text="", font=("Segoe UI", 10),
                                    bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.cycle_label.pack(pady=(0, 10))

        self.time_label = tk.Label(card, text="25:00", font=("Segoe UI", 68, "bold"),
                                   bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
        self.time_label.pack(pady=5)

        self.overtime_label = tk.Label(card, text="", font=("Segoe UI", 10),
                                       bg=Theme.BG_CARD, fg=Theme.ACCENT_ALERT)
        self.overtime_label.pack(pady=(0, 5))

        self.progress = ttk.Progressbar(card, length=340, mode="determinate",
                                        style="Custom.Horizontal.TProgressbar")
        self.progress.pack(pady=(5, 15))

        self.start_btn = tk.Button(card, text="开始专注", font=("Segoe UI", 14, "bold"),
                                   bg=Theme.ACCENT, fg="white", bd=0, width=16, height=2,
                                   cursor="hand2", command=self._toggle_start)
        self.start_btn.pack(pady=(0, 8))

        btn_row = tk.Frame(card, bg=Theme.BG_CARD)
        btn_row.pack(pady=(0, 20))

        self.skip_btn = tk.Button(btn_row, text="⏭ 跳过", font=("Segoe UI", 10),
                                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=8, height=1,
                                  cursor="hand2", command=self._skip, state="disabled")
        self.skip_btn.pack(side="left", padx=5)

        self.stop_btn = tk.Button(btn_row, text="⏹ 停止", font=("Segoe UI", 10),
                                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=8, height=1,
                                  cursor="hand2", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=5)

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

        self.stat_rest_count = tk.Label(row, text=str(summary["rest_count"]),
                                        font=("Segoe UI", 20, "bold"), bg=Theme.BG_CARD, fg=Theme.TEXT_DIM)
        self.stat_rest_count.grid(row=0, column=2, padx=25)
        tk.Label(row, text="休息次数", font=("Segoe UI", 8),
                 bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).grid(row=1, column=2, padx=25)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Custom.Horizontal.TProgressbar", thickness=8,
                        troughcolor=Theme.PROGRESS_BG, background=Theme.ACCENT,
                        bordercolor=Theme.BG_CARD, lightcolor=Theme.ACCENT, darkcolor=Theme.ACCENT)
        style.configure("TMenubutton", background=Theme.BG_INPUT, foreground=Theme.TEXT,
                        bordercolor=Theme.BG_INPUT, arrowcolor=Theme.TEXT)

    # ─────────── 计时引擎回调 ───────────
    def _on_tick(self, remaining, total, phase):
        self.root.after(0, lambda: self._update_timer(remaining, total, phase))

    def _on_phase_change(self, phase, cycle, total_cycles):
        self.root.after(0, lambda: self._update_phase_display(phase, cycle, total_cycles))

    def _on_phase_end(self, finished_phase, next_phase, cycle, total_cycles):
        """阶段结束 — 启动铃声 + 视觉特效 + 弹窗"""
        self.root.after(0, lambda: self._handle_phase_end(finished_phase, next_phase, cycle, total_cycles))

    def _on_complete(self):
        self.root.after(0, self._handle_complete)

    # ─────────── 阶段结束处理 ───────────
    def _handle_phase_end(self, finished_phase, next_phase, cycle, total_cycles):
        if finished_phase == Phase.FOCUS:
            self.stats.record_focus(self.config.get("focus_time", 25))
            self._refresh_stats()
            self.notifier.notify_focus_end(cycle + 1, total_cycles)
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

    # ─────────── 提醒弹窗（v3 重构） ───────────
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

        # 居中
        popup.update_idletasks()
        sw, sh = popup.winfo_screenwidth(), popup.winfo_screenheight()
        popup.geometry(f"+{(sw - 420) // 2}+{(sh - 320) // 2}")

        color = Theme.ACCENT_ALERT if alert_type == "focus" else Theme.ACCENT_REST
        icon = "🎯" if alert_type == "focus" else "☕"

        tk.Label(popup, text=f"{icon} {title}", font=("Segoe UI", 16, "bold"),
                 bg=Theme.BG, fg=color).pack(pady=(25, 10))
        tk.Label(popup, text=message, font=("Segoe UI", 11),
                 bg=Theme.BG, fg=Theme.TEXT, wraplength=380, justify="center").pack(pady=(0, 15))

        # ── 三按钮布局 ──
        btn_row = tk.Frame(popup, bg=Theme.BG)
        btn_row.pack(pady=(0, 20))

        # 按钮 1: 进入下一阶段（休息/专注）
        if alert_type == "focus":
            btn1_text = "☕ 开始休息"
            btn1_color = Theme.ACCENT_REST
        else:
            btn1_text = "🎯 开始专注"
            btn1_color = Theme.ACCENT_FOCUS

        tk.Button(btn_row, text=btn1_text, font=("Segoe UI", 11, "bold"),
                  bg=btn1_color, fg="white", bd=0, width=12, height=1, cursor="hand2",
                  command=self._on_alert_confirm).pack(side="left", padx=5)

        # 按钮 2: 只停止铃声（不进入下一阶段）
        tk.Button(btn_row, text="🔇 停止铃声", font=("Segoe UI", 10),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, width=10, height=1, cursor="hand2",
                  command=self._on_alert_stop_sound).pack(side="left", padx=5)

        # 按钮 3: 关闭弹窗（不停止铃声）
        tk.Button(btn_row, text="✕ 关闭", font=("Segoe UI", 10),
                  bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM, bd=0, width=8, height=1, cursor="hand2",
                  command=self._on_alert_close).pack(side="left", padx=5)

        self.alert_popup = popup

        # 启动弹窗抖动效果
        self.visual.shake_window(popup)

    def _on_alert_confirm(self):
        """用户确认 — 停止铃声 + 视觉特效 + 进入下一阶段"""
        self.notifier.stop_alert()
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None
        if self.engine.is_alerting:
            self.engine.confirm_alert()

    def _on_alert_stop_sound(self):
        """只停止铃声和视觉特效，不进入下一阶段，计时继续"""
        self.notifier.stop_alert()

    def _on_alert_close(self):
        """关闭弹窗（铃声继续）"""
        if self.alert_popup and self.alert_popup.winfo_exists():
            self.alert_popup.destroy()
        self.alert_popup = None

    # ─────────── 显示更新 ───────────
    def _update_timer(self, remaining, total, phase):
        if phase == Phase.ALERTING:
            # ALERTING 状态：显示超时计时
            mm = remaining // 60
            ss = remaining % 60
            self.time_label.config(text=f"+{mm:02d}:{ss:02d}", fg=Theme.ACCENT_ALERT)
            self.overtime_label.config(text="⏰ 已超时，请确认")
            self.progress["value"] = 100
        else:
            mm = remaining // 60
            ss = remaining % 60
            self.time_label.config(text=f"{mm:02d}:{ss:02d}")
            self.overtime_label.config(text="")
            if total > 0:
                self.progress["value"] = (1 - remaining / total) * 100
            else:
                self.progress["value"] = 0

    def _update_phase_display(self, phase, cycle, total_cycles):
        if phase == Phase.FOCUS:
            self.phase_label.config(text="专注中", fg=Theme.ACCENT_FOCUS)
            self.cycle_label.config(text=f"第 {cycle} / {total_cycles} 轮")
            self.time_label.config(fg=Theme.TEXT_BRIGHT)
            self.start_btn.config(text="⏸ 暂停", bg=Theme.ACCENT_PAUSE, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self._update_progress_color(Theme.ACCENT_FOCUS)

        elif phase == Phase.SHORT_REST:
            self.phase_label.config(text="短休息", fg=Theme.ACCENT_REST)
            self.cycle_label.config(text=f"已完成 {cycle} / {total_cycles} 轮")
            self.start_btn.config(text="▶ 继续", bg=Theme.ACCENT_REST, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self._update_progress_color(Theme.ACCENT_REST)

        elif phase == Phase.LONG_REST:
            self.phase_label.config(text="长休息", fg=Theme.ACCENT_REST)
            self.cycle_label.config(text=f"已完成 {cycle} / {total_cycles} 轮")
            self.start_btn.config(text="▶ 继续", bg=Theme.ACCENT_REST, state="normal")
            self.skip_btn.config(state="normal")
            self.stop_btn.config(state="normal")
            self._update_progress_color(Theme.ACCENT_REST)

        elif phase == Phase.PAUSED:
            self.phase_label.config(text="已暂停", fg=Theme.ACCENT_PAUSE)
            self.start_btn.config(text="▶ 继续", bg=Theme.ACCENT, state="normal")
            self.skip_btn.config(state="disabled")
            self.stop_btn.config(state="normal")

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

    # ─────────── 按钮事件 ───────────
    def _toggle_start(self):
        if self.engine.is_alerting:
            self._on_alert_confirm()
        elif self.engine.is_running and not self.engine.is_paused:
            self.engine.pause()
        elif self.engine.is_paused:
            self.engine.resume()
        else:
            self.engine.start()

    def _skip(self):
        if messagebox.askyesno("跳过", "确定要跳过当前阶段吗？", parent=self.root):
            self.notifier.stop_alert()
            if self.alert_popup and self.alert_popup.winfo_exists():
                self.alert_popup.destroy()
            self.engine.skip()

    def _stop(self):
        if messagebox.askyesno("停止", "确定要停止当前专注计划吗？", parent=self.root):
            self.notifier.stop_alert()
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
        """把计划的全部字段应用到当前配置"""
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
        self.stat_rest_count.config(text=str(summary["rest_count"]))

    # ─────────── 全部完成 ───────────
    def _handle_complete(self):
        self._refresh_stats()
        self.notifier.notify_all_complete()
        messagebox.showinfo("全部完成",
                            "恭喜！你已完成所有专注计划。\n"
                            f"今日专注 {self.stats.get_today_summary()['focus_minutes']} 分钟，"
                            f"完成 {self.stats.get_today_summary()['focus_count']} 轮。",
                            parent=self.root)

    # ─────────── 设置窗口 ───────────
    def _open_settings(self):
        SettingsWindow(self.root, self.config, self)

    # ─────────── 关闭 ───────────
    def _on_close(self):
        if self.engine.is_running and not self.engine.is_paused:
            reply = messagebox.askyesnocancel(
                "确认退出", "专注计划正在进行中，确定要退出吗？\n\n"
                "选择「是」退出程序\n选择「否」最小化到后台",
                parent=self.root)
            if reply is None:
                return
            elif reply:
                self.notifier.stop_alert()
                self.engine.stop()
                self.root.destroy()
            else:
                self.root.iconify()
        else:
            self.notifier.stop_alert()
            self.root.destroy()


# ═══════════════════ 设置窗口（分页） ═══════════════════
class SettingsWindow:
    def __init__(self, parent, config, app):
        self.config = config
        self.app = app
        self.win = tk.Toplevel(parent)
        self.win.title("设置")
        self.win.geometry("500x580")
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
        ]
        for key, label in tabs:
            btn = tk.Button(tab_frame, text=label, font=("Segoe UI", 9),
                            bg=Theme.BG_CARD if self.current_page.get() == key else Theme.BG_INPUT,
                            fg=Theme.TEXT_BRIGHT if self.current_page.get() == key else Theme.TEXT_DIM,
                            bd=0, padx=12, pady=4, cursor="hand2",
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
        self._switch_page("time")

    def _switch_page(self, key):
        self.current_page.set(key)
        for k, btn in self.tab_buttons.items():
            if k == key:
                btn.config(bg=Theme.BG_CARD, fg=Theme.TEXT_BRIGHT)
            else:
                btn.config(bg=Theme.BG_INPUT, fg=Theme.TEXT_DIM)
        pages = {"time": self.page_time, "alert": self.page_alert,
                 "sound": self.page_sound, "plans": self.page_plans}
        for k, page in pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()

    # ──────── 时间设置页 ────────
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

    # ──────── 提醒设置页 ────────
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

        # 说明
        tk.Label(page, text="💡 v3 改进：铃声提醒后不再自动跳过，\n"
                            "需要你手动确认进入下一阶段。\n"
                            "停止铃声只暂停声音，计时继续。",
                 font=("Segoe UI", 8), bg=Theme.BG, fg=Theme.TEXT_DIM,
                 justify="left").pack(anchor="w", pady=(10, 0))

    # ──────── 铃声设置页 ────────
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
                                        bd=0, height=5, selectbackground=Theme.ACCENT,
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
        self.preview_status_label = tk.Label(page, textvariable=self.preview_status_var,
                                             font=("Segoe UI", 8), bg=Theme.BG,
                                             fg=Theme.TEXT_DIM)
        self.preview_status_label.pack(anchor="w", pady=(5, 0))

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

        def make_preview_button(parent, var, default_key):
            def do_preview():
                sound_val = var.get()
                display_name = sound_val
                path = self.app.notifier._resolve_sound_path(sound_val)
                if not path:
                    messagebox.showinfo("提示", f"铃声「{sound_val}」是内置蜂鸣，无法预览进度",
                                        parent=self.win)
                    try:
                        self.app.notifier._play_legacy_builtin(sound_val)
                    except Exception:
                        pass
                    return
                self._start_preview(path, display_name)
            return tk.Button(parent, text="▶", font=("Segoe UI", 8),
                            bg=Theme.BG_INPUT, fg=Theme.TEXT, bd=0, padx=6, cursor="hand2",
                            command=do_preview)

        # 专注结束铃声
        row1 = tk.Frame(self.sound_selectors_frame, bg=Theme.BG)
        row1.pack(fill="x", pady=(2, 0))
        tk.Label(row1, text="专注结束铃声", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")
        if not hasattr(self, "sf_focus_var"):
            self.sf_focus_var = tk.StringVar(value=self.config.get("sound_focus_end", "ding-dong"))
        make_preview_button(row1, self.sf_focus_var, "ding-dong").pack(side="right")

        focus_display = self._sound_to_display(self.sf_focus_var.get(), builtin_map)
        self.sf_focus_display_var = tk.StringVar(value=focus_display)
        ttk.OptionMenu(self.sound_selectors_frame, self.sf_focus_display_var,
                       focus_display, *all_items,
                       command=make_resolver(self.sf_focus_var, "ding-dong")).pack(fill="x", pady=(0, 5))

        # 休息结束铃声
        row2 = tk.Frame(self.sound_selectors_frame, bg=Theme.BG)
        row2.pack(fill="x", pady=(2, 0))
        tk.Label(row2, text="休息结束铃声", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")
        if not hasattr(self, "sf_rest_var"):
            self.sf_rest_var = tk.StringVar(value=self.config.get("sound_rest_end", "morning-bell"))
        make_preview_button(row2, self.sf_rest_var, "morning-bell").pack(side="right")

        rest_display = self._sound_to_display(self.sf_rest_var.get(), builtin_map)
        self.sf_rest_display_var = tk.StringVar(value=rest_display)
        ttk.OptionMenu(self.sound_selectors_frame, self.sf_rest_display_var,
                       rest_display, *all_items,
                       command=make_resolver(self.sf_rest_var, "morning-bell")).pack(fill="x", pady=(0, 5))

        # 全部完成铃声
        row3 = tk.Frame(self.sound_selectors_frame, bg=Theme.BG)
        row3.pack(fill="x", pady=(2, 0))
        tk.Label(row3, text="全部完成铃声", font=("Segoe UI", 9),
                 bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")
        if not hasattr(self, "sf_complete_var"):
            self.sf_complete_var = tk.StringVar(value=self.config.get("sound_complete", "fanfare"))
        make_preview_button(row3, self.sf_complete_var, "fanfare").pack(side="right")

        complete_display = self._sound_to_display(self.sf_complete_var.get(), builtin_map)
        self.sf_complete_display_var = tk.StringVar(value=complete_display)
        ttk.OptionMenu(self.sound_selectors_frame, self.sf_complete_display_var,
                       complete_display, *all_items,
                       command=make_resolver(self.sf_complete_var, "fanfare")).pack(fill="x", pady=(0, 10))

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
                messagebox.showinfo("成功", f"已导入：{name}\n可在上方下拉选择作为铃声", parent=self.win)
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
        self._start_preview(path, filename)

    def _start_preview(self, filepath, display_name=""):
        ok = self.app.notifier.play_preview(filepath)
        if not ok:
            messagebox.showerror("错误", f"播放失败：文件不存在", parent=self.win)
            return
        self.preview_status_var.set(f"▶ 正在播放: {display_name}  ...")
        self.preview_progress["value"] = 0
        self.preview_progress["maximum"] = 100
        self._preview_file_label = display_name
        if self._preview_timer_id:
            self.win.after_cancel(self._preview_timer_id)
        self._preview_timer_id = self.win.after(300, self._poll_preview_progress)

    def _poll_preview_progress(self):
        is_playing, pos_ms, length_ms = self.app.notifier.get_play_status()
        if is_playing and length_ms > 0:
            pct = (pos_ms / length_ms) * 100
            self.preview_progress["value"] = pct
            pos_s = pos_ms / 1000
            len_s = length_ms / 1000
            self.preview_status_var.set(
                f"▶ 正在播放: {getattr(self, '_preview_file_label', '')}  "
                f"{pos_s:.1f}s / {len_s:.1f}s"
            )
            self._preview_timer_id = self.win.after(200, self._poll_preview_progress)
        elif is_playing and length_ms == 0:
            self.preview_status_var.set(f"▶ 正在播放: {getattr(self, '_preview_file_label', '')}")
            self._preview_timer_id = self.win.after(500, self._poll_preview_progress)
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
            self.app.notifier._mci_stop()
            try:
                os.remove(path)
                self._refresh_music_list()
                self._rebuild_sound_selectors()
            except Exception as e:
                messagebox.showerror("错误", f"删除失败：{e}", parent=self.win)

    # ──────── 计划管理页 ────────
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
        self.plans_tree.column("focus", width=50)
        self.plans_tree.column("short", width=50)
        self.plans_tree.column("long", width=50)
        self.plans_tree.column("interval", width=70)
        self.plans_tree.column("cycles", width=50)
        self.plans_tree.pack(fill="both", expand=True)
        self._refresh_plans_tree()

        detail_frame = tk.LabelFrame(page, text="计划详情", font=("Segoe UI", 9),
                                     bg=Theme.BG_CARD, fg=Theme.TEXT, bd=1, relief="flat", labelanchor="n")
        detail_frame.pack(fill="x", pady=5)

        self.detail_label = tk.Label(detail_frame, text="选择上方计划查看详情", font=("Segoe UI", 9),
                                     bg=Theme.BG_CARD, fg=Theme.TEXT_DIM, justify="left", anchor="w")
        self.detail_label.pack(fill="x", padx=8, pady=5)
        self.plans_tree.bind("<<TreeviewSelect>>", self._on_plan_select)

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

    def _on_plan_select(self, event):
        sel = self.plans_tree.selection()
        if not sel:
            return
        name = self.plans_tree.item(sel[0], "text")
        plan = self.config.get_plan(name)
        if plan:
            detail = (
                f"名称：{plan['name']}\n"
                f"专注 {plan.get('focus_time', '?')}分 / 短休 {plan.get('short_rest', '?')}分 / "
                f"长休 {plan.get('long_rest', '?')}分\n"
                f"长休间隔：每 {plan.get('long_rest_interval', '?')} 轮\n"
                f"总轮数：{plan.get('total_cycles', '?')} 轮\n"
                f"专注结束铃声：{plan.get('sound_focus_end', '默认')}\n"
                f"休息结束铃声：{plan.get('sound_rest_end', '默认')}\n"
                f"完成铃声：{plan.get('sound_complete', '默认')}\n"
                f"连续铃声：{'是' if plan.get('continuous_alert', True) else '否'}  "
                f"持续 {plan.get('alert_duration', '?')}秒"
            )
            self.detail_label.config(text=detail)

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

    # ──────── 保存 ────────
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
        self.config.set("sound_focus_end", self.sf_focus_var.get())
        self.config.set("sound_rest_end", self.sf_rest_var.get())
        self.config.set("sound_complete", self.sf_complete_var.get())

        if self.app and not self.app.engine.is_running:
            self.app._update_display_idle()
        messagebox.showinfo("成功", "设置已保存", parent=self.win)
        self.win.destroy()

    # ──────── 辅助 ────────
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
        self.plan = plan

        self.win = tk.Toplevel(parent)
        self.win.title("编辑计划" if self.editing else "新建计划")
        self.win.geometry("420x560")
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
        self.sf_focus_var = tk.StringVar(value=p.get("sound_focus_end", "ding-dong"))
        self.sf_rest_var = tk.StringVar(value=p.get("sound_rest_end", "morning-bell"))
        self.sf_complete_var = tk.StringVar(value=p.get("sound_complete", "fanfare"))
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

        tk.Label(content, text="铃声设置", font=("Segoe UI", 10, "bold"),
                 bg=Theme.BG, fg=Theme.TEXT).pack(anchor="w", pady=(8, 3))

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

        for label_text, var in [("专注结束", self.sf_focus_var),
                                ("休息结束", self.sf_rest_var),
                                ("全部完成", self.sf_complete_var)]:
            row = tk.Frame(content, bg=Theme.BG)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label_text, font=("Segoe UI", 9),
                     bg=Theme.BG, fg=Theme.TEXT_DIM).pack(side="left")
            current_display = var.get()
            for disp, fn in builtin_map.items():
                if fn == var.get():
                    current_display = disp
                    break
            display_var = tk.StringVar(value=current_display)
            def make_resolver(dvar, bmap, ovar):
                def resolver(val):
                    if val in bmap:
                        ovar.set(bmap[val])
                    else:
                        ovar.set(val)
                return resolver
            ttk.OptionMenu(row, display_var, current_display, *all_items,
                           command=make_resolver(display_var, builtin_map, var)).pack(side="right")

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
            "sound_focus_end": self.sf_focus_var.get(),
            "sound_rest_end": self.sf_rest_var.get(),
            "sound_complete": self.sf_complete_var.get(),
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
    root = tk.Tk()
    app = StudyOnTimeApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
