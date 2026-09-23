"""
计时引擎模块 v5 - 基于时间戳的精准计时

v5 变更:
  - 基于时间戳计算剩余时间（EndTime - now），消除累积漂移
  - Timeline 数组记录每次活跃/暂停的时间段
  - 暂停/恢复时自动校准结束时间
  - 状态持久化（每tick写status.json，崩溃可恢复）
  - 会话状态区分 completed / abandoned
"""
import threading
import time
import json
import os
from enum import Enum
from datetime import datetime

STATUS_FILE = os.path.join(os.path.expanduser("~"), ".studyontime", "status.json")


class Phase(Enum):
    IDLE = "idle"
    FOCUS = "focus"
    SHORT_REST = "short"
    LONG_REST = "long"
    PAUSED = "paused"
    ALERTING = "alerting"


class TimerEngine:
    def __init__(self, config, on_tick=None, on_phase_change=None,
                 on_complete=None, on_phase_end=None):
        self.config = config
        self.on_tick = on_tick
        self.on_phase_change = on_phase_change
        self.on_complete = on_complete
        self.on_phase_end = on_phase_end

        self.phase = Phase.IDLE
        self.cycle = 0
        self.total_cycles = config.get("total_cycles", 8)
        self.remaining = 0
        self.total_seconds = 0

        # 时间戳核心字段
        self._start_time = 0.0      # 当前会话开始时间戳
        self._end_time = 0.0        # 当前会话预计结束时间戳
        self._pause_time = 0.0      # 暂停时刻的时间戳
        self._paused_total = 0.0    # 本会话累计暂停秒数

        self._timer = None
        self._running = False
        self._paused = False
        self._prev_phase = None
        self._last_finished_focus = False
        self._overtime = 0

        # 当前会话的任务名/标签
        self.task_name = ""
        self.tags = []

        # Timeline: [{start, end, type: "active"|"paused"}]
        self.timeline = []

    @property
    def is_running(self):
        return self._running

    @property
    def is_paused(self):
        return self._paused

    @property
    def is_alerting(self):
        return self.phase == Phase.ALERTING

    @property
    def end_time_dt(self):
        """返回预计结束时间的 datetime 对象"""
        if self._end_time:
            return datetime.fromtimestamp(self._end_time)
        return None

    def start(self, task_name="", tags=None):
        self.cycle = 0
        self.total_cycles = self.config.get("total_cycles", 8)
        self.task_name = task_name
        self.tags = tags or []
        self._enter_focus()

    def _enter_focus(self):
        if self.cycle >= self.total_cycles:
            self._finish()
            return
        self.phase = Phase.FOCUS
        duration = self.config.get("focus_time", 25) * 60
        self._begin_session(duration)
        self._running = True
        self._paused = False
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle + 1, self.total_cycles)
        self._tick()

    def _enter_rest(self):
        self.cycle += 1
        if self.cycle >= self.total_cycles:
            self._finish()
            return
        interval = self.config.get("long_rest_interval", 4)
        if self.cycle % interval == 0:
            self.phase = Phase.LONG_REST
            minutes = self.config.get("long_rest", 15)
        else:
            self.phase = Phase.SHORT_REST
            minutes = self.config.get("short_rest", 5)
        self._begin_session(minutes * 60)
        self._running = True
        self._paused = False
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)
        self._tick()

    def _begin_session(self, duration_seconds):
        """初始化新会话的时间戳"""
        now = time.time()
        self.total_seconds = duration_seconds
        self.remaining = duration_seconds
        self._start_time = now
        self._end_time = now + duration_seconds
        self._pause_time = 0.0
        self._paused_total = 0.0
        self.timeline = [{"start": now, "end": 0, "type": "active"}]

    def _tick(self):
        if not self._running or self._paused:
            return
        if self._timer:
            self._timer.cancel()

        # 基于时间戳计算剩余时间 — 无累积漂移
        now = time.time()
        self.remaining = max(0, int(self._end_time - now))

        if self.on_tick:
            self.on_tick(self.remaining, self.total_seconds, self.phase)

        # 持久化状态（每tick写入，崩溃可恢复）
        self._save_status()

        if self.remaining <= 0:
            self._on_phase_end()
            return

        self._timer = threading.Timer(1.0, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _on_phase_end(self):
        """阶段自然结束 — 进入 ALERTING"""
        finished = self.phase
        self._last_finished_focus = (finished == Phase.FOCUS)

        # 关闭 timeline 最后一段
        if self.timeline:
            self.timeline[-1]["end"] = time.time()

        # 计算下一阶段
        if finished == Phase.FOCUS:
            interval = self.config.get("long_rest_interval", 4)
            nxt = Phase.LONG_REST if (self.cycle + 1) % interval == 0 else Phase.SHORT_REST
        else:
            nxt = Phase.FOCUS

        if self.on_phase_end:
            self.on_phase_end(finished, nxt, self.cycle, self.total_cycles)

        self.phase = Phase.ALERTING
        self._running = False
        self._overtime = 0

        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)

        self._start_overtime()

    def _start_overtime(self):
        if self.phase != Phase.ALERTING:
            return
        self._overtime += 1
        if self.on_tick:
            self.on_tick(self._overtime, 0, self.phase)
        self._timer = threading.Timer(1.0, self._start_overtime)
        self._timer.daemon = True
        self._timer.start()

    def get_overtime(self):
        return self._overtime

    def _proceed(self):
        if self._timer:
            self._timer.cancel()
        self._clear_status()
        if self._last_finished_focus:
            self._enter_rest()
        else:
            self._enter_focus()

    def confirm_alert(self):
        if self.phase != Phase.ALERTING:
            return
        self._proceed()

    def skip(self):
        if self._timer:
            self._timer.cancel()
        if self.phase == Phase.FOCUS:
            self._last_finished_focus = True
            self._enter_rest()
        elif self.phase in (Phase.SHORT_REST, Phase.LONG_REST):
            self._last_finished_focus = False
            self._enter_focus()
        elif self.phase == Phase.ALERTING:
            self._proceed()
        else:
            self._enter_focus()

    def rewind(self, seconds=60):
        """回退指定秒数（对照 gnome-pomodoro timer.shorten）"""
        if not self._running or self._paused:
            return
        # 结束时间后移 = 剩余时间增加
        self._end_time += seconds
        self.remaining = max(0, int(self._end_time - time.time()))
        # 不超过会话总时长
        if self.remaining > self.total_seconds:
            self._end_time = time.time() + self.total_seconds
            self.remaining = self.total_seconds
        if self.on_tick:
            self.on_tick(self.remaining, self.total_seconds, self.phase)

    def pause(self):
        if self._running and not self._paused:
            self._paused = True
            self._pause_time = time.time()
            self._prev_phase = self.phase
            self.phase = Phase.PAUSED
            if self.on_phase_change:
                self.on_phase_change(self.phase, self.cycle, self.total_cycles)

    def resume(self):
        if self._paused:
            now = time.time()
            pause_duration = now - self._pause_time
            self._paused_total += pause_duration
            # 重算结束时间：原结束时间 + 本次暂停时长
            self._end_time += pause_duration
            self.remaining = max(0, int(self._end_time - now))

            # timeline 记录暂停段
            if self.timeline:
                self.timeline[-1]["end"] = self._pause_time
            self.timeline.append({"start": now, "end": 0, "type": "active"})

            self._paused = False
            self.phase = self._prev_phase
            self._running = True
            self._pause_time = 0.0
            if self.on_phase_change:
                self.on_phase_change(self.phase, self.cycle, self.total_cycles)
            self._tick()

    def stop(self):
        if self._timer:
            self._timer.cancel()
        self._running = False
        self._paused = False
        self.phase = Phase.IDLE
        self.remaining = 0
        self._overtime = 0
        self.cycle = 0
        self._last_finished_focus = False
        self._clear_status()
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)
        if self.on_tick:
            self.on_tick(0, 0, self.phase)

    def _finish(self):
        if self._timer:
            self._timer.cancel()
        self._running = False
        self._paused = False
        self.phase = Phase.IDLE
        self._clear_status()
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)
        if self.on_complete:
            self.on_complete()

    def get_elapsed_seconds(self):
        """计算本会话实际活跃时长（排除暂停）"""
        if not self.timeline:
            return 0
        total = 0
        for seg in self.timeline:
            if seg["type"] == "active":
                end = seg["end"] if seg["end"] else time.time()
                total += end - seg["start"]
        return int(total)

    def get_progress(self):
        if self.total_seconds == 0:
            return 0.0
        return 1.0 - (self.remaining / self.total_seconds)

    def get_phase_label(self):
        return {
            Phase.IDLE: "准备开始",
            Phase.FOCUS: "专注中",
            Phase.SHORT_REST: "短休息",
            Phase.LONG_REST: "长休息",
            Phase.PAUSED: "已暂停",
            Phase.ALERTING: "时间到",
        }.get(self.phase, "未知")

    def get_remaining_minutes_seconds(self):
        return self.remaining // 60, self.remaining % 60

    # ─────────── 状态持久化 ───────────
    def _save_status(self):
        try:
            data = {
                "phase": self.phase.value,
                "cycle": self.cycle,
                "total_cycles": self.total_cycles,
                "remaining": self.remaining,
                "total_seconds": self.total_seconds,
                "start_time": self._start_time,
                "end_time": self._end_time,
                "paused_total": self._paused_total,
                "task_name": self.task_name,
                "tags": self.tags,
                "timestamp": time.time(),
            }
            os.makedirs(os.path.dirname(STATUS_FILE), exist_ok=True)
            with open(STATUS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    def _clear_status(self):
        try:
            if os.path.exists(STATUS_FILE):
                os.remove(STATUS_FILE)
        except Exception:
            pass

    @staticmethod
    def load_status():
        """加载上次未完成的会话状态（崩溃恢复用）"""
        try:
            if os.path.exists(STATUS_FILE):
                with open(STATUS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception:
            pass
        return None

    @staticmethod
    def clear_status():
        try:
            if os.path.exists(STATUS_FILE):
                os.remove(STATUS_FILE)
        except Exception:
            pass
