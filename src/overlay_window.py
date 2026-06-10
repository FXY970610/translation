"""
全屏翻译覆盖层
鼠标穿透的遮罩层，在原文字位置显示翻译内容
"""

import logging

from PyQt6.QtCore import Qt, QRectF, QTimer, pyqtSlot
from PyQt6.QtGui import QPainter, QColor, QFont, QPen
from PyQt6.QtWidgets import (
    QWidget, QApplication, QHBoxLayout, QLabel, QPushButton
)

logger = logging.getLogger(__name__)

# 控制栏高度
_CONTROL_BAR_HEIGHT = 36
# 自动关闭倒计时秒数
_AUTO_CLOSE_SECONDS = 30
# 加载超时秒数（超时后自动显示错误）
_LOADING_TIMEOUT_SECONDS = 90


def _enable_mouse_pass_through(hwnd: int):
    """使用 Win32 API 设置窗口鼠标穿透（Windows 上更可靠）"""
    try:
        import ctypes
        from ctypes import wintypes
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        WS_EX_TOOLWINDOW = 0x00000080

        user32 = ctypes.windll.user32
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ex_style |= WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOOLWINDOW
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex_style)
        logger.debug(f"OverlayWindow Win32 鼠标穿透已启用 (hwnd={hwnd:#x}, ex_style={ex_style:#x})")
    except Exception as e:
        logger.warning(f"Win32 鼠标穿透设置失败: {e}")


class ControlBar(QWidget):
    """控制栏 — 浮动在覆盖层上方，响应鼠标操作"""

    def __init__(self, on_close):
        super().__init__()
        self._countdown = _AUTO_CLOSE_SECONDS
        self._on_close = on_close

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedHeight(_CONTROL_BAR_HEIGHT)
        self.setStyleSheet("""
            QLabel {
                color: #a6adc8;
                font-size: 12px;
                font-family: "Microsoft YaHei";
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._hint_label = QLabel("  全屏翻译中 · 鼠标穿透 · 点击右侧关闭  ")
        layout.addWidget(self._hint_label)
        layout.addStretch()

        close_btn = QPushButton("✕ 关闭")
        close_btn.setFixedSize(100, _CONTROL_BAR_HEIGHT)
        close_btn.setStyleSheet("""
            QPushButton {
                background: rgba(30, 30, 46, 220);
                color: #f38ba8;
                border: none;
                border-radius: 8px;
                font-size: 13px;
                font-family: "Microsoft YaHei";
                font-weight: bold;
            }
            QPushButton:hover {
                background: rgba(243, 139, 168, 40);
                color: #f38ba8;
            }
        """)
        close_btn.clicked.connect(self._dismiss)
        layout.addWidget(close_btn)

        self.adjustSize()

    def show_at_top(self):
        """在屏幕顶部居中显示"""
        screen = QApplication.primaryScreen().geometry()
        self.move(
            screen.center().x() - self.width() // 2,
            screen.top()
        )
        self.show()
        logger.debug("ControlBar 已显示")

        # 启动倒计时
        if _AUTO_CLOSE_SECONDS > 0:
            self._countdown = _AUTO_CLOSE_SECONDS
            self._countdown_timer = QTimer(self)
            self._countdown_timer.timeout.connect(self._tick)
            self._countdown_timer.start(1000)

    def _tick(self):
        """倒计时"""
        self._countdown -= 1
        if self._countdown <= 0:
            self._countdown_timer.stop()
            self._dismiss()
        else:
            self._hint_label.setText(
                f"  全屏翻译中 · {self._countdown}秒后自动关闭 · 鼠标穿透 · 点击右侧关闭  "
            )

    def _dismiss(self):
        """关闭控制栏和覆盖层"""
        logger.debug("ControlBar 关闭")
        if hasattr(self, '_countdown_timer'):
            self._countdown_timer.stop()
        self.hide()
        self._on_close()


class OverlayWindow(QWidget):
    """全屏翻译覆盖层 — 鼠标穿透，在原位显示翻译"""

    def __init__(self):
        super().__init__()
        self._translations = []
        self._loading = False
        self._loading_dots = 0
        self._control_bar = None
        self._setup_ui()

    def _setup_ui(self):
        """初始化界面"""
        # 不使用 X11BypassWindowManagerHint（仅 Linux 有效，Windows 上可能干扰）
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # Qt 层面的鼠标穿透（作为 Win32 API 的补充）
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

        # 覆盖所有屏幕
        total_rect = QApplication.primaryScreen().geometry()
        for screen in QApplication.screens():
            total_rect = total_rect.united(screen.geometry())
        self.setGeometry(total_rect)
        logger.debug(f"OverlayWindow 初始化: 区域={total_rect}")

    def showEvent(self, event):
        """窗口显示后启用 Win32 鼠标穿透（需在 show 后调用，hwnd 才有效）"""
        super().showEvent(event)
        QTimer.singleShot(50, lambda: _enable_mouse_pass_through(int(self.winId())))

    def show_loading(self):
        """显示加载状态"""
        logger.debug("OverlayWindow 进入加载状态")
        self._loading = True
        self._translations = []
        self.show()
        self._load_timer = QTimer(self)
        self._load_timer.timeout.connect(self._load_tick)
        self._load_timer.start(400)

        # ⚠ 超时保护：超过 _LOADING_TIMEOUT_SECONDS 秒自动显示超时错误
        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._on_loading_timeout)
        self._timeout_timer.start(_LOADING_TIMEOUT_SECONDS * 1000)

    def _on_loading_timeout(self):
        """加载超时回调"""
        logger.error(f"全屏翻译加载超时（超过{_LOADING_TIMEOUT_SECONDS}秒）")
        self.show_error(f"翻译请求超时（超过{_LOADING_TIMEOUT_SECONDS}秒），请检查 API 配置或网络连接")

    def _load_tick(self):
        """加载动画帧"""
        self._loading_dots = (self._loading_dots + 1) % 4
        self.update()

    @pyqtSlot(list)
    def show_translations(self, translations):
        """显示翻译结果（通过 invokeMethod 从子线程调用）"""
        print(f"[Overlay] 收到 {len(translations or [])} 条翻译, 准备渲染")
        logger.info(f"OverlayWindow 收到翻译结果: {len(translations or [])} 条")
        self._stop_loading()
        self._loading = False
        self._translations = translations or []
        self.update()

        # 显示控制栏
        if self._translations:
            self._control_bar = ControlBar(on_close=self._dismiss_overlay)
            self._control_bar.show_at_top()

    @pyqtSlot(str)
    def show_error(self, error_msg: str):
        """显示错误信息（通过 invokeMethod 从子线程调用）"""
        print(f"[Overlay] 错误: {error_msg}")
        logger.warning(f"OverlayWindow 显示错误: {error_msg}")
        self._stop_loading()
        self._loading = False
        self._translations = [{"translation": f"❌ {error_msg}", "x": 20, "y": 40, "w": 60, "h": 10}]
        self.update()

        # 显示控制栏（即使出错也允许关闭）
        self._control_bar = ControlBar(on_close=self._dismiss_overlay)
        self._control_bar.show_at_top()

    def _stop_loading(self):
        """停止加载定时器"""
        if hasattr(self, '_load_timer'):
            self._load_timer.stop()
        if hasattr(self, '_timeout_timer'):
            self._timeout_timer.stop()

    def _dismiss_overlay(self):
        """关闭覆盖层"""
        logger.debug("OverlayWindow 关闭")
        self._stop_loading()
        self._translations = []
        self._loading = False
        self.update()
        self.hide()

    def paintEvent(self, event):
        """绘制覆盖层"""
        try:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)

            # 半透明暗化遮罩
            painter.fillRect(self.rect(), QColor(0, 0, 0, 80))

            if self._loading:
                self._draw_loading(painter)
            elif self._translations:
                self._draw_translations(painter)

            painter.end()
        except Exception as e:
            logger.exception(f"paintEvent 异常: {e}")

    def _draw_loading(self, painter):
        """绘制加载状态"""
        dots = "." * self._loading_dots
        text = f"🔍 正在识别和翻译中{dots}"

        font = QFont("Microsoft YaHei", 22, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#4FC3F7"))

        rect = self.rect()
        fm = painter.fontMetrics()
        text_width = fm.horizontalAdvance(text)
        x = (rect.width() - text_width) // 2
        y = rect.height() // 2
        painter.drawText(x, y, text)

    def _draw_translations(self, painter):
        """绘制翻译标签"""
        screen_w = self.width()
        screen_h = self.height()

        for item in self._translations:
            translation = item.get("translation", "")
            x_pct = item.get("x", 0)
            y_pct = item.get("y", 0)
            w_pct = item.get("w", 10)
            h_pct = item.get("h", 3)

            # 百分比 → 像素坐标
            px = x_pct / 100.0 * screen_w
            py = y_pct / 100.0 * screen_h
            pw = max(w_pct / 100.0 * screen_w, 40)
            ph = max(h_pct / 100.0 * screen_h, 22)

            # 绘制标签半透明背景
            bg_rect = QRectF(px - 2, py - 2, pw + 4, ph + 4)
            painter.fillRect(bg_rect, QColor(30, 30, 46, 200))
            border_color = QColor("#4FC3F7")
            border_color.setAlpha(80)
            painter.setPen(QPen(border_color, 1))
            painter.drawRoundedRect(bg_rect, 6, 6)

            # 绘制翻译文字
            font = QFont("Microsoft YaHei", 11)
            painter.setFont(font)
            painter.setPen(QColor("#cdd6f4"))

            text_rect = QRectF(px + 4, py + 1, pw - 8, ph - 2)
            painter.drawText(
                text_rect,
                Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextDontClip,
                translation
            )
