"""
系统托盘模块 v5.1
- ctypes Shell_NotifyIconW 创建托盘图标
- 右键菜单：显示/暂停/跳过/停止/退出
- tooltip 显示当前状态

v5.1 修复:
  - Python 3.9 的 ctypes.wintypes 没有 WNDPROC/LRESULT，改为自定义
  - WNDCLASS/NOTIFYICONDATA 移到模块级，只定义一次
  - 回调函数持有引用防止被 GC
  - 托盘线程异常兜底，不影响主程序
"""
import ctypes
import threading
import traceback
from ctypes import wintypes, Structure, sizeof, byref


# ─────────── Windows 常量与类型 ───────────
# wintypes 中缺失的类型，自己定义
LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_LBUTTONUP = 0x0202
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_NULL = 0x0000

TPM_RIGHTALIGN = 0x0008
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100

IDI_APPLICATION = 32512
IDI_INFORMATION = 32514

MF_SEPARATOR = 0x00000800


class NOTIFYICONDATA(Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


class WNDCLASS(Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class POINT(Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(Structure):
    _fields_ = [
        ("hWnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
shell32 = ctypes.windll.shell32

# ─────────── API 原型声明（修复 OverflowError）───────────
# 64 位 Windows 上句柄/LPARAM 可超 32 位；ctypes 默认按 c_int
# 转换参数会导致 "int too long to convert"。必须显式声明原型。
HINSTANCE = wintypes.HINSTANCE
HMENU = wintypes.HMENU
LPVOID = ctypes.c_void_p

user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int,
                                   wintypes.HWND, HMENU, HINSTANCE, LPVOID]
user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterClassW.argtypes = [LPVOID]
user32.GetMessageW.restype = ctypes.c_int
user32.GetMessageW.argtypes = [LPVOID, wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.TranslateMessage.argtypes = [LPVOID]
user32.DispatchMessageW.argtypes = [LPVOID]
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.PostMessageW.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadIconW.argtypes = [HINSTANCE, wintypes.LPCWSTR]

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
user32.LoadImageW.restype = wintypes.HICON
user32.LoadImageW.argtypes = [HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]


def _load_app_icon(cx=32, cy=32):
    """从 assets/StudyOnTime.ico 加载应用图标；失败返回 0（调用方回退系统图标）"""
    try:
        from icon_loader import icon_path
        path = icon_path("StudyOnTime.ico")
        import os
        if os.path.exists(path):
            return user32.LoadImageW(None, path, IMAGE_ICON, cx, cy, LR_LOADFROMFILE)
    except Exception:
        pass
    return 0
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetCursorPos.argtypes = [LPVOID]
user32.CreatePopupMenu.restype = HMENU
user32.CreatePopupMenu.argtypes = []
user32.AppendMenuW.restype = wintypes.BOOL
user32.AppendMenuW.argtypes = [HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, LPVOID]
user32.DestroyMenu.argtypes = [HMENU]

shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, LPVOID]

kernel32.GetModuleHandleW.restype = HINSTANCE
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]


class SystemTray:
    def __init__(self, app):
        self.app = app
        self._hwnd = None
        self._thread = None
        self._running = False
        self._menu_actions = {}
        # 持有 WNDPROC 回调的引用，防止被垃圾回收
        self._wnd_proc_ref = WNDPROC(self._wnd_proc)
        self._ready = threading.Event()
        self._lock = threading.Lock()

    def start(self):
        """在独立线程中创建隐藏窗口 + 托盘图标"""
        self._running = True
        self._thread = threading.Thread(target=self._run_safe, daemon=True)
        self._thread.start()
        # 等待托盘线程就绪（最多2秒，不阻塞主程序）
        self._ready.wait(timeout=2.0)
        return self._ready.is_set()

    def stop(self):
        """移除托盘图标并结束托盘线程"""
        self._running = False
        if self._hwnd:
            try:
                user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def _run_safe(self):
        """托盘线程入口（异常兜底）"""
        try:
            self._run()
        except Exception:
            traceback.print_exc()

    def _run(self):
        """托盘窗口的消息循环"""
        hInstance = kernel32.GetModuleHandleW(None)

        wnd_class = "StudyOnTimeTray"
        wc = WNDCLASS()
        wc.style = 0
        wc.lpfnWndProc = self._wnd_proc_ref
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hInstance
        wc.hIcon = _load_app_icon(32, 32) or user32.LoadIconW(None, wintypes.LPCWSTR(IDI_INFORMATION))
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = wnd_class

        if not user32.RegisterClassW(byref(wc)):
            # 已注册过（例如上次退出未清理），直接复用
            pass

        self._hwnd = user32.CreateWindowExW(
            0, wnd_class, "StudyOnTime Tray", 0,
            0, 0, 0, 0, 0, 0, hInstance, None
        )
        if not self._hwnd:
            raise RuntimeError(f"CreateWindowExW 失败: {ctypes.GetLastError()}")

        self._add_icon()
        self._ready.set()

        # 消息循环
        msg = MSG()
        while self._running:
            ret = user32.GetMessageW(byref(msg), None, 0, 0)
            if ret == 0 or ret == -1:
                break
            user32.TranslateMessage(byref(msg))
            user32.DispatchMessageW(byref(msg))

        self._delete_icon()

    def _add_icon(self):
        """添加托盘图标"""
        hIcon = _load_app_icon(32, 32) or user32.LoadIconW(None, wintypes.LPCWSTR(IDI_INFORMATION))
        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = hIcon
        nid.szTip = "StudyOnTime 专注时间助手"
        shell32.Shell_NotifyIconW(NIM_ADD, byref(nid))

    def _delete_icon(self):
        if not self._hwnd:
            return
        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, byref(nid))

    def update_tooltip(self, text):
        """更新 tooltip（从任意线程调用安全）"""
        if not self._hwnd:
            return
        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_TIP
        nid.szTip = text[:127]
        shell32.Shell_NotifyIconW(NIM_MODIFY, byref(nid))

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        """托盘窗口的消息处理"""
        if msg == WM_TRAYICON:
            mouse = lparam & 0xFFFF if lparam else lparam
            if mouse == WM_LBUTTONDBLCLK:
                self._post_to_app("show")
            elif mouse == WM_RBUTTONUP:
                self._show_menu()
            elif mouse == WM_LBUTTONUP:
                self._post_to_app("show")
        elif msg == WM_DESTROY:
            user32.PostQuitMessage(0)
        elif msg == WM_CLOSE:
            self._running = False
            user32.DestroyWindow(hwnd)
            return 0

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _post_to_app(self, action):
        """把动作安全地抛回 tkinter 主线程执行"""
        try:
            self.app.root.after(0, lambda: self._dispatch(action))
        except Exception:
            pass

    def _show_menu(self):
        """显示右键菜单（在托盘线程中直接调用，TrackPopupMenu 阻塞直到选择）"""
        pos = POINT()
        user32.GetCursorPos(byref(pos))
        user32.SetForegroundWindow(self._hwnd)

        menu = user32.CreatePopupMenu()

        engine = self.app.engine
        if engine.phase.value == "idle":
            labels = [("显示主窗口", "show"), ("开始专注", "start"), ("退出", "exit")]
        elif engine.is_alerting:
            labels = [("显示主窗口", "show"), ("确认继续", "confirm"), ("退出", "exit")]
        elif engine.is_running:
            labels = [("显示主窗口", "show"), ("暂停", "pause"), ("跳过", "skip"),
                      ("停止", "stop"), ("退出", "exit")]
        else:
            labels = [("显示主窗口", "show"), ("退出", "exit")]

        for i, (label, action) in enumerate(labels):
            if action == "exit":
                user32.AppendMenuW(menu, MF_SEPARATOR, 0, "")
            user32.AppendMenuW(menu, 0, i + 1, label)
            self._menu_actions[i + 1] = action

        cmd = user32.TrackPopupMenu(
            menu, TPM_RIGHTALIGN | TPM_BOTTOMALIGN | TPM_RETURNCMD,
            pos.x, pos.y, 0, self._hwnd, None
        )
        user32.DestroyMenu(menu)

        if cmd > 0:
            action = self._menu_actions.get(cmd, "")
            if action:
                self._post_to_app(action)

    def _dispatch(self, action):
        """在主线程中执行托盘菜单动作"""
        app = self.app
        if action == "show":
            app._show_from_tray()
        elif action == "start":
            app._toggle_start()
        elif action == "pause":
            app._toggle_start()
        elif action == "skip":
            app._skip()
        elif action == "stop":
            app._stop()
        elif action == "confirm":
            app._on_alert_confirm()
        elif action == "exit":
            app._quit_from_tray()
