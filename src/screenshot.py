"""
截图区域选择模块
实现全屏半透明遮罩，鼠标拖拽选择区域
"""

from PyQt6.QtCore import Qt, QRect, QPoint
from PyQt6.QtGui import QScreen, QPainter, QColor, QPen, QFont, QCursor, QPixmap
from PyQt6.QtWidgets import QWidget, QApplication

from mss import mss


class ScreenshotSelector(QWidget):
    """全屏截图选择器，用户拖拽选择区域后返回截图"""

    def __init__(self, callback):
        """
        Args:
            callback: 选择完成后的回调函数，参数为 PIL.Image
        """
        super().__init__()
        self.callback = callback
        self.start_pos = None
        self.end_pos = None
        self.selecting = False
        self.screenshot_pixmap = None

        self._setup_ui()
        self._capture_screens()

    def _setup_ui(self):
        """初始化界面"""
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _capture_screens(self):
        """截取全屏截图"""
        # 获取所有屏幕的组合区域
        screens = QApplication.screens()
        if not screens:
            return

        # 计算所有屏幕的联合区域
        total_rect = screens[0].geometry()
        for screen in screens[1:]:
            total_rect = total_rect.united(screen.geometry())

        # 使用 mss 截取全屏
        with mss() as sct:
            # 获取所有显示器的联合区域
            monitor = {
                "left": total_rect.x(),
                "top": total_rect.y(),
                "width": total_rect.width(),
                "height": total_rect.height()
            }
            sct_img = sct.grab(monitor)
            # mss 返回的截图转为 QPixmap
            from PIL import Image
            import io
            # sct_img.rgb 已经是 RGB 格式字节，直接创建 Image
            img = Image.frombytes("RGB", sct_img.size, bytes(sct_img.rgb))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            self.screenshot_pixmap = QPixmap()
            self.screenshot_pixmap.loadFromData(buf.read(), "PNG")

        # 设置窗口大小覆盖所有屏幕
        self.setGeometry(total_rect)

    def show_and_select(self):
        """显示选择器"""
        self._capture_screens()
        self.show()
        self.setFocus()
        self.activateWindow()

    def paintEvent(self, event):
        """绘制遮罩和选区"""
        if not self.screenshot_pixmap:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 绘制截图背景
        painter.drawPixmap(0, 0, self.screenshot_pixmap)

        # 绘制半透明遮罩
        overlay = QColor(0, 0, 0, 140)
        painter.fillRect(self.rect(), overlay)

        # 如果有选区，绘制选区
        if self.start_pos and self.end_pos:
            selection = QRect(self.start_pos, self.end_pos).normalized()

            # 选区内显示原始截图（无遮罩）
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.drawPixmap(selection, self.screenshot_pixmap, selection)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

            # 选区边框
            pen = QPen(QColor("#4FC3F7"), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRect(selection)

            # 选区大小提示
            size_text = f"{selection.width()} × {selection.height()}"
            font = QFont("Microsoft YaHei", 10)
            painter.setFont(font)
            painter.setPen(QColor("#FFFFFF"))

            label_rect = QRect(selection.topLeft(), QPoint(
                selection.right(), selection.top() - 24
            ))
            if label_rect.height() > 0:
                painter.fillRect(label_rect, QColor(0, 0, 0, 160))
                painter.drawText(label_rect, Qt.AlignmentFlag.AlignCenter, size_text)

        painter.end()

    def mousePressEvent(self, event):
        """鼠标按下，开始选择"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_pos = event.pos()
            self.end_pos = event.pos()
            self.selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        """鼠标移动，更新选区"""
        if self.selecting:
            self.end_pos = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        """鼠标释放，完成选择"""
        if event.button() == Qt.MouseButton.LeftButton and self.selecting:
            self.selecting = False
            self.end_pos = event.pos()
            self._finish_selection()

    def _finish_selection(self):
        """完成选择，截取区域并回调"""
        if not self.start_pos or not self.end_pos:
            self.close()
            return

        selection = QRect(self.start_pos, self.end_pos).normalized()

        # 选区太小则忽略
        if selection.width() < 10 or selection.height() < 10:
            self.close()
            return

        # 从截图中裁剪选中区域
        from PIL import Image
        import io

        from PyQt6.QtCore import QBuffer, QByteArray

        cropped = self.screenshot_pixmap.copy(selection)
        byte_array = QByteArray()
        buf = QBuffer(byte_array)
        buf.open(QBuffer.OpenModeFlag.WriteOnly)
        cropped.save(buf, "PNG")
        buf.close()
        img = Image.open(io.BytesIO(bytes(byte_array)))

        self.close()
        self.callback(img)

    def keyPressEvent(self, event):
        """按 ESC 取消"""
        if event.key() == Qt.Key.Key_Escape:
            self.selecting = False
            self.close()
        else:
            super().keyPressEvent(event)
