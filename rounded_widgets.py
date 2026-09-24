"""
圆角组件库 v7.0 - Canvas 自绘现代 UI 组件

tkinter 原生控件无圆角/无现代样式, 此模块用 Canvas 自绘:
  RoundedFrame    圆角卡片容器 (内嵌 Frame 承载内容)
  RoundedButton   圆角按钮 (描边 / 按压 / 禁用 / 矢量图标)
  IconButton      矢量图标按钮 (hover 圆角底色)
  ToggleSwitch    iOS 风格开关
  NumberStepper   数字步进器 (- N +)
  DropdownButton  下拉按钮 + PopupMenu 主题化菜单
  draw_icon       20+ 个矢量图标 (线条风格, 替代 emoji)

所有组件支持 set_colors() 用于主题切换原地换肤。
"""
import tkinter as tk
import tkinter.font as tkfont
import math


def _round_pts(x1, y1, x2, y2, r, steps=6):
    """生成圆角矩形平滑多边形点集"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = []
    corners = [
        (x2 - r, y2 - r, 0.0),      # 右下
        (x1 + r, y2 - r, 90.0),     # 左下
        (x1 + r, y1 + r, 180.0),    # 左上
        (x2 - r, y1 + r, 270.0),    # 右上
    ]
    for cx, cy, start in corners:
        for i in range(steps + 1):
            a = math.radians(start + 90.0 * i / steps)
            pts.extend([cx + r * math.cos(a), cy + r * math.sin(a)])
    return pts


def round_rect(c, x1, y1, x2, y2, r, **kw):
    """在 canvas 上画圆角矩形（多边形近似）"""
    return c.create_polygon(_round_pts(x1, y1, x2, y2, r), smooth=True, **kw)


# ═══════════════════ 矢量图标 ═══════════════════

def _L(c, pts, color, wd):
    c.create_line(*pts, fill=color, width=wd, capstyle="round", joinstyle="round")


def _icon_play(c, cx, cy, s, color, wd, bg):
    r = s * 0.30
    pts = [cx - r * 0.7, cy - r, cx - r * 0.7, cy + r, cx + r, cy]
    c.create_polygon(pts, fill=color, outline=color, width=wd, joinstyle="round")


def _icon_pause(c, cx, cy, s, color, wd, bg):
    bw = s * 0.16
    for dx in (-s * 0.16, s * 0.16):
        _L(c, [cx + dx, cy - s * 0.26, cx + dx, cy + s * 0.26], color, bw)


def _icon_stop(c, cx, cy, s, color, wd, bg):
    r = s * 0.24
    round_rect(c, cx - r, cy - r, cx + r, cy + r, s * 0.08, fill=color, outline="")


def _icon_skip(c, cx, cy, s, color, wd, bg):
    # 三角 + 竖条
    r = s * 0.24
    pts = [cx - r, cy - r, cx - r, cy + r, cx + r * 0.5, cy]
    c.create_polygon(pts, fill=color, outline=color, width=wd, joinstyle="round")
    _L(c, [cx + r * 0.9, cy - r, cx + r * 0.9, cy + r], color, wd * 1.2)


def _icon_rewind(c, cx, cy, s, color, wd, bg):
    # 竖条 + 反三角
    r = s * 0.24
    _L(c, [cx - r * 0.9, cy - r, cx - r * 0.9, cy + r], color, wd * 1.2)
    pts = [cx + r, cy - r, cx + r, cy + r, cx - r * 0.5, cy]
    c.create_polygon(pts, fill=color, outline=color, width=wd, joinstyle="round")


def _icon_chart(c, cx, cy, s, color, wd, bg):
    base = cy + s * 0.30
    for dx, h in ((-s * 0.26, 0.42), (0.0, 0.68), (s * 0.26, 0.54)):
        _L(c, [cx + dx, base, cx + dx, base - s * h], color, s * 0.15)


def _icon_gear(c, cx, cy, s, color, wd, bg):
    r_in, r_out = s * 0.20, s * 0.36
    for i in range(8):
        a = math.radians(i * 45)
        _L(c, [cx + r_in * 1.3 * math.cos(a), cy + r_in * 1.3 * math.sin(a),
               cx + r_out * math.cos(a), cy + r_out * math.sin(a)], color, wd * 1.3)
    c.create_oval(cx - r_in, cy - r_in, cx + r_in, cy + r_in, outline=color, width=wd)


def _icon_sun(c, cx, cy, s, color, wd, bg):
    r = s * 0.18
    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
    for i in range(8):
        a = math.radians(i * 45 + 22)
        _L(c, [cx + s * 0.30 * math.cos(a), cy + s * 0.30 * math.sin(a),
               cx + s * 0.40 * math.cos(a), cy + s * 0.40 * math.sin(a)], color, wd)


def _icon_moon(c, cx, cy, s, color, wd, bg):
    r = s * 0.30
    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")
    # 用底色挖掉一块形成月牙
    r2 = s * 0.26
    ox, oy = cx + s * 0.14, cy - s * 0.10
    c.create_oval(ox - r2, oy - r2, ox + r2, oy + r2, fill=bg, outline="")


def _icon_pip(c, cx, cy, s, color, wd, bg):
    # 画中画: 外框 + 右下角小窗
    r = s * 0.32
    round_rect(c, cx - r, cy - r * 0.8, cx + r, cy + r * 0.8, s * 0.08,
               fill="", outline=color, width=wd)
    w2, h2 = s * 0.26, s * 0.18
    x2, y2 = cx + r - s * 0.06, cy + r * 0.8 - s * 0.06
    round_rect(c, x2 - w2, y2 - h2, x2, y2, s * 0.04, fill=color, outline="")


def _icon_chevron(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.22, cy - s * 0.08, cx, cy + s * 0.14, cx + s * 0.22, cy - s * 0.08],
       color, wd)


def _icon_check(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.26, cy + s * 0.02, cx - s * 0.06, cy + s * 0.22,
           cx + s * 0.28, cy - s * 0.20], color, wd)


def _icon_plus(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.24, cy, cx + s * 0.24, cy], color, wd)
    _L(c, [cx, cy - s * 0.24, cx, cy + s * 0.24], color, wd)


def _icon_minus(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.24, cy, cx + s * 0.24, cy], color, wd)


def _icon_minimize(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.18, cy + s * 0.12, cx + s * 0.18, cy + s * 0.12], color, wd)


def _icon_close(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.2, cy - s * 0.2, cx + s * 0.2, cy + s * 0.2], color, wd)
    _L(c, [cx - s * 0.2, cy + s * 0.2, cx + s * 0.2, cy - s * 0.2], color, wd)


def _icon_trash(c, cx, cy, s, color, wd, bg):
    _L(c, [cx - s * 0.26, cy - s * 0.16, cx + s * 0.26, cy - s * 0.16], color, wd)
    _L(c, [cx - s * 0.08, cy - s * 0.26, cx + s * 0.08, cy - s * 0.26], color, wd)
    pts = [cx - s * 0.20, cy - s * 0.10, cx - s * 0.14, cy + s * 0.28,
           cx + s * 0.14, cy + s * 0.28, cx + s * 0.20, cy - s * 0.10]
    c.create_line(*pts, fill=color, width=wd, capstyle="round", joinstyle="round")


def _icon_edit(c, cx, cy, s, color, wd, bg):
    # 铅笔: 斜线笔身 + 笔尖
    _L(c, [cx - s * 0.10, cy + s * 0.10, cx + s * 0.22, cy - s * 0.22], color, s * 0.16)
    pts = [cx - s * 0.26, cy + s * 0.26, cx - s * 0.04, cy + s * 0.16,
           cx - s * 0.16, cy + s * 0.04]
    c.create_polygon(pts, fill=color, outline="")


def _icon_music(c, cx, cy, s, color, wd, bg):
    # 八分音符
    c.create_oval(cx - s * 0.30, cy + s * 0.10, cx - s * 0.06, cy + s * 0.30,
                  fill=color, outline="")
    _L(c, [cx - s * 0.06, cy + s * 0.20, cx - s * 0.06, cy - s * 0.26], color, wd)
    _L(c, [cx - s * 0.06, cy - s * 0.26, cx + s * 0.24, cy - s * 0.16], color, wd)


def _icon_flame(c, cx, cy, s, color, wd, bg):
    u = s
    pts = [(0.50, -0.40), (0.60, -0.18), (0.72, -0.02), (0.76, 0.16),
           (0.64, 0.34), (0.50, 0.42), (0.34, 0.34), (0.24, 0.14),
           (0.26, -0.04), (0.38, -0.18)]
    c.create_polygon([p for px, py in pts for p in (cx + px * u, cy + py * u)],
                     fill=color, outline="", smooth=True)


def _icon_bell(c, cx, cy, s, color, wd, bg):
    c.create_arc(cx - s * 0.22, cy - s * 0.28, cx + s * 0.22, cy + s * 0.16,
                 start=0, extent=180, style="arc", outline=color, width=wd)
    _L(c, [cx - s * 0.22, cy - s * 0.06, cx - s * 0.22, cy + s * 0.14], color, wd)
    _L(c, [cx + s * 0.22, cy - s * 0.06, cx + s * 0.22, cy + s * 0.14], color, wd)
    _L(c, [cx - s * 0.28, cy + s * 0.14, cx + s * 0.28, cy + s * 0.14], color, wd)
    c.create_oval(cx - s * 0.05, cy + s * 0.20, cx + s * 0.05, cy + s * 0.30,
                  fill=color, outline="")


def _icon_clock(c, cx, cy, s, color, wd, bg):
    r = s * 0.32
    c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=wd)
    _L(c, [cx, cy, cx, cy - s * 0.18], color, wd)
    _L(c, [cx, cy, cx + s * 0.13, cy + s * 0.05], color, wd)


def _icon_target(c, cx, cy, s, color, wd, bg):
    for r, w in ((s * 0.32, wd), (s * 0.18, wd)):
        c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=w)
    r = s * 0.05
    c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")


def _icon_coffee(c, cx, cy, s, color, wd, bg):
    # 杯子 + 把手
    round_rect(c, cx - s * 0.24, cy - s * 0.14, cx + s * 0.14, cy + s * 0.26,
               s * 0.06, fill="", outline=color, width=wd)
    c.create_arc(cx + s * 0.08, cy - s * 0.06, cx + s * 0.32, cy + s * 0.16,
                 start=-90, extent=180, style="arc", outline=color, width=wd)
    _L(c, [cx - s * 0.30, cy + s * 0.32, cx + s * 0.30, cy + s * 0.32], color, wd)


ICONS = {
    "play": _icon_play, "pause": _icon_pause, "stop": _icon_stop,
    "skip": _icon_skip, "rewind": _icon_rewind, "chart": _icon_chart,
    "gear": _icon_gear, "sun": _icon_sun, "moon": _icon_moon,
    "pip": _icon_pip, "chevron": _icon_chevron, "check": _icon_check,
    "plus": _icon_plus, "minus": _icon_minus, "close": _icon_close,
    "minimize": _icon_minimize,
    "trash": _icon_trash, "edit": _icon_edit, "music": _icon_music,
    "flame": _icon_flame, "bell": _icon_bell, "clock": _icon_clock,
    "target": _icon_target, "coffee": _icon_coffee,
}


def draw_icon(c, name, cx, cy, size, color, wd=None, bg=None):
    """在 canvas 上绘制矢量图标。bg 仅个别图标(如 moon)需要用于镂空。"""
    fn = ICONS.get(name)
    if fn is None:
        return
    if wd is None:
        wd = max(1.2, size * 0.09)
    if bg is None:
        bg = c.cget("bg")
    fn(c, cx, cy, size, color, wd, bg)


# ═══════════════════ 圆角卡片 ═══════════════════
class RoundedFrame(tk.Frame):
    """圆角卡片: Canvas 画圆角背景 + 内嵌 Frame 放内容

    用法:
        rf = RoundedFrame(parent, bg="#fff", outline="#e0dedb", radius=16)
        rf.pack(fill="both", expand=True, padx=20, pady=10)
        tk.Label(rf.inner, ...).pack(...)
    """

    def __init__(self, parent, bg="#ffffff", outline="", radius=16,
                 padx=0, pady=0, anchor="nw", **kw):
        try:
            container_bg = parent["bg"]
        except (tk.TclError, TypeError, KeyError):
            container_bg = bg
        super().__init__(parent, bg=container_bg)
        self._bg = bg
        self._outline = outline
        self._radius = radius
        self._container_bg = container_bg
        self._anchor = anchor   # "nw"(默认) / "center"(水平居中)

        self.canvas = tk.Canvas(self, bg=container_bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=bg, bd=0)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")

        self._pad_x = padx   # 内容与圆角边的留白
        self._pad_y = pady
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.bind("<Configure>", self._on_outer_configure)
        # 首次布局同步（inner Configure 触发前 canvas 请求尺寸为 0）
        self._sync_size()
        self.after(10, self._sync_size)
        self.after(50, self._sync_size)
        self.after(200, self._sync_size)

    # 让外部 getattr 透传到 inner (pack/grid 常用)
    def pack(self, **kw):
        return super().pack(**kw)

    def _on_inner_configure(self, event):
        self._sync_size()

    def _sync_size(self):
        """把 inner 的请求尺寸同步给 canvas window（驱动外框撑开）

        若外框已被布局管理器拉伸（fill="both"/expand），则让 inner 跟随外框
        宽度铺满（内容用 fill="x" 时会横向填满），避免右侧留大片空白。
        """
        w = self.inner.winfo_reqwidth()
        h = self.inner.winfo_reqheight()
        x = self._pad_x
        y = self._pad_y
        outer_w = self.winfo_width()
        outer_h = self.winfo_height()
        stretched = outer_w > 1 and outer_w > w + self._pad_x * 2
        if stretched:
            # 跟随外框: inner 填满外框减去 padding
            w = max(w, outer_w - self._pad_x * 2)
        if self._anchor == "center" and not stretched:
            if outer_w > w:
                x = (outer_w - w) / 2
            if outer_h > h:
                y = (outer_h - h) / 2
        elif stretched:
            x = self._pad_x
            if outer_h > h:
                y = (outer_h - h) / 2
        self.canvas.coords(self._win, x, y)
        self.canvas.itemconfigure(self._win, width=max(0, w), height=max(0, h))
        # canvas 请求尺寸决定 RoundedFrame 自然尺寸（fill="x" 时高度由此而来）
        self.canvas.configure(width=w + self._pad_x * 2, height=h + self._pad_y * 2)

    def _on_outer_configure(self, event):
        self.redraw(event.width, event.height)
        self._sync_size()

    def redraw(self, w=None, h=None):
        if w is None:
            w = self.winfo_width()
        if h is None:
            h = self.winfo_height()
        if w < 4 or h < 4:
            return
        c = self.canvas
        c.delete("bg")
        r = self._radius
        pts = _round_pts(0.5, 0.5, w - 0.5, h - 0.5, r)
        c.create_polygon(pts, fill=self._bg, outline=self._outline,
                         width=1 if self._outline else 0, smooth=True, tags=("bg",))
        c.tag_lower("bg")

    def set_colors(self, bg=None, outline=None, container_bg=None):
        if bg is not None:
            self._bg = bg
            self.inner.configure(bg=bg)
        if outline is not None:
            self._outline = outline
        if container_bg is not None:
            self._container_bg = container_bg
            self.configure(bg=container_bg)
            self.canvas.configure(bg=container_bg)
        self.redraw()


# ═══════════════════ 圆角按钮 ═══════════════════
class RoundedButton(tk.Canvas):
    """圆角按钮: Canvas 自绘, hover/按压/禁用, 支持文字或矢量图标"""

    def __init__(self, parent, text="", icon=None, command=None, font=("Segoe UI", 10),
                 bg="#e5e3e0", fg="#2d2b30", hover="#d4d2ce", outline="",
                 radius=10, padx=12, pady=6, width=None, height=None,
                 tooltip=None, **kw):
        self._txt = text
        self._icon = icon
        self._cmd = command
        self._bg = bg
        self._fg = fg
        self._hover = hover
        self._outline = outline
        self._radius = radius
        self._padx = padx
        self._pady = pady
        self._font = font
        self._enabled = True
        self._hovering = False
        self._pressed = False

        if width and height:
            w, h = width, height
        else:
            tmp = tk.Label(parent, text=text if text else " ", font=font)
            tw = tmp.winfo_reqwidth() if text else (height - pady * 2)
            th = tmp.winfo_reqheight()
            tmp.destroy()
            w = (tw if text else th) + padx * 2
            h = th + pady * 2
        self._bw, self._bh = w, h

        try:
            container_bg = parent["bg"]
        except tk.TclError:
            container_bg = bg
        super().__init__(parent, width=w, height=h, bg=container_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._draw()

        self.bind("<Button-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        if tooltip:
            attach_tooltip(self, tooltip)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", self._on_leave)

    # ── 绘制 ──
    def _draw(self):
        self.delete("all")
        if not self._enabled:
            bg = self._mix(self._bg, self.cget("bg"), 0.55)
            fg = self._mix(self._fg, bg, 0.55)
        elif self._pressed:
            bg = self._mix(self._bg, "#000000", 0.12)
            fg = self._fg
        elif self._hovering:
            bg = self._hover
            fg = self._fg
        else:
            bg = self._bg
            fg = self._fg
        pts = _round_pts(1, 1, self._bw - 1, self._bh - 1, self._radius)
        self.create_polygon(pts, fill=bg, outline=self._outline or "",
                            width=1 if self._outline else 0, smooth=True)
        if self._icon:
            draw_icon(self, self._icon, self._bw / 2, self._bh / 2,
                      min(self._bh - self._pady * 2, 16), fg, bg=bg)
        if self._txt:
            self.create_text(self._bw / 2, self._bh / 2, text=self._txt,
                             font=self._font, fill=fg)

    @staticmethod
    def _mix(c1, c2, t):
        try:
            a = tuple(int(c1.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            b = tuple(int(c2.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return c1
        return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))

    # ── 事件 ──
    def _on_press(self, _e):
        if self._enabled:
            self._pressed = True
            self._draw()

    def _on_release(self, _e):
        if self._enabled and self._pressed:
            self._pressed = False
            self._draw()
            if self._cmd:
                self._cmd()

    def _set_hover(self, on):
        self._hovering = on
        self._draw()

    def _on_leave(self, _e):
        self._hovering = False
        self._pressed = False
        self._draw()

    # ── 状态 ──
    def config_state(self, enabled):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def configure(self, cnf=None, **kw):
        state = kw.pop("state", None)
        super().configure(cnf, **kw)
        if state is not None:
            self.config_state(state in ("normal", "active", True))

    config = configure

    def set_text(self, text):
        self._txt = text
        self._draw()

    def set_colors(self, bg=None, fg=None, hover=None, outline=None):
        if bg is not None:
            self._bg = bg
        if fg is not None:
            self._fg = fg
        if hover is not None:
            self._hover = hover
        if outline is not None:
            self._outline = outline
        self._draw()


# ═══════════════════ 图标按钮 ═══════════════════
class Tooltip:
    """轻量悬浮提示: 延迟 500ms 显示, 无边框黑底白字小窗"""

    def __init__(self, widget, text, delay=500):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._after_id = None
        self._tip = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress-1>", self._hide, add="+")

    def set_text(self, text):
        self.text = text

    def _schedule(self, event=None):
        self._cancel()
        self._after_id = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self._after_id:
            self.widget.after_cancel(self._after_id)
            self._after_id = None

    def _show(self):
        if self._tip or not self.text:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self._tip = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        # 无边框窗口上 Toplevel 需要置顶否则可能被盖住
        try:
            tw.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(tw, text=self.text, bg="#2a2d35", fg="#f5f6fa",
                 font=("Segoe UI", 9), padx=8, pady=3, bd=0).pack()
        # 鼠标已离开则不显示
        try:
            wx, wy = self.widget.winfo_pointerx(), self.widget.winfo_pointery()
            rx, ry = self.widget.winfo_rootx(), self.widget.winfo_rooty()
            ww, wh = self.widget.winfo_width(), self.widget.winfo_height()
            if not (rx <= wx < rx + ww and ry <= wy < ry + wh):
                self._hide()
        except Exception:
            pass

    def _hide(self, event=None):
        self._cancel()
        if self._tip:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


def attach_tooltip(widget, text, delay=500):
    """给任意控件挂 tooltip"""
    return Tooltip(widget, text, delay)


class IconButton(tk.Canvas):
    """矢量图标按钮: 默认透明底, hover 显示圆角底色, 可选 tooltip"""

    def __init__(self, parent, icon, command=None, size=30, icon_size=15,
                 fg="#7a8194", hover_bg="#d9dde5", hover_fg=None, radius=8,
                 tooltip=None):
        self._icon = icon
        self._cmd = command
        self._size = size
        self._icon_size = icon_size
        self._fg = fg
        self._hover_bg = hover_bg
        self._hover_fg = hover_fg or fg
        self._radius = radius
        self._hovering = False
        self._enabled = True
        try:
            container_bg = parent["bg"]
        except tk.TclError:
            container_bg = "#ffffff"
        super().__init__(parent, width=size, height=size, bg=container_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._draw()
        self.bind("<Button-1>", self._on_click)
        if tooltip:
            attach_tooltip(self, tooltip)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _draw(self):
        self.delete("all")
        bg = self.cget("bg")
        fg = self._fg if self._enabled else self._mix(self._fg, bg, 0.6)
        if self._hovering and self._enabled:
            round_rect(self, 1.5, 1.5, self._size - 1.5, self._size - 1.5,
                       self._radius, fill=self._hover_bg, outline="")
            fg = self._hover_fg
        draw_icon(self, self._icon, self._size / 2, self._size / 2,
                  self._icon_size, fg, bg=bg)

    @staticmethod
    def _mix(c1, c2, t):
        try:
            a = tuple(int(c1.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            b = tuple(int(c2.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return c1
        return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))

    def _on_click(self, _e):
        if self._enabled and self._cmd:
            self._cmd()

    def _set_hover(self, on):
        self._hovering = on
        self._draw()

    # ── 状态 (兼容 tk 的 state= 接口) ──
    def config_state(self, enabled):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def configure(self, cnf=None, **kw):
        state = kw.pop("state", None)
        super().configure(cnf, **kw)
        if state is not None:
            self.config_state(state in ("normal", "active", True))

    config = configure

    def set_icon(self, icon):
        self._icon = icon
        self._draw()

    def set_colors(self, fg=None, hover_bg=None, hover_fg=None, container_bg=None):
        if fg is not None:
            self._fg = fg
        if hover_bg is not None:
            self._hover_bg = hover_bg
        if hover_fg is not None:
            self._hover_fg = hover_fg
        if container_bg is not None:
            self.configure(bg=container_bg)
        self._draw()


# ═══════════════════ 开关 ═══════════════════
class ToggleSwitch(tk.Canvas):
    """iOS 风格开关"""

    def __init__(self, parent, initial=False, command=None,
                 on_color="#3b6fe0", off_color="#d9dde5", knob="#ffffff"):
        self._sw, self._sh = 40, 22
        self._on = bool(initial)
        self._cmd = command
        self._on_color = on_color
        self._off_color = off_color
        self._knob = knob
        try:
            container_bg = parent["bg"]
        except tk.TclError:
            container_bg = "#ffffff"
        super().__init__(parent, width=self._sw, height=self._sh, bg=container_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._draw()
        self.bind("<Button-1>", self._toggle)

    def _draw(self):
        self.delete("all")
        track = self._on_color if self._on else self._off_color
        round_rect(self, 1, 1, self._sw - 1, self._sh - 1, (self._sh - 2) / 2,
                   fill=track, outline="")
        r = (self._sh - 8) / 2
        cx = self._sw - 4 - r if self._on else 4 + r
        cy = self._sh / 2
        self.create_oval(cx - r, cy - r + 1, cx + r, cy + r + 1,
                         fill=self._mix(self._knob, "#000000", 0.15), outline="")
        self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=self._knob, outline="")

    @staticmethod
    def _mix(c1, c2, t):
        try:
            a = tuple(int(c1.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            b = tuple(int(c2.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        except Exception:
            return c1
        return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(a, b))

    def _toggle(self, _e=None):
        self._on = not self._on
        self._draw()
        if self._cmd:
            self._cmd(self._on)

    def get(self):
        return self._on

    def set(self, on, fire=False):
        self._on = bool(on)
        self._draw()
        if fire and self._cmd:
            self._cmd(self._on)

    def set_colors(self, on_color=None, off_color=None, container_bg=None):
        if on_color:
            self._on_color = on_color
        if off_color:
            self._off_color = off_color
        if container_bg:
            self.configure(bg=container_bg)
        self._draw()


# ═══════════════════ 数字步进器 ═══════════════════
class NumberStepper(tk.Frame):
    """(-) N (+) 步进器, 直接操作 IntVar"""

    def __init__(self, parent, var, min_val, max_val, step=1,
                 bg="#ffffff", btn_bg="#e8eaef", btn_hover="#d9dde5",
                 fg="#20242e", width=3):
        super().__init__(parent, bg=bg)
        self.var = var
        self._min = min_val
        self._max = max_val
        self._step = step
        self._fg = fg

        self.minus_btn = IconButton(self, "minus", size=26, icon_size=12,
                                    fg=fg, hover_bg=btn_hover,
                                    command=lambda: self._nudge(-step))
        self.minus_btn.pack(side="left")
        self.value_label = tk.Label(self, text=str(var.get()), width=width,
                                    font=("Consolas", 11, "bold"), bg=bg, fg=fg)
        self.value_label.pack(side="left", padx=2)
        self.plus_btn = IconButton(self, "plus", size=26, icon_size=12,
                                   fg=fg, hover_bg=btn_hover,
                                   command=lambda: self._nudge(step))
        self.plus_btn.pack(side="left")
        self.value_label.bind("<MouseWheel>",
                              lambda e: self._nudge(step if e.delta > 0 else -step))

    def _nudge(self, d):
        v = self.var.get() + d
        v = max(self._min, min(self._max, v))
        self.var.set(v)
        self.value_label.config(text=str(v))

    def refresh(self):
        self.value_label.config(text=str(self.var.get()))

    def set_colors(self, bg=None, fg=None, hover_bg=None):
        if bg:
            self.configure(bg=bg)
            self.value_label.configure(bg=bg)
        if fg:
            self._fg = fg
            self.value_label.configure(fg=fg)
        for b in (self.minus_btn, self.plus_btn):
            b.set_colors(fg=fg, hover_bg=hover_bg, container_bg=bg)


# ═══════════════════ 弹出菜单 + 下拉按钮 ═══════════════════
class PopupMenu(tk.Toplevel):
    """主题化弹出菜单 (圆角 + 描边 + hover 高亮 + 选中勾)"""

    MAGIC = "#ff00ff"

    def __init__(self, anchor, items, current=None, on_select=None,
                 theme=None, font=("Segoe UI", 10), row_h=32, min_width=0):
        super().__init__(anchor)
        self._items = list(items)
        self._on_select = on_select
        self._hover_idx = -1
        th = theme
        self._card = th.card
        self._border = th.card_border
        self._fg = th.fg
        self._subtle = th.subtle
        self._hover = th.btn_active
        self._accent = th.accent
        self._font = font
        self._row_h = row_h

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=self.MAGIC)
        try:
            self.attributes("-transparentcolor", self.MAGIC)
        except tk.TclError:
            pass

        # 计算宽度
        f = tkfont.Font(font=font)
        text_w = max((f.measure(str(i)) for i in self._items), default=60)
        w = max(min_width, text_w + 56)
        h = row_h * len(self._items) + 10
        self._pw, self._ph = w, h

        if current in self._items:
            self._current_idx = self._items.index(current)
        else:
            self._current_idx = -1

        self.canvas = tk.Canvas(self, width=w, height=h, bg=self.MAGIC,
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self._draw()

        # 定位: anchor 正下方, 屏幕内 clamp
        self.update_idletasks()
        ax = anchor.winfo_rootx()
        ay = anchor.winfo_rooty() + anchor.winfo_height() + 4
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = min(ax, sw - w - 8)
        y = min(ay, sh - h - 8)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-1>", self._on_click)
        self.canvas.bind("<Leave>", lambda e: self._set_hover(-1))
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<FocusOut>", lambda e: self.after(50, self._maybe_close))
        self.after(30, self.focus_force)

    def _maybe_close(self):
        try:
            if self.focus_get() is None:
                self.destroy()
        except Exception:
            pass

    def _draw(self):
        c = self.canvas
        c.delete("all")
        round_rect(c, 1, 1, self._pw - 1, self._ph - 1, 10,
                   fill=self._card, outline=self._border, width=1)
        for i, item in enumerate(self._items):
            y0 = 5 + i * self._row_h
            if i == self._hover_idx:
                round_rect(c, 4, y0, self._pw - 4, y0 + self._row_h, 7,
                           fill=self._hover, outline="")
            if i == self._current_idx:
                draw_icon(c, "check", 18, y0 + self._row_h / 2, 12, self._accent)
            c.create_text(34, y0 + self._row_h / 2, text=str(item),
                          anchor="w", font=self._font, fill=self._fg)

    def _row_at(self, y):
        idx = (y - 5) // self._row_h
        return idx if 0 <= idx < len(self._items) else -1

    def _on_motion(self, e):
        self._set_hover(self._row_at(e.y))

    def _set_hover(self, idx):
        if idx != self._hover_idx:
            self._hover_idx = idx
            self._draw()

    def _on_click(self, e):
        idx = self._row_at(e.y)
        if idx >= 0:
            self.destroy()
            if self._on_select:
                self._on_select(self._items[idx])


class DropdownButton(tk.Canvas):
    """下拉选择按钮: 圆角 + 当前值 + chevron, 点击弹 PopupMenu"""

    def __init__(self, parent, values, current=None, command=None, theme=None,
                 font=("Segoe UI", 9), padx=10, pady=5, radius=9):
        th = theme
        self._bg_c = th.btn
        self._fg_c = th.fg
        self._hover_c = th.btn_active
        self._border_c = th.card_border
        self._values = list(values)
        self._cmd = command
        self._font = font
        self._radius = radius
        self._hovering = False
        self._popup = None
        self._text = current if current is not None else (self._values[0] if self._values else "")

        f = tkfont.Font(font=font)
        tw = max((f.measure(str(v)) for v in self._values), default=40)
        self._bw = tw + padx * 2 + 18
        self._bh = f.metrics("linespace") + pady * 2
        try:
            container_bg = parent["bg"]
        except tk.TclError:
            container_bg = self._bg_c
        super().__init__(parent, width=self._bw, height=self._bh, bg=container_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._draw()
        self.bind("<Button-1>", lambda e: self.open_menu())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))

    def _draw(self):
        self.delete("all")
        bg = self._hover_c if self._hovering else self._bg_c
        pts = _round_pts(1, 1, self._bw - 1, self._bh - 1, self._radius)
        self.create_polygon(pts, fill=bg, outline=self._border_c, width=1, smooth=True)
        self.create_text(10, self._bh / 2, text=str(self._text), anchor="w",
                         font=self._font, fill=self._fg_c)
        draw_icon(self, "chevron", self._bw - 13, self._bh / 2, 11,
                  self._fg_c, bg=bg)

    def _set_hover(self, on):
        self._hovering = on
        self._draw()

    def open_menu(self):
        if self._popup and self._popup.winfo_exists():
            self._popup.destroy()
            self._popup = None
            return
        from theme import Theme
        self._popup = PopupMenu(self, self._values, current=self._text,
                                on_select=self._select, theme=Theme,
                                font=self._font, min_width=self._bw)

    def _select(self, val):
        self._text = val
        self._draw()
        if self._cmd:
            self._cmd(val)

    def set(self, val):
        self._text = val
        self._draw()

    def get(self):
        return self._text

    def set_values(self, values, current=None):
        self._values = list(values)
        if current is not None:
            self._text = current
        self._draw()

    def set_colors(self, bg=None, fg=None, hover=None, border=None, container_bg=None):
        if bg:
            self._bg_c = bg
        if fg:
            self._fg_c = fg
        if hover:
            self._hover_c = hover
        if border:
            self._border_c = border
        if container_bg:
            self.configure(bg=container_bg)
        self._draw()
