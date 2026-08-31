"""
计时引擎模块 - 管理专注/休息的状态机和倒计时
v3: ALERTING 状态不再自动倒计时，改为超时计时，等待用户操作
"""
import threading
from enum import Enum


class Phase(Enum):
    IDLE = "idle"
    FOCUS = "focus"
    SHORT_REST = "short"
    LONG_REST = "long"
    PAUSED = "paused"
    ALERTING = "alerting"   # 阶段结束提醒中（等待用户操作）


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
        self._timer = None
        self._running = False
        self._paused = False
        self._prev_phase = None
        self._last_finished_focus = False
        self._overtime = 0  # ALERTING 状态下的超时秒数

    @property
    def is_running(self):
        return self._running

    @property
    def is_paused(self):
        return self._paused

    @property
    def is_alerting(self):
        return self.phase == Phase.ALERTING

    def start(self):
        self.cycle = 0
        self.total_cycles = self.config.get("total_cycles", 8)
        self._enter_focus()

    def _enter_focus(self):
        if self.cycle >= self.total_cycles:
            self._finish()
            return
        self.phase = Phase.FOCUS
        self.total_seconds = self.config.get("focus_time", 25) * 60
        self.remaining = self.total_seconds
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
        self.total_seconds = minutes * 60
        self.remaining = self.total_seconds
        self._running = True
        self._paused = False
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)
        self._tick()

    def _tick(self):
        if not self._running or self._paused:
            return
        if self._timer:
            self._timer.cancel()
        if self.on_tick:
            self.on_tick(self.remaining, self.total_seconds, self.phase)
        if self.remaining <= 0:
            self._on_phase_end()
            return
        self.remaining -= 1
        self._timer = threading.Timer(1.0, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _on_phase_end(self):
        """阶段自然结束 — 进入 ALERTING，等待用户操作（不自动继续）"""
        finished = self.phase
        self._last_finished_focus = (finished == Phase.FOCUS)

        # 计算下一阶段
        if finished == Phase.FOCUS:
            interval = self.config.get("long_rest_interval", 4)
            nxt = Phase.LONG_REST if (self.cycle + 1) % interval == 0 else Phase.SHORT_REST
        else:
            nxt = Phase.FOCUS

        # 触发回调（GUI 用来启动铃声 + 弹窗 + 特效）
        if self.on_phase_end:
            self.on_phase_end(finished, nxt, self.cycle, self.total_cycles)

        self.phase = Phase.ALERTING
        self._running = False
        self._overtime = 0

        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)

        # 开始超时计时（向上计数，让用户知道已超时多久）
        self._start_overtime()

    def _start_overtime(self):
        """ALERTING 状态下超时计时（每秒 +1）"""
        if self.phase != Phase.ALERTING:
            return
        self._overtime += 1
        if self.on_tick:
            # remaining 传入 overtime 值，total 传入 0 表示 ALERTING 模式
            self.on_tick(self._overtime, 0, self.phase)
        self._timer = threading.Timer(1.0, self._start_overtime)
        self._timer.daemon = True
        self._timer.start()

    def get_overtime(self):
        """获取 ALERTING 状态下的超时秒数"""
        return self._overtime

    def _proceed(self):
        """ALERTING 结束后进入下一阶段"""
        if self._timer:
            self._timer.cancel()
        if self._last_finished_focus:
            self._enter_rest()
        else:
            self._enter_focus()

    def confirm_alert(self):
        """用户手动确认 — 进入下一阶段"""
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

    def pause(self):
        if self._running and not self._paused:
            self._paused = True
            self._prev_phase = self.phase
            self.phase = Phase.PAUSED
            if self.on_phase_change:
                self.on_phase_change(self.phase, self.cycle, self.total_cycles)

    def resume(self):
        if self._paused:
            self._paused = False
            self.phase = self._prev_phase
            self._running = True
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
        if self.on_phase_change:
            self.on_phase_change(self.phase, self.cycle, self.total_cycles)
        if self.on_complete:
            self.on_complete()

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
