"""
颜色主题模块 v7.0 - 设计令牌化双主题

DARK  "Midnight Ink" 午夜墨: 深墨底 + 三层表面递进 + 高明度阶段色(保证暗底对比)
LIGHT "Cloud Paper"  云纸白: 冷调纸白 + 纯白浮卡 + 柔和描边 + 饱和阶段色

设计令牌:
  bg          页面底色 (最深/最底)
  card        卡片表面 (浮起层)
  card_border 卡片描边 (1px 层次分隔)
  btn/btn_active  可交互表面 / hover
  pomo/brk/warn   专注 / 休息 / 警告 阶段语义色
  accent      品牌强调色 (链接/选中/次要动作)

Theme 为模块级单例实例, set_theme 原地修改属性,
所有 from theme import Theme 的模块自动看到新颜色。
向后兼容: 保留旧属性名 (BG_CARD / ACCENT_FOCUS / TEXT_DIM 等)。
"""
from dataclasses import dataclass


def mix(c1: str, c2: str, t: float) -> str:
    """颜色插值: t=0 → c1, t=1 → c2"""
    def parse(c):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    r1, g1, b1 = parse(c1)
    r2, g2, b2 = parse(c2)
    return "#%02x%02x%02x" % (int(r1 + (r2 - r1) * t),
                              int(g1 + (g2 - g1) * t),
                              int(b1 + (b2 - b1) * t))


def lighten(c: str, t: float) -> str:
    return mix(c, "#ffffff", t)


def darken(c: str, t: float) -> str:
    return mix(c, "#000000", t)


@dataclass
class Palette:
    # 基础
    name: str
    bg: str            # 窗口背景
    card: str          # 卡片背景
    card_border: str   # 卡片描边
    fg: str            # 主文字
    subtle: str        # 次要文字
    accent: str        # 品牌强调色
    accent_fg: str     # 强调色上的文字
    btn: str           # 普通按钮
    btn_active:        str  # 按钮 hover
    pomo: str          # 专注色
    brk: str           # 休息色
    grid: str          # 网格/分隔/进度槽
    warn: str          # 警告/超时


# 旧属性名 → 新调色板字段的映射
_COMPAT_MAP = {
    "BG": "bg",
    "BG_CARD": "card",
    "BG_INPUT": "btn",
    "ACCENT": "accent",
    "ACCENT_FOCUS": "pomo",
    "ACCENT_REST": "brk",
    "ACCENT_ALERT": "warn",
    "TEXT": "fg",
    "TEXT_DIM": "subtle",
    "TEXT_BRIGHT": "fg",
    "PROGRESS_BG": "grid",
    "GREEN": "brk",
    "BTN_BG": "btn",
    "BTN_ACTIVE": "btn_active",
}


def _make_compat(cls):
    """给 Palette 加旧版兼容 property"""
    for old, new in _COMPAT_MAP.items():
        if old == "TEXT_BRIGHT":
            # 亮色文字: 暗色主题用 fg, 亮色主题用纯白
            setattr(cls, old, property(
                lambda self: "#ffffff" if self.name == "light" else self.fg))
            continue
        setattr(cls, old, property(
            lambda self, n=new: getattr(self, n)))
    return cls


@_make_compat
class _PaletteImpl(Palette):
    # ── 派生语义色 ──
    @property
    def focus_tint(self) -> str:
        """专注色淡底 (pill/标签背景)"""
        return mix(self.pomo, self.card, 0.86)

    @property
    def rest_tint(self) -> str:
        return mix(self.brk, self.card, 0.86)

    @property
    def accent_tint(self) -> str:
        return mix(self.accent, self.card, 0.88)

    @property
    def warn_tint(self) -> str:
        return mix(self.warn, self.card, 0.88)


# ── Midnight Ink 暗色 ────────────────────────────────────────
# 层次: bg(沉底) → card(浮起) → btn(可交互) → btn_active(hover)
# 阶段色提高明度以保证深底对比: 专注=暖橙 / 休息=薄荷绿 / 警告=柔红
DARK = _PaletteImpl(
    name="dark",
    bg="#101218",
    card="#1a1e28",
    card_border="#2a3040",
    fg="#e8eaf1",
    subtle="#8b93a7",
    accent="#5b8def",
    accent_fg="#ffffff",
    btn="#242a38",
    btn_active="#303849",
    pomo="#ff9f43",
    brk="#38d9a9",
    grid="#272d3b",
    warn="#ff6b6b",
)

# ── Cloud Paper 亮色（默认主题）──────────────────────────────
LIGHT = _PaletteImpl(
    name="light",
    bg="#eef0f4",
    card="#ffffff",
    card_border="#e3e6ec",
    fg="#20242e",
    subtle="#7a8194",
    accent="#3b6fe0",
    accent_fg="#ffffff",
    btn="#e8eaef",
    btn_active="#d9dde5",
    pomo="#ea580c",
    brk="#0ca678",
    grid="#e2e4ea",
    warn="#dc2626",
)


def get_theme(dark: bool) -> _PaletteImpl:
    return DARK if dark else LIGHT


def _copy_into(target: _PaletteImpl, source: _PaletteImpl):
    for f in source.__dataclass_fields__:
        setattr(target, f, getattr(source, f))


# 模块级单例: 独立实例（避免 set_theme 污染 DARK/LIGHT 原型）
Theme = _PaletteImpl(**{f: getattr(DARK, f) for f in DARK.__dataclass_fields__})
# 暂停色（不属于调色板，固定）
Theme.PAUSE_DARK = "#fbbf24"
Theme.PAUSE_LIGHT = "#d97706"


def set_theme(dark: bool):
    """原地切换主题（所有引用 Theme 的模块立即生效）"""
    _copy_into(Theme, get_theme(dark))
    Theme.PAUSE = Theme.PAUSE_LIGHT if not dark else Theme.PAUSE_DARK


# 初始化 PAUSE
Theme.PAUSE = Theme.PAUSE_DARK
# 旧的 ACCENT_PAUSE 指向暂停色
setattr(type(Theme), "ACCENT_PAUSE", property(
    lambda self: self.PAUSE))
