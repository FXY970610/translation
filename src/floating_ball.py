"""
悬浮球 UI 组件
始终置顶、可拖拽、带动画的悬浮球
"""

from PyQt6.QtCore import Qt, QPoint, QSize, QRectF, QTimer, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QIcon, QPixmap, QCursor
from PyQt6.QtWidgets import QWidget, QMenu, QSystemTrayIcon, QApplication


class FloatingBall(QWidget):
    """悬浮球组件"""

    def __init__(self, on_screenshot, on_settings, on_quit, on_fullscreen=None):
        super().__init__()
        self.on_screenshot = on_screenshot
        self.on_settings = on_settings
        self.on_quit = on_quit
        self.on_fullscreen = on_fullscreen

        self._ball_size = 52
        self._opacity = 0.85
        self._hover_scale = 1.0
        self._press_offset = 0.0
        self._drag_pos = None
        self._is_dragging = False
        self._pulse_phase = 0.0

        self._setup_ui()
        self._setup_tray()
        self._start_pulse_animation()
        self._setup_topmost_timer()

    def _setup_ui(self):
        """初始化界面"""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.X11BypassWindowManagerHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFixedSize(self._ball_size + 12, self._ball_size + 12)

        # 初始位置：屏幕右侧居中
        screen = QApplication.primaryScreen().geometry()
        self.move(
            screen.right() - self.width() - 20,
            screen.center().y() - self.height() // 2
        )

    def _create_menu(self, parent=None):
        """创建统一的右键菜单"""
        menu = QMenu(parent)
        # 禁用系统阴影和背景绘制，使用完全自定义样式
        menu.setWindowFlags(
            menu.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint
        )
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        menu.setStyleSheet("""
            QMenu {
                background: #1e1e2e;
                color: #cdd6f4;
                border: 1px solid #45475a;
                border-radius: 10px;
                padding: 6px;
            }
            QMenu::item {
                padding: 8px 20px;
                border-radius: 6px;
                min-width: 120px;
            }
            QMenu::item:selected {
                background: #313244;
            }
            QMenu::separator {
                background: #45475a;
                height: 1px;
                margin: 6px 10px;
            }
        """)

        action_screenshot = menu.addAction("📸  截图翻译")
        action_screenshot.triggered.connect(self._on_click)
        if self.on_fullscreen:
            action_fullscreen = menu.addAction("🖥  全屏翻译")
            action_fullscreen.triggered.connect(self._on_fullscreen)
        action_settings = menu.addAction("⚙️  设置")
        action_settings.triggered.connect(self.on_settings)
        menu.addSeparator()
        action_quit = menu.addAction("❌  退出")
        action_quit.triggered.connect(self._quit)

        return menu

    def _setup_tray(self):
        """设置系统托盘"""
        # 创建托盘图标（使用简单 pixmap）
        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#4FC3F7"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(2, 2, 28, 28)
        font = QFont("Arial", 16, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(QRectF(0, 0, 32, 32), Qt.AlignmentFlag.AlignCenter, "译")
        painter.end()

        self._tray_icon = QSystemTrayIcon(QIcon(pixmap), self)
        self._tray_icon.setContextMenu(self._create_menu())
        self._tray_icon.setToolTip("即时翻译 - 点击截图翻译")
        self._tray_icon.activated.connect(self._tray_activated)
        self._tray_icon.show()

    def _tray_activated(self, reason):
        """托盘图标激活"""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._on_click()

    def _start_pulse_animation(self):
        """启动呼吸动画"""
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._pulse_tick)
        self._pulse_timer.start(50)

    def _setup_topmost_timer(self):
        """启动定时器，定期强制置顶，确保悬浮球始终在最顶层"""
        self._topmost_timer = QTimer(self)
        self._topmost_timer.timeout.connect(self._force_topmost)
        # 每 500 毫秒检查一次置顶状态
        self._topmost_timer.start(500)

    def _force_topmost(self):
        """强制窗口置顶（兼容 Windows 全屏/其他置顶窗口场景）"""
        # 使用 Win32 API SetWindowPos 将窗口设为 HWND_TOPMOST
        try:
            import ctypes
            hwnd = int(self.winId())
            # HWND_TOPMOST = -1, SWP_NOSIZE = 0x0001, SWP_NOMOVE = 0x0002, SWP_SHOWWINDOW = 0x0040
            ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
        except Exception:
            pass

    def _pulse_tick(self):
        """呼吸动画帧"""
        self._pulse_phase += 0.05
        if self._pulse_phase > 6.28:
            self._pulse_phase -= 6.28
        self.update()

    def paintEvent(self, event):
        """绘制悬浮球"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2
        cy = self.height() / 2
        radius = self._ball_size / 2

        # 呼吸效果：使用正弦波产生周期性光晕变化
        pulse = 0.08 * (1 + 0.5 * (1 + __import__('math').sin(self._pulse_phase)))  # 调大系数使呼吸更明显
        glow_radius = radius + 6 + pulse * 15

        # 外圈光晕
        glow_color = QColor("#4FC3F7")
        glow_color.setAlpha(30)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow_color)
        painter.drawEllipse(QRectF(
            cx - glow_radius, cy - glow_radius,
            glow_radius * 2, glow_radius * 2
        ))

        # 主体渐变
        from PyQt6.QtGui import QRadialGradient
        gradient = QRadialGradient(cx - radius * 0.3, cy - radius * 0.3, radius * 1.2)
        gradient.setColorAt(0, QColor("#81D4FA"))
        gradient.setColorAt(0.6, QColor("#4FC3F7"))
        gradient.setColorAt(1, QColor("#0288D1"))

        painter.setBrush(gradient)
        painter.setPen(QPen(QColor("#B3E5FC"), 1.5))
        painter.drawEllipse(QRectF(
            cx - radius, cy - radius,
            radius * 2, radius * 2
        ))

        # 中间文字 "译"
        font = QFont("Microsoft YaHei", 18, QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor("#FFFFFF"))

        # 文字阴影
        painter.setPen(QColor(0, 0, 0, 60))
        text_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        painter.drawText(text_rect.adjusted(1, 1, 1, 1), Qt.AlignmentFlag.AlignCenter, "译")

        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, "译")

        painter.end()

    def mousePressEvent(self, event):
        """鼠标按下"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._is_dragging = False
            self._press_offset = 2
            self.update()

    def mouseMoveEvent(self, event):
        """鼠标移动 - 拖拽"""
        if self._drag_pos and event.buttons() & Qt.MouseButton.LeftButton:
            self._is_dragging = True
            new_pos = event.globalPosition().toPoint() - self._drag_pos

            # 限制在屏幕范围内
            screen = QApplication.primaryScreen().geometry()
            new_pos.setX(max(screen.left(), min(new_pos.x(), screen.right() - self.width())))
            new_pos.setY(max(screen.top(), min(new_pos.y(), screen.bottom() - self.height())))

            self.move(new_pos)

    def mouseReleaseEvent(self, event):
        """鼠标释放"""
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._is_dragging:
                self._on_click()
            self._drag_pos = None
            self._is_dragging = False
            self._press_offset = 0
            self.update()

    def _on_click(self):
        """点击事件 - 开始截图"""
        self.hide()
        # 立即处理窗口隐藏事件，确保悬浮球已从屏幕上消失
        QApplication.processEvents()
        # 短暂延迟确保窗口系统完成重绘，避免截到悬浮球残影
        QTimer.singleShot(60, self.on_screenshot)

    def _on_fullscreen(self):
        """全屏翻译事件"""
        if self.on_fullscreen:
            self.hide()
            QApplication.processEvents()
            QTimer.singleShot(60, self.on_fullscreen)

    def contextMenuEvent(self, event):
        """右键菜单"""
        menu = self._create_menu(self)
        menu.exec(event.globalPos())

    def _quit(self):
        """退出应用"""
        self._tray_icon.hide()
        self.on_quit()

    def show_after_screenshot(self):
        """截图完成后重新显示并恢复置顶"""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.X11BypassWindowManagerHint
        )
        self.show()
        self.activateWindow()
        self.raise_()
