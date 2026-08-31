"""
统计追踪模块 v5 - 记录每日专注数据
v5: 会话状态区分(completed/abandoned) + 任务名/标签 + 连续打卡 + 小时聚合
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
                "focus_count": 0,
                "focus_minutes": 0,
                "rest_count": 0,
                "completed": 0,
                "abandoned": 0,
                "sessions": []
            }
        return self.data[key]

    def record_focus(self, minutes, task_name="", tags=None, completed=True):
        """记录一次专注会话

        Args:
            minutes: 实际专注分钟数
            task_name: 任务名称
            tags: 标签列表
            completed: True=自然完成, False=提前放弃
        """
        today = self._ensure_today()
        today["focus_count"] += 1
        today["focus_minutes"] += minutes
        if completed:
            today["completed"] += 1
        else:
            today["abandoned"] += 1
        today["sessions"].append({
            "type": "focus",
            "minutes": minutes,
            "task": task_name or "",
            "tags": tags or [],
            "time": datetime.now().strftime("%H:%M"),
            "timestamp": datetime.now().isoformat(),
            "completed": completed
        })
        self.save()

    def record_rest(self, minutes, rest_type="short", completed=True):
        today = self._ensure_today()
        today["rest_count"] += 1
        today["sessions"].append({
            "type": rest_type + "_rest",
            "minutes": minutes,
            "time": datetime.now().strftime("%H:%M"),
            "timestamp": datetime.now().isoformat(),
            "completed": completed
        })
        self.save()

    def get_today(self):
        return self._ensure_today()

    def get_today_summary(self):
        today = self._ensure_today()
        return {
            "focus_count": today["focus_count"],
            "focus_minutes": today["focus_minutes"],
            "rest_count": today["rest_count"],
            "completed": today.get("completed", 0),
            "abandoned": today.get("abandoned", 0),
        }

    def get_week_data(self):
        """获取最近7天数据（含当天）"""
        result = []
        for i in range(6, -1, -1):
            d = date.today() - timedelta(days=i)
            key = d.isoformat()
            day_data = self.data.get(key, {})
            result.append({
                "date": key,
                "weekday": d.weekday(),
                "weekday_name": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][d.weekday()],
                "focus_count": day_data.get("focus_count", 0),
                "focus_minutes": day_data.get("focus_minutes", 0),
                "rest_count": day_data.get("rest_count", 0),
                "completed": day_data.get("completed", 0),
                "abandoned": day_data.get("abandoned", 0),
            })
        return result

    def get_total_focus_minutes(self):
        return sum(d.get("focus_minutes", 0) for d in self.data.values())

    def get_streak(self):
        """计算连续打卡天数（从今天往前找连续有专注记录的天）"""
        streak = 0
        d = date.today()
        while True:
            key = d.isoformat()
            day = self.data.get(key, {})
            if day.get("focus_count", 0) > 0:
                streak += 1
                d -= timedelta(days=1)
            else:
                break
        return streak

    def get_all_sessions(self, days=7):
        """获取最近N天的所有会话记录（按时间倒序）"""
        sessions = []
        for i in range(days):
            d = date.today() - timedelta(days=i)
            key = d.isoformat()
            day_data = self.data.get(key, {})
            for s in day_data.get("sessions", []):
                s_copy = dict(s)
                s_copy["date"] = key
                sessions.append(s_copy)
        sessions.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        return sessions

    def get_sessions_by_tag(self, tag):
        """按标签过滤会话"""
        result = []
        for key, day_data in self.data.items():
            for s in day_data.get("sessions", []):
                if tag in s.get("tags", []):
                    s_copy = dict(s)
                    s_copy["date"] = key
                    result.append(s_copy)
        result.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        return result

    def get_hourly_distribution(self):
        """获取按小时聚合的专注时长分布（最近30天）"""
        hourly = {h: 0 for h in range(24)}
        for i in range(30):
            d = date.today() - timedelta(days=i)
            key = d.isoformat()
            day_data = self.data.get(key, {})
            for s in day_data.get("sessions", []):
                if s.get("type") == "focus":
                    try:
                        hour = int(s.get("time", "00:00")[:2])
                        hourly[hour] += s.get("minutes", 0)
                    except (ValueError, IndexError):
                        pass
        return hourly

    def get_completion_rate(self):
        """获取最近7天的完成率"""
        total = 0
        completed = 0
        for i in range(7):
            d = date.today() - timedelta(days=i)
            key = d.isoformat()
            day_data = self.data.get(key, {})
            total += day_data.get("focus_count", 0)
            completed += day_data.get("completed", 0)
        if total == 0:
            return 0.0
        return completed / total
