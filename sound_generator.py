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



def _mallet(freq, duration, amplitude=0.5):
    """木琴/马林巴音色: 基频+快速衰减泛音, 清亮电子感(类似手机提示音)"""
    n = int(SAMPLE_RATE * duration)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-6 * t)  # 快速指数衰减=敲击感
        val = (amplitude * math.sin(2 * math.pi * freq * t)
               + amplitude * 0.5 * math.sin(2 * math.pi * freq * 4 * t) * math.exp(-12 * t)
               + amplitude * 0.25 * math.sin(2 * math.pi * freq * 5.4 * t) * math.exp(-20 * t))
        out.append(val * env)
    return out


def _pluck(freq, duration, amplitude=0.5):
    """电子拨弦音色(微信提示音类): 正弦+颤音+快衰减"""
    n = int(SAMPLE_RATE * duration)
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-4 * t)
        vibrato = 1 + 0.003 * math.sin(2 * math.pi * 6 * t)
        out.append(amplitude * env * math.sin(2 * math.pi * freq * vibrato * t))
    return out


def _tone_seq(notes, note_dur=0.12, gap=0.02, amp=0.5, mallet=True):
    """音符序列: [(freq, dur_mult), ...] 或频率列表"""
    parts = []
    for item in notes:
        if isinstance(item, tuple):
            f, dm = item
        else:
            f, dm = item, 1.0
        d = note_dur * dm
        tone = _mallet(f, d, amp) if mallet else _pluck(f, d, amp)
        parts.append(tone)
        parts.append([0.0] * int(SAMPLE_RATE * gap))
    return _concat(*parts)


# ─────────── 铃声设计 ───────────

def _gen_ding_dong():
    """
    清脆双音 (iOS 提示音风格) — E6→C6 木琴双击，清亮不刺耳
    """
    return _tone_seq([(1318, 1.0), (1046, 2.0)], note_dur=0.15, gap=0.06, amp=0.55)


def _gen_morning_bell():
    """
    日出闹钟 — C5→E5→G5→C6 渐强上行四音，温和唤醒
    """
    seq = []
    for i, f in enumerate([523, 659, 784, 1046]):
        seq.append((f, 1.0 if i < 3 else 3.0))
    return _tone_seq(seq, note_dur=0.16, gap=0.05, amp=0.5)


def _gen_fanfare():
    """
    成就达成 — C5→E5→G5→C6→E6 快速琶音 + 结尾长音，游戏成就风格
    """
    seq = [(523, 1.0), (659, 1.0), (784, 1.0), (1046, 1.0), (1318, 3.0)]
    return _tone_seq(seq, note_dur=0.1, gap=0.03, amp=0.5)


def _gen_gentle_chime():
    """
    轻快提示 (微信风格) — G5→C6 电子拨弦双音
    """
    t1 = _pluck(784, 0.25, 0.5)
    t2 = _pluck(1046, 0.5, 0.5)
    return _concat(t1, [0.0] * int(SAMPLE_RATE * 0.03), t2)


def _gen_urgent_alarm():
    """
    雷达闹铃 (iOS Radar 风格) — A5/E6 快速交替三轮，强提醒
    """
    beeps = []
    for _ in range(3):
        b = _tone_seq([(880, 1.0), (1318, 1.0)], note_dur=0.11, gap=0.02, amp=0.5)
        beeps.append(b)
        beeps.append([0.0] * int(SAMPLE_RATE * 0.08))
    return _concat(*beeps)


def _gen_wind_chime():
    """
    木琴琶音 (Marimba 风格) — C大调五声上行两轮，轻盈灵动
    """
    seq1 = [523, 587, 659, 784, 880, 1046]
    seq2 = [1046, 880, 784, 659]
    all_notes = [(f, 1.0) for f in seq1] + [(f, 1.5) for f in seq2]
    return _tone_seq(all_notes, note_dur=0.13, gap=0.02, amp=0.45)


# ─────────── 铃声注册表 ───────────

# (文件名, 显示名, 生成函数, 适用场景)
SOUNDS = [
    ("ding-dong",      "清脆双音",   _gen_ding_dong,     "专注结束"),
    ("morning-bell",   "日出闹钟",   _gen_morning_bell,  "休息结束"),
    ("fanfare",        "成就达成",   _gen_fanfare,       "全部完成"),
    ("gentle-chime",   "轻快提示",   _gen_gentle_chime,  "通用提醒"),
    ("urgent-alarm",   "雷达闹铃",   _gen_urgent_alarm,  "强提醒"),
    ("wind-chime",     "木琴琶音",   _gen_wind_chime,    "柔和提醒"),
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
