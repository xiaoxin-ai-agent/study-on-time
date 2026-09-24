"""
统计图表视图模块 v7
- 概览卡片: 连续打卡 / 总累计 / 本周专注 / 完成率
- 7天专注柱状图 (Canvas 圆角柱, 今日 accent 高亮)
- 会话历史表格 (状态列彩色圆点)
"""
import tkinter as tk
from tkinter import ttk
from theme import Theme, mix, lighten
from rounded_widgets import RoundedFrame, round_rect
from datetime import date

FONT = "Segoe UI"


class StatsView:
    def __init__(self, parent, stats, root):
        self.stats = stats
        self.root = root
        self.frame = tk.Frame(parent, bg=Theme.bg)
        self._build()

    def _build(self):
        self._build_overview()
        self._build_chart()
        self._build_history()

    # ---- 概览卡片 ----
    def _build_overview(self):
        T = Theme
        card = RoundedFrame(self.frame, bg=T.card, outline=T.card_border,
                            radius=14, anchor="center")
        card.pack(fill="x", padx=6, pady=(6, 4))

        streak = self.stats.get_streak()
        total = self.stats.get_total_focus_minutes()
        rate = self.stats.get_completion_rate()
        week_data = self.stats.get_week_data()
        week_total = sum(d["focus_minutes"] for d in week_data)

        items = [
            (str(streak), "连续打卡", T.pomo),
            (f"{total}m", "总累计", T.brk),
            (f"{week_total}m", "本周专注", T.accent),
            (f"{rate:.0%}", "完成率", T.brk),
        ]
        for i, (val, label, color) in enumerate(items):
            cell = tk.Frame(card.inner, bg=T.card)
            cell.grid(row=0, column=i, padx=10, pady=10)
            tk.Label(cell, text=val, font=(FONT, 17, "bold"),
                     bg=T.card, fg=color).pack()
            tk.Label(cell, text=label, font=(FONT, 8),
                     bg=T.card, fg=T.subtle).pack(pady=(1, 0))
            if i < 3:
                sep = tk.Frame(card.inner, bg=T.grid, width=1)
                sep.grid(row=0, column=i * 2 + 1, sticky="ns", pady=12)
        card.inner.grid_columnconfigure((0, 2, 4, 6), weight=1)

    # ---- 柱状图卡片 ----
    def _build_chart(self):
        T = Theme
        card = RoundedFrame(self.frame, bg=T.card, outline=T.card_border, radius=14)
        card.pack(fill="both", expand=True, padx=6, pady=4)

        tk.Label(card.inner, text="最近 7 天专注时长", font=(FONT, 10, "bold"),
                 bg=T.card, fg=T.fg).pack(anchor="w", padx=14, pady=(10, 2))

        self.canvas = tk.Canvas(card.inner, height=150, bg=T.card,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.canvas.bind("<Configure>", lambda e: self._draw_chart())
        self._draw_chart()

    def _draw_chart(self):
        T = Theme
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

        pad_left, pad_bottom, pad_top = 34, 22, 14
        chart_w = w - pad_left - 10
        chart_h = h - pad_bottom - pad_top
        slot = chart_w / 7
        bar_w = min(slot * 0.52, 34)
        today = date.today().isoformat()

        # Y 轴网格线 + 刻度
        for i in range(5):
            y = pad_top + chart_h * (1 - i / 4)
            val = int(max_min * i / 4)
            c.create_line(pad_left, y, w - 8, y, fill=T.grid, dash=(2, 3))
            c.create_text(pad_left - 5, y, text=str(val), anchor="e",
                          font=(FONT, 7), fill=T.subtle)

        # 圆角柱
        for i, d in enumerate(week_data):
            x_center = pad_left + slot * i + slot / 2
            minutes = d["focus_minutes"]
            bar_h = (minutes / max_min) * chart_h if max_min > 0 else 0
            bar_h = max(bar_h, 3) if minutes > 0 else 2
            y_top = pad_top + chart_h - bar_h
            y_bot = pad_top + chart_h

            is_today = d["date"] == today
            if minutes > 0:
                color = T.accent if is_today else T.pomo
                # 顶部亮色渐变 (两段近似)
                round_rect(c, x_center - bar_w / 2, y_top,
                           x_center + bar_w / 2, y_bot, 4,
                           fill=color, outline="")
                if bar_h > 10:
                    round_rect(c, x_center - bar_w / 2, y_top,
                               x_center + bar_w / 2, y_top + min(10, bar_h / 2),
                               4, fill=lighten(color, 0.18), outline="")
            else:
                # 空数据: 短灰色底柱
                round_rect(c, x_center - bar_w / 2, y_bot - 2,
                           x_center + bar_w / 2, y_bot, 1,
                           fill=T.grid, outline="")

            if minutes > 0:
                c.create_text(x_center, y_top - 7, text=str(minutes),
                              font=(FONT, 7, "bold"),
                              fill=T.fg if is_today else T.subtle)

            label = "今天" if is_today else d["weekday_name"]
            c.create_text(x_center, h - 8, text=label,
                          font=(FONT, 7, "bold" if is_today else "normal"),
                          fill=T.accent if is_today else T.subtle)

    # ---- 历史卡片 ----
    def _build_history(self):
        T = Theme
        card = RoundedFrame(self.frame, bg=T.card, outline=T.card_border, radius=14)
        card.pack(fill="both", expand=True, padx=6, pady=4)

        tk.Label(card.inner, text="会话历史", font=(FONT, 10, "bold"),
                 bg=T.card, fg=T.fg).pack(anchor="w", padx=14, pady=(10, 2))

        columns = ("date", "time", "type", "task", "duration", "status")
        self.tree = ttk.Treeview(card.inner, columns=columns, show="headings", height=7)
        self.tree.heading("date", text="日期")
        self.tree.heading("time", text="时间")
        self.tree.heading("type", text="类型")
        self.tree.heading("task", text="任务")
        self.tree.heading("duration", text="时长")
        self.tree.heading("status", text="状态")
        self.tree.column("date", width=78, anchor="center")
        self.tree.column("time", width=48, anchor="center")
        self.tree.column("type", width=52, anchor="center")
        self.tree.column("task", width=170)
        self.tree.column("duration", width=48, anchor="center")
        self.tree.column("status", width=70, anchor="center")

        style = ttk.Style()
        style.configure("Stats.Treeview", background=T.card, foreground=T.fg,
                        fieldbackground=T.card, borderwidth=0, rowheight=24)
        style.configure("Stats.Treeview.Heading", background=T.card,
                        foreground=T.subtle, borderwidth=0, font=(FONT, 8))
        style.map("Stats.Treeview",
                  background=[("selected", T.accent_tint)],
                  foreground=[("selected", T.accent)])
        self.tree["style"] = "Stats.Treeview"

        # 行标签: 完成=正常, 放弃=淡色
        self.tree.tag_configure("done", foreground=T.fg)
        self.tree.tag_configure("abandon", foreground=T.subtle)

        self.tree.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._refresh_history()

    def _refresh_history(self):
        T = Theme
        for item in self.tree.get_children():
            self.tree.delete(item)
        sessions = self.stats.get_all_sessions(days=7)
        type_map = {"focus": "专注", "short_rest": "短休", "long_rest": "长休"}
        for s in sessions[:60]:
            completed = s.get("completed", True)
            status = f"● 完成" if completed else f"● 放弃"
            self.tree.insert("", "end", tags=("done" if completed else "abandon",),
                             values=(
                s.get("date", ""),
                s.get("time", ""),
                type_map.get(s.get("type", ""), s.get("type", "")),
                s.get("task", "") or "—",
                f'{s.get("minutes", 0)}m',
                status,
            ))

    def refresh(self):
        """刷新所有统计视图"""
        self._draw_chart()
        self._refresh_history()
