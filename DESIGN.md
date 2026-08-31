# StudyOnTime v5 优化方案

参考 ayoisaiah/focus 开源项目设计，结合 StudyOnTime 现有架构。

## 一、优化项总览（8项）

| 优先级 | 模块 | 核心改动 |
|--------|------|----------|
| P1 | 计时器精度 | 时间戳计算替代递减计数，消除漂移 |
| P2 | 任务意图 | 主界面任务输入框，统计记录任务名+标签 |
| P3 | 统计图表 | 7天柱状图 + 会话历史表 + 连续打卡 |
| P4 | 系统托盘 | 最小化到托盘，右键菜单，后台计时 |
| P5 | 环境音 | 内置白噪音生成+循环播放，专注时播放 |
| P6 | 迷你模式 | 置顶小窗口，只显示阶段+时间 |
| P7 | 状态持久化 | 崩溃恢复+单实例锁 |
| P8 | 会话状态 | completed/abandoned区分+开机自启 |

## 二、各模块设计

### P1: 计时器精度修复 (timer_engine.py)
- `_start_time`: 会话开始的时间戳
- `_end_time`: 会话结束的时间戳 = start_time + duration
- `_paused_at`: 暂停时的时间戳
- `_paused_elapsed`: 累计暂停时长
- remaining = end_time - now - paused_elapsed（恢复时重算end_time）
- Timeline数组: [{start, end, type: "active"|"paused"}]

### P2: 任务意图 (main.py + stats.py)
- 主界面新增任务输入框（"今天要做什么？"占位符）
- 开始专注时记录task_name到stats
- 支持标签：输入框中用#前缀添加标签（如"写报告 #工作 #紧急"）
- 设置中可开启"必须填写任务才能开始专注"

### P3: 统计图表 (stats_view.py 新模块)
- 7天柱状图：Canvas绘制，每天一根柱子，高度=专注分钟数
- 会话历史表：Treeview，列=开始时间/结束时间/任务/时长/状态
- 连续打卡：计算连续有专注记录的天数
- 周/月汇总：总专注时长、完成率、平均每日

### P4: 系统托盘 (system_tray.py 新模块)
- ctypes Shell_NotifyIconW 创建托盘图标
- 右键菜单：显示主窗口/暂停恢复/跳过/停止/退出
- 关闭窗口→最小化到托盘（非退出）
- 托盘tooltip显示当前状态

### P5: 环境音 (ambient_sound.py 新模块)
- 生成4种白噪音WAV：雨声/风声/咖啡馆/海浪
- 用numpy生成噪声+滤波器模拟自然声音
- MCI循环播放，专注时播放，休息时暂停
- 设置中可选环境音+音量

### P6: 迷你模式 (mini_mode.py 新模块)
- 140x50无边框置顶窗口
- 显示"🎯 23:45"或"☕ 04:12"
- 鼠标拖动移动位置
- 双击恢复主窗口
- 右键菜单操作

### P7: 状态持久化 (timer_engine.py + config.py)
- 每tick写status.json（phase/cycle/remaining/end_time/task）
- 启动时检测status.json，offer恢复
- 文件锁保证单实例

### P8: 会话状态 (stats.py + main.py)
- Stop/Skip during focus → abandoned
- Natural completion → completed
- 开机自启：注册表 HKCU\...\Run
