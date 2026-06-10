"""
截图区域选择模块
实现全屏半透明遮罩，鼠标拖拽选择区域
"""

from PyQt6.QtCore import Qt, QRect, QPoint, QElapsedTimer
from PyQt6.QtGui import QImage, QPainter, QColor, QPen, QFont, QCursor, QPixmap
from PyQt6.QtWidgets import QWidget, QApplication

from mss import mss

# 拖拽选择帧率限制（帧间隔毫秒数，约 60fps）
_MOVE_FRAME_INTERVAL_MS = 16


class ScreenshotSelector(QWidget):
    """全屏截图选择器，用户拖拽选择区域后返回截图"""

    def __init__(self, callback, on_cancel=None):
        """
        Args:
            callback: 选择完成后的回调函数，参数为 PIL.Image
            on_cancel: 取消截图时的回调函数（ESC 或关闭窗口）
        """
        super().__init__()
        self.callback = callback
        self.on_cancel = on_cancel
        self.start_pos = None
        self.end_pos = None
        self.selecting = False
        self.screenshot_pixmap = None
        self._dimmed_pixmap = None  # 预渲染的暗化背景，避免每帧重复计算
        self._selection_completed = False  # 标记是否已完成有效选区

        self._setup_ui()
        # 帧率节流：记录上次绘制时间
        self._last_move_paint = QElapsedTimer()
        self._last_move_paint.start()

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
        """截取全屏截图，并预渲染暗化背景"""
        screens = QApplication.screens()
        if not screens:
            return

        # 计算所有屏幕的联合区域
        total_rect = screens[0].geometry()
        for screen in screens[1:]:
            total_rect = total_rect.united(screen.geometry())

        # 使用 mss 截取全屏，直接构造 QImage 避免 PIL/PNG 往返
        with mss() as sct:
            monitor = {
                "left": total_rect.x(),
                "top": total_rect.y(),
                "width": total_rect.width(),
                "height": total_rect.height()
            }
            sct_img = sct.grab(monitor)
            q_img = QImage(
                bytes(sct_img.rgb),
                sct_img.width,
                sct_img.height,
                sct_img.width * 3,
                QImage.Format.Format_RGB888
            )
            self.screenshot_pixmap = QPixmap.fromImage(q_img)

        # 预渲染暗化背景：原图 + 半透明黑色遮罩合成一次，拖拽时直接绘制
        self._dimmed_pixmap = QPixmap(self.screenshot_pixmap.size())
        dim_painter = QPainter(self._dimmed_pixmap)
        dim_painter.drawPixmap(0, 0, self.screenshot_pixmap)
        dim_painter.fillRect(self._dimmed_pixmap.rect(), QColor(0, 0, 0, 140))
        dim_painter.end()

        # 设置窗口大小覆盖所有屏幕
        self.setGeometry(total_rect)

    def show_and_select(self):
        """显示选择器"""
        self._capture_screens()
        self.show()
        self.setFocus()
        self.activateWindow()

    def paintEvent(self, event):
        """绘制遮罩和选区（使用预渲染暗化背景，每帧只需一张全屏贴图）"""
        if not self._dimmed_pixmap:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 直接绘制预渲染的暗化背景（原图 + 遮罩已合成）
        painter.drawPixmap(0, 0, self._dimmed_pixmap)

        # 如果有选区，在暗化背景上"挖洞"显示原始截图
        if self.start_pos and self.end_pos:
            selection = QRect(self.start_pos, self.end_pos).normalized()

            # 选区内显示原始截图（CompositionMode_Source 直接用源像素替换）
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.drawPixmap(selection, self.screenshot_pixmap, selection)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

            # 选区虚线边框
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
        """鼠标移动，更新选区（帧率节流至 ~60fps，避免无效重绘）"""
        if self.selecting:
            self.end_pos = event.pos()
            # 节流：距上次绘制不足 16ms 则跳过本次 update
            if self._last_move_paint.hasExpired(_MOVE_FRAME_INTERVAL_MS):
                self._last_move_paint.restart()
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

        # 从截图中裁剪选中区域，避免 PNG 编解码开销
        from PIL import Image

        cropped = self.screenshot_pixmap.copy(selection)
        # QImage → PIL Image 直接转换，跳过 PNG 往返
        qimg = cropped.toImage().convertToFormat(QImage.Format.Format_RGB888)
        ptr = qimg.bits()
        ptr.setsize(qimg.sizeInBytes())
        img = Image.frombytes("RGB", (qimg.width(), qimg.height()), bytes(ptr))

        self._selection_completed = True
        self.close()
        self.callback(img, selection)  # 同时传图片和选区矩形

    def closeEvent(self, event):
        """窗口关闭时，如果未完成有效选区，触发取消回调"""
        if not self._selection_completed and self.on_cancel:
            self.on_cancel()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        """按 ESC 取消"""
        if event.key() == Qt.Key.Key_Escape:
            self.selecting = False
            self.close()
        else:
            super().keyPressEvent(event)
