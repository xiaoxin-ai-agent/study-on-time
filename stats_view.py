"""
统计图表视图模块 v5
- 7天专注柱状图（Canvas绘制）
- 会话历史表格（Treeview）
- 连续打卡/完成率/总累计 概览
"""
import tkinter as tk
from tkinter import ttk
from theme import Theme
from datetime import date


class StatsView:
    def __init__(self, parent, stats, root):
        self.stats = stats
        self.root = root
        self.frame = tk.Frame(parent, bg=Theme.BG)
        self._build()

    def _build(self):
        self._build_overview()
        self._build_chart()
        self._build_history()

    def _build_overview(self):
        overview = tk.Frame(self.frame, bg=Theme.BG_CARD)
        overview.pack(fill="x", padx=5, pady=5)

        streak = self.stats.get_streak()
        total = self.stats.get_total_focus_minutes()
        rate = self.stats.get_completion_rate()
        week_data = self.stats.get_week_data()
        week_total = sum(d["focus_minutes"] for d in week_data)

        items = [
            (str(streak), "连续打卡", Theme.ACCENT),
            (f"{total}m", "总累计", Theme.GREEN),
            (f"{week_total}m", "本周专注", Theme.ACCENT_FOCUS),
            (f"{rate:.0%}", "完成率", Theme.ACCENT_REST),
        ]
        for i, (val, label, color) in enumerate(items):
            tk.Label(overview, text=val, font=("Segoe UI", 18, "bold"),
                     bg=Theme.BG_CARD, fg=color).grid(row=0, column=i, padx=15, pady=(8, 0))
            tk.Label(overview, text=label, font=("Segoe UI", 8),
                     bg=Theme.BG_CARD, fg=Theme.TEXT_DIM).grid(row=1, column=i, padx=15, pady=(0, 8))

    def _build_chart(self):
        chart_frame = tk.Frame(self.frame, bg=Theme.BG_CARD)
        chart_frame.pack(fill="both", expand=True, padx=5, pady=5)

        tk.Label(chart_frame, text="最近7天专注时长", font=("Segoe UI", 10, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(anchor="w", padx=10, pady=(8, 4))

        self.canvas = tk.Canvas(chart_frame, height=160, bg=Theme.BG_CARD,
                                highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self.canvas.bind("<Configure>", lambda e: self._draw_chart())

        self._draw_chart()

    def _draw_chart(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 10 or h < 10:
            self.root.after(100, self._draw_chart)
            return

        week_data = self.stats.get_week_data()
        max_min = max((d["focus_minutes"] for d in week_data), default=60)
        if max_min < 60:
            max_min = 60

        padding_left = 36
        padding_bottom = 24
        padding_top = 10
        chart_w = w - padding_left - 10
        chart_h = h - padding_bottom - padding_top
        bar_width = chart_w / 7 * 0.6
        bar_gap = chart_w / 7 * 0.4

        # Y轴刻度线
        for i in range(5):
            y = padding_top + chart_h * (1 - i / 4)
            val = int(max_min * i / 4)
            c.create_line(padding_left, y, w - 10, y, fill=Theme.BG_INPUT, dash=(2, 3))
            c.create_text(padding_left - 4, y, text=str(val), anchor="e",
                          font=("Segoe UI", 7), fill=Theme.TEXT_DIM)

        # 柱子
        for i, d in enumerate(week_data):
            x = padding_left + (chart_w / 7) * i + bar_gap / 2
            bar_h = (d["focus_minutes"] / max_min) * chart_h if max_min > 0 else 0
            y_top = padding_top + chart_h - bar_h
            y_bottom = padding_top + chart_h

            color = Theme.ACCENT_FOCUS if d["focus_minutes"] > 0 else Theme.BG_INPUT
            c.create_rectangle(x, y_top, x + bar_width, y_bottom, fill=color, outline="")

            # 数值标签
            if d["focus_minutes"] > 0:
                c.create_text(x + bar_width / 2, y_top - 6,
                              text=str(d["focus_minutes"]), font=("Segoe UI", 7),
                              fill=Theme.TEXT_BRIGHT)

            # X轴标签
            today = date.today().isoformat()
            label = "今天" if d["date"] == today else d["weekday_name"]
            c.create_text(x + bar_width / 2, h - 8, text=label,
                          font=("Segoe UI", 7), fill=Theme.TEXT_DIM)

    def _build_history(self):
        hist_frame = tk.Frame(self.frame, bg=Theme.BG_CARD)
        hist_frame.pack(fill="both", expand=True, padx=5, pady=5)

        tk.Label(hist_frame, text="会话历史", font=("Segoe UI", 10, "bold"),
                 bg=Theme.BG_CARD, fg=Theme.TEXT).pack(anchor="w", padx=10, pady=(8, 4))

        columns = ("date", "time", "type", "task", "duration", "status")
        self.tree = ttk.Treeview(hist_frame, columns=columns, show="headings", height=8)
        self.tree.heading("date", text="日期")
        self.tree.heading("time", text="时间")
        self.tree.heading("type", text="类型")
        self.tree.heading("task", text="任务")
        self.tree.heading("duration", text="时长")
        self.tree.heading("status", text="状态")
        self.tree.column("date", width=80)
        self.tree.column("time", width=50)
        self.tree.column("type", width=60)
        self.tree.column("task", width=160)
        self.tree.column("duration", width=50)
        self.tree.column("status", width=60)

        style = ttk.Style()
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                        fieldbackground=Theme.BG_CARD, borderwidth=0)
        style.configure("Treeview.Heading", background=Theme.BG_INPUT,
                        foreground=Theme.TEXT, borderwidth=0)
        style.map("Treeview", background=[("selected", Theme.ACCENT)])
        # 行字体颜色 tag 双保险：确保随主题变化（style 缓存在部分环境下不即时刷新）
        self.tree.tag_configure("row", foreground=Theme.TEXT)
        self.tree.tag_configure("heading_btn", background=Theme.BG_INPUT)

        self.tree.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        self._refresh_history()

    def _refresh_history(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        sessions = self.stats.get_all_sessions(days=7)
        type_map = {"focus": "专注", "short_rest": "短休", "long_rest": "长休"}
        status_map = {True: "完成", False: "放弃"}
        for s in sessions[:50]:
            self.tree.insert("", "end", tags=("row",), values=(
                s.get("date", ""),
                s.get("time", ""),
                type_map.get(s.get("type", ""), s.get("type", "")),
                s.get("task", "") or "—",
                f'{s.get("minutes", 0)}m',
                status_map.get(s.get("completed", True), "—"),
            ))

    def refresh_theme(self):
        """主题切换时刷新表格颜色"""
        self.tree.tag_configure("row", foreground=Theme.TEXT)
        style = ttk.Style()
        style.configure("Treeview", background=Theme.BG_CARD, foreground=Theme.TEXT,
                        fieldbackground=Theme.BG_CARD, borderwidth=0)
        style.configure("Treeview.Heading", background=Theme.BG_INPUT,
                        foreground=Theme.TEXT, borderwidth=0)
        self._refresh_history()

    def refresh(self):
        """刷新所有统计视图"""
        self._draw_chart()
        self._refresh_history()
