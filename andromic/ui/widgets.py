"""Reusable styled widgets: cards, buttons, badges, switches, sliders and inputs."""
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QListView, QPushButton,
                               QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import icons, theme


def mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor(round(a.red() + (b.red() - a.red()) * t),
                  round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t),
                  round(a.alpha() + (b.alpha() - a.alpha()) * t))


def _animation(owner, callback, duration=140) -> QVariantAnimation:
    anim = QVariantAnimation(owner)
    anim.setDuration(duration if theme.animations else 0)
    anim.setEasingCurve(QEasingCurve(QEasingCurve.Type.OutCubic))
    anim.valueChanged.connect(callback)
    return anim


def label(text="", size=theme.TYPE_BODY, bold=False, muted=False, wrap=False) -> QLabel:
    widget = QLabel(text)
    widget.setFont(theme.font(size, bold))
    widget.setProperty("muted", muted)
    widget.setWordWrap(wrap)
    return widget


def page_title(text: str) -> QLabel:
    return label(text, theme.TYPE_TITLE, bold=True)


def badge(text: str, kind: str = "neutral") -> QLabel:
    """Compact status pill badge (neutral, success, warning, danger, accent)."""
    c = theme.colors
    styles = {
        "neutral": (c.field, c.muted, c.border_strong),
        "success": (c.success_bg, c.success, c.success_bg),
        "warning": (c.warning_bg, c.warning, c.warning_border),
        "danger": (c.danger_bg, c.danger, c.danger_border),
        "accent": (c.accent_soft, c.accent, c.accent_soft),
    }
    bg, fg, border = styles.get(kind, styles["neutral"])
    pill = QLabel(text)
    pill.setFont(theme.font(8.5, bold=True))
    pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pill.setStyleSheet(
        f"background: {bg}; color: {fg}; border: 1px solid {border};"
        f"border-radius: 6px; padding: 2px 8px;"
    )
    pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return pill


def hbox(spacing=8):
    widget = QWidget()
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    return widget, layout


class Card(QFrame):
    """Opaque surface with subtle 1px border; add children to `.lay`."""

    def __init__(self, margins=(16, 14, 16, 14), spacing=10, shadow=False):
        super().__init__()
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(*margins)
        self.lay.setSpacing(spacing)
        self.lay.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)


class Button(QPushButton):
    def __init__(self, text="", kind="tonal", height=36, icon: Optional[str] = None,
                 anchor="center", size=theme.TYPE_BODY, bold=False):
        super().__init__(text)
        self.kind, self.icon_name, self.anchor = kind, icon, anchor
        self.size, self.bold = size, bold
        self._hover = 0.0
        self._base_height = max(30, height)
        self.setMinimumHeight(self._base_height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._anim = _animation(self, self._set_hover, 120)
        self.setMinimumWidth(max(44, self.sizeHint().width()))
        self.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(theme.font(self.size, self.bold))
        text_w = metrics.horizontalAdvance(self.text())
        pad = 28 if self.text() else 16
        icon_w = (24 if self.text() else 20) if self.icon_name else 0
        return QSize(text_w + pad + icon_w, self._base_height)

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self.update()

    def set_text(self, text: str) -> None:
        self.setText(text)
        self.update()

    def _set_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event) -> None:
        self._animate(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate(0.0)
        super().leaveEvent(event)

    def _scheme(self):
        c = theme.colors
        if not self.isEnabled():
            return (QColor(c.surface_alt), QColor(c.surface_alt),
                    QColor(c.muted), QColor(c.muted), QColor(c.border))
        table = {
            "primary": (QColor(c.cta_bg), QColor(c.cta_hover),
                        QColor(c.cta_fg), QColor(c.cta_fg), QColor(c.cta_bg)),
            "accent": (QColor(c.accent), QColor(c.accent_hover),
                       QColor(c.on_accent), QColor(c.on_accent), QColor(c.accent)),
            "tonal": (QColor(c.field), QColor(c.field_hover),
                      QColor(c.text), QColor(c.text), QColor(c.border_strong)),
            "danger": (QColor(c.danger_bg), QColor(c.danger_bg).lighter(118),
                       QColor(c.danger), QColor(c.danger), QColor(c.danger_border)),
            "ghost": (None, QColor(c.field), QColor(c.muted), QColor(c.text), None),
            "nav": (None, QColor(c.field), QColor(c.muted), QColor(c.text), None),
            "nav_active": (QColor(c.field_hover), QColor(c.field_hover),
                           QColor(c.text), QColor(c.text), QColor(c.border_strong)),
        }
        return table.get(self.kind, table["tonal"])

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base, hover, fg, fg_hover, border = self._scheme()
        t = 1.0 if self.isDown() else self._hover
        if base is None:
            fill = QColor(hover)
            fill.setAlpha(round(255 * t))
        else:
            fill = mix(base, hover, t)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 9.0
        if border is not None:
            painter.setPen(QPen(border, 1.0))
        else:
            painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, radius, radius)

        if self.kind == "nav_active":
            c = theme.colors
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c.cta_bg))
            painter.drawRoundedRect(QRectF(2.5, rect.height() * 0.22, 3.0, rect.height() * 0.56), 1.5, 1.5)

        color = mix(fg, fg_hover, t)
        left = 12.0 if self.kind.startswith("nav") else 14.0
        if self.icon_name:
            if not self.text():
                icons.draw(painter, self.icon_name,
                           QRectF(rect.width() / 2 - 9, rect.height() / 2 - 9, 18, 18), color)
                return
            icons.draw(painter, self.icon_name,
                       QRectF(left, rect.height() / 2 - 9, 18, 18), color)
            left += 26
        painter.setPen(color)
        painter.setFont(theme.font(self.size, self.bold or self.kind in ("primary", "nav_active")))
        if self.anchor == "left" or self.kind.startswith("nav"):
            text_rect = QRectF(left, 0, rect.width() - left - 8, rect.height())
            flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        else:
            offset = 12 if self.icon_name else 0
            text_rect = QRectF(offset, 0, rect.width() - offset, rect.height())
            flags = Qt.AlignmentFlag.AlignCenter
        painter.drawText(text_rect, flags, self.text())


class Switch(QAbstractButton):
    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._pos = 1.0 if checked else 0.0
        self._anim = _animation(self, self._set_pos, 140)
        self.toggled.connect(self._animate)

    def _set_pos(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def paintEvent(self, _event) -> None:
        c = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(mix(QColor(c.track), QColor(c.accent), self._pos))
        painter.drawRoundedRect(QRectF(0, 1, 44, 22), 11, 11)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QPointF(12 + 20 * self._pos, 12), 8.5, 8.5)


class ToggleRow(QWidget):
    def __init__(self, title: str, checked=False, hint=""):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        title_label = label(title, theme.TYPE_BODY, wrap=True)
        title_label.setMinimumWidth(0)
        texts.addWidget(title_label)
        if hint:
            hint_label = label(hint, theme.TYPE_CAPTION, muted=True, wrap=True)
            hint_label.setMinimumWidth(0)
            texts.addWidget(hint_label)
        row.addLayout(texts, 1)
        self.switch = Switch(checked)
        row.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignTop)
        self.setMinimumHeight(34 if hint else 30)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def isChecked(self) -> bool:
        return self.switch.isChecked()

    def setChecked(self, value: bool) -> None:
        self.switch.setChecked(value)

    @property
    def toggled(self):
        return self.switch.toggled


class SliderRow(QWidget):
    changed = Signal(int)

    def __init__(self, low: int, high: int, step: int, value: int, fmt: Callable[[int], str]):
        super().__init__()
        self.step, self.fmt = step, fmt
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        row.setSizeConstraint(QHBoxLayout.SizeConstraint.SetMinimumSize)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(low // step, high // step)
        self.slider.setValue(round(value / step))
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setMinimumWidth(120)
        self.value_label = label(fmt(self.value()), theme.TYPE_BODY, bold=True)
        self.value_label.setMinimumWidth(92)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.slider, 1)
        row.addWidget(self.value_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.slider.valueChanged.connect(self._on_change)

    def value(self) -> int:
        return self.slider.value() * self.step

    def _on_change(self, _raw) -> None:
        self.value_label.setText(self.fmt(self.value()))
        self.changed.emit(self.value())


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, items: Iterable, value: Optional[str] = None, height=34):
        super().__init__()
        self.items = list(items)
        self.value = value if value is not None else self.items[0][0]
        metrics = QFontMetrics(theme.font(theme.TYPE_BODY, True))
        self.widths = [max(metrics.horizontalAdvance(text) + 28, 48) for _key, text in self.items]
        self.setMinimumWidth(sum(self.widths) + 8)
        self.setMinimumHeight(height)
        self.setMaximumHeight(height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._from = self._to = self._target()
        self._t = 1.0
        self._anim = _animation(self, self._set_t, 160)

    def _index(self) -> int:
        return [k for k, _t in self.items].index(self.value)

    def _target(self):
        index = self._index()
        return 3 + sum(self.widths[:index]), self.widths[index]

    def set_value(self, value: str) -> None:
        """Select a value without emitting ``changed`` (used when refreshing)."""
        if value not in [key for key, _text in self.items] or value == self.value:
            return
        self._from = self._current()
        self.value = value
        self._to = self._target()
        self._t = 1.0
        self.update()

    def _set_t(self, value) -> None:
        self._t = float(value)
        self.update()

    def mousePressEvent(self, event) -> None:
        x = event.position().x() - 3
        for (key, _text), width in zip(self.items, self.widths):
            if 0 <= x <= width:
                if key != self.value:
                    self._from = self._current()
                    self.value = key
                    self._to = self._target()
                    self._anim.stop()
                    self._anim.setStartValue(0.0)
                    self._anim.setEndValue(1.0)
                    self._anim.start()
                    self.changed.emit(key)
                return
            x -= width

    def _current(self):
        return (self._from[0] + (self._to[0] - self._from[0]) * self._t,
                self._from[1] + (self._to[1] - self._from[1]) * self._t)

    def paintEvent(self, _event) -> None:
        c = theme.colors
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        height = self.height()
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(c.border), 1.0))
        painter.setBrush(QColor(c.seg_bg))
        painter.drawRoundedRect(rect, 9, 9)
        x, width = self._current()
        painter.setPen(QPen(QColor(c.border_strong), 1.0))
        painter.setBrush(QColor(c.seg_active))
        painter.drawRoundedRect(QRectF(x, 3, width, height - 6), 6, 6)
        offset = 3.0
        for (key, text), item_width in zip(self.items, self.widths):
            active = key == self.value
            painter.setFont(theme.font(theme.TYPE_BODY, active))
            painter.setPen(QColor(c.text if active else c.muted))
            painter.drawText(QRectF(offset, 0, item_width, height), Qt.AlignmentFlag.AlignCenter, text)
            offset += item_width


class Field(QLineEdit):
    def __init__(self, text="", placeholder=""):
        super().__init__(text)
        self.setPlaceholderText(placeholder)
        self.setFont(theme.font(theme.TYPE_BODY))


class Select(QComboBox):
    """Combo box with a clean popup; `picked` fires only on user choice."""

    picked = Signal(str)

    def __init__(self, values=(), value=""):
        super().__init__()
        self.setFont(theme.font(theme.TYPE_BODY))
        self.setMaxVisibleItems(10)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        view = QListView()
        self.setView(view)
        popup = view.window()
        popup.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                             | Qt.WindowType.NoDropShadowWindowHint)
        self.set_values(values)
        if value:
            self.set_value(value)
        self.textActivated.connect(self.picked)

    def wheelEvent(self, event) -> None:
        event.ignore()

    def set_values(self, values) -> None:
        current = self.currentText()
        self.blockSignals(True)
        self.clear()
        self.addItems([str(v) for v in values])
        index = self.findText(current)
        if index >= 0:
            self.setCurrentIndex(index)
        self.blockSignals(False)

    def set_value(self, value: str) -> None:
        self.blockSignals(True)
        index = self.findText(value)
        if index < 0 and value:
            self.addItem(value)
            index = self.findText(value)
        self.setCurrentIndex(index)
        self.blockSignals(False)

    def value(self) -> str:
        return self.currentText()
