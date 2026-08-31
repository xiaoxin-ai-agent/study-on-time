"""
提醒模块 v3 - 纯铃声提醒 + 视觉特效（无系统通知）
"""
import os
import time
import threading
import winsound
from config import Config
from sound_generator import ensure_builtin_sounds, get_builtin_path

# 启动时确保内置铃声已生成
ensure_builtin_sounds()


class Notifier:
    def __init__(self, config):
        self.config = config
        self._alert_thread = None
        self._alert_stop = threading.Event()
        self._visual_effect = None  # 视觉特效回调（由 GUI 设置）

    def set_visual_effect(self, effect_callback):
        """设置视觉特效回调（start_effect / stop_effect）"""
        self._visual_effect = effect_callback

    # ─────────── 对外接口 ───────────
    def start_alert(self, sound_key, alert_type="focus"):
        """启动连续铃声提醒 + 视觉特效（无系统通知）"""
        self.stop_alert()
        self._alert_stop.clear()

        # 启动视觉特效
        if self._visual_effect:
            try:
                self._visual_effect.start_effect(alert_type)
            except Exception:
                pass

        # 连续铃声
        if self.config.get("sound_enabled", True):
            continuous = self.config.get("continuous_alert", True)
            if continuous:
                self._alert_thread = threading.Thread(
                    target=self._continuous_loop,
                    args=(sound_key,), daemon=True)
                self._alert_thread.start()
            else:
                self._play_once(sound_key)

    def stop_alert(self):
        """停止铃声 + 视觉特效"""
        self._alert_stop.set()
        self._mci_stop()
        self._alert_thread = None

        # 停止视觉特效
        if self._visual_effect:
            try:
                self._visual_effect.stop_effect()
            except Exception:
                pass

    # ─────────── 连续铃声循环 ───────────
    def _continuous_loop(self, sound_key):
        duration = self.config.get("alert_duration", 15)
        interval = self.config.get("alert_interval", 2)
        elapsed = 0
        while not self._alert_stop.is_set() and elapsed < duration:
            self._play_once(sound_key)
            self._alert_stop.wait(interval)
            elapsed += interval

    # ─────────── 单次播放 ───────────
    def _play_once(self, sound_key):
        sound = self.config.get(sound_key, "ding-dong")
        if not sound:
            return
        try:
            if sound in ("ding", "bell", "alarm"):
                self._play_legacy_builtin(sound)
            else:
                path = self._resolve_sound_path(sound)
                if path:
                    self._play_file(path)
                else:
                    winsound.MessageBeep()
        except Exception:
            try:
                winsound.MessageBeep()
            except Exception:
                pass

    def _resolve_sound_path(self, sound):
        """将配置中的铃声值解析为完整文件路径，返回 None 则无法播放"""
        if os.path.isfile(sound):
            return sound
        music_path = Config.get_music_path(sound)
        if os.path.isfile(music_path):
            return music_path
        builtin_path = get_builtin_path(sound)
        if builtin_path:
            return builtin_path
        return None

    def _play_legacy_builtin(self, sound_type):
        """旧版内置铃声 (ding/bell/alarm)，用 winsound.Beep"""
        try:
            if sound_type == "ding":
                winsound.Beep(880, 300)
                time.sleep(0.1)
                winsound.Beep(1175, 500)
            elif sound_type == "bell":
                winsound.Beep(660, 800)
            elif sound_type == "alarm":
                for _ in range(3):
                    winsound.Beep(1000, 200)
                    time.sleep(0.1)
        except Exception:
            pass

    # ─────────── 自定义音乐文件 (MCI) ───────────
    def _play_file(self, filepath):
        self._mci_play(filepath)

    def _mci_play(self, filepath):
        alias = self._MCI_ALIAS
        ext = os.path.splitext(filepath)[1].lower()
        self._mci_send_safe(f"close {alias}")
        if ext == ".wav":
            mci_type = "waveaudio"
        elif ext in (".mp3", ".wma"):
            mci_type = "mpegvideo"
        else:
            mci_type = None
        try:
            if mci_type:
                cmd = f'open "{filepath}" type {mci_type} alias {alias}'
            else:
                cmd = f'open "{filepath}" alias {alias}'
            self._mci_send(cmd)
            self._mci_send(f"play {alias} from 0")
        except Exception:
            try:
                self._mci_send_safe(f"close {alias}")
                self._mci_send(f'open "{filepath}" alias {alias}')
                self._mci_send(f"play {alias} from 0")
            except Exception:
                if ext == ".wav":
                    try:
                        winsound.PlaySound(filepath, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    except Exception:
                        pass

    def _mci_stop(self):
        self._mci_send_safe(f"close {self._MCI_ALIAS}")

    # ─────────── MCI 状态查询 ───────────
    _MCI_ALIAS = "studyontime_bgm"

    def get_play_status(self):
        """返回 (is_playing, position_ms, length_ms)"""
        try:
            pos = self._mci_send(f"status {self._MCI_ALIAS} position")
            length = self._mci_send(f"status {self._MCI_ALIAS} length")
            pos_ms = int(pos) if pos and pos.isdigit() else 0
            length_ms = int(length) if length and length.isdigit() else 0
            return (pos_ms > 0, pos_ms, length_ms)
        except Exception:
            return (False, 0, 0)

    def stop_preview(self):
        """停止试听播放"""
        self._mci_stop()
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass

    def play_preview(self, filepath):
        """试听播放 — 统一入口"""
        if not os.path.isfile(filepath):
            return False
        self._mci_stop()
        try:
            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass
        self._play_file(filepath)
        return True

    @staticmethod
    def _mci_send(cmd):
        import ctypes
        from ctypes import wintypes
        mciSendStringW = ctypes.windll.winmm.mciSendStringW
        mciSendStringW.restype = wintypes.DWORD
        mciSendStringW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR,
                                   wintypes.DWORD, wintypes.HANDLE)
        buf = ctypes.create_unicode_buffer(256)
        ret = mciSendStringW(cmd, buf, 256, None)
        if ret != 0:
            raise RuntimeError(f"MCI command failed: {cmd} (code={ret})")
        return buf.value

    @staticmethod
    def _mci_send_safe(cmd):
        try:
            Notifier._mci_send(cmd)
        except Exception:
            pass

    # ─────────── 便捷方法（v3 简化） ───────────
    def notify_focus_end(self, cycle, total_cycles):
        """专注结束 — 启动铃声 + 视觉特效"""
        self.start_alert("sound_focus_end", alert_type="focus")

    def notify_rest_end(self, cycle, total_cycles):
        """休息结束 — 启动铃声 + 视觉特效"""
        self.start_alert("sound_rest_end", alert_type="rest")

    def notify_all_complete(self):
        """全部完成 — 启动铃声 + 视觉特效"""
        self.start_alert("sound_complete", alert_type="complete")
