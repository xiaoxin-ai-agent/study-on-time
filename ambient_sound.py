"""
环境音/白噪音模块 v5
- 4种内置白噪音 WAV 生成（雨声/风声/咖啡馆/海浪）
- MCI 循环播放
- 专注时播放，休息时暂停
"""
import os
import struct
import wave
import random
import threading

AMBIENT_DIR = os.path.join(os.path.expanduser("~"), ".studyontime", "ambient_sounds")

SOUNDS = {
    "rain": "雨声",
    "wind": "风声",
    "stream": "小河流水",
    "ocean": "海浪",
}


def _generate_noise_wav(filepath, duration_sec=10, sample_rate=22050):
    """生成白噪音 WAV 文件（纯标准库）"""
    samples = _generate_noise_samples(duration_sec, sample_rate)
    _write_wav(filepath, samples, sample_rate)


def _generate_noise_samples(duration_sec, sample_rate):
    """生成基础白噪音样本"""
    import math

    n_samples = int(duration_sec * sample_rate)
    samples = []

    for i in range(n_samples):
        # 基础白噪音
        val = random.gauss(0, 0.3)

        # 低通滤波（简单移动平均）
        if i > 0:
            val = 0.7 * samples[-1] + 0.3 * val

        samples.append(val)
    return samples


def _generate_rain(filepath):
    """雨声：高频白噪音 + 随机滴答"""
    import math

    duration = 10
    sample_rate = 22050
    n = int(duration * sample_rate)
    samples = []
    prev = 0
    for i in range(n):
        t = i / sample_rate
        # 持续雨声背景
        val = random.gauss(0, 0.2)
        val = 0.6 * prev + 0.4 * val
        prev = val
        # 随机滴答声
        if random.random() < 0.001:
            val += 0.5 * math.sin(t * 2 * math.pi * 2000)
        samples.append(val)
    _write_wav(filepath, samples, sample_rate)


def _generate_wind(filepath):
    """风声：低频白噪音 + 缓慢振幅调制"""
    import math

    duration = 10
    sample_rate = 22050
    n = int(duration * sample_rate)
    samples = []
    prev = 0
    for i in range(n):
        t = i / sample_rate
        val = random.gauss(0, 0.15)
        val = 0.85 * prev + 0.15 * val
        prev = val
        # 缓慢振幅调制（模拟阵风）
        amplitude = 0.5 + 0.5 * math.sin(2 * math.pi * 0.2 * t)
        val *= amplitude
        samples.append(val)
    _write_wav(filepath, samples, sample_rate)


def _generate_stream(filepath):
    """小河流水：宽带流水噪音 + 随机水泡声（与雨/风明显区分）"""
    import math

    duration = 10
    sample_rate = 22050
    n = int(duration * sample_rate)
    samples = []
    prev1 = 0   # 低通（水流底色）
    prev2 = 0   # 高通分支（流水嘶嘶声）
    bubble_until = -1
    bubble_f0 = bubble_df = bubble_amp = 0.0
    for i in range(n):
        t = i / sample_rate
        raw = random.gauss(0, 0.22)
        prev1 = 0.55 * prev1 + 0.45 * raw          # 柔和底色（区别于雨声的0.6/0.4+滴答）
        hiss = raw - prev1                          # 高通分量: 流水嘶嘶
        val = 0.75 * prev1 + 0.45 * hiss
        # 随机气泡: 短促上滑音（咕噜感, 雨声没有）
        if i >= bubble_until and random.random() < 0.0012:
            bubble_until = i + int(0.04 * sample_rate)      # 40ms 气泡
            bubble_f0 = random.uniform(300, 900)            # 起始频率
            bubble_df = random.uniform(400, 1200)           # 上滑量
            bubble_amp = random.uniform(0.12, 0.3)
        if i < bubble_until:
            k = (i - (bubble_until - int(0.04 * sample_rate))) / (0.04 * sample_rate)
            f = bubble_f0 + bubble_df * k
            env = math.sin(math.pi * k)                     # 中间响两头轻
            val += bubble_amp * env * math.sin(2 * math.pi * f * t)
        samples.append(val)
    _write_wav(filepath, samples, sample_rate)


def _generate_ocean(filepath):
    """海浪：极低频噪音 + 周期性浪涌"""
    import math

    duration = 10
    sample_rate = 22050
    n = int(duration * sample_rate)
    samples = []
    prev = 0
    for i in range(n):
        t = i / sample_rate
        val = random.gauss(0, 0.1)
        val = 0.9 * prev + 0.1 * val
        prev = val
        # 海浪周期（约6秒一个浪）
        wave_amplitude = 0.3 + 0.7 * (0.5 + 0.5 * math.sin(2 * math.pi * (1.0/6.0) * t))
        val *= wave_amplitude
        samples.append(val)
    _write_wav(filepath, samples, sample_rate)


def _write_wav(filepath, samples, sample_rate):
    max_val = max(abs(s) for s in samples) or 1.0
    scale = 30000 / max_val
    with wave.open(filepath, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        for s in samples:
            val = int(max(-32768, min(32767, s * scale)))
            wf.writeframes(struct.pack("<h", val))


_GENERATORS = {
    "rain": _generate_rain,
    "wind": _generate_wind,
    "stream": _generate_stream,
    "ocean": _generate_ocean,
}


def ensure_ambient_sounds():
    """确保所有环境音已生成"""
    os.makedirs(AMBIENT_DIR, exist_ok=True)
    for key, name in SOUNDS.items():
        filepath = os.path.join(AMBIENT_DIR, f"{key}.wav")
        if not os.path.exists(filepath):
            try:
                _GENERATORS[key](filepath)
            except Exception as e:
                print(f"生成环境音 {name} 失败: {e}")


def get_ambient_path(sound_key):
    """获取环境音文件路径"""
    if sound_key in SOUNDS:
        path = os.path.join(AMBIENT_DIR, f"{sound_key}.wav")
        if os.path.exists(path):
            return path
    return None


def list_ambient_sounds():
    """返回 [(key, display_name), ...]"""
    return [(k, v) for k, v in SOUNDS.items()]


class AmbientPlayer:
    """环境音播放器（MCI 播放 + 线程监控循环）"""
    _ALIAS = "studyontime_ambient"

    def __init__(self):
        self._playing = False
        self._current_sound = None
        self._lock = threading.Lock()
        self._monitor_thread = None
        self._stop_event = threading.Event()

    def play(self, sound_key):
        with self._lock:
            self._stop_internal()
            path = get_ambient_path(sound_key)
            if not path:
                return False
            try:
                self._mci_send_safe(f"close {self._ALIAS}")
                cmd = f'open "{path}" type waveaudio alias {self._ALIAS}'
                self._mci_send(cmd)
                self._mci_send_safe(f"setaudio {self._ALIAS} volume to 500")
                self._mci_send(f"play {self._ALIAS}")
                self._playing = True
                self._current_sound = sound_key
                self._stop_event.clear()
                # 启动监控线程实现循环播放
                self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
                self._monitor_thread.start()
                return True
            except Exception as e:
                print(f"环境音播放失败: {e}")
                return False

    def _monitor_loop(self):
        """监控播放状态，结束后重新播放"""
        while not self._stop_event.is_set() and self._playing:
            self._stop_event.wait(0.5)
            if self._stop_event.is_set():
                break
            try:
                pos = self._mci_send(f"status {self._ALIAS} position")
                length = self._mci_send(f"status {self._ALIAS} length")
                pos_ms = int(pos) if pos and pos.isdigit() else 0
                length_ms = int(length) if length and length.isdigit() else 0
                if length_ms > 0 and pos_ms >= length_ms:
                    self._mci_send(f"play {self._ALIAS} from 0")
            except Exception:
                break

    def stop(self):
        with self._lock:
            self._stop_internal()

    def _stop_internal(self):
        self._stop_event.set()
        self._playing = False
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=1.0)
            self._monitor_thread = None
        self._mci_send_safe(f"close {self._ALIAS}")
        self._current_sound = None

    @property
    def is_playing(self):
        return self._playing

    @property
    def current_sound(self):
        return self._current_sound

    def set_volume(self, volume):
        """设置音量 (0-1000)"""
        try:
            self._mci_send_safe(f"setaudio {self._ALIAS} volume to {int(volume)}")
        except Exception:
            pass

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
            AmbientPlayer._mci_send(cmd)
        except Exception:
            pass
