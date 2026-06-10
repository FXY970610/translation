"""
翻译结果展示窗口
显示翻译结果，支持一键复制、重新翻译等
"""

from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QSize, QRectF, pyqtSlot, QPoint
from PyQt6.QtGui import QPainter, QColor, QFont, QCursor, QClipboard
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QApplication, QTextEdit
)


class ResultWindow(QWidget):
    """翻译结果展示窗口"""

    def __init__(self, on_retry=None):
        super().__init__()
        self.on_retry = on_retry
        self._result_text = ""
        self._setup_ui()

    def _setup_ui(self):
        """初始化界面"""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(480, 360)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # 主布局
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 内容容器
        container = QFrame()
        container.setObjectName("container")
        container.setStyleSheet("""
            #container {
                background: rgba(30, 30, 46, 240);
                border: 1px solid rgba(79, 195, 247, 80);
                border-radius: 16px;
            }
        """)

        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(20, 16, 20, 16)
        container_layout.setSpacing(12)

        # 标题栏
        title_bar = QHBoxLayout()
        title_bar.setSpacing(8)

        title_label = QLabel("🌐 翻译结果")
        title_label.setStyleSheet("""
            color: #4FC3F7;
            font-size: 14px;
            font-weight: bold;
            font-family: "Microsoft YaHei";
        """)
        title_bar.addWidget(title_label)
        title_bar.addStretch()

        # 关闭按钮
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #6c7086;
                border: none;
                border-radius: 14px;
                font-size: 14px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 30);
                color: #f38ba8;
            }
        """)
        close_btn.clicked.connect(self.hide)
        title_bar.addWidget(close_btn)

        container_layout.addLayout(title_bar)

        # 分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setStyleSheet("background: rgba(79, 195, 247, 40); max-height: 1px;")
        container_layout.addWidget(separator)

        # 结果文本区
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setStyleSheet("""
            QTextEdit {
                background: rgba(49, 50, 68, 180);
                border: 1px solid rgba(79, 195, 247, 30);
                border-radius: 10px;
                color: #cdd6f4;
                font-size: 15px;
                font-family: "Microsoft YaHei";
                padding: 12px;
                selection-background-color: rgba(79, 195, 247, 60);
            }
            /* 滚动条默认透明隐藏 */
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: transparent;
                border-radius: 4px;
                min-height: 30px;
            }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }
            /* 鼠标悬停时显示滚动条 */
            QTextEdit:hover QScrollBar::handle:vertical {
                background: rgba(79, 195, 247, 120);
            }
            QTextEdit:hover QScrollBar::handle:vertical:hover {
                background: rgba(79, 195, 247, 180);
            }
        """)
        container_layout.addWidget(self.result_text)

        # 底部操作栏
        actions_bar = QHBoxLayout()
        actions_bar.setSpacing(8)

        # 复制按钮
        copy_btn = self._create_action_btn("📋 复制", "#4FC3F7")
        copy_btn.clicked.connect(self._copy_result)
        actions_bar.addWidget(copy_btn)

        # 重试按钮
        if self.on_retry:
            retry_btn = self._create_action_btn("🔄 重试", "#A6E3A1")
            retry_btn.clicked.connect(self._retry)
            actions_bar.addWidget(retry_btn)

        actions_bar.addStretch()

        # 状态标签
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("""
            color: #6c7086;
            font-size: 11px;
            font-family: "Microsoft YaHei";
        """)
        actions_bar.addWidget(self.status_label)

        container_layout.addLayout(actions_bar)
        layout.addWidget(container)

        # 使窗口可拖拽
        self._drag_pos = None

    def _create_action_btn(self, text: str, color: str) -> QPushButton:
        """创建操作按钮"""
        btn = QPushButton(text)
        btn.setStyleSheet(f"""
            QPushButton {{
                background: rgba(49, 50, 68, 180);
                color: {color};
                border: 1px solid rgba({color}, 60);
                border-radius: 8px;
                padding: 6px 14px;
                font-size: 12px;
                font-family: "Microsoft YaHei";
            }}
            QPushButton:hover {{
                background: rgba(49, 50, 68, 240);
                border-color: {color};
            }}
            QPushButton:pressed {{
                background: rgba(49, 50, 68, 255);
            }}
        """)
        return btn

    def show_result(self, text: str, source_image=None):
        """显示翻译结果"""
        self._result_text = text
        self.result_text.setPlainText(text)

        # 恢复样式
        self.result_text.setStyleSheet(self.result_text.styleSheet().replace(
            "color: #f38ba8", "color: #cdd6f4"
        ))

        # 使用 show_loading 时固定的位置，避免翻译期间鼠标移动导致窗口偏移
        if hasattr(self, '_fixed_pos'):
            self.move(self._fixed_pos)
        else:
            # 兜底：按当前鼠标位置计算
            cursor_pos = QCursor.pos()
            x = min(cursor_pos.x() + 20,
                    QApplication.primaryScreen().geometry().right() - self.width() - 10)
            y = min(cursor_pos.y() + 20,
                    QApplication.primaryScreen().geometry().bottom() - self.height() - 10)
            self.move(x, y)

        self.show()
        self.setFocus()
        self.activateWindow()
        self.status_label.setText("翻译完成 ✓")

    @pyqtSlot(str)
    def show_translate_result(self, text: str):
        """线程安全的翻译结果显示（通过 QMetaObject.invokeMethod 调用）"""
        self.show_result(text)

    @pyqtSlot(str)
    def show_translate_error(self, error_msg: str):
        """线程安全的错误显示"""
        self.show_error(error_msg)

    def show_loading(self):
        """显示加载状态"""
        self.result_text.setPlainText("⏳ 正在翻译中...")
        self.status_label.setText("请稍候...")

        # 计算并固定窗口位置（基于当前鼠标位置）
        cursor_pos = QCursor.pos()
        x = min(cursor_pos.x() + 20,
                QApplication.primaryScreen().geometry().right() - self.width() - 10)
        y = min(cursor_pos.y() + 20,
                QApplication.primaryScreen().geometry().bottom() - self.height() - 10)
        self._fixed_pos = QPoint(x, y)
        self.move(x, y)

        self.show()
        self.setFocus()

    def show_error(self, error_msg: str):
        """显示错误信息"""
        self._result_text = ""
        self.result_text.setPlainText(f"❌ {error_msg}")
        self.result_text.setStyleSheet(self.result_text.styleSheet().replace(
            "color: #cdd6f4", "color: #f38ba8"
        ))
        self.status_label.setText("翻译失败")

    def _copy_result(self):
        """复制翻译结果"""
        if self._result_text:
            clipboard = QApplication.clipboard()
            clipboard.setText(self._result_text)
            self.status_label.setText("已复制到剪贴板 ✓")

            # 2秒后恢复
            QTimer.singleShot(2000, lambda: self.status_label.setText(""))

    def _retry(self):
        """重试翻译"""
        if self.on_retry:
            self.on_retry()

    def mousePressEvent(self, event):
        """鼠标按下 - 开始拖拽"""
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        """鼠标移动 - 拖拽"""
        if self._drag_pos and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        """鼠标释放"""
        self._drag_pos = None

    def keyPressEvent(self, event):
        """按 ESC 关闭"""
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        elif event.key() == Qt.Key.Key_C and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._copy_result()
