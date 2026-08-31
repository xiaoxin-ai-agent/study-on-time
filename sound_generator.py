"""
内置铃声生成模块
首次运行时自动生成 6 种适合提醒/闹铃的 WAV 音频文件

设计原则:
  - 频率范围 400-2000Hz (人耳敏感区，不刺耳)
  - ADSR 包络 (快速起音 + 自然衰减) 消除爆音
  - 多泛音叠加产生丰富音色
  - 每种铃声 1-3 秒，足够引起注意但不烦人
"""
import os
import wave
import struct
import math
import random

BUILTIN_DIR = os.path.join(os.path.expanduser("~"), ".studyontime", "builtin_sounds")

SAMPLE_RATE = 44100

# ─────────── 音频工具 ───────────

def _write_wav(filepath, samples):
    """将 float 样本列表写入 16-bit PCM WAV"""
    with wave.open(filepath, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        frames = b""
        for s in samples:
            # 限幅
            v = max(-1.0, min(1.0, s))
            frames += struct.pack("<h", int(v * 32767))
        w.writeframes(frames)


def _sine(freq, duration, amplitude=0.5, harmonics=0):
    """生成带泛音的正弦波"""
    n = int(SAMPLE_RATE * duration)
    samples = []
    for i in range(n):
        t = i / SAMPLE_RATE
        val = 0
        # 基频
        val += amplitude * math.sin(2 * math.pi * freq * t)
        # 泛音 (2x, 3x, 4x 频率，振幅递减)
        for h in range(2, harmonics + 2):
            val += (amplitude / (h * 2)) * math.sin(2 * math.pi * freq * h * t)
        samples.append(val)
    return samples


def _envelope_adr(samples, attack=0.01, decay=0.3):
    """ADR 包络: 快速起音 + 指数衰减，消除首尾爆音"""
    n = len(samples)
    atk_n = int(SAMPLE_RATE * attack)
    dec_n = int(SAMPLE_RATE * decay)
    result = []
    for i in range(n):
        if i < atk_n:
            # 起音: 线性上升
            env = i / max(atk_n, 1)
        elif i < atk_n + dec_n:
            # 衰减: 指数曲线
            pos = (i - atk_n) / max(dec_n, 1)
            env = math.exp(-3 * pos)
        else:
            # 持续低衰减
            pos = (i - atk_n - dec_n) / max(n - atk_n - dec_n, 1)
            env = math.exp(-3) * math.exp(-2 * pos)
        result.append(samples[i] * env)
    return result


def _mix(*tracks):
    """混合多个音轨 (取平均)"""
    max_len = max(len(t) for t in tracks)
    result = [0.0] * max_len
    for t in tracks:
        for i in range(len(t)):
            result[i] += t[i]
    return [s / len(tracks) for s in result]


def _concat(*tracks):
    """顺序拼接多个音轨"""
    result = []
    for t in tracks:
        result.extend(t)
    return result


# ─────────── 铃声设计 ───────────

def _gen_ding_dong():
    """
    叮咚门铃 — C5(523Hz) 0.25s → G4(392Hz) 0.6s
    经典双音，清晰明确，适合专注结束
    """
    tone1 = _envelope_adr(_sine(523, 0.3, 0.5, harmonics=2), attack=0.005, decay=0.25)
    tone2 = _envelope_adr(_sine(392, 0.7, 0.5, harmonics=3), attack=0.005, decay=0.6)
    return _concat(tone1, tone2)


def _gen_morning_bell():
    """
    晨钟 — 寺院钟声效果
    基频 220Hz + 泛音 440/660/880Hz，长衰减 2.5s
    低沉悠远，适合休息结束唤醒
    """
    dur = 2.5
    base = _sine(220, dur, 0.4, harmonics=0)
    h2 = _sine(440, dur, 0.2, harmonics=0)
    h3 = _sine(660, dur, 0.12, harmonics=0)
    h4 = _sine(880, dur, 0.08, harmonics=0)
    mixed = _mix(base, h2, h3, h4)
    return _envelope_adr(mixed, attack=0.003, decay=2.0)


def _gen_fanfare():
    """
    完成 — 三音上升 fanfare: C5→E5→G5，各 0.2s + 长音 0.5s
    明亮庆祝感，适合全部完成
    """
    t1 = _envelope_adr(_sine(523, 0.25, 0.4, harmonics=2), attack=0.005, decay=0.2)
    t2 = _envelope_adr(_sine(659, 0.25, 0.4, harmonics=2), attack=0.005, decay=0.2)
    t3 = _envelope_adr(_sine(784, 0.25, 0.4, harmonics=2), attack=0.005, decay=0.2)
    t4 = _envelope_adr(_sine(1047, 0.6, 0.5, harmonics=3), attack=0.005, decay=0.5)
    return _concat(t1, t2, t3, t4)


def _gen_gentle_chime():
    """
    轻柔钟琴 — 880Hz + 1318Hz，短促 0.8s
    清脆柔和，通用提醒
    """
    dur = 0.8
    t1 = _sine(880, dur, 0.35, harmonics=1)
    t2 = _sine(1318, dur, 0.2, harmonics=1)
    mixed = _mix(t1, t2)
    return _envelope_adr(mixed, attack=0.005, decay=0.7)


def _gen_urgent_alarm():
    """
    急促闹铃 — 1000Hz/1200Hz 交替 3 次，各 0.15s
    强提醒，适合需要立即注意的场景
    """
    beeps = []
    for _ in range(3):
        b1 = _envelope_adr(_sine(1000, 0.18, 0.5, harmonics=1), attack=0.003, decay=0.12)
        b2 = _envelope_adr(_sine(1200, 0.18, 0.5, harmonics=1), attack=0.003, decay=0.12)
        beeps.append(_concat(b1, b2))
    return _concat(*beeps)


def _gen_wind_chime():
    """
    风铃 — 4 个不同频率随机延迟叠加，总时长 2s
    轻盈空灵，适合柔和提醒
    """
    freqs = [880, 1108, 1318, 1568]
    total_dur = 2.0
    total_n = int(SAMPLE_RATE * total_dur)
    result = [0.0] * total_n
    random.seed(42)  # 固定随机种子保证可复现
    for freq in freqs:
        # 每个音延迟不同
        delay = random.uniform(0, 0.5)
        dur = random.uniform(1.0, 1.5)
        tone = _envelope_adr(_sine(freq, dur, 0.25, harmonics=1), attack=0.01, decay=dur * 0.8)
        start = int(delay * SAMPLE_RATE)
        for i in range(len(tone)):
            if start + i < total_n:
                result[start + i] += tone[i]
    # 归一化
    max_val = max(abs(s) for s in result) or 1
    return [s / max_val * 0.6 for s in result]


# ─────────── 铃声注册表 ───────────

# (文件名, 显示名, 生成函数, 适用场景)
SOUNDS = [
    ("ding-dong",      "叮咚门铃",   _gen_ding_dong,     "专注结束"),
    ("morning-bell",   "晨钟",       _gen_morning_bell,  "休息结束"),
    ("fanfare",        "完成号角",   _gen_fanfare,       "全部完成"),
    ("gentle-chime",   "轻柔钟琴",   _gen_gentle_chime,  "通用提醒"),
    ("urgent-alarm",   "急促闹铃",   _gen_urgent_alarm,  "强提醒"),
    ("wind-chime",     "风铃",       _gen_wind_chime,    "柔和提醒"),
]


def ensure_builtin_sounds():
    """确保所有内置铃声已生成，返回 {文件名: 绝对路径} 字典"""
    os.makedirs(BUILTIN_DIR, exist_ok=True)
    result = {}
    for filename, display, gen_func, scene in SOUNDS:
        wav_path = os.path.join(BUILTIN_DIR, filename + ".wav")
        if not os.path.exists(wav_path):
            samples = gen_func()
            _write_wav(wav_path, samples)
        result[filename] = wav_path
    return result


def list_builtin_sounds():
    """返回 [(文件名, 显示名, 场景, 路径)] 列表"""
    ensure_builtin_sounds()
    sounds = []
    for filename, display, _, scene in SOUNDS:
        wav_path = os.path.join(BUILTIN_DIR, filename + ".wav")
        sounds.append((filename, display, scene, wav_path))
    return sounds


def get_builtin_path(filename):
    """根据文件名返回内置铃声的完整路径，不存在返回 None"""
    path = os.path.join(BUILTIN_DIR, filename + ".wav")
    if os.path.isfile(path):
        return path
    # 也支持带 .wav 后缀的文件名
    path2 = os.path.join(BUILTIN_DIR, filename)
    if os.path.isfile(path2):
        return path2
    return None


def get_display_name(filename):
    """根据文件名获取显示名"""
    for fn, display, _, _ in SOUNDS:
        if fn == filename or fn + ".wav" == filename:
            return display
    return filename
