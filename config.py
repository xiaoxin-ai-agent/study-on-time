"""
配置管理模块 v3 - 持久化用户设置和专注计划
v3: 移除 current_task / notify_system / auto_start_next / auto_start_delay
"""
import json
import os
import shutil

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".studyontime")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
MUSIC_DIR = os.path.join(CONFIG_DIR, "music")

DEFAULT_CONFIG = {
    # ── 时间设置 ──
    "focus_time": 25,
    "short_rest": 5,
    "long_rest": 15,
    "long_rest_interval": 4,
    "total_cycles": 8,

    # ── 提醒设置 ──
    "sound_enabled": True,
    "notify_popup": True,           # 弹窗提醒
    "continuous_alert": True,       # 连续铃声提醒
    "alert_duration": 15,           # 连续铃声持续秒数
    "alert_interval": 2,            # 连续铃声间隔秒数

    # ── 外观 ──
    "dark_theme": False,

    # ── 声音类型 ──
    "sound_focus_end": "ding-dong",
    "sound_rest_end": "morning-bell",
    "sound_complete": "fanfare",

    # ── 预设计划 ──
    "plans": [
        {
            "name": "番茄工作法",
            "focus_time": 25,
            "short_rest": 5,
            "long_rest": 15,
            "long_rest_interval": 4,
            "total_cycles": 8,
            "sound_focus_end": "ding-dong",
            "sound_rest_end": "morning-bell",
            "sound_complete": "fanfare",
            "continuous_alert": True,
            "alert_duration": 15
        },
        {
            "name": "深度工作",
            "focus_time": 50,
            "short_rest": 10,
            "long_rest": 20,
            "long_rest_interval": 3,
            "total_cycles": 6,
            "sound_focus_end": "gentle-chime",
            "sound_rest_end": "wind-chime",
            "sound_complete": "fanfare",
            "continuous_alert": True,
            "alert_duration": 20
        },
        {
            "name": "短冲刺",
            "focus_time": 15,
            "short_rest": 3,
            "long_rest": 10,
            "long_rest_interval": 5,
            "total_cycles": 12,
            "sound_focus_end": "gentle-chime",
            "sound_rest_end": "gentle-chime",
            "sound_complete": "fanfare",
            "continuous_alert": False,
            "alert_duration": 10
        },
        {
            "name": "考试复习",
            "focus_time": 45,
            "short_rest": 10,
            "long_rest": 30,
            "long_rest_interval": 2,
            "total_cycles": 6,
            "sound_focus_end": "urgent-alarm",
            "sound_rest_end": "morning-bell",
            "sound_complete": "fanfare",
            "continuous_alert": True,
            "alert_duration": 25
        }
    ]
}


class Config:
    def __init__(self):
        import copy
        self.data = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self):
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                    for key in DEFAULT_CONFIG:
                        if key in saved:
                            self.data[key] = saved[key]
        except Exception as e:
            print(f"加载配置失败，使用默认配置: {e}")

    def save(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存配置失败: {e}")

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    # ── 计划管理 ──
    @property
    def plans(self):
        return self.data.get("plans", [])

    def get_plan(self, name):
        for plan in self.data.get("plans", []):
            if plan["name"] == name:
                return plan
        return None

    def add_plan(self, plan_dict):
        plans = self.data.setdefault("plans", [])
        for i, p in enumerate(plans):
            if p["name"] == plan_dict["name"]:
                plans[i] = plan_dict
                self.save()
                return
        plans.append(plan_dict)
        self.save()

    def delete_plan(self, name):
        self.data["plans"] = [p for p in self.data.get("plans", []) if p["name"] != name]
        self.save()

    # ── 自定义音乐 ──
    @staticmethod
    def get_music_dir():
        os.makedirs(MUSIC_DIR, exist_ok=True)
        return MUSIC_DIR

    @staticmethod
    def list_music_files():
        os.makedirs(MUSIC_DIR, exist_ok=True)
        valid_exts = {".wav", ".mp3", ".wma", ".mid", ".midi"}
        result = []
        try:
            for f in os.listdir(MUSIC_DIR):
                ext = os.path.splitext(f)[1].lower()
                if ext in valid_exts:
                    result.append(f)
        except Exception:
            pass
        result.sort()
        return result

    @staticmethod
    def import_music_file(src_path):
        os.makedirs(MUSIC_DIR, exist_ok=True)
        filename = os.path.basename(src_path)
        dst = os.path.join(MUSIC_DIR, filename)
        shutil.copy2(src_path, dst)
        return filename

    @staticmethod
    def get_music_path(filename):
        return os.path.join(MUSIC_DIR, filename)
