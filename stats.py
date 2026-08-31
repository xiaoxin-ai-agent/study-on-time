"""
统计追踪模块 - 记录每日专注数据
"""
import json
import os
from datetime import date, datetime, timedelta

STATS_DIR = os.path.join(os.path.expanduser("~"), ".studyontime")
STATS_FILE = os.path.join(STATS_DIR, "stats.json")


class Stats:
    def __init__(self):
        self.data = {}
        self.load()

    def load(self):
        try:
            if os.path.exists(STATS_FILE):
                with open(STATS_FILE, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
        except Exception:
            self.data = {}

    def save(self):
        try:
            os.makedirs(STATS_DIR, exist_ok=True)
            with open(STATS_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _today_key(self):
        return date.today().isoformat()

    def _ensure_today(self):
        key = self._today_key()
        if key not in self.data:
            self.data[key] = {
                "focus_count": 0,       # 完成专注轮数
                "focus_minutes": 0,     # 专注总分钟数
                "rest_count": 0,        # 休息次数
                "sessions": []          # 每次记录
            }
        return self.data[key]

    def record_focus(self, minutes, task_name=""):
        today = self._ensure_today()
        today["focus_count"] += 1
        today["focus_minutes"] += minutes
        today["sessions"].append({
            "type": "focus",
            "minutes": minutes,
            "task": task_name,
            "time": datetime.now().strftime("%H:%M")
        })
        self.save()

    def record_rest(self, minutes, rest_type="short"):
        today = self._ensure_today()
        today["rest_count"] += 1
        today["sessions"].append({
            "type": rest_type + "_rest",
            "minutes": minutes,
            "time": datetime.now().strftime("%H:%M")
        })
        self.save()

    def get_today(self):
        return self._ensure_today()

    def get_today_summary(self):
        today = self._ensure_today()
        return {
            "focus_count": today["focus_count"],
            "focus_minutes": today["focus_minutes"],
            "rest_count": today["rest_count"]
        }

    def get_week_data(self):
        """获取最近7天数据"""
        result = []
        for i in range(6, -1, -1):
            d = date.today() - timedelta(days=i)
            key = d.isoformat()
            day_data = self.data.get(key, {})
            result.append({
                "date": key,
                "weekday": d.weekday(),
                "focus_count": day_data.get("focus_count", 0),
                "focus_minutes": day_data.get("focus_minutes", 0),
                "rest_count": day_data.get("rest_count", 0)
            })
        return result

    def get_total_focus_minutes(self):
        return sum(d.get("focus_minutes", 0) for d in self.data.values())
