"""Colour palettes, unified typography and Modern Dark UI stylesheet.

Andromic 3.0: opaque graphite / near-black surfaces, crisp 1px borders,
moderate corner rounding, Inter / system sans typography with DPI scaling,
and zero Liquid Glass / translucency / heavy shadows.
"""
from types import SimpleNamespace

from PySide6.QtGui import QColor, QFont, QFontDatabase

from . import icons

# Unified typography scale (points; scaled with OS DPI and user font_scale).
TYPE_TITLE = 17
TYPE_H2 = 12.5
TYPE_H3 = 11
TYPE_BODY = 10
TYPE_CAPTION = 9

PALETTES = {
    "light": dict(
        bg="#F2F4F7", card="#FFFFFF", surface_alt="#F7F8FA",
        field="#ECEEF2", field_hover="#E2E5EB",
        text="#17181C", muted="#5C6270", accent="#3482FF", accent_hover="#2A6FE0",
        accent_soft="#DDEAFF", on_accent="#FFFFFF",
        cta_bg="#17181C", cta_hover="#2A2D35", cta_fg="#FFFFFF",
        seg_bg="#E6E9EE", seg_active="#FFFFFF",
        track="#DFE3E9", border="#DDE0E6", border_strong="#C8CDD6",
        danger="#DC2626", danger_bg="#FEE2E2", danger_border="#FCA5A5",
        success="#16A34A", success_bg="#DCFCE7",
        warning="#D97706", warning_bg="#FEF3C7", warning_border="#FCD34D",
    ),
    "dark": dict(
        # Modern Dark graphite & near-black palette (Andromic 3.0).
        bg="#0D0E11", card="#14151A", surface_alt="#181A20",
        field="#1C1E26", field_hover="#242731",
        text="#F3F4F6", muted="#8E93A2", accent="#6AA8FF", accent_hover="#8AB9FF",
        accent_soft="#1B283D", on_accent="#0B111B",
        cta_bg="#F3F4F6", cta_hover="#FFFFFF", cta_fg="#0D0E11",
        seg_bg="#181A20", seg_active="#242731",
        track="#252832", border="#242630", border_strong="#323644",
        danger="#F87171", danger_bg="#2A1619", danger_border="#4D2228",
        success="#34D399", success_bg="#142E22",
        warning="#FBBF24", warning_bg="#2B2110", warning_border="#6B4C1B",
    ),
}

colors = SimpleNamespace(**PALETTES["dark"])
current = "dark"
_family = "Inter"
_mono = "Consolas"
_PREFERRED = ("Inter", "Inter Variable", "Segoe UI Variable Text", "Segoe UI Variable",
              "SF Pro Text", "SF Pro Display", "HarmonyOS Sans", "MiSans",
              "Helvetica Neue", "Roboto", "Noto Sans", "Noto Sans CJK", "Ubuntu",
              "Cantarell", "DejaVu Sans", "Segoe UI", "Arial", "sans-serif")
_MONO = ("JetBrains Mono", "Cascadia Mono", "Consolas", "SF Mono", "Menlo",
         "DejaVu Sans Mono", "Courier New", "monospace")

# Appearance options controlled by the Customization page.
animations = True
density = "comfortable"
corner_radius = 12
font_scale = 100
background = ""
background_image = ""
use_background_image = False
_font_family_override = ""


def set_theme(name: str, accent: str = "", custom: dict = None) -> None:
    global current, animations, density, corner_radius, font_scale, background
    global background_image, use_background_image, _font_family_override, _family
    custom = custom or {}
    current = name if name in PALETTES else "dark"
    if custom.get("theme") in PALETTES:
        current = custom["theme"]
    palette = dict(PALETTES[current])
    accent_value = custom.get("accent_color") or accent
    candidate = QColor(str(accent_value)) if accent_value else QColor()
    if candidate.isValid():
        palette["accent"] = candidate.name(QColor.NameFormat.HexRgb)
        palette["accent_hover"] = candidate.darker(112).name(QColor.NameFormat.HexRgb)
        soft = candidate.darker(280) if current == "dark" else candidate.lighter(175)
        palette["accent_soft"] = soft.name(QColor.NameFormat.HexRgb)
    try:
        animations = bool(custom.get("animations", True))
    except (TypeError, ValueError):
        animations = True
    density = "compact" if custom.get("density") == "compact" else "comfortable"
    try:
        corner_radius = min(32, max(8, int(custom.get("corner_radius", 12))))
    except (TypeError, ValueError):
        corner_radius = 12
    try:
        font_scale = min(125, max(85, int(custom.get("font_scale", 100))))
    except (TypeError, ValueError):
        font_scale = 100
    background = ""
    bg_candidate = QColor(str(custom.get("background") or "")) if custom.get("background") else QColor()
    if bg_candidate.isValid():
        background = bg_candidate.name(QColor.NameFormat.HexRgb)
        palette["bg"] = background

    background_image = str(custom.get("background_image") or "").strip()
    use_background_image = bool(custom.get("use_background_image", False))
    _font_family_override = str(custom.get("font_family") or "").strip()
    for key, value in palette.items():
        setattr(colors, key, value)


def init_fonts() -> QFont:
    global _family, _mono
    available = set(QFontDatabase.families())
    _family = next((f for f in _PREFERRED if f in available), _family)
    if _font_family_override and _font_family_override in available:
        _family = _font_family_override
    _mono = next((f for f in _MONO if f in available), _mono)
    return font(TYPE_BODY)


def set_font_family(name: str) -> None:
    global _family
    if name and name in set(QFontDatabase.families()):
        _family = name
    init_fonts()


def _quality(f: QFont) -> QFont:
    try:
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.PreferQuality)
    except Exception:
        try:
            f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        except Exception:
            pass
    try:
        f.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    except Exception:
        pass
    return f


def font(size: float = TYPE_BODY, bold: bool = False) -> QFont:
    family = _font_family_override or _family
    f = QFont(family)
    f.setPointSizeF(float(size) * (font_scale / 100.0))
    f.setBold(bold)
    try:
        f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    except Exception:
        pass
    return _quality(f)


def mono(size: float = TYPE_BODY) -> QFont:
    f = QFont(_mono)
    f.setPointSizeF(float(size) * (font_scale / 100.0))
    return _quality(f)


def stylesheet() -> str:
    c = colors
    chevron = icons.chevron_file(c.muted)
    radius = corner_radius
    field_radius = max(6, min(12, radius - 2))
    compact = density == "compact"
    field_pad = "5px 10px" if compact else "7px 12px"
    field_height = "18px" if compact else "20px"
    item_pad = "6px 10px" if compact else "9px 12px"

    return f"""
QMainWindow {{ background: {c.bg}; }}
#root {{ background: {c.bg}; }}
QDialog {{ background: {c.bg}; }}
QLabel {{ background: transparent; color: {c.text}; }}
QLabel[muted="true"] {{ color: {c.muted}; }}
QToolTip {{ background: {c.card}; color: {c.text}; border: 1px solid {c.border_strong};
            padding: 6px 10px; border-radius: 8px; }}
QFrame#card {{ background: {c.card}; border: 1px solid {c.border}; border-radius: {radius}px; }}
QFrame#sidebar {{ background: {c.card}; border: 1px solid {c.border}; border-radius: {radius}px; }}
QFrame#topbar {{ background: {c.card}; border: 1px solid {c.border}; border-radius: {radius}px; }}
QFrame#pill {{ background: {c.surface_alt}; border: 1px solid {c.border}; border-radius: {field_radius}px; }}

QLineEdit {{ background: {c.field}; color: {c.text}; border: 1px solid {c.border};
             border-radius: {field_radius}px; padding: {field_pad}; min-height: {field_height};
             selection-background-color: {c.accent}; selection-color: {c.on_accent}; }}
QLineEdit:focus {{ border: 1px solid {c.accent}; }}

QComboBox {{ background: {c.field}; color: {c.text}; border: 1px solid {c.border};
             border-radius: {field_radius}px; padding: {field_pad}; min-height: {field_height}; }}
QComboBox:hover {{ background: {c.field_hover}; border-color: {c.border_strong}; }}
QComboBox:on {{ border: 1px solid {c.accent}; }}
QComboBox::drop-down {{ border: none; width: 30px; subcontrol-origin: padding;
                        subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{ background: {c.card}; color: {c.text};
    border: 1px solid {c.border_strong}; border-radius: {field_radius}px; padding: 4px; outline: 0; }}
QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 2px 10px; border-radius: 6px; }}
QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover
    {{ background: {c.field_hover}; color: {c.text}; }}

QSpinBox {{ background: {c.field}; color: {c.text}; border: 1px solid {c.border};
            border-radius: {field_radius}px; padding: {field_pad}; min-height: {field_height}; }}
QSpinBox:focus {{ border: 1px solid {c.accent}; }}

QListWidget {{ background: transparent; border: none; outline: 0; color: {c.text}; }}
QListWidget::item {{ padding: {item_pad}; border-radius: {field_radius}px;
                     border: 1px solid transparent; margin-bottom: 2px; }}
QListWidget::item:hover:!selected {{ background: {c.field}; }}
QListWidget::item:selected {{ background: {c.field_hover}; color: {c.text};
                              border: 1px solid {c.border_strong}; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{ background: {c.surface_alt}; color: {c.muted}; padding: 7px 14px;
                border: 1px solid {c.border}; border-radius: {field_radius}px; margin-right: 6px; }}
QTabBar::tab:hover:!selected {{ background: {c.field}; color: {c.text}; }}
QTabBar::tab:selected {{ background: {c.cta_bg}; color: {c.cta_fg}; border-color: {c.cta_bg}; }}

QPlainTextEdit {{ background: {c.card}; color: {c.text}; border: 1px solid {c.border};
                  border-radius: {radius}px; padding: 12px; }}

QProgressBar {{ background: {c.track}; border: none; border-radius: 3px;
                min-height: 6px; max-height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {c.accent}; border-radius: 3px; }}

QSlider::groove:horizontal {{ height: 5px; background: {c.track}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c.accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c.cta_bg}; border: 2px solid {c.accent};
                              width: 12px; height: 12px; margin: -5px 0; border-radius: 7px; }}

QScrollArea, QAbstractScrollArea {{ background: transparent; border: none; }}
QScrollArea::viewport {{ background: transparent; }}
#scrollInner, #navHolder {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {c.track}; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {c.muted}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {c.track}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMessageBox {{ background: {c.bg}; }}
QMessageBox QLabel {{ color: {c.text}; }}
QMessageBox QPushButton {{ background: {c.field}; color: {c.text}; border: 1px solid {c.border_strong};
    border-radius: 8px; padding: 7px 18px; min-width: 72px; }}
QMessageBox QPushButton:hover {{ background: {c.field_hover}; }}
QPushButton {{
    background-color: {c.field}; color: {c.text}; border: 1px solid {c.border_strong};
    border-radius: {field_radius}px; min-height: 32px; padding: 6px 14px; min-width: 48px;
}}
QPushButton:hover {{ background-color: {c.field_hover}; }}
QPushButton:pressed {{ background-color: {c.accent_soft}; color: {c.accent}; }}
QPushButton:disabled {{ background-color: {c.surface_alt}; color: {c.muted}; border-color: {c.border}; }}
QPushButton:focus {{ border: 1px solid {c.accent}; outline: none; }}
QPushButton#primary {{ background-color: {c.cta_bg}; color: {c.cta_fg}; border-color: {c.cta_bg}; }}
"""
