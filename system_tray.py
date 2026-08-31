"""
系统托盘模块 v5
- ctypes Shell_NotifyIconW 创建托盘图标
- 右键菜单：显示/暂停/跳过/停止/退出
- tooltip 显示当前状态
"""
import ctypes
import threading
from ctypes import wintypes, Structure, sizeof


# Windows API 常量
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

TPM_RIGHTALIGN = 0x0008
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100

GWL_WNDPROC = -4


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


class SystemTray:
    def __init__(self, app):
        self.app = app
        self._hwnd = None
        self._thread = None
        self._running = False
        self._menu_actions = {}
        self._old_wndproc = None

    def start(self):
        """在独立线程中创建隐藏窗口 + 托盘图标"""
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """移除托盘图标"""
        self._running = False
        if self._hwnd:
            try:
                ctypes.windll.user32.PostMessageW(self._hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass

    def _run(self):
        """托盘窗口的消息循环"""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        hInstance = kernel32.GetModuleHandleW(None)

        # 注册窗口类
        wnd_class = "StudyOnTimeTray"
        WNDCLASS = Structure
        class WNDCLASS(Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", wintypes.WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        wc = WNDCLASS()
        wc.style = 0
        wc.lpfnWndProc = self._wnd_proc
        wc.cbClsExtra = 0
        wc.cbWndExtra = 0
        wc.hInstance = hInstance
        wc.hIcon = 0
        wc.hCursor = 0
        wc.hbrBackground = 0
        wc.lpszMenuName = None
        wc.lpszClassName = wnd_class

        user32.RegisterClassW(byref(wc))

        self._hwnd = user32.CreateWindowExW(
            0, wnd_class, "StudyOnTime Tray", 0,
            0, 0, 0, 0, 0, 0, hInstance, None
        )

        # 创建托盘图标
        self._add_icon()

        # 消息循环
        msg = MSG()
        while self._running:
            ret = user32.GetMessageW(byref(msg), None, 0, 0)
            if ret <= 0:
                break
            user32.TranslateMessage(byref(msg))
            user32.DispatchMessageW(byref(msg))

        self._delete_icon()

    def _add_icon(self):
        """添加托盘图标"""
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # 加载系统图标
        hIcon = user32.LoadIconW(0, 32514)  # IDI_INFORMATION

        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = hIcon
        nid.szTip = "StudyOnTime 专注时间助手"

        user32.Shell_NotifyIconW(NIM_ADD, byref(nid))

    def _delete_icon(self):
        user32 = ctypes.windll.user32
        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        user32.Shell_NotifyIconW(NIM_DELETE, byref(nid))

    def update_tooltip(self, text):
        """更新 tooltip"""
        if not self._hwnd:
            return
        user32 = ctypes.windll.user32
        nid = NOTIFYICONDATA()
        nid.cbSize = sizeof(NOTIFYICONDATA)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_TIP
        nid.szTip = text[:127]
        user32.Shell_NotifyIconW(NIM_MODIFY, byref(nid))

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        """托盘窗口的消息处理"""
        user32 = ctypes.windll.user32

        if msg == WM_TRAYICON:
            if lparam == WM_LBUTTONDBLCLK:
                # 双击 → 显示主窗口
                self.app.root.after(0, self.app._show_from_tray)
            elif lparam == WM_RBUTTONUP:
                # 右键 → 显示菜单
                self._show_menu()
            elif lparam == WM_LBUTTONUP:
                self.app.root.after(0, self.app._show_from_tray)
        elif msg == 0x0010:  # WM_CLOSE
            self._running = False
            user32.PostQuitMessage(0)

        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _show_menu(self):
        """显示右键菜单"""
        user32 = ctypes.windll.user32
        pos = POINT()
        user32.GetCursorPos(byref(pos))
        user32.SetForegroundWindow(self._hwnd)

        menu = user32.CreatePopupMenu()

        # 菜单项
        engine = self.app.engine
        is_running = engine.is_running

        labels = []
        if engine.phase.value == "idle":
            labels = [("开始专注", "start"), ("退出", "exit")]
        elif engine.is_alerting:
            labels = [("确认继续", "confirm"), ("显示主窗口", "show"), ("退出", "exit")]
        elif is_running:
            labels = [("显示主窗口", "show"), ("暂停", "pause"), ("跳过", "skip"),
                      ("停止", "stop"), ("退出", "exit")]
        else:
            labels = [("显示主窗口", "show"), ("退出", "exit")]

        for i, (label, action) in enumerate(labels):
            if action == "exit":
                user32.AppendMenuW(menu, 0x00000800, 0, "")  # MF_SEPARATOR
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
                self.app.root.after(0, lambda: self._dispatch(action))

    def _dispatch(self, action):
        if action == "show":
            self.app._show_from_tray()
        elif action == "start":
            self.app._toggle_start()
        elif action == "pause":
            self.app._toggle_start()
        elif action == "skip":
            self.app._skip()
        elif action == "stop":
            self.app._stop()
        elif action == "confirm":
            self.app._on_alert_confirm()
        elif action == "exit":
            self.app._quit_from_tray()


# 导入 byref
from ctypes import byref
