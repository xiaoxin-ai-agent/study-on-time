"""
视觉特效模块 v3.1 - 炫酷提醒效果
1. 主窗口边框呼吸闪烁（红/绿渐变）
2. 弹窗抖动效果
3. 全屏边缘光晕闪烁（鼠标穿透，不阻挡点击）
4. 时间数字脉冲缩放动画
"""
import tkinter as tk
import ctypes
import threading


class VisualEffect:
    """管理所有视觉特效的启停"""

    # 光晕中心区的透明色（用 -transparentcolor 让该色区域鼠标穿透）
    _TRANSPARENT_COLOR = "#ff00ff"  # 纯洋红，UI 中不会用到

    # 颜色配置
    COLORS = {
        "focus": {"primary": "#ff6b6b", "secondary": "#e94560", "glow": "#ff4444"},
        "rest": {"primary": "#0f9d8f", "secondary": "#20bf6b", "glow": "#00ff88"},
        "complete": {"primary": "#feca57", "secondary": "#ff9ff3", "glow": "#ffeaa7"},
    }

    def __init__(self, app):
        self.app = app
        self.root = app.root
        self._active = False
        self._stop_event = threading.Event()
        self._overlay = None

        # 边框闪烁状态
        self._border_phase = 0

    def start_effect(self, alert_type="focus"):
        """启动视觉特效"""
        self.stop_effect()
        self._active = True
        self._stop_event.clear()
        self.colors = self.COLORS.get(alert_type, self.COLORS["focus"])

        # 在主线程中启动 UI 特效
        self.root.after(0, self._start_ui_effects)

    def _start_ui_effects(self):
        """在主线程中启动 UI 特效"""
        if not self._active:
            return
        self._start_border_pulse()
        self._start_time_pulse()
        self._start_edge_glow()

    def stop_effect(self):
        """停止所有视觉特效"""
        self._active = False
        self._stop_event.set()
        if self.root:
            self.root.after(0, self._cleanup_effects)

    def _cleanup_effects(self):
        """清理所有特效 UI"""
        try:
            self.root.configure(bg=Theme.BG)
        except Exception:
            pass
        if self._overlay:
            try:
                self._overlay.destroy()
            except Exception:
                pass
            self._overlay = None

    # ─────────── 1. 主窗口边框呼吸闪烁 ───────────
    def _start_border_pulse(self):
        if not self._active:
            return
        colors = [self.colors["primary"], self.colors["secondary"],
                  Theme.BG, self.colors["secondary"], self.colors["primary"],
                  Theme.BG]
        color = colors[self._border_phase % len(colors)]
        try:
            self.root.configure(bg=color)
        except Exception:
            pass
        self._border_phase += 1
        self.root.after(300, self._start_border_pulse)

    # ─────────── 2. 时间数字脉冲缩放 ───────────
    def _start_time_pulse(self):
        if not self._active:
            return
        sizes = [68, 72, 68, 64]
        colors = [Theme.TEXT_BRIGHT, self.colors["glow"],
                  Theme.TEXT_BRIGHT, self.colors["primary"]]
        idx = self._border_phase % len(sizes)
        try:
            self.app.time_label.config(font=("Segoe UI", sizes[idx], "bold"),
                                       fg=colors[idx])
        except Exception:
            pass
        self.root.after(300, self._start_time_pulse)

    # ─────────── 3. 全屏边缘光晕（鼠标穿透） ───────────
    def _start_edge_glow(self):
        """创建全屏半透明覆盖层，边缘发光 + 中心鼠标穿透"""
        if not self._active:
            return
        if self._overlay and self._overlay.winfo_exists():
            try:
                self._overlay.destroy()
            except Exception:
                pass

        tc = self._TRANSPARENT_COLOR

        self._overlay = tk.Toplevel(self.root)
        self._overlay.overrideredirect(True)
        self._overlay.attributes("-topmost", True)
        self._overlay.configure(bg=tc)

        sw = self._overlay.winfo_screenwidth()
        sh = self._overlay.winfo_screenheight()
        self._overlay.geometry(f"{sw}x{sh}+0+0")

        # Canvas 背景用透明色，中心区域自动穿透
        canvas = tk.Canvas(self._overlay, highlightthickness=0, bg=tc)
        canvas.pack(fill="both", expand=True)

        border_w = 50
        glow_color = self.colors["glow"]
        canvas.create_rectangle(0, 0, sw, border_w, fill=glow_color, outline="")
        canvas.create_rectangle(0, sh - border_w, sw, sh, fill=glow_color, outline="")
        canvas.create_rectangle(0, 0, border_w, sh, fill=glow_color, outline="")
        canvas.create_rectangle(sw - border_w, 0, sw, sh, fill=glow_color, outline="")

        # ① -transparentcolor: 中心区域变透明 + 鼠标穿透
        try:
            self._overlay.attributes("-transparentcolor", tc)
        except Exception:
            pass

        # ② 设置初始透明度
        try:
            self._overlay.attributes("-alpha", 0.25)
        except Exception:
            pass

        # ③ WS_EX_TRANSPARENT: 整个窗口鼠标穿透（必须在窗口映射后设置）
        self._overlay.update_idletasks()
        self._make_click_through(self._overlay)

        # 闪烁动画 — 只更新 alpha，不重建窗口
        self._overlay_glow_phase = 0
        self._animate_edge_glow()

    @staticmethod
    def _make_click_through(window):
        """用 Windows API 让窗口鼠标穿透"""
        try:
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020

            # 向上遍历找到真正的顶层 HWND
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
            if not hwnd:
                hwnd = window.winfo_id()

            # 用 GetAncestor 找根窗口（更可靠）
            GA_ROOT = 2
            root_hwnd = ctypes.windll.user32.GetAncestor(hwnd, GA_ROOT)
            if root_hwnd:
                hwnd = root_hwnd

            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)

            # 验证
            verify = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            return bool(verify & WS_EX_TRANSPARENT)
        except Exception as e:
            print(f"click_through error: {e}")
            return False

    def _animate_edge_glow(self):
        """光晕闪烁动画 — 只更新 alpha，不重建窗口"""
        if not self._active or not self._overlay or not self._overlay.winfo_exists():
            return
        alphas = [0.10, 0.25, 0.15, 0.05]
        try:
            self._overlay.attributes("-alpha", alphas[self._overlay_glow_phase % len(alphas)])
        except Exception:
            pass
        self._overlay_glow_phase += 1
        self.root.after(400, self._animate_edge_glow)

    # ─────────── 4. 弹窗抖动效果 ───────────
    def shake_window(self, window):
        """窗口抖动效果（类似 MSN 晃动）"""
        import time
        try:
            x = window.winfo_x()
            y = window.winfo_y()
            for i in range(8):
                dx = 8 if i % 2 == 0 else -8
                dy = 4 if i % 4 < 2 else -4
                window.geometry(f"+{x + dx}+{y + dy}")
                window.update()
                time.sleep(0.04)
            window.geometry(f"+{x}+{y}")
        except Exception:
            pass

    # ─────────── 5. 渐变颜色过渡 ───────────
    def fade_label(self, label, from_color, to_color, steps=10, delay=30, callback=None):
        """标签颜色渐变动画"""
        def hex_to_rgb(h):
            h = h.lstrip("#")
            return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))

        def rgb_to_hex(rgb):
            return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"

        try:
            r1, g1, b1 = hex_to_rgb(from_color)
            r2, g2, b2 = hex_to_rgb(to_color)
        except Exception:
            return

        def step(current):
            if current > steps:
                if callback:
                    callback()
                return
            t = current / steps
            r = int(r1 + (r2 - r1) * t)
            g = int(g1 + (g2 - g1) * t)
            b = int(b1 + (b2 - b1) * t)
            try:
                label.config(fg=rgb_to_hex((r, g, b)))
            except Exception:
                return
            self.root.after(delay, lambda: step(current + 1))
        step(0)


# Theme 从独立模块导入（避免循环依赖）
from theme import Theme
