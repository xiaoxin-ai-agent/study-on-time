"""
窗口圆角效果 v6.6

Win11: DwmSetWindowAttribute(DWMWA_WINDOW_CORNER_PREFERENCE=33, ROUND)
       → 系统原生抗锯齿圆角 + 阴影, 标题栏完好
Win10: DWM 不支持该属性 → SetWindowRgn 区域裁剪回退（轻微锯齿）

v6.6 修复: Win10 rgn 路径旧版从"客户区原点"开始裁剪, 标题栏在客户区
上方(约39px)被整条裁掉 → 窗口无法拖动/最小化/关闭。
现改为对"窗口矩形"整体裁剪: 标题栏完整保留, 四角圆角画在窗口矩形上
(含四周不可见缩放边框, 视觉圆角半径略大于客户区半径, 可接受)。
"""
import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
_gdi32 = ctypes.windll.gdi32
try:
    _dwmapi = ctypes.windll.dwmapi
except OSError:
    _dwmapi = None

_user32.GetParent.argtypes = [wintypes.HWND]
_user32.GetParent.restype = wintypes.HWND
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
_user32.SetWindowRgn.restype = wintypes.INT
_gdi32.CreateRoundRectRgn.argtypes = [wintypes.INT] * 6
_gdi32.CreateRoundRectRgn.restype = wintypes.HRGN

if _dwmapi is not None:
    _dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.HRESULT

DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


def apply_rounded(root, radius=12):
    """给 tkinter 顶层窗口加圆角。

    返回 'dwm' (Win11 原生圆角) / 'rgn' (Win10 区域裁剪) / None (失败)。
    radius 仅对 rgn 路径生效 (dwm 路径系统固定小圆角)。
    """
    # Tk 的 winfo_id 是内部子窗口, GetParent 才是带标题栏的顶层 HWND
    hwnd = _user32.GetParent(root.winfo_id())
    if not hwnd:
        return None

    if _dwmapi is not None:
        try:
            pref = wintypes.DWORD(DWMWCP_ROUND)
            hr = _dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(pref), ctypes.sizeof(pref))
            if hr == 0:
                return "dwm"
        except OSError:
            pass

    # ── Win10 回退: 对窗口矩形整体裁剪（保留标题栏）──
    state = {"dims": None}

    def _apply():
        rc = wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rc))
        w, h = rc.right - rc.left, rc.bottom - rc.top
        if w < 20 or h < 20:
            return
        dims = (w, h)
        if state["dims"] == dims:
            return
        state["dims"] = dims
        # 圆角画在窗口矩形四角; +1 覆盖右下边缘像素。
        # 标题栏(含拖动区/最小化/关闭按钮)完整保留在裁剪区内。
        rgn = _gdi32.CreateRoundRectRgn(
            0, 0, w + 1, h + 1, radius * 2, radius * 2)
        _user32.SetWindowRgn(hwnd, rgn, True)

    _apply()
    root.bind("<Configure>", lambda e: root.after_idle(_apply), add="+")
    return "rgn"
