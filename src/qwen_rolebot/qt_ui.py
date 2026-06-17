"""PySide6 dynamic interface for the local role-play bot."""

from __future__ import annotations

import html
import json
import math
import random
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QEasingCurve, QObject, QPoint, QPropertyAnimation, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .app_paths import ensure_runtime_dirs
from .auth import AuthError, AuthService, UserSession
from .crawler import (
    RoleCrawlerPlanner,
    crawl_clean_export,
    default_output_path,
    default_url_file_for_role,
    discover_crawl_candidates,
    load_urls_from_file,
    safe_role_filename,
)
from .db import Database
from .llm_core import LocalLLM
from .logging_config import setup_logging
from .memory import MemoryService
from .role_dataset_builder import default_roleplay_dataset_path
from .role_cards import RoleCardService, default_adapter_path_for_role
from .role_icons import ensure_role_icon, resolve_icon_path
from .role_research import RoleResearchConfig, research_role
from .theme import APP_QSS, COLORS
from .tool_executor import ToolExecutor
from .training import (
    TRAINING_PRESETS,
    FineTuneConfig,
    apply_training_preset,
    train_qwen_lora,
    validate_training_dataset,
)
from .user_registry import export_registered_users


TRAINING_PRESET_LABELS = {
    "快速试跑": "smoke",
    "快速训练": "fast",
    "均衡训练": "balanced",
    "质量优先": "quality",
}

ROLE_RUNTIME_PRESETS = {
    "更快回复": {
        "max_new_tokens": 64,
        "recent_context_messages": 2,
        "do_sample": False,
        "prompt_persona_chars": 220,
        "prompt_tone_chars": 90,
        "prompt_boundary_chars": 100,
        "prompt_policy_chars": 70,
        "prompt_skill_chars": 160,
        "prompt_total_chars": 820,
    },
    "平衡默认": {
        "max_new_tokens": 96,
        "recent_context_messages": 3,
        "do_sample": False,
        "prompt_persona_chars": 280,
        "prompt_tone_chars": 120,
        "prompt_boundary_chars": 140,
        "prompt_policy_chars": 90,
        "prompt_skill_chars": 260,
        "prompt_total_chars": 1050,
    },
    "角色表现更强": {
        "max_new_tokens": 128,
        "recent_context_messages": 3,
        "do_sample": False,
        "prompt_persona_chars": 360,
        "prompt_tone_chars": 160,
        "prompt_boundary_chars": 160,
        "prompt_policy_chars": 110,
        "prompt_skill_chars": 420,
        "prompt_total_chars": 1350,
    },
}


@dataclass
class Star:
    x: float
    y: float
    speed: float
    radius: float
    phase: float
    color_index: int = 0
    last_cycle: int = -1


STAR_COLORS = [
    (244, 248, 255),
    (255, 232, 168),
    (78, 107, 165),
]


def random_star(rng: random.Random, *, radius_min: float = 0.8, radius_max: float = 2.1) -> Star:
    return Star(
        x=rng.random(),
        y=rng.random(),
        speed=1.0,
        radius=rng.uniform(radius_min, radius_max),
        phase=rng.random(),
        color_index=rng.randrange(len(STAR_COLORS)),
    )


def relocate_star(star: Star, rng: random.Random) -> None:
    star.x = rng.random()
    star.y = rng.random()
    star.radius = rng.uniform(0.75, 2.2)
    star.color_index = rng.randrange(len(STAR_COLORS))


def star_alpha(star: Star, tick: float, rng: random.Random, cycle_seconds: float = 5.8) -> int:
    cycle_position = tick * star.speed / cycle_seconds + star.phase
    cycle = int(cycle_position)
    local = cycle_position - cycle
    if cycle != star.last_cycle:
        star.last_cycle = cycle
        if cycle > 0:
            relocate_star(star, rng)
            local = star.phase
    pulse = math.sin(local * math.pi)
    if pulse <= 0.02:
        return 0
    return int(8 + 132 * (pulse**2.35))


class DynamicBackdrop(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.tick = 0.0
        asset_dir = ensure_runtime_dirs().asset_dir
        flow_path = asset_dir / "flow_background.png"
        legacy_path = asset_dir / "blackshore_background.png"
        self.background_path = flow_path if flow_path.exists() else legacy_path
        self.background = QPixmap(str(self.background_path)) if self.background_path.exists() else QPixmap()
        self.star_rng = random.Random(42)
        self.stars = [random_star(self.star_rng, radius_min=0.55, radius_max=1.9) for _ in range(190)]
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(33)

    def advance(self) -> None:
        self.tick += 0.018
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        painter.fillRect(rect, QColor(COLORS["bg"]))

        self._paint_depth_gradient(painter)
        if not self.background.isNull():
            self._paint_reference_background(painter)
        self._paint_flow_fields(painter)
        self._paint_fog(painter)
        self._paint_stars_and_relays(painter)

    def _paint_reference_background(self, painter: QPainter) -> None:
        scaled = self.background.scaled(
            self.width(),
            self.height(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        painter.save()
        painter.setOpacity(0.16)
        painter.drawPixmap(x, y, scaled)
        painter.restore()
        painter.fillRect(self.rect(), QColor(2, 7, 18, 178))

    def _paint_depth_gradient(self, painter: QPainter) -> None:
        w, h = max(1, self.width()), max(1, self.height())
        gradient = QLinearGradient(0, 0, w, h)
        gradient.setColorAt(0.0, QColor(6, 13, 28))
        gradient.setColorAt(0.34, QColor(4, 10, 23))
        gradient.setColorAt(0.68, QColor(2, 7, 18))
        gradient.setColorAt(1.0, QColor(1, 4, 12))
        painter.fillRect(0, 0, w, h, gradient)

    def _paint_flow_fields(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        glows = [
            (w * (0.22 + math.sin(self.tick * 0.18) * 0.03), h * 0.28, QColor(20, 48, 92, 42)),
            (w * (0.72 + math.cos(self.tick * 0.16) * 0.04), h * 0.62, QColor(8, 28, 64, 34)),
            (w * 0.50, h * (0.18 + math.sin(self.tick * 0.14) * 0.04), QColor(255, 232, 168, 8)),
        ]
        painter.setPen(Qt.PenStyle.NoPen)
        for cx, cy, color in glows:
            radius = max(w, h) * 0.26
            glow = QRadialGradient(QPointF(cx, cy), radius)
            glow.setColorAt(0.0, color)
            glow.setColorAt(0.52, QColor(color.red(), color.green(), color.blue(), max(2, color.alpha() // 3)))
            glow.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(cx, cy), radius, radius * 0.62)

    def _paint_coastline(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        sea = QLinearGradient(0, h * 0.70, 0, h)
        sea.setColorAt(0.0, QColor(30, 85, 130, 42))
        sea.setColorAt(1.0, QColor(2, 9, 18, 210))
        painter.fillRect(0, int(h * 0.70), w, int(h * 0.30), sea)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(3, 8, 16, 225))
        left = QPolygonF(
            [
                QPointF(0, h),
                QPointF(0, h * 0.58),
                QPointF(w * 0.06, h * 0.48),
                QPointF(w * 0.12, h * 0.64),
                QPointF(w * 0.18, h * 0.54),
                QPointF(w * 0.24, h * 0.75),
                QPointF(w * 0.32, h),
            ]
        )
        painter.drawPolygon(left)
        painter.setBrush(QColor(12, 22, 38, 180))
        far = QPolygonF(
            [
                QPointF(w * 0.74, h * 0.80),
                QPointF(w * 0.82, h * 0.71),
                QPointF(w * 0.92, h * 0.82),
                QPointF(w, h * 0.80),
                QPointF(w, h),
                QPointF(w * 0.74, h),
            ]
        )
        painter.drawPolygon(far)

    def _paint_light_pillar(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        cx = w * 0.58
        pillar_w = w * 0.065
        glow = QRadialGradient(QPointF(cx, h * 0.52), w * 0.23)
        glow.setColorAt(0.0, QColor(216, 250, 255, 95))
        glow.setColorAt(0.45, QColor(80, 180, 255, 42))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(cx, h * 0.56), w * 0.25, h * 0.34)

        beam = QLinearGradient(cx - pillar_w, 0, cx + pillar_w, 0)
        beam.setColorAt(0.0, QColor(120, 190, 255, 0))
        beam.setColorAt(0.28, QColor(200, 240, 255, 115))
        beam.setColorAt(0.5, QColor(255, 255, 255, 225))
        beam.setColorAt(0.72, QColor(190, 220, 255, 115))
        beam.setColorAt(1.0, QColor(120, 190, 255, 0))
        painter.fillRect(QRectF(cx - pillar_w, 0, pillar_w * 2, h * 0.86), beam)

        painter.setPen(QPen(QColor(240, 254, 255, 80), 2))
        for y in (0.30, 0.42, 0.58):
            painter.drawEllipse(QPointF(cx, h * y), pillar_w * 0.68, pillar_w * 0.16)

    def _paint_orbit_rings(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        cx = w * (0.52 + math.sin(self.tick * 0.25) * 0.015)
        cy = h * 0.32
        pulse = math.sin(self.tick * 0.8)
        painter.setPen(QPen(QColor(236, 223, 186, 95), 1.0))
        painter.drawEllipse(QRectF(cx - w * 0.43, cy - h * 0.13 + pulse * 3, w * 0.86, h * 0.26))
        painter.setPen(QPen(QColor(180, 255, 244, 58), 1.0))
        painter.drawEllipse(QRectF(cx - w * 0.24, cy + h * 0.04, w * 0.48, h * 0.12))
        for dx in (-0.28, -0.08, 0.18, 0.34):
            x = cx + w * dx
            y = cy + h * (0.01 + math.sin(self.tick + dx) * 0.035)
            painter.setPen(QPen(QColor(224, 248, 255, 72), 1))
            painter.drawLine(int(x), int(y), int(x + math.sin(self.tick + dx) * 28), int(h * 0.62))
            painter.drawEllipse(QPointF(x, y), 21, 8)

    def _paint_fog(self, painter: QPainter) -> None:
        return

    def _paint_stars_and_relays(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        for star in self.stars:
            x = star.x * w
            y = star.y * h
            alpha = star_alpha(star, self.tick, self.star_rng)
            if alpha <= 0:
                continue
            pulse = max(0.0, min(1.0, (alpha - 12) / 150))
            painter.setPen(Qt.PenStyle.NoPen)
            r, g, b = STAR_COLORS[star.color_index]
            radius = star.radius * (0.58 + pulse * 0.52)
            if pulse > 0.86:
                painter.setBrush(QColor(r, g, b, min(70, alpha // 2)))
                painter.drawEllipse(QPointF(x, y), radius * 2.2, radius * 2.2)
            painter.setBrush(QColor(r, g, b, max(10, alpha)))
            painter.drawEllipse(QPointF(x, y), radius, radius)

    def _paint_tide_lines(self, painter: QPainter) -> None:
        w, h = self.width(), self.height()
        base = h * 0.90
        for row in range(2):
            path = QPainterPath()
            y0 = base + row * 28
            path.moveTo(0, y0)
            for x in range(0, w + 80, 80):
                y = y0 + math.sin(x * 0.006 + self.tick * 0.55 + row) * 2.2
                path.lineTo(x, y)
            painter.setPen(QPen(QColor(123, 231, 240, 8 - row * 2), 1.0))
            painter.drawPath(path)

    def _paint_black_flower(self, painter: QPainter) -> None:
        cx = self.width() - 124
        cy = 105
        pulse = 0.92 + 0.08 * math.sin(self.tick * 2.4)
        painter.save()
        painter.translate(cx, cy)
        painter.scale(0.42 * pulse, 0.42 * pulse)
        paint_black_flower_mark(painter, glow=True)
        painter.restore()


def star_path(radius: float, inner: float, points: int = 4) -> QPainterPath:
    path = QPainterPath()
    for i in range(points * 2):
        angle = -math.pi / 2 + i * math.pi / points
        r = radius if i % 2 == 0 else inner
        point = QPointF(math.cos(angle) * r, math.sin(angle) * r)
        if i == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)
    path.closeSubpath()
    return path


def paint_black_flower_mark(painter: QPainter, glow: bool = False) -> None:
    if glow:
        painter.setPen(QPen(QColor(220, 250, 255, 60), 5))
        painter.drawEllipse(QPointF(0, 0), 110, 110)

    painter.setPen(QPen(QColor(250, 252, 255, 220), 9))
    painter.drawLine(-96, 78, -18, 128)
    painter.drawLine(-54, 96, 28, 148)
    painter.drawLine(48, 76, 126, 28)

    painter.setPen(QPen(QColor(0, 0, 0, 245), 18))
    painter.drawLine(-90, 72, -18, 118)
    painter.drawLine(-50, 91, 24, 138)
    painter.drawLine(42, 70, 116, 25)

    for angle in range(0, 360, 60):
        painter.save()
        painter.rotate(angle)
        petal = QPainterPath()
        petal.moveTo(0, -12)
        petal.cubicTo(42, -52, 80, -70, 106, -116)
        petal.cubicTo(48, -106, 18, -58, 0, -12)
        painter.setBrush(QColor(0, 0, 0, 245))
        painter.setPen(QPen(QColor(255, 255, 255, 235), 7))
        painter.drawPath(petal)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 245))
        painter.drawPath(star_path(25, 8, 4))
        painter.restore()

    painter.setBrush(QColor(0, 0, 0, 245))
    painter.setPen(QPen(QColor(255, 255, 255, 235), 7))
    painter.drawEllipse(QPointF(0, 0), 25, 25)

    painter.setBrush(QColor(0, 0, 0, 245))
    painter.setPen(QPen(QColor(255, 255, 255, 220), 5))
    for poly in (
        QPolygonF([QPointF(-142, -88), QPointF(-112, -70), QPointF(-134, -54)]),
        QPolygonF([QPointF(112, -74), QPointF(170, -132), QPointF(132, -38)]),
        QPolygonF([QPointF(-164, 74), QPointF(-112, 36), QPointF(-96, 94)]),
        QPolygonF([QPointF(128, 86), QPointF(166, 78), QPointF(140, 120)]),
    ):
        painter.drawPolygon(poly)


def is_black_flower_role(role_name: str) -> bool:
    lowered = role_name.lower()
    return any(token in lowered for token in ("守岸人", "黑海岸", "shorekeeper", "black shores"))


class RoleSigil(QWidget):
    def __init__(self, role_card: dict[str, Any] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.tick = 0.0
        self.role_name = "角色"
        self.icon = QPixmap()
        self.use_role_image = False
        self.setFixedSize(176, 150)
        asset_dir = ensure_runtime_dirs().asset_dir
        lit_path = asset_dir / "black_flower_logo_lit.png"
        self.logo_path = lit_path if lit_path.exists() else asset_dir / "black_flower_logo.png"
        self.logo = QPixmap(str(self.logo_path)) if self.logo_path.exists() else QPixmap()
        self.set_role_card(role_card or {"name": "角色"})
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.timer.start(8)

    def advance(self) -> None:
        self.tick += 0.012
        self.update()

    def set_role_card(self, role_card: dict[str, Any]) -> None:
        self.role_name = str(role_card.get("name") or "角色")
        self.use_role_image = is_black_flower_role(self.role_name)
        icon_path = resolve_icon_path(str(role_card.get("icon_path") or "")) if self.use_role_image else None
        self.icon = QPixmap(str(icon_path)) if icon_path and icon_path.exists() else QPixmap()
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pulse = 0.94 + 0.04 * math.sin(self.tick * 2.0)
        cx = self.width() / 2
        cy = self.height() / 2
        painter.setBrush(QColor(210, 245, 255, 18))
        painter.setPen(QPen(QColor(230, 250, 255, 70), 1.8))
        painter.drawEllipse(QPointF(cx, cy), 80 * pulse, 62 * pulse)
        painter.setPen(QPen(QColor(238, 220, 175, 54), 1.1))
        painter.drawEllipse(QPointF(cx, cy), 104 * pulse, 38 * pulse)
        painter.setPen(QPen(QColor(143, 220, 255, 72), 1.2))
        painter.drawArc(QRectF(cx - 74, cy - 54, 148, 108), int((self.tick * 220) % 360 * 16), 115 * 16)

        if self.use_role_image and not self.icon.isNull():
            target_w = int(self.width() * pulse)
            target_h = int(self.height() * pulse)
            scaled = self.icon.scaled(
                target_w,
                target_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
            return
        if self.use_role_image and not self.logo.isNull():
            scaled = self.logo.scaled(
                int(self.width() * pulse),
                int(self.height() * pulse),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap((self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled)
            return

        painter.save()
        painter.translate(cx, cy)
        seed = sum((index + 1) * ord(char) for index, char in enumerate(self.role_name)) or 42
        painter.rotate(math.sin(self.tick * 0.8) * 3.5)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for radius, alpha, offset in ((54, 145, 0), (38, 95, 1.2), (22, 72, 2.4)):
            painter.setPen(QPen(QColor(206, 238, 255, alpha), 1.7))
            painter.drawArc(
                QRectF(-radius, -radius, radius * 2, radius * 2),
                int(((self.tick + offset + seed % 9) * 64) % 360 * 16),
                210 * 16,
            )
        painter.setPen(QPen(QColor(143, 220, 255, 115), 1.4))
        for index in range(6):
            angle = index * math.tau / 6 + self.tick * 0.22
            inner = QPointF(math.cos(angle) * 18, math.sin(angle) * 18)
            outer = QPointF(math.cos(angle) * 58, math.sin(angle) * 58)
            painter.drawLine(inner, outer)
        painter.setBrush(QColor(210, 245, 255, 150))
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(3):
            angle = self.tick * (0.5 + index * 0.18) + index * math.tau / 3 + seed % 13
            painter.drawEllipse(QPointF(math.cos(angle) * 48, math.sin(angle) * 35), 3.2, 3.2)
        painter.setPen(QPen(QColor(244, 251, 255, 170), 1.6))
        painter.setBrush(QColor(7, 19, 32, 190))
        painter.drawEllipse(QPointF(0, 0), 15, 15)
        painter.restore()


class GlassPanel(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("GlassPanel")


class SurfacePanel(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SurfacePanel")


class DetailPopup(QFrame):
    def __init__(
        self,
        title: str,
        text: str,
        save_callback=None,
        *,
        multiline: bool = True,
        read_only: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("DetailPopup")
        self.save_callback = save_callback
        self.read_only = read_only
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        label = QLabel(title)
        label.setObjectName("DetailTitle")
        close = QPushButton("关闭")
        close.clicked.connect(self.close_popup)
        header.addWidget(label)
        header.addStretch(1)
        header.addWidget(close)
        layout.addLayout(header)

        if multiline:
            self.editor = QPlainTextEdit()
            self.editor.setPlainText(text)
            self.editor.setMinimumHeight(220)
        else:
            self.editor = QLineEdit()
            self.editor.setText(text)
        if read_only:
            self.editor.setReadOnly(True)
        layout.addWidget(self.editor, 1)

        if not read_only:
            actions = QHBoxLayout()
            actions.addStretch(1)
            save = QPushButton("保存更改")
            save.setObjectName("PrimaryButton")
            save.clicked.connect(self.save_and_close)
            actions.addWidget(save)
            layout.addLayout(actions)

    def editor_text(self) -> str:
        if isinstance(self.editor, QPlainTextEdit):
            return self.editor.toPlainText()
        return self.editor.text()

    def save_and_close(self) -> None:
        if self.save_callback:
            self.save_callback(self.editor_text())
        self.close_popup()

    def close_popup(self) -> None:
        self.hide()
        self.deleteLater()


class LoginSignalLines(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.tick = 0.0
        self.star_rng = random.Random(314)
        self.login_stars = [random_star(self.star_rng, radius_min=0.7, radius_max=2.1) for _ in range(34)]
        self.setFixedHeight(112)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(16)

    def advance(self) -> None:
        self.tick += 0.018
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        glow = QRadialGradient(QPointF(w * 0.5, h * 0.54), max(1, w * 0.46))
        glow.setColorAt(0.0, QColor(23, 52, 96, 44))
        glow.setColorAt(0.42, QColor(12, 29, 64, 18))
        glow.setColorAt(1.0, QColor(12, 29, 64, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(w * 0.5, h * 0.54), w * 0.46, h * 0.72)

        for star in self.login_stars:
            x = star.x * w
            y = star.y * h
            alpha = star_alpha(star, self.tick, self.star_rng)
            if alpha <= 0:
                continue
            pulse = max(0.0, min(1.0, (alpha - 12) / 150))
            radius = star.radius * (0.45 + pulse * 0.55)
            r, g, b = STAR_COLORS[star.color_index]
            color = QColor(r, g, b, alpha)
            painter.setPen(Qt.PenStyle.NoPen)
            if pulse > 0.88 and radius > 1.3:
                painter.setBrush(QColor(color.red(), color.green(), color.blue(), min(80, alpha // 2)))
                painter.drawEllipse(QPointF(x, y), radius * 2.1, radius * 2.1)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x, y), radius, radius)


class HoverLiftFilter(QObject):
    def __init__(self, widget: QWidget, grow_px: int = 2, lift_px: int = 1):
        super().__init__(widget)
        self.widget = widget
        self.grow_px = grow_px
        self.lift_px = lift_px
        self.base_geometry = QRect()
        self.animation: QPropertyAnimation | None = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is not self.widget or not self.widget.isEnabled():
            return False
        if event.type() == QEvent.Type.Enter:
            self.base_geometry = self.widget.geometry()
            target = self.base_geometry.adjusted(-self.grow_px, -self.grow_px, self.grow_px, self.grow_px)
            target.translate(0, -self.lift_px)
            self.animate_to(target)
        elif event.type() == QEvent.Type.Leave and not self.base_geometry.isNull():
            self.animate_to(self.base_geometry)
        return False

    def animate_to(self, geometry: QRect) -> None:
        if self.animation:
            self.animation.stop()
        self.animation = QPropertyAnimation(self.widget, b"geometry", self)
        self.animation.setDuration(150)
        self.animation.setStartValue(self.widget.geometry())
        self.animation.setEndValue(geometry)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.start()


class Worker(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    def __init__(self, fn, *args, progress_enabled: bool = False):
        super().__init__()
        self.fn = fn
        self.args = args
        self.progress_enabled = progress_enabled

    def run(self) -> None:
        try:
            if self.progress_enabled:
                self.finished.emit(self.fn(*self.args, self.progress.emit))
            else:
                self.finished.emit(self.fn(*self.args))
        except Exception as exc:
            self.failed.emit(str(exc))


class WorkerCallbackBridge(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(str)

    @Slot(object)
    def emit_finished(self, payload: object) -> None:
        self.finished.emit(payload)

    @Slot(str)
    def emit_failed(self, error: str) -> None:
        self.failed.emit(error)

    @Slot(str)
    def emit_progress(self, message: str) -> None:
        self.progress.emit(message)


class QtRoleBotApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("百答 - Qwen3-1.7B")
        self.resize(1220, 760)
        self.setMinimumSize(1040, 640)

        self.paths = ensure_runtime_dirs()
        self.logger = setup_logging()
        self.db = Database(self.paths.db_path)
        self.db.initialize()
        self.auth = AuthService(self.db)
        self.auth.ensure_default_admin()
        self.role_service = RoleCardService(self.db)
        self.role_service.ensure_defaults()
        self.memory_service = MemoryService(self.db)
        self.tool_executor = ToolExecutor(self.db)
        self.llm = LocalLLM()

        self.session: UserSession | None = None
        self.role_cards: list[dict[str, Any]] = []
        self.chat_threads: list[QThread] = []
        self.training_threads: list[QThread] = []
        self.preload_threads: list[QThread] = []
        self.crawler_threads: list[QThread] = []
        self.icon_threads: list[QThread] = []
        self.active_workers: list[Worker] = []
        self.active_callback_bridges: list[WorkerCallbackBridge] = []
        self.ui_animations: list[QPropertyAnimation] = []
        self.hover_filters: list[HoverLiftFilter] = []
        self.detail_popup: DetailPopup | None = None
        self.current_conversation_id: int | None = None
        self.conversations: list[dict[str, Any]] = []
        self.page_transitioning = False
        self.preload_started = False
        self.chat_busy = False
        self.loading_tick = 0
        self.loading_status_base = ""
        self.loading_stage_base = ""
        self.loading_timer = QTimer(self)
        self.loading_timer.setInterval(420)
        self.loading_timer.timeout.connect(self.update_loading_indicator)

        app = QApplication.instance()
        if app:
            app.setStyleSheet(APP_QSS)

        self.shell = QWidget()
        self.setCentralWidget(self.shell)
        self.backdrop = DynamicBackdrop(self.shell)
        self.content = QWidget(self.shell)
        self.shell_layout = QGridLayout(self.shell)
        self.shell_layout.setContentsMargins(0, 0, 0, 0)
        self.shell_layout.addWidget(self.backdrop, 0, 0)
        self.shell_layout.addWidget(self.content, 0, 0)

        self.show_login()
        self.clean_demo_chat_noise()
        self.refresh_user_registry()
        QTimer.singleShot(300, self.start_model_preload)

    def _clear_content(self) -> None:
        self.close_detail_popup()
        self.hover_filters.clear()
        layout = self.content.layout()
        if layout:
            self._clear_layout(layout)
            QWidget().setLayout(layout)

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            child_layout = item.layout()
            if child_layout:
                self._clear_layout(child_layout)
                child_layout.deleteLater()
            widget = item.widget()
            if widget:
                widget.setParent(None)
                widget.deleteLater()

    def fade_in_widget(self, widget: QWidget, duration: int = 220) -> None:
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(duration)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def finish() -> None:
            widget.setGraphicsEffect(None)
            if animation in self.ui_animations:
                self.ui_animations.remove(animation)

        animation.finished.connect(finish)
        self.ui_animations.append(animation)
        animation.start()

    def fade_out_widget(self, widget: QWidget, done, duration: int = 130) -> None:
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(duration)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InCubic)

        def finish() -> None:
            widget.setGraphicsEffect(None)
            if animation in self.ui_animations:
                self.ui_animations.remove(animation)
            done()

        animation.finished.connect(finish)
        self.ui_animations.append(animation)
        animation.start()

    def page_entry_widgets(self, page: QWidget) -> list[QWidget]:
        layout = page.layout()
        if not layout:
            return [page]
        widgets: list[QWidget] = []

        def collect(target_layout) -> None:
            for index in range(target_layout.count()):
                item = target_layout.itemAt(index)
                widget = item.widget()
                child_layout = item.layout()
                if widget and widget.isVisible():
                    widgets.append(widget)
                elif child_layout:
                    collect(child_layout)

        collect(layout)
        return widgets[:10] or [page]

    def animate_page_entry(self, page: QWidget) -> None:
        for index, widget in enumerate(self.page_entry_widgets(page)):
            self.stagger_widget_entry(widget, delay=min(index * 42, 210))

    def stagger_widget_entry(self, widget: QWidget, delay: int = 0) -> None:
        end_pos = widget.pos()
        widget.move(end_pos + QPoint(0, 10))
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(0.0)
        widget.setGraphicsEffect(effect)

        opacity = QPropertyAnimation(effect, b"opacity", self)
        opacity.setDuration(210)
        opacity.setStartValue(0.0)
        opacity.setEndValue(1.0)
        opacity.setEasingCurve(QEasingCurve.Type.OutCubic)

        slide = QPropertyAnimation(widget, b"pos", self)
        slide.setDuration(230)
        slide.setStartValue(widget.pos())
        slide.setEndValue(end_pos)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        def finish() -> None:
            widget.setGraphicsEffect(None)
            widget.move(end_pos)
            for animation in (opacity, slide):
                if animation in self.ui_animations:
                    self.ui_animations.remove(animation)

        opacity.finished.connect(finish)
        self.ui_animations.extend([opacity, slide])
        QTimer.singleShot(delay, opacity.start)
        QTimer.singleShot(delay, slide.start)

    def enable_hover_lift(self, widget: QWidget, grow_px: int = 2, lift_px: int = 1) -> None:
        if widget.property("_hover_lift_enabled"):
            return
        hover_filter = HoverLiftFilter(widget, grow_px=grow_px, lift_px=lift_px)
        widget.installEventFilter(hover_filter)
        widget.setProperty("_hover_lift_enabled", True)
        self.hover_filters.append(hover_filter)

    def enable_button_motion(self, root: QWidget) -> None:
        for button in root.findChildren(QPushButton):
            self.enable_hover_lift(button, grow_px=2, lift_px=1)

    def detail_button(self, title: str) -> QPushButton:
        button = QPushButton(title)
        button.setObjectName("DetailButton")
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.enable_hover_lift(button, grow_px=2, lift_px=1)
        return button

    def widget_text(self, widget: QWidget) -> str:
        if isinstance(widget, QPlainTextEdit):
            return widget.toPlainText()
        if isinstance(widget, QTextEdit):
            return widget.toPlainText()
        if isinstance(widget, QLineEdit):
            return widget.text()
        if isinstance(widget, QSpinBox):
            return str(widget.value())
        if isinstance(widget, QDoubleSpinBox):
            return str(widget.value())
        return ""

    def set_widget_text(self, widget: QWidget, text: str) -> None:
        if isinstance(widget, QPlainTextEdit):
            widget.setPlainText(text)
        elif isinstance(widget, QTextEdit):
            widget.setPlainText(text)
        elif isinstance(widget, QLineEdit):
            widget.setText(text)
        elif isinstance(widget, QSpinBox):
            value = text.strip()
            if value and value.replace(".", "", 1).replace("-", "", 1).isdigit():
                widget.setValue(int(float(value)))
        elif isinstance(widget, QDoubleSpinBox):
            value = text.strip()
            if value and value.replace(".", "", 1).replace("-", "", 1).isdigit():
                widget.setValue(float(value))

    def close_detail_popup(self) -> None:
        if self.detail_popup:
            self.detail_popup.close_popup()
            self.detail_popup = None

    def open_widget_detail(
        self,
        title: str,
        widget: QWidget,
        anchor: QWidget,
        *,
        multiline: bool | None = None,
        read_only: bool = False,
    ) -> None:
        is_multiline = isinstance(widget, (QPlainTextEdit, QTextEdit)) if multiline is None else multiline
        self.open_text_detail(
            title,
            self.widget_text(widget),
            anchor,
            multiline=is_multiline,
            read_only=read_only,
            save_callback=None if read_only else lambda value, item=widget: self.set_widget_text(item, value),
        )

    def open_text_detail(
        self,
        title: str,
        text: str,
        anchor: QWidget,
        *,
        multiline: bool = True,
        read_only: bool = False,
        save_callback=None,
    ) -> None:
        self.close_detail_popup()
        popup = DetailPopup(title, text, save_callback, multiline=multiline, read_only=read_only, parent=self.content)
        self.detail_popup = popup
        popup.destroyed.connect(lambda obj=None, item=popup: setattr(self, "detail_popup", None) if self.detail_popup is item else None)
        width = min(620, max(460, int(self.content.width() * 0.38)))
        height = 390 if multiline else 178
        origin = anchor.mapTo(self.content, QPoint(anchor.width() + 12, 0))
        fallback = anchor.mapTo(self.content, QPoint(0, anchor.height() + 10))
        x = origin.x()
        y = origin.y()
        if x + width > self.content.width() - 20:
            x = fallback.x()
            y = fallback.y()
        x = max(20, min(x, max(20, self.content.width() - width - 20)))
        y = max(20, min(y, max(20, self.content.height() - height - 20)))
        popup.setGeometry(x, y, width, height)
        popup.raise_()
        popup.show()
        self.fade_in_widget(popup, 170)

    def clean_demo_chat_noise(self) -> None:
        removed = self.db.delete_test_chat_messages()
        if removed:
            self.db.log_event("INFO", "chat", f"removed demo smoke test messages: {removed}")

    def refresh_user_registry(self) -> None:
        path = export_registered_users(self.db)
        self.db.log_event("INFO", "user", f"exported registered user registry: {path}")

    def show_login(self) -> None:
        self._clear_content()
        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)

        panel = GlassPanel()
        panel.setObjectName("LoginPanel")
        panel.setFixedWidth(462)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(40, 32, 40, 34)
        panel_layout.setSpacing(16)

        login_art = LoginSignalLines(panel)
        login_art.setFixedHeight(104)
        title = QLabel("百答")
        title.setObjectName("LoginTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.login_user = QLineEdit()
        self.login_user.setPlaceholderText("用户名")
        self.login_user.setFixedHeight(54)
        self.login_pass = QLineEdit()
        self.login_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_pass.setPlaceholderText("密码")
        self.login_pass.setFixedHeight(54)

        login_btn = QPushButton("登录")
        login_btn.setObjectName("PrimaryButton")
        login_btn.setFixedHeight(58)
        login_btn.clicked.connect(self.handle_login)
        register_btn = QPushButton("注册普通用户")
        register_btn.setObjectName("SecondaryButton")
        register_btn.setFixedHeight(56)
        register_btn.clicked.connect(self.handle_register)

        panel_layout.addWidget(login_art)
        panel_layout.addWidget(title)
        panel_layout.addSpacing(16)
        panel_layout.addWidget(self.login_user)
        panel_layout.addWidget(self.login_pass)
        panel_layout.addSpacing(8)
        panel_layout.addWidget(login_btn)
        panel_layout.addWidget(register_btn)

        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(panel)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self.enable_button_motion(panel)
        self.fade_in_widget(panel, 340)
        QTimer.singleShot(360, lambda item=panel: self.apply_login_shadow(item))

    def apply_login_shadow(self, widget: QWidget) -> None:
        if not widget or not widget.parent():
            return
        shadow = QGraphicsDropShadowEffect(widget)
        shadow.setBlurRadius(42)
        shadow.setOffset(0, 16)
        shadow.setColor(QColor(0, 0, 0, 150))
        widget.setGraphicsEffect(shadow)

    def handle_login(self) -> None:
        try:
            self.session = self.auth.login(self.login_user.text(), self.login_pass.text())
        except AuthError as exc:
            QMessageBox.warning(self, "登录失败", str(exc))
            return
        self.show_workspace()

    def handle_register(self) -> None:
        try:
            self.auth.register(self.login_user.text(), self.login_pass.text(), "user")
        except AuthError as exc:
            QMessageBox.warning(self, "注册失败", str(exc))
            return
        self.refresh_user_registry()
        QMessageBox.information(self, "注册成功", "普通用户已创建，可以直接登录。")

    def show_workspace(self) -> None:
        self._clear_content()
        self.refresh_role_cards()
        layout = QHBoxLayout(self.content)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)
        layout.addWidget(self.build_nav(), 0)
        layout.addWidget(self.build_main_area(), 1)
        layout.addWidget(self.build_status_panel(), 0)
        self.fade_in_widget(self.content, 240)
        self.start_model_preload()

    def build_nav(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("SideRail")
        rail.setFixedWidth(170)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(14, 18, 14, 18)
        layout.setSpacing(10)
        title = QLabel("百答")
        title.setObjectName("Title")
        title.setFont(QFont("Microsoft YaHei UI", 16, QFont.Weight.Bold))
        layout.addWidget(title)
        user = QLabel(f"{self.session.username} · {self.session.role}")
        user.setObjectName("Subtle")
        layout.addWidget(user)
        layout.addSpacing(18)

        self.nav_buttons: list[QPushButton] = []
        for index, label in enumerate(["聊天", "角色卡", "资料采集", "微调训练", "日志"]):
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.switch_page(i))
            self.enable_hover_lift(button, grow_px=2, lift_px=1)
            layout.addWidget(button)
            self.nav_buttons.append(button)
        self.nav_buttons[0].setChecked(True)
        layout.addStretch(1)
        logout = QPushButton("退出登录")
        logout.clicked.connect(self.show_login)
        self.enable_hover_lift(logout, grow_px=2, lift_px=1)
        layout.addWidget(logout)
        return rail

    def build_main_area(self) -> GlassPanel:
        panel = GlassPanel()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        self.page_title = QLabel("聊天")
        self.page_title.setObjectName("Title")
        layout.addWidget(self.page_title)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.build_chat_page())
        self.pages.addWidget(self.build_role_page())
        self.pages.addWidget(self.build_crawler_page())
        self.pages.addWidget(self.build_training_page())
        self.pages.addWidget(self.build_logs_page())
        layout.addWidget(self.pages, 1)
        self.enable_button_motion(panel)
        return panel

    def build_status_panel(self) -> GlassPanel:
        panel = GlassPanel()
        panel.setFixedWidth(300)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        beacon_wrap = QHBoxLayout()
        beacon_wrap.addStretch(1)
        self.role_sigil = RoleSigil(self.current_role_card() if self.role_cards else {"name": "角色"})
        self.enable_hover_lift(self.role_sigil, grow_px=3, lift_px=1)
        beacon_wrap.addWidget(self.role_sigil)
        beacon_wrap.addStretch(1)
        layout.addLayout(beacon_wrap)
        self.role_sigil_label = QLabel("当前角色")
        self.role_sigil_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.role_sigil_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #f4fbff;")
        layout.addWidget(self.role_sigil_label)
        self.model_status = QLabel(self.model_load_status_text())
        self.model_status.setObjectName("Subtle")
        self.model_status.setWordWrap(True)
        layout.addWidget(self.model_status)
        cuda_text = self.detect_cuda_status()
        cuda = QLabel(cuda_text)
        cuda.setObjectName("Subtle")
        layout.addWidget(cuda)
        self.role_summary = QLabel("")
        self.role_summary.setWordWrap(True)
        layout.addWidget(self.role_summary)
        layout.addStretch(1)
        self.update_role_summary()
        return panel

    def model_load_status_text(self) -> str:
        if self.llm.is_loaded():
            return "模型状态：Qwen3-1.7B 已就绪"
        if self.llm.load_error():
            return f"模型状态：{self.llm.load_error_hint()}"
        if self.preload_started:
            return "模型状态：预热中"
        if (self.paths.model_dir / "qwen3-1.7b").exists():
            return "模型状态：等待预热"
        return "模型状态：演示模式"

    def start_model_preload(self) -> None:
        if not (self.paths.model_dir / "qwen3-1.7b").exists():
            return
        role_card = self.current_role_card() if self.role_cards and hasattr(self, "role_combo") else None
        if self.preload_threads or (self.preload_started and self.llm.is_ready_for_role(role_card)):
            return
        if self.llm.load_error():
            if hasattr(self, "model_status"):
                self.model_status.setText(self.model_load_status_text())
            if hasattr(self, "chat_stage"):
                self.chat_stage.setText("演示模式")
            return
        self.preload_started = True
        self.start_loading_indicator("模型状态：预热中", "预热中")
        self.logger.info("ui.preload.start")
        self.run_worker(self.preload_threads, self._preload_model_task, self.on_preload_done, self.on_preload_failed, role_card)

    def _preload_model_task(self, role_card: dict[str, Any] | None = None) -> bool:
        return self.llm.preload(role_card)

    def on_preload_done(self, ok: bool) -> None:
        self.stop_loading_indicator()
        if hasattr(self, "model_status"):
            self.model_status.setText(self.model_load_status_text() if not ok else "模型状态：Qwen3-1.7B 已就绪")
        if self.chat_busy and ok:
            self.start_loading_indicator("", "生成中")
        elif hasattr(self, "chat_stage"):
            self.chat_stage.setText("就绪" if ok else "演示模式")
        self.logger.info("ui.preload.done ok=%s", ok)

    def on_preload_failed(self, error: str) -> None:
        self.stop_loading_indicator()
        if hasattr(self, "model_status"):
            self.model_status.setText("模型状态：加载失败，演示模式")
        if hasattr(self, "chat_stage"):
            self.chat_stage.setText("模型加载失败")
        self.logger.error("ui.preload.failed error=%s", error)

    def start_loading_indicator(self, status_base: str = "", stage_base: str = "") -> None:
        self.loading_status_base = status_base
        self.loading_stage_base = stage_base
        self.loading_tick = 0
        self.update_loading_indicator()
        if not self.loading_timer.isActive():
            self.loading_timer.start()

    def stop_loading_indicator(self) -> None:
        if self.loading_timer.isActive():
            self.loading_timer.stop()
        self.loading_status_base = ""
        self.loading_stage_base = ""

    def update_loading_indicator(self) -> None:
        dots = "." * (self.loading_tick % 3 + 1)
        self.loading_tick += 1
        if self.loading_status_base and hasattr(self, "model_status"):
            self.model_status.setText(self.loading_status_base + dots)
        if self.loading_stage_base and hasattr(self, "chat_stage"):
            self.chat_stage.setText(self.loading_stage_base + dots)

    def detect_cuda_status(self) -> str:
        try:
            import torch

            if torch.cuda.is_available():
                return f"CUDA：{torch.cuda.get_device_name(0)}"
        except Exception:
            return "CUDA：状态未知"
        return "CUDA：不可用"

    def switch_page(self, index: int) -> None:
        titles = ["聊天", "角色卡", "资料采集", "微调训练", "日志"]
        if index < 0 or index >= self.pages.count() or self.page_transitioning:
            return
        if index == self.pages.currentIndex():
            for i, button in enumerate(self.nav_buttons):
                button.setChecked(i == index)
            return
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)
        old_page = self.pages.currentWidget()
        self.page_transitioning = True

        def show_new_page() -> None:
            self.pages.setCurrentIndex(index)
            self.page_title.setText(titles[index])
            current = self.pages.currentWidget()
            if current:
                self.fade_in_widget(current, 180)
                self.animate_page_entry(current)
            if index == 4:
                self.refresh_logs()
            self.page_transitioning = False

        if old_page:
            self.fade_out_widget(old_page, show_new_page)
        else:
            show_new_page()

    def refresh_role_cards(self) -> None:
        self.role_cards = self.role_service.list_cards()

    def current_role_card(self) -> dict[str, Any]:
        name = self.role_combo.currentText() if hasattr(self, "role_combo") else ""
        for card in self.role_cards:
            if card["name"] == name:
                return card
        return self.role_cards[0]

    def role_card_by_name(self, name: str) -> dict[str, Any]:
        for card in self.role_cards:
            if card["name"] == name:
                return card
        return self.role_cards[0]

    def assistant_display_name(self) -> str:
        if not self.role_cards:
            return "角色助手"
        try:
            name = str(self.current_role_card().get("name") or "").strip()
        except Exception:
            name = ""
        return name or "角色助手"

    def build_chat_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        toolbar = SurfacePanel()
        top = QHBoxLayout(toolbar)
        top.setContentsMargins(14, 10, 14, 10)
        top.setSpacing(10)
        self.role_combo = QComboBox()
        self.role_combo.addItems([card["name"] for card in self.role_cards])
        self.role_combo.currentTextChanged.connect(self.update_role_summary)
        self.role_combo.currentTextChanged.connect(lambda text: self.load_chat_conversations())
        self.role_combo.currentTextChanged.connect(lambda text: self.start_model_preload())
        self.chat_conversation_combo = QComboBox()
        self.chat_conversation_combo.currentIndexChanged.connect(self.on_chat_conversation_selected)
        new_chat = QPushButton("新对话")
        new_chat.clicked.connect(self.create_new_chat_conversation)
        clear_chat = QPushButton("清除历史")
        clear_chat.clicked.connect(self.clear_current_chat_history)
        refresh = QPushButton("刷新历史")
        refresh.clicked.connect(self.load_chat_conversations)
        top.addWidget(QLabel("角色卡"))
        top.addWidget(self.role_combo)
        top.addSpacing(10)
        top.addWidget(QLabel("会话"))
        top.addWidget(self.chat_conversation_combo, 1)
        top.addWidget(new_chat)
        top.addWidget(clear_chat)
        top.addWidget(refresh)
        layout.addWidget(toolbar)

        self.chat_view = QTextEdit()
        self.chat_view.setObjectName("ChatView")
        self.chat_view.setReadOnly(True)
        layout.addWidget(self.chat_view, 1)

        composer = SurfacePanel()
        bottom = QHBoxLayout(composer)
        bottom.setContentsMargins(12, 10, 12, 10)
        bottom.setSpacing(10)
        self.chat_input = QPlainTextEdit()
        self.chat_input.setPlaceholderText(f"向 {self.assistant_display_name()} 发送消息...")
        self.chat_input.setFixedHeight(84)
        self.chat_stage = QLabel("就绪")
        self.chat_stage.setObjectName("Subtle")
        self.chat_stage.setFixedWidth(96)
        self.chat_stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        send = QPushButton("发送")
        send.setObjectName("PrimaryButton")
        send.clicked.connect(self.handle_send)
        bottom.addWidget(self.chat_input, 1)
        bottom.addWidget(self.chat_stage)
        bottom.addWidget(send)
        layout.addWidget(composer)
        self.load_chat_conversations()
        return page

    def conversation_title_from_message(self, message: str) -> str:
        text = " ".join(message.strip().split())
        if not text:
            return "新对话"
        for mark in ("？", "?", "。", "！", "!", "，", ","):
            if mark in text:
                part = text.split(mark, 1)[0].strip()
                if len(part) >= 4:
                    text = part
                    break
        return text if len(text) <= 18 else text[:18] + "..."

    def load_chat_conversations(self, preferred_id: int | None = None) -> None:
        if not self.session or not hasattr(self, "chat_conversation_combo") or not self.role_cards:
            return
        role_card_id = int(self.current_role_card()["id"])
        conversations = self.db.list_chat_conversations(self.session.user_id, role_card_id=role_card_id)
        if not conversations:
            conversation_id = self.db.create_chat_conversation(self.session.user_id, role_card_id, "新对话")
            conversations = self.db.list_chat_conversations(self.session.user_id, role_card_id=role_card_id)
            preferred_id = conversation_id
        target_id = preferred_id or self.current_conversation_id
        ids = [int(item["id"]) for item in conversations]
        if target_id not in ids:
            target_id = ids[0] if ids else None
        self.conversations = conversations
        self.chat_conversation_combo.blockSignals(True)
        self.chat_conversation_combo.clear()
        for item in conversations:
            title = str(item.get("title") or "新对话")
            self.chat_conversation_combo.addItem(title, int(item["id"]))
        if target_id in ids:
            self.chat_conversation_combo.setCurrentIndex(ids.index(int(target_id)))
        self.chat_conversation_combo.blockSignals(False)
        self.current_conversation_id = int(target_id) if target_id else None
        self.refresh_chat_history()

    def on_chat_conversation_selected(self, index: int) -> None:
        if not hasattr(self, "chat_conversation_combo") or index < 0:
            return
        data = self.chat_conversation_combo.itemData(index)
        self.current_conversation_id = int(data) if data is not None else None
        self.refresh_chat_history()

    def create_new_chat_conversation(self) -> None:
        if not self.session or not self.role_cards:
            return
        role_card_id = int(self.current_role_card()["id"])
        conversation_id = self.db.create_chat_conversation(self.session.user_id, role_card_id, "新对话")
        self.current_conversation_id = conversation_id
        self.load_chat_conversations(conversation_id)

    def clear_current_chat_history(self) -> None:
        if not self.session or not self.current_conversation_id:
            return
        answer = QMessageBox.question(self, "清除历史", "清除当前会话的聊天历史？")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.db.clear_chat_conversation_messages(self.session.user_id, self.current_conversation_id)
        self.load_chat_conversations(self.current_conversation_id)

    def refresh_chat_history(self) -> None:
        if not self.session or not hasattr(self, "chat_view"):
            return
        self.chat_view.clear()
        if not self.current_conversation_id:
            return
        assistant_name = self.assistant_display_name()
        messages = [
            item
            for item in self.db.get_recent_messages(
                self.session.user_id,
                limit=80,
                conversation_id=self.current_conversation_id,
            )
            if not self.is_demo_test_message(str(item.get("content", "")))
        ][-30:]
        for item in messages:
            who = "你" if item["sender"] == "user" else str(item.get("role_name") or assistant_name)
            name_color = COLORS["accent"] if item["sender"] == "assistant" else COLORS["text"]
            self.chat_view.append(
                "<div style='margin:12px 0 18px 0;'>"
                f"<span style='color:{name_color}; font-weight:600;'>{html.escape(who)}</span><br>"
                f"<span style='color:{COLORS['text']};'>{html.escape(str(item['content']))}</span>"
                "</div>"
            )

    def is_demo_test_message(self, content: str) -> bool:
        return content.strip().lower() in {"smoke test", "smoketest"}

    def append_chat(self, who: str, content: str) -> None:
        if self.is_demo_test_message(content):
            return
        name_color = COLORS["accent"] if who != "你" else COLORS["text"]
        self.chat_view.append(
            "<div style='margin:12px 0 18px 0;'>"
            f"<span style='color:{name_color}; font-weight:600;'>{html.escape(who)}</span><br>"
            f"<span style='color:{COLORS['text']};'>{html.escape(content)}</span>"
            "</div>"
        )
        animation = QPropertyAnimation(self.chat_view, b"windowOpacity", self)
        animation.setDuration(180)
        animation.setStartValue(0.86)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: self.ui_animations.remove(animation) if animation in self.ui_animations else None)
        self.ui_animations.append(animation)
        animation.start()

    def handle_send(self) -> None:
        if not self.session:
            return
        message = self.chat_input.toPlainText().strip()
        if not message:
            return
        if self.is_demo_test_message(message):
            self.chat_input.clear()
            self.clean_demo_chat_noise()
            self.refresh_chat_history()
            return
        self.logger.info("ui.chat.send chars=%s role=%s", len(message), self.current_role_card().get("name", ""))
        self.chat_input.clear()
        role_card = self.current_role_card()
        role_card_id = int(role_card["id"])
        conversation_id = self.current_conversation_id
        if not conversation_id:
            conversation_id = self.db.create_chat_conversation(self.session.user_id, role_card_id, "新对话")
            self.current_conversation_id = conversation_id
            self.load_chat_conversations(conversation_id)
        if self.db.count_conversation_messages(self.session.user_id, conversation_id) == 0:
            title = self.conversation_title_from_message(message)
            self.db.update_chat_conversation_title(self.session.user_id, conversation_id, title)
            if hasattr(self, "chat_conversation_combo") and self.chat_conversation_combo.currentIndex() >= 0:
                self.chat_conversation_combo.setItemText(self.chat_conversation_combo.currentIndex(), title)
        self.db.add_chat_message(self.session.user_id, role_card_id, "user", message, conversation_id=conversation_id)
        self.append_chat("你", message)
        self.chat_busy = True
        if not self.llm.is_loaded() and (self.paths.model_dir / "qwen3-1.7b").exists():
            self.start_model_preload()
            self.start_loading_indicator("模型状态：预热中", "等待预热")
            wait_text = "本地模型正在预热，首条消息会等模型加载完成后继续生成。"
        else:
            self.start_loading_indicator("", "生成中")
            wait_text = "本地模型正在生成回复，请稍等。"
        self.append_chat(self.assistant_display_name(), wait_text)

        memory_summary = self.memory_service.maybe_update_summary(self.session.user_id, role_card_id)
        history = self.db.get_recent_messages(
            self.session.user_id,
            limit=4,
            role_card_id=role_card_id,
            conversation_id=conversation_id,
        )
        self.run_worker(
            self.chat_threads,
            self._chat_task,
            lambda reply, card=role_card, cid=conversation_id: self.on_chat_done(reply, card, cid),
            self.on_worker_failed,
            message,
            role_card,
            history,
            memory_summary,
        )

    def _chat_task(
        self,
        message: str,
        role_card: dict[str, Any],
        history: list[dict[str, str]],
        memory_summary: str,
    ) -> str:
        self.logger.info("ui.chat.worker.start chars=%s role=%s", len(message), role_card.get("name", ""))
        result = self.llm.chat(message, role_card, history, memory_summary=memory_summary)
        reply = result.text
        if result.tool_request and self.session:
            tool_result = self.tool_executor.execute(
                self.session.user_id,
                result.tool_request["name"],
                result.tool_request.get("args", {}),
            )
            reply += "\n\n工具结果：" + tool_result.message
        self.logger.info("ui.chat.worker.done used_real_model=%s reply_chars=%s", result.used_real_model, len(reply))
        return reply

    def on_chat_done(
        self,
        reply: str,
        role_card: dict[str, Any] | None = None,
        conversation_id: int | None = None,
    ) -> None:
        if not self.session:
            return
        self.chat_busy = False
        self.stop_loading_indicator()
        role_card = role_card or self.current_role_card()
        self.db.add_chat_message(
            self.session.user_id,
            int(role_card["id"]),
            "assistant",
            reply,
            conversation_id=conversation_id,
        )
        self.memory_service.maybe_update_summary(self.session.user_id, int(role_card["id"]))
        if hasattr(self, "chat_stage"):
            self.chat_stage.setText("已完成")
        if conversation_id == self.current_conversation_id:
            self.refresh_chat_history()

    def build_role_page(self) -> QWidget:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("PageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page_layout.addWidget(scroll)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.setSpacing(10)
        scroll.setWidget(content)
        card = self.current_role_card()

        picker_row = QHBoxLayout()
        self.role_edit_combo = QComboBox()
        self.role_edit_combo.addItems([item["name"] for item in self.role_cards])
        self.role_edit_combo.setCurrentText(card["name"])
        picker_row.addWidget(QLabel("选择要编辑的角色卡"))
        picker_row.addWidget(self.role_edit_combo, 1)
        layout.addLayout(picker_row)

        self.role_name = QLineEdit(card["name"], content)
        self.role_persona = QPlainTextEdit(str(card["persona"]), content)
        self.role_tone = QPlainTextEdit(str(card["tone"]), content)
        self.role_boundaries = QPlainTextEdit(str(card["boundaries"]), content)
        self.role_policy = QPlainTextEdit(str(card["tool_policy"]), content)
        self.role_skill_pack = QPlainTextEdit(str(card.get("skill_pack", "")), content)
        self.role_model_preset = QPlainTextEdit(str(card.get("model_preset", "{}")), content)
        self.role_adapter_path = QLineEdit(str(card.get("adapter_path", "")), content)
        self.role_icon_path = QLineEdit(str(card.get("icon_path", "")), content)
        for widget in (
            self.role_name,
            self.role_persona,
            self.role_tone,
            self.role_boundaries,
            self.role_policy,
            self.role_skill_pack,
            self.role_model_preset,
            self.role_adapter_path,
            self.role_icon_path,
        ):
            widget.hide()

        fields_panel = SurfacePanel()
        fields_layout = QVBoxLayout(fields_panel)
        fields_layout.setContentsMargins(12, 12, 12, 12)
        fields_layout.setSpacing(10)
        role_fields = [
            ("角色名称", self.role_name, False),
            ("人设", self.role_persona, True),
            ("语气", self.role_tone, True),
            ("安全边界", self.role_boundaries, True),
            ("工具策略", self.role_policy, True),
            ("专长知识包", self.role_skill_pack, True),
            ("推理预设 JSON", self.role_model_preset, True),
            ("QLoRA Adapter 路径", self.role_adapter_path, False),
            ("UI 图标路径", self.role_icon_path, False),
        ]
        for label, widget, multiline in role_fields:
            button = self.detail_button(label)
            button.clicked.connect(
                lambda checked=False, title=label, field=widget, item=button, multi=multiline: self.open_widget_detail(
                    title,
                    field,
                    item,
                    multiline=multi,
                )
            )
            fields_layout.addWidget(button)
        fields_layout.addStretch(1)
        layout.addWidget(fields_panel)

        runtime_row = QHBoxLayout()
        self.role_runtime_preset_combo = QComboBox()
        self.role_runtime_preset_combo.addItems(list(ROLE_RUNTIME_PRESETS.keys()))
        self.role_runtime_preset_combo.setCurrentText("平衡默认")
        apply_runtime = QPushButton("应用推理模板")
        apply_runtime.clicked.connect(self.apply_role_runtime_preset)
        runtime_row.addWidget(QLabel("推理性能模板"))
        runtime_row.addWidget(self.role_runtime_preset_combo)
        runtime_row.addWidget(apply_runtime)
        runtime_row.addStretch(1)
        layout.addLayout(runtime_row)

        icon_buttons = QHBoxLayout()
        regen_icon = QPushButton("重生成图标")
        regen_icon.clicked.connect(lambda: self.start_role_icon_regeneration(False))
        ai_icon = QPushButton("本地模型设计图标")
        ai_icon.clicked.connect(lambda: self.start_role_icon_regeneration(True))
        icon_buttons.addWidget(regen_icon)
        icon_buttons.addWidget(ai_icon)
        icon_buttons.addStretch(1)
        layout.addLayout(icon_buttons)

        role_actions = QHBoxLayout()
        check = QPushButton("检查角色卡")
        check.clicked.connect(self.check_role_card)
        clone = QPushButton("复制为新角色")
        clone.clicked.connect(self.clone_role_card)
        export = QPushButton("导出 JSON")
        export.clicked.connect(self.export_role_card_json)
        import_card = QPushButton("导入 JSON")
        import_card.clicked.connect(self.import_role_card_json)
        role_actions.addWidget(check)
        role_actions.addWidget(clone)
        role_actions.addWidget(export)
        role_actions.addWidget(import_card)
        role_actions.addStretch(1)
        layout.addLayout(role_actions)

        save = QPushButton("保存角色卡")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self.save_role_card)
        layout.addWidget(save)
        self.role_edit_combo.currentTextChanged.connect(self.load_role_editor_card)
        return page

    def load_role_editor_card(self, role_name: str) -> None:
        if not hasattr(self, "role_name"):
            return
        card = self.role_card_by_name(role_name)
        self.role_name.setText(str(card.get("name", "")))
        self.role_persona.setPlainText(str(card.get("persona", "")))
        self.role_tone.setPlainText(str(card.get("tone", "")))
        self.role_boundaries.setPlainText(str(card.get("boundaries", "")))
        self.role_policy.setPlainText(str(card.get("tool_policy", "")))
        self.role_skill_pack.setPlainText(str(card.get("skill_pack", "")))
        self.role_model_preset.setPlainText(str(card.get("model_preset", "{}")))
        self.role_adapter_path.setText(str(card.get("adapter_path", "")))
        self.role_icon_path.setText(str(card.get("icon_path", "")))

    def save_role_card(self) -> None:
        card = self.role_editor_payload()
        try:
            self.role_service.save_card(card)
        except ValueError as exc:
            QMessageBox.warning(self, "保存失败", str(exc))
            return
        self.refresh_role_ui_after_save(card["name"])
        self.db.log_event("INFO", "role", f"saved role card: {card['name']}")
        QMessageBox.information(self, "已保存", "角色卡已写入 SQLite。")

    def refresh_role_ui_after_save(self, role_name: str) -> None:
        self.refresh_role_cards()
        self.role_combo.clear()
        self.role_combo.addItems([item["name"] for item in self.role_cards])
        self.role_combo.setCurrentText(role_name)
        if hasattr(self, "role_edit_combo"):
            self.role_edit_combo.blockSignals(True)
            self.role_edit_combo.clear()
            self.role_edit_combo.addItems([item["name"] for item in self.role_cards])
            self.role_edit_combo.setCurrentText(role_name)
            self.role_edit_combo.blockSignals(False)
            self.load_role_editor_card(role_name)
        if hasattr(self, "crawler_role_combo"):
            self.crawler_role_combo.clear()
            self.crawler_role_combo.addItems([item["name"] for item in self.role_cards])
            self.crawler_role_combo.setCurrentText(role_name)
            self.refresh_crawler_defaults()
        if hasattr(self, "training_role_combo"):
            self.training_role_combo.clear()
            self.training_role_combo.addItems([item["name"] for item in self.role_cards])
            self.training_role_combo.setCurrentText(role_name)
        self.update_role_summary()

    def role_editor_payload(self) -> dict[str, str]:
        return {
            "name": self.role_name.text(),
            "persona": self.role_persona.toPlainText(),
            "tone": self.role_tone.toPlainText(),
            "boundaries": self.role_boundaries.toPlainText(),
            "tool_policy": self.role_policy.toPlainText(),
            "skill_pack": self.role_skill_pack.toPlainText(),
            "model_preset": self.role_model_preset.toPlainText(),
            "adapter_path": self.role_adapter_path.text().strip(),
            "icon_path": self.role_icon_path.text().strip(),
        }

    def apply_role_runtime_preset(self) -> None:
        label = self.role_runtime_preset_combo.currentText()
        preset = ROLE_RUNTIME_PRESETS.get(label, ROLE_RUNTIME_PRESETS["平衡默认"])
        self.role_model_preset.setPlainText(json.dumps(preset, ensure_ascii=False, indent=2))
        self.db.log_event("INFO", "role", f"applied runtime preset {label} to role editor")

    def check_role_card(self) -> None:
        card = self.role_editor_payload()
        problems: list[str] = []
        tips: list[str] = []
        if not card["name"].strip():
            problems.append("角色名称不能为空。")
        if len(card["persona"].strip()) < 24:
            problems.append("人设太短，模型容易认不清自己是谁。")
        if len(card["tone"].strip()) < 12:
            tips.append("语气可以再补几句，让回答更稳定。")
        if "删除" not in card["boundaries"] and "危险" not in card["boundaries"]:
            tips.append("安全边界里最好明确拒绝删除文件、任意命令等危险操作。")
        try:
            preset = json.loads(card["model_preset"] or "{}")
            if not isinstance(preset, dict):
                problems.append("推理预设 JSON 必须是对象。")
            elif int(preset.get("max_new_tokens", 96)) > 160:
                tips.append("max_new_tokens 偏大，会让本地回复更慢。")
        except (json.JSONDecodeError, TypeError, ValueError):
            problems.append("推理预设 JSON 格式不正确。")
        adapter = card["adapter_path"].strip()
        if adapter and not (self.paths.root / adapter).exists() and not Path(adapter).exists():
            tips.append("Adapter 路径目前不存在，聊天时会退回基础模型。")

        if problems:
            QMessageBox.warning(self, "角色卡需要修一下", "\n".join(problems + tips))
            return
        message = "角色卡基本可用。"
        if tips:
            message += "\n\n建议：\n" + "\n".join(tips)
        QMessageBox.information(self, "检查完成", message)

    def clone_role_card(self) -> None:
        card = self.role_editor_payload()
        base = card["name"].strip() or "新角色"
        names = {item["name"] for item in self.role_cards}
        clone_name = f"{base}_副本"
        index = 2
        while clone_name in names:
            clone_name = f"{base}_副本{index}"
            index += 1
        card["name"] = clone_name
        card["adapter_path"] = ""
        card["icon_path"] = ""
        try:
            self.role_service.save_card(card)
        except ValueError as exc:
            QMessageBox.warning(self, "复制失败", str(exc))
            return
        self.refresh_role_ui_after_save(clone_name)
        self.db.log_event("INFO", "role", f"cloned role card: {clone_name}")
        QMessageBox.information(self, "已复制", f"已生成新角色卡：{clone_name}")

    def export_role_card_json(self) -> None:
        card = self.role_editor_payload()
        role_name = card["name"].strip()
        if not role_name:
            QMessageBox.warning(self, "无法导出", "角色名称不能为空。")
            return
        export_dir = self.paths.config_dir / "exported_role_cards"
        export_dir.mkdir(parents=True, exist_ok=True)
        path = export_dir / f"{safe_role_filename(role_name)}.json"
        path.write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
        self.db.log_event("INFO", "role", f"exported role card: {path}")
        QMessageBox.information(self, "已导出", f"角色卡已导出到：\n{path}")

    def import_role_card_json(self) -> None:
        path_text, _ = QFileDialog.getOpenFileName(
            self,
            "导入角色卡 JSON",
            str(self.paths.config_dir),
            "JSON 文件 (*.json)",
        )
        if not path_text:
            return
        try:
            data = json.loads(Path(path_text).read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是一个角色卡对象。")
            self.role_service.save_card(data)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        role_name = str(data.get("name") or "").strip()
        self.refresh_role_ui_after_save(role_name)
        self.db.log_event("INFO", "role", f"imported role card: {role_name}")
        QMessageBox.information(self, "已导入", f"角色卡已导入：{role_name}")

    def start_role_icon_regeneration(self, use_local_model: bool = False) -> None:
        card = self.role_editor_payload()
        if not card["name"].strip():
            QMessageBox.warning(self, "缺少角色名", "请先填写角色名称。")
            return
        if not is_black_flower_role(card["name"]):
            self.role_icon_path.setText("")
            QMessageBox.information(self, "使用通用徽记", "普通角色会使用右侧的通用动态线框徽记，不再生成单独 PNG 图标。")
            return
        self.role_icon_path.setText("正在生成图标，请稍等")
        self.run_worker(
            self.icon_threads,
            self._regenerate_role_icon_task,
            self.on_role_icon_regenerated,
            self.on_worker_failed,
            card,
            use_local_model,
        )

    def _regenerate_role_icon_task(self, card: dict[str, str], use_local_model: bool) -> dict[str, str]:
        updated = dict(card)
        updated["icon_path"] = ""
        updated["icon_path"] = ensure_role_icon(updated, force=True, use_local_model=use_local_model)
        self.role_service.save_card(updated)
        return updated

    def on_role_icon_regenerated(self, card: dict[str, str]) -> None:
        self.refresh_role_cards()
        role_name = card["name"]
        if hasattr(self, "role_combo"):
            self.role_combo.clear()
            self.role_combo.addItems([item["name"] for item in self.role_cards])
            self.role_combo.setCurrentText(role_name)
        if hasattr(self, "role_edit_combo"):
            self.role_edit_combo.blockSignals(True)
            self.role_edit_combo.clear()
            self.role_edit_combo.addItems([item["name"] for item in self.role_cards])
            self.role_edit_combo.setCurrentText(role_name)
            self.role_edit_combo.blockSignals(False)
            self.load_role_editor_card(role_name)
        self.update_role_summary()
        self.db.log_event("INFO", "role", f"regenerated role icon: {role_name}")
        QMessageBox.information(self, "图标已生成", f"角色图标已更新：{card.get('icon_path', '')}")

    def build_crawler_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        top = QHBoxLayout()
        self.crawler_role_combo = QComboBox()
        self.crawler_role_combo.addItems([card["name"] for card in self.role_cards])
        self.crawler_role_combo.setCurrentText(self.current_role_card()["name"])
        self.crawler_role_combo.currentTextChanged.connect(lambda text: self.refresh_crawler_defaults())
        self.crawler_audit_combo = QComboBox()
        self.crawler_audit_combo.addItems(["rules", "hybrid"])
        self.research_mode_combo = QComboBox()
        self.research_mode_combo.addItems(["选择现有角色卡", "新建角色卡"])
        self.research_mode_combo.currentTextChanged.connect(lambda text: self.update_crawler_mode_state())
        top.addWidget(QLabel("现有角色卡"))
        top.addWidget(self.crawler_role_combo)
        top.addSpacing(16)
        top.addWidget(QLabel("审核模式"))
        top.addWidget(self.crawler_audit_combo)
        top.addSpacing(16)
        top.addWidget(QLabel("角色途径"))
        top.addWidget(self.research_mode_combo)
        top.addStretch(1)
        layout.addLayout(top)

        self.research_keyword_input = QLineEdit(page)
        self.research_keyword_input.setPlaceholderText("例如：守岸人")
        self.research_keyword_input.textChanged.connect(lambda text: self.refresh_crawler_output_name())
        self.research_keyword_input.hide()
        self.crawler_requirement = QPlainTextEdit(page)
        self.crawler_requirement.setPlainText(
            "围绕当前角色卡，抓取可用于 QLoRA 微调的事实资料和原创问答素材，去掉版权、目录、广告和重复内容。"
        )
        self.crawler_requirement.hide()
        self.crawler_urls_edit = QPlainTextEdit(page)
        self.crawler_urls_edit.hide()
        self.crawler_output_input = QLineEdit(page)
        self.crawler_output_input.hide()
        self.crawler_log = QTextEdit(page)
        self.crawler_log.setReadOnly(True)
        self.crawler_log.hide()

        details_panel = SurfacePanel()
        details_layout = QVBoxLayout(details_panel)
        details_layout.setContentsMargins(12, 12, 12, 12)
        details_layout.setSpacing(10)
        keyword_btn = self.detail_button("角色关键词 / 新角色名")
        keyword_btn.clicked.connect(
            lambda checked=False, item=keyword_btn: self.open_text_detail(
                "角色关键词 / 新角色名",
                self.research_keyword_input.text(),
                item,
                multiline=False,
                save_callback=lambda value: self.research_keyword_input.setText(value),
            )
        )
        requirement_btn = self.detail_button("角色数据需求")
        requirement_btn.clicked.connect(
            lambda checked=False, item=requirement_btn: self.open_widget_detail("角色数据需求", self.crawler_requirement, item)
        )
        urls_btn = self.detail_button("资料 URL")
        urls_btn.clicked.connect(lambda checked=False, item=urls_btn: self.open_widget_detail("资料 URL", self.crawler_urls_edit, item))
        output_btn = self.detail_button("最终训练 JSONL")
        output_btn.clicked.connect(
            lambda checked=False, item=output_btn: self.open_widget_detail("最终训练 JSONL", self.crawler_output_input, item, multiline=False)
        )
        self.crawler_log_button = self.detail_button("运行输出")
        self.crawler_log_button.clicked.connect(lambda checked=False: self.open_crawler_log_detail())
        for button in [keyword_btn, requirement_btn, urls_btn, output_btn, self.crawler_log_button]:
            details_layout.addWidget(button)
        details_layout.addStretch(1)
        layout.addWidget(details_panel)

        buttons = QHBoxLayout()
        plan_btn = QPushButton("生成爬取计划")
        plan_btn.clicked.connect(self.generate_crawler_plan)
        discover_btn = QPushButton("自动寻找网站")
        discover_btn.clicked.connect(self.auto_find_crawler_sites)
        crawl_btn = QPushButton("只爬取清洗资料")
        crawl_btn.clicked.connect(self.start_crawler)
        research_btn = QPushButton("生成角色卡/训练 JSONL")
        research_btn.clicked.connect(lambda: self.start_role_research(False))
        train_btn = QPushButton("生成并开始微调")
        train_btn.setObjectName("PrimaryButton")
        train_btn.clicked.connect(lambda: self.start_role_research(True))
        buttons.addStretch(1)
        buttons.addWidget(plan_btn)
        buttons.addWidget(discover_btn)
        buttons.addWidget(crawl_btn)
        buttons.addWidget(research_btn)
        buttons.addWidget(train_btn)
        layout.addLayout(buttons)

        layout.addStretch(1)
        self.refresh_crawler_defaults()
        self.update_crawler_mode_state()
        return page

    def open_crawler_log_detail(self) -> None:
        if hasattr(self, "crawler_log_button"):
            self.open_widget_detail("运行输出", self.crawler_log, self.crawler_log_button, read_only=True)

    def refresh_crawler_defaults(self) -> None:
        if not hasattr(self, "crawler_role_combo"):
            return
        role_name = self.crawler_role_combo.currentText()
        self.refresh_crawler_output_name()
        source_file = default_url_file_for_role(role_name)
        if source_file:
            current = self.crawler_urls_edit.toPlainText().strip()
            if not current:
                self.crawler_urls_edit.setPlainText("\n".join(load_urls_from_file(source_file)))

    def update_crawler_mode_state(self) -> None:
        if not hasattr(self, "research_mode_combo"):
            return
        new_role = self.research_mode_combo.currentText().startswith("新建")
        self.crawler_role_combo.setEnabled(not new_role)
        self.research_keyword_input.setPlaceholderText("例如：守岸人" if new_role else "例如：守岸人资料、战斗口吻、项目助手")
        self.refresh_crawler_output_name()

    def crawler_target_role_name(self) -> str:
        keyword = self.research_keyword_input.text().strip()
        if self.research_mode_combo.currentText().startswith("新建"):
            return keyword or "新角色"
        return self.crawler_role_combo.currentText() or "角色"

    def crawler_dataset_output_path(self) -> Path:
        keyword = self.research_keyword_input.text().strip()
        role_name = self.crawler_target_role_name()
        if self.research_mode_combo.currentText().startswith("新建"):
            return default_roleplay_dataset_path(role_name)
        if keyword:
            filename = f"{safe_role_filename(role_name)}_{safe_role_filename(keyword)}_roleplay_sft.jsonl"
            return Path("datasets") / "role_research" / filename
        return default_roleplay_dataset_path(role_name)

    def refresh_crawler_output_name(self) -> None:
        if hasattr(self, "crawler_output_input"):
            self.crawler_output_input.setText(str(self.crawler_dataset_output_path()))

    def crawler_urls(self) -> list[str]:
        return [
            line.strip()
            for line in self.crawler_urls_edit.toPlainText().splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    def build_crawler_plan(self):
        role_card = self.role_card_by_name(self.crawler_role_combo.currentText())
        crawl_name = self.research_keyword_input.text().strip() or str(role_card["name"])
        output_path = default_output_path(crawl_name)
        return RoleCrawlerPlanner(role_card, self.crawler_requirement.toPlainText()).build_plan(
            urls=self.crawler_urls(),
            output_path=output_path if isinstance(output_path, Path) else Path(output_path),
            audit_mode=self.crawler_audit_combo.currentText(),
        )

    def generate_crawler_plan(self) -> None:
        plan = self.build_crawler_plan()
        self.crawler_log.clear()
        if not plan.urls and self.research_keyword_input.text().strip():
            self.crawler_log.append("当前没有手动 URL；点击“开始爬取生成 JSONL”时会先按关键词自动寻找资料网站。")
        self.crawler_log.append(plan.to_markdown())
        self.open_crawler_log_detail()

    def auto_find_crawler_sites(self) -> None:
        keyword = self.research_keyword_input.text().strip()
        if not keyword:
            QMessageBox.warning(self, "缺少关键词", "请先输入角色关键词，例如：守岸人。")
            return
        self.crawler_log.clear()
        self.crawler_log.append(f"开始根据关键词“{keyword}”自动寻找资料网站。")
        self.open_crawler_log_detail()
        self.run_worker(
            self.crawler_threads,
            self._discover_crawler_sites_task,
            self.on_discover_sites_done,
            self.on_discover_sites_failed,
            keyword,
            self.crawler_requirement.toPlainText().strip(),
            self.crawler_urls(),
        )

    def _discover_crawler_sites_task(self, keyword: str, requirement: str, seed_urls: list[str]):
        return discover_crawl_candidates(
            keyword,
            requirement=requirement,
            seed_urls=seed_urls,
            max_sources=12,
            timeout=20,
            search_web=True,
        )

    def on_discover_sites_done(self, candidates) -> None:
        urls: list[str] = []
        seen: set[str] = set()
        for item in candidates:
            if item.url in seen:
                continue
            seen.add(item.url)
            urls.append(item.url)
        if urls:
            self.crawler_urls_edit.setPlainText("\n".join(urls))
        self.crawler_log.append(f"自动寻找完成：候选资料网站 {len(urls)} 个。")
        for item in candidates[:8]:
            title = item.title or item.url
            self.crawler_log.append(f"候选：{title} -> {item.url}")
        self.open_crawler_log_detail()

    def on_discover_sites_failed(self, error: str) -> None:
        self.db.log_event("ERROR", "crawler", "auto discover failed: " + error)
        self.crawler_log.append("自动寻找网站失败：" + error)
        self.open_crawler_log_detail()
        QMessageBox.warning(self, "自动寻找失败", error)

    def start_crawler(self) -> None:
        plan = self.build_crawler_plan()
        if not plan.urls:
            keyword = self.research_keyword_input.text().strip()
            if not keyword:
                QMessageBox.warning(self, "缺少关键词或 URL", "请填写角色关键词，或至少提供一个可以公开访问的网页地址。")
                return
            self.crawler_log.clear()
            self.crawler_log.append(f"没有填写 URL，开始根据关键词“{keyword}”自动寻找资料网站。")
            self.open_crawler_log_detail()
            self.run_worker(
                self.crawler_threads,
                self._crawler_task_with_auto_sites,
                self.on_crawler_done,
                self.on_crawler_failed,
                plan,
                keyword,
                self.crawler_requirement.toPlainText().strip(),
                progress=self.crawler_log.append,
            )
            return
        self.crawler_log.append("开始爬取、清洗、审核和去重，请稍等。")
        self.open_crawler_log_detail()
        self.run_worker(self.crawler_threads, self._crawler_task, self.on_crawler_done, self.on_crawler_failed, plan)

    def _crawler_task(self, plan) -> dict[str, Any]:
        report = crawl_clean_export(plan.to_config())
        report["plan"] = plan.to_markdown()
        return report

    def _crawler_task_with_auto_sites(self, plan, keyword: str, requirement: str, progress_callback) -> dict[str, Any]:
        candidates = discover_crawl_candidates(
            keyword,
            requirement=requirement,
            max_sources=min(12, max(1, plan.max_pages)),
            timeout=plan.timeout,
            search_web=True,
        )
        urls = [item.url for item in candidates]
        progress_callback(f"自动找到候选资料网站 {len(urls)} 个。")
        for item in candidates[:6]:
            title = item.title or item.url
            progress_callback(f"候选：{title} -> {item.url}")
        if not urls:
            raise ValueError("没有自动找到可用资料网站，请换一个关键词，或手动补充 URL。")
        plan.urls = urls
        progress_callback("开始爬取、清洗、审核和去重。")
        report = crawl_clean_export(plan.to_config())
        report["plan"] = plan.to_markdown()
        report["auto_discovered_urls"] = urls
        return report

    def on_crawler_done(self, report: dict[str, Any]) -> None:
        message = (
            f"完成：读取 URL {report['urls']} 个，抽取片段 {report['raw_chunks']} 个，"
            f"去重后 {report['clean_chunks']} 个，写入 records {report['records']} 条。\n"
            f"输出文件：{report['output_path']}"
        )
        if report["errors"]:
            message += "\n部分页面失败：\n" + "\n".join(
                f"- {item['url']}：{item['error']}" for item in report["errors"]
            )
        self.db.log_event("INFO", "crawler", message)
        self.crawler_log.append(message)
        self.open_crawler_log_detail()

    def on_crawler_failed(self, error: str) -> None:
        self.db.log_event("ERROR", "crawler", error)
        self.crawler_log.append("爬取失败：" + error)
        self.open_crawler_log_detail()
        QMessageBox.warning(self, "爬取失败", error)

    def start_role_research(self, auto_train: bool = False) -> None:
        keyword = self.research_keyword_input.text().strip()
        if not keyword:
            QMessageBox.warning(self, "缺少关键词", "请先输入角色关键词。新建角色时它会作为角色名。")
            return
        requirement = self.crawler_requirement.toPlainText().strip()
        urls = self.crawler_urls()
        audit_mode = self.crawler_audit_combo.currentText()
        mode_text = self.research_mode_combo.currentText()
        save_as_new_role = mode_text.startswith("新建")
        base_role_card = self.role_card_by_name(self.crawler_role_combo.currentText())
        target_role_name = self.crawler_target_role_name()
        dataset_output = self.crawler_dataset_output_path()
        self.crawler_output_input.setText(str(dataset_output))
        self.crawler_log.clear()
        self.crawler_log.append(f"开始关键词研究：{keyword}")
        self.crawler_log.append(f"角色途径：{mode_text}")
        self.crawler_log.append(f"训练集目标角色：{target_role_name}")
        self.crawler_log.append(f"最终训练 JSONL：{dataset_output}")
        if auto_train:
            self.crawler_log.append("生成完成后将继续启动 QLoRA 微调。")
        self.open_crawler_log_detail()
        self.run_worker(
            self.crawler_threads,
            self._role_research_task,
            self.on_role_research_done,
            self.on_crawler_failed,
            keyword,
            requirement,
            urls,
            audit_mode,
            str(dataset_output),
            save_as_new_role,
            base_role_card,
            auto_train,
            progress=self.crawler_log.append,
        )

    def _role_research_task(
        self,
        keyword: str,
        requirement: str,
        urls: list[str],
        audit_mode: str,
        dataset_output_text: str,
        save_as_new_role: bool,
        base_role_card: dict[str, Any],
        auto_train: bool,
        progress_callback,
    ) -> dict[str, Any]:
        target_role_name = keyword if save_as_new_role else str(base_role_card.get("name", keyword))
        dataset_output = Path(dataset_output_text)
        result = research_role(
            RoleResearchConfig(
                keyword=keyword,
                requirement=requirement,
                seed_urls=urls,
                search_web=True,
                audit_mode=audit_mode,
                dataset_output_path=dataset_output,
                base_role_card=None if save_as_new_role else base_role_card,
                save_as_new_role=save_as_new_role,
                log_callback=progress_callback,
            )
        )
        card_id = None
        if save_as_new_role:
            card_id = self.role_service.save_card(result.role_card)
            self.db.log_event("INFO", "crawler", f"role research saved new card: {keyword}")
        else:
            self.db.log_event("INFO", "crawler", f"role research supplemented dataset: {keyword} -> {target_role_name}")
        training_message = ""
        trained_adapter_path = ""
        training_error = ""
        if auto_train:
            adapter_path = default_adapter_path_for_role(result.role_card["name"])
            cfg = FineTuneConfig(
                base_model="models/qwen3-1.7b",
                dataset_path=str(dataset_output),
                output_dir=adapter_path,
            )
            progress_callback(f"开始 QLoRA 微调：{cfg.dataset_path} -> {cfg.output_dir}")
            run_id = self.db.add_training_run(f"{result.role_card['name']} QLoRA", cfg.dataset_path, cfg.output_dir, cfg.base_model)
            try:
                if not self.llm.reset_loaded_model():
                    raise RuntimeError("本地聊天模型正在加载或生成，请等它结束后再开始 QLoRA 训练。")
                summary = train_qwen_lora(cfg)
                self.db.finish_training_run(run_id, "finished", summary)
                updated_card = dict(result.role_card if save_as_new_role else base_role_card)
                updated_card["adapter_path"] = cfg.output_dir
                self.role_service.save_card(updated_card)
                trained_adapter_path = cfg.output_dir
                training_message = f"QLoRA 微调完成，adapter 已绑定到角色卡：{cfg.output_dir}"
                progress_callback(training_message)
            except Exception as exc:
                training_error = str(exc)
                self.db.finish_training_run(run_id, "failed", {"error": training_error})
                training_message = "QLoRA 微调失败，但角色卡和最终训练 JSONL 已保留：" + training_error
                progress_callback(training_message)
        mode_result = (
            f"新角色卡已保存到 SQLite，id={card_id}"
            if save_as_new_role
            else f"已保留原角色卡“{target_role_name}”，只生成补充训练 JSONL"
        )
        if training_message:
            mode_result += "\n" + training_message
        return {
            "message": result.to_markdown() + "\n\n" + mode_result,
            "role_name": result.role_card["name"],
            "saved_card": save_as_new_role or bool(trained_adapter_path),
            "dataset_path": str(dataset_output),
            "trained_adapter_path": trained_adapter_path,
            "training_error": training_error,
        }

    def on_role_research_done(self, payload: dict[str, Any]) -> None:
        saved_card = bool(payload.get("saved_card"))
        if saved_card:
            self.refresh_role_cards()
        role_name = str(payload.get("role_name", ""))
        if saved_card and hasattr(self, "role_combo"):
            self.role_combo.clear()
            self.role_combo.addItems([item["name"] for item in self.role_cards])
            if role_name:
                self.role_combo.setCurrentText(role_name)
        if saved_card and hasattr(self, "crawler_role_combo"):
            self.crawler_role_combo.clear()
            self.crawler_role_combo.addItems([item["name"] for item in self.role_cards])
            if role_name:
                self.crawler_role_combo.setCurrentText(role_name)
        if saved_card and hasattr(self, "role_edit_combo"):
            self.role_edit_combo.blockSignals(True)
            self.role_edit_combo.clear()
            self.role_edit_combo.addItems([item["name"] for item in self.role_cards])
            if role_name:
                self.role_edit_combo.setCurrentText(role_name)
            self.role_edit_combo.blockSignals(False)
            if role_name:
                self.load_role_editor_card(role_name)
        self.update_role_summary()
        if hasattr(self, "training_role_combo"):
            self.training_role_combo.clear()
            self.training_role_combo.addItems([item["name"] for item in self.role_cards])
            if role_name:
                self.training_role_combo.setCurrentText(role_name)
        dataset_path = str(payload.get("dataset_path", ""))
        if dataset_path and hasattr(self, "dataset_input"):
            self.dataset_input.setText(dataset_path)
        if payload.get("trained_adapter_path"):
            self.llm.reset_loaded_model()
            self.refresh_training_runs()
        self.crawler_log.append(str(payload.get("message", "关键词角色研究完成。")))
        self.open_crawler_log_detail()

    def build_training_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        form_panel = SurfacePanel()
        form = QVBoxLayout(form_panel)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(12)

        top = QGridLayout()
        top.setHorizontalSpacing(12)
        top.setVerticalSpacing(10)
        self.training_role_combo = QComboBox()
        self.training_role_combo.addItems([card["name"] for card in self.role_cards])
        self.training_role_combo.currentTextChanged.connect(self.update_training_adapter_default)
        self.training_preset_combo = QComboBox()
        self.training_preset_combo.addItems(list(TRAINING_PRESET_LABELS.keys()))
        self.training_preset_combo.setCurrentText("快速训练")
        self.training_preset_combo.currentTextChanged.connect(self.apply_training_preset_to_fields)

        self.base_model_input = QLineEdit("models/qwen3-1.7b", page)
        self.dataset_input = QLineEdit("datasets/shorekeeper_sft.jsonl", page)
        self.output_input = QLineEdit(default_adapter_path_for_role(self.training_role_combo.currentText()), page)
        top_fields = [
            ("绑定角色", self.training_role_combo),
            ("训练档位", self.training_preset_combo),
            ("基础模型", self.base_model_input),
            ("训练数据", self.dataset_input),
            ("输出目录", self.output_input),
        ]
        for row, (label, widget) in enumerate(top_fields):
            top.addWidget(QLabel(label), row, 0)
            top.addWidget(widget, row, 1)
        top.setColumnStretch(1, 1)
        form.addLayout(top)

        self.max_steps_spin = QSpinBox(page)
        self.max_steps_spin.setRange(-1, 100000)
        self.max_seq_spin = QSpinBox(page)
        self.max_seq_spin.setRange(256, 4096)
        self.epochs_spin = QDoubleSpinBox(page)
        self.epochs_spin.setRange(0.1, 10.0)
        self.epochs_spin.setDecimals(1)
        self.epochs_spin.setSingleStep(0.5)
        self.learning_rate_spin = QDoubleSpinBox(page)
        self.learning_rate_spin.setRange(0.000001, 0.01)
        self.learning_rate_spin.setDecimals(6)
        self.learning_rate_spin.setSingleStep(0.00005)
        self.grad_accum_spin = QSpinBox(page)
        self.grad_accum_spin.setRange(1, 64)
        self.lora_r_spin = QSpinBox(page)
        self.lora_r_spin.setRange(4, 64)
        self.lora_alpha_spin = QSpinBox(page)
        self.lora_alpha_spin.setRange(8, 128)

        form.addWidget(QLabel("训练参数"))
        params = QGridLayout()
        params.setHorizontalSpacing(12)
        params.setVerticalSpacing(10)
        training_fields = [
            ("最大步数", self.max_steps_spin),
            ("序列长度", self.max_seq_spin),
            ("训练轮次", self.epochs_spin),
            ("学习率", self.learning_rate_spin),
            ("梯度累积", self.grad_accum_spin),
            ("LoRA rank", self.lora_r_spin),
            ("LoRA alpha", self.lora_alpha_spin),
        ]
        for index, (label, widget) in enumerate(training_fields):
            row = index // 2
            col = (index % 2) * 2
            params.addWidget(QLabel(label), row, col)
            params.addWidget(widget, row, col + 1)
        params.setColumnStretch(1, 1)
        params.setColumnStretch(3, 1)
        form.addLayout(params)
        layout.addWidget(form_panel)

        self.training_log = QTextEdit(page)
        self.training_log.setReadOnly(True)
        self.training_log.setMinimumHeight(220)

        actions = QHBoxLayout()
        apply_preset = QPushButton("应用档位")
        apply_preset.clicked.connect(self.apply_training_preset_to_fields)
        check_dataset = QPushButton("检查训练集")
        check_dataset.clicked.connect(self.check_training_dataset)
        train = QPushButton("开始 QLoRA 训练")
        train.setObjectName("PrimaryButton")
        train.clicked.connect(self.start_training)
        actions.addWidget(apply_preset)
        actions.addWidget(check_dataset)
        actions.addStretch(1)
        actions.addWidget(train)
        layout.addLayout(actions)

        layout.addWidget(self.training_log, 1)
        self.apply_training_preset_to_fields()
        self.refresh_training_runs()
        return page

    def open_training_log_detail(self) -> None:
        if hasattr(self, "training_log_button"):
            self.open_widget_detail("训练输出", self.training_log, self.training_log_button, read_only=True)

    def update_training_adapter_default(self, role_name: str) -> None:
        if hasattr(self, "output_input"):
            self.output_input.setText(default_adapter_path_for_role(role_name))
        if hasattr(self, "dataset_input"):
            self.dataset_input.setText(str(default_roleplay_dataset_path(role_name)))

    def current_training_preset_key(self) -> str:
        label = self.training_preset_combo.currentText() if hasattr(self, "training_preset_combo") else "均衡训练"
        return TRAINING_PRESET_LABELS.get(label, "balanced")

    def apply_training_preset_to_fields(self) -> None:
        if not hasattr(self, "max_steps_spin"):
            return
        cfg = apply_training_preset(FineTuneConfig(), self.current_training_preset_key())
        self.max_steps_spin.setValue(cfg.max_steps)
        self.max_seq_spin.setValue(cfg.max_seq_length)
        self.epochs_spin.setValue(cfg.num_train_epochs)
        self.learning_rate_spin.setValue(cfg.learning_rate)
        self.grad_accum_spin.setValue(cfg.gradient_accumulation_steps)
        self.lora_r_spin.setValue(cfg.lora_r)
        self.lora_alpha_spin.setValue(cfg.lora_alpha)

    def training_config_from_ui(self) -> FineTuneConfig:
        cfg = FineTuneConfig(
            base_model=self.base_model_input.text().strip(),
            dataset_path=self.dataset_input.text().strip(),
            output_dir=self.output_input.text().strip(),
        )
        cfg.preset_name = self.current_training_preset_key()
        cfg.max_steps = self.max_steps_spin.value()
        cfg.max_seq_length = self.max_seq_spin.value()
        cfg.num_train_epochs = self.epochs_spin.value()
        cfg.learning_rate = self.learning_rate_spin.value()
        cfg.gradient_accumulation_steps = self.grad_accum_spin.value()
        cfg.lora_r = self.lora_r_spin.value()
        cfg.lora_alpha = self.lora_alpha_spin.value()
        cfg.lora_dropout = TRAINING_PRESETS.get(cfg.preset_name, {}).get("lora_dropout", 0.05)
        return cfg

    def check_training_dataset(self) -> dict[str, Any] | None:
        if not hasattr(self, "training_log"):
            return None
        report = validate_training_dataset(self.dataset_input.text().strip())
        self.training_log.append(self.format_dataset_report(report))
        self.open_training_log_detail()
        return report

    def format_dataset_report(self, report: dict[str, Any]) -> str:
        roles = ", ".join(f"{key}:{value}" for key, value in sorted(report.get("roles", {}).items())) or "无"
        warnings = report.get("warnings") or []
        warning_text = "\n".join(f"- {item}" for item in warnings) if warnings else "- 没有明显问题"
        return (
            "\n训练集检查结果\n"
            f"路径：{report.get('path', '')}\n"
            f"可用：{'是' if report.get('ok') else '否'}，记录数：{report.get('records', 0)}，坏行：{report.get('bad_lines', 0)}，重复：{report.get('duplicate_records', 0)}\n"
            f"平均字符：{report.get('avg_chars', 0)}，最大字符：{report.get('max_chars', 0)}，消息角色：{roles}\n"
            f"建议：\n{warning_text}\n"
        )

    def refresh_training_runs(self) -> None:
        if not hasattr(self, "training_log"):
            return
        self.training_log.clear()
        runs = self.db.list_training_runs(limit=20)
        if not runs:
            self.training_log.append("还没有训练记录。")
            return
        for run in runs:
            self.training_log.append(f"[{run['status']}] {run['name']} | {run['dataset_path']} -> {run['output_dir']}")

    def start_training(self) -> None:
        cfg = self.training_config_from_ui()
        report = validate_training_dataset(cfg.dataset_path)
        if not report.get("ok"):
            QMessageBox.warning(self, "训练集不可用", self.format_dataset_report(report))
            return
        if not self.llm.reset_loaded_model():
            QMessageBox.warning(self, "模型正忙", "本地聊天模型正在加载或生成，请等它结束后再开始 QLoRA 训练。")
            return
        role_name = self.training_role_combo.currentText() if hasattr(self, "training_role_combo") else ""
        run_id = self.db.add_training_run("Qwen3-1.7B QLoRA", cfg.dataset_path, cfg.output_dir, cfg.base_model)
        self.refresh_training_runs()
        self.training_log.append(
            f"\n开始训练：角色={role_name}，档位={cfg.preset_name}，max_steps={cfg.max_steps}，seq={cfg.max_seq_length}，LoRA r={cfg.lora_r}"
        )
        self.open_training_log_detail()
        self.run_worker(self.training_threads, self._train_task, lambda summary: self.on_training_done(run_id, summary, role_name, cfg.output_dir), lambda error: self.on_training_failed(run_id, error), cfg)

    def _train_task(self, cfg: FineTuneConfig) -> dict[str, Any]:
        return train_qwen_lora(cfg)

    def on_training_done(self, run_id: int, summary: dict[str, Any], role_name: str = "", adapter_path: str = "") -> None:
        self.db.finish_training_run(run_id, "finished", summary)
        if role_name and adapter_path:
            self.bind_adapter_to_role(role_name, adapter_path)
        self.refresh_training_runs()
        self.open_training_log_detail()

    def bind_adapter_to_role(self, role_name: str, adapter_path: str) -> None:
        card = self.role_card_by_name(role_name)
        updated = dict(card)
        updated["adapter_path"] = adapter_path
        self.role_service.save_card(updated)
        self.refresh_role_cards()
        if hasattr(self, "role_combo"):
            self.role_combo.clear()
            self.role_combo.addItems([item["name"] for item in self.role_cards])
            self.role_combo.setCurrentText(role_name)
        if hasattr(self, "role_edit_combo"):
            self.role_edit_combo.blockSignals(True)
            self.role_edit_combo.clear()
            self.role_edit_combo.addItems([item["name"] for item in self.role_cards])
            self.role_edit_combo.setCurrentText(role_name)
            self.role_edit_combo.blockSignals(False)
            self.load_role_editor_card(role_name)
        if hasattr(self, "crawler_role_combo"):
            self.crawler_role_combo.clear()
            self.crawler_role_combo.addItems([item["name"] for item in self.role_cards])
        if hasattr(self, "training_role_combo"):
            self.training_role_combo.clear()
            self.training_role_combo.addItems([item["name"] for item in self.role_cards])
            self.training_role_combo.setCurrentText(role_name)
        self.llm.reset_loaded_model()
        self.db.log_event("INFO", "training", f"bound adapter to role {role_name}: {adapter_path}")

    def on_training_failed(self, run_id: int, error: str) -> None:
        self.db.finish_training_run(run_id, "failed", {"error": error})
        self.refresh_training_runs()
        self.open_training_log_detail()
        QMessageBox.warning(self, "训练失败", error)

    def build_logs_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        refresh = QPushButton("刷新日志")
        refresh.clicked.connect(self.refresh_logs)
        layout.addWidget(refresh)
        self.log_table = QTableWidget(0, 4)
        self.log_table.setHorizontalHeaderLabels(["时间", "级别", "分类", "消息"])
        layout.addWidget(self.log_table, 1)
        self.refresh_logs()
        return page

    def refresh_logs(self) -> None:
        if not hasattr(self, "log_table"):
            return
        logs = self.db.list_logs(limit=100)
        self.log_table.setRowCount(len(logs))
        for row, item in enumerate(logs):
            for col, key in enumerate(["created_at", "level", "category", "message"]):
                self.log_table.setItem(row, col, QTableWidgetItem(str(item[key])))
        self.log_table.resizeColumnsToContents()

    def update_role_summary(self) -> None:
        if not hasattr(self, "role_summary") or not self.role_cards:
            return
        card = self.current_role_card()
        role_name = str(card.get("name", "角色"))
        if hasattr(self, "role_sigil"):
            self.role_sigil.set_role_card(card)
        if hasattr(self, "role_sigil_label"):
            self.role_sigil_label.setText(role_name)
        if hasattr(self, "chat_input"):
            self.chat_input.setPlaceholderText(f"向 {role_name} 发送消息...")
        self.role_summary.setText(f"当前角色：{role_name}")

    def run_worker(self, pool: list[QThread], fn, done, failed, *args, progress=None) -> None:
        thread = QThread(self)
        worker = Worker(fn, *args, progress_enabled=progress is not None)
        bridge = WorkerCallbackBridge(self)
        worker_name = getattr(fn, "__name__", "worker")
        self.logger.info("ui.worker.prepare name=%s active_threads=%s", worker_name, len(pool))
        worker.moveToThread(thread)
        self.active_workers.append(worker)
        self.active_callback_bridges.append(bridge)
        bridge.finished.connect(done)
        bridge.failed.connect(failed)
        if progress is not None:
            bridge.progress.connect(progress)
        thread.started.connect(lambda name=worker_name: self.logger.info("ui.worker.thread.started name=%s", name))
        thread.started.connect(worker.run)
        if progress is not None:
            worker.progress.connect(bridge.emit_progress, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(bridge.emit_finished, Qt.ConnectionType.BlockingQueuedConnection)
        worker.failed.connect(bridge.emit_failed, Qt.ConnectionType.BlockingQueuedConnection)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: pool.remove(thread) if thread in pool else None)
        thread.finished.connect(lambda item=worker: self.active_workers.remove(item) if item in self.active_workers else None)
        thread.finished.connect(lambda item=bridge: self.active_callback_bridges.remove(item) if item in self.active_callback_bridges else None)
        thread.finished.connect(bridge.deleteLater)
        thread.finished.connect(lambda name=worker_name: self.logger.info("ui.worker.thread.finished name=%s", name))
        pool.append(thread)
        thread.start()

    def on_worker_failed(self, error: str) -> None:
        self.chat_busy = False
        self.stop_loading_indicator()
        if hasattr(self, "chat_stage"):
            self.chat_stage.setText("任务失败")
        QMessageBox.warning(self, "任务失败", error)


def run_app() -> None:
    app = QApplication(sys.argv)
    window = QtRoleBotApp()
    window.show()
    sys.exit(app.exec())
