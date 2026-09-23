"""
窗口圆角效果 v6.4

Win11: DwmSetWindowAttribute(DWMWA_WINDOW_CORNER_PREFERENCE=33, ROUND)
       → 系统原生抗锯齿圆角 + 阴影, 标题栏完好
Win10: DWM 不支持该属性 → SetWindowRgn 区域裁剪回退（轻微锯齿）

关键坑: 裁剪坐标系是"窗口矩形"而非"客户区"。Win10 DWM 窗口四周有
约 8px 不可见缩放边框, 必须用 ClientToScreen 把客户区原点映射到
窗口坐标, 否则圆角画在屏幕外看不见。
"""
import ctypes
from ctypes import wintypes

_user32 = ctypes.windll.user32
_gdi32 = ctypes.windll.gdi32
try:
    _dwmapi = ctypes.windll.dwmapi
except OSError:
    _dwmapi = None

# ── 原型声明（64 位安全; 未声明时 c_int 截断大句柄 → OverflowError）──
_user32.GetParent.argtypes = [wintypes.HWND]
_user32.GetParent.restype = wintypes.HWND
_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.ClientToScreen.restype = wintypes.BOOL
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

    # ── 路径 1: Win11 DWM 原生圆角（抗锯齿, 最优）──
    # Win10 上该属性不存在 → E_INVALIDARG(-2147024809), ctypes 把
    # FAILED HRESULT 转成 OSError, 需捕获后走回退路径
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

    # ── 路径 2: Win10 SetWindowRgn 区域裁剪 ──
    state = {"dims": None}

    def _apply():
        w, h = root.winfo_width(), root.winfo_height()
        if w < 20 or h < 20:
            return
        # 客户区原点 → 窗口坐标偏移（扣除不可见缩放边框）
        pt = wintypes.POINT(0, 0)
        _user32.ClientToScreen(hwnd, ctypes.byref(pt))
        rc = wintypes.RECT()
        _user32.GetWindowRect(hwnd, ctypes.byref(rc))
        ox, oy = pt.x - rc.left, pt.y - rc.top
        dims = (ox, oy, w, h)
        if state["dims"] == dims:      # 尺寸没变不重复裁
            return
        state["dims"] = dims
        # 椭圆宽高 = radius*2 → 圆角半径 = radius; +1 覆盖右下边缘像素
        rgn = _gdi32.CreateRoundRectRgn(
            ox, oy, ox + w + 1, oy + h + 1, radius * 2, radius * 2)
        # 系统接管 region 所有权, 旧 region 由系统自动释放
        _user32.SetWindowRgn(hwnd, rgn, True)

    _apply()
    # 拖拽缩放时跟随重裁（after_idle 去抖到布局完成后）
    root.bind("<Configure>", lambda e: root.after_idle(_apply), add="+")
    return "rgn"
