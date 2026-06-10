"""
即时翻译 - 主程序入口
悬浮球式即时翻译工具，支持截图翻译 + 大模型 API
"""

import sys
import threading
import logging
import time

from PyQt6.QtCore import Qt, QTimer, QObject, pyqtSignal
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont

from .config import AppConfig, load_config, save_config
from .translator import Translator, TranslationError
from .floating_ball import FloatingBall
from .screenshot import ScreenshotSelector
from .result_window import ResultWindow
from .settings_dialog import SettingsDialog
from .overlay_window import OverlayWindow
from .ocr_engine import OCREngine

logger = logging.getLogger(__name__)


class HotkeySignal(QObject):
    """用于跨线程安全投递全局快捷键信号的 QObject"""
    triggered = pyqtSignal()


class InstantTranslateApp:
    """即时翻译应用主类"""

    def __init__(self):
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        # 全局字体
        font = QFont("Microsoft YaHei", 10)
        self.app.setFont(font)

        # 加载配置
        self.config = load_config()

        # 初始化翻译器
        self.translator = Translator(self.config)

        # 初始化 OCR 引擎
        self.ocr_engine = OCREngine()

        # 保存截图用的临时变量
        self._last_screenshot = None

        # 初始化 UI 组件
        self._init_ui()

    def _init_ui(self):
        """初始化所有 UI 组件"""
        # 翻译结果窗口
        self.result_window = ResultWindow(on_retry=self._retry_translation)

        # 悬浮球
        self.floating_ball = FloatingBall(
            on_screenshot=self._start_screenshot,
            on_settings=self._open_settings,
            on_quit=self._quit,
            on_fullscreen=self._start_fullscreen_translate
        )

        # 截图选择器（延迟创建）
        self.screenshot_selector = None

        # 全屏翻译覆盖层（延迟创建）
        self.overlay_window = None

        # 显示悬浮球
        self.floating_ball.show()

        # 注册全局快捷键 Ctrl+Q → 全屏翻译
        self._hotkey_signal = HotkeySignal()
        self._hotkey_signal.triggered.connect(self._start_fullscreen_translate)
        self._register_hotkey()

    def _start_screenshot(self):
        """开始截图选择"""
        self.screenshot_selector = ScreenshotSelector(
            callback=self._on_screenshot_done,
            on_cancel=lambda: self.floating_ball.show_after_screenshot()
        )
        self.screenshot_selector.show_and_select()

    def _on_screenshot_done(self, image, selection_rect=None):
        """截图完成回调（selection_rect 是全屏翻译模式传入的选区）"""
        import time
        self._screenshot_time = time.time()
        self._last_screenshot = image
        self.floating_ball.show_after_screenshot()

        # 显示加载状态
        self.result_window.show_loading()

        # 在后台线程执行翻译
        thread = threading.Thread(target=self._do_translate, args=(image,), daemon=True)
        thread.start()

    def _do_translate(self, image):
        """执行翻译（在后台线程中）"""
        import time
        from PyQt6.QtCore import QMetaObject, Q_ARG
        t0 = time.time()
        try:
            result = self.translator.translate_image(image)
            # 线程安全地投递到主线程更新 UI
            QMetaObject.invokeMethod(
                self.result_window, "show_translate_result",
                Qt.ConnectionType.QueuedConnection,
                Q_ARG(str, result)
            )
        except TranslationError as e:
            QMetaObject.invokeMethod(
                self.result_window, "show_translate_error",
                Qt.ConnectionType.QueuedConnection,
                Q_ARG(str, str(e))
            )
        except Exception as e:
            QMetaObject.invokeMethod(
                self.result_window, "show_translate_error",
                Qt.ConnectionType.QueuedConnection,
                Q_ARG(str, f"未知错误: {str(e)}")
            )

    def _start_fullscreen_translate(self):
        """开始区域翻译 — 用户拖拽选择区域，只翻译该区域"""
        print("[全屏翻译] 请拖拽选择要翻译的区域...")
        logger.info("区域翻译：等待用户选择区域")

        # 隐藏悬浮球
        self.floating_ball.hide()
        QApplication.processEvents()

        # 使用 ScreenshotSelector 让用户选择区域
        self.screenshot_selector = ScreenshotSelector(
            callback=self._on_region_selected,
            on_cancel=lambda: (
                print("[全屏翻译] 取消选区"),
                self.floating_ball.show_after_screenshot()
            )
        )
        self.screenshot_selector.show_and_select()

    def _on_region_selected(self, image, selection_rect):
        """用户选择区域完成 → OCR + 翻译 + 原地渲染"""
        print(f"[全屏翻译] 选区完成: {selection_rect.width()}x{selection_rect.height()}, 图片={image.size}")

        # 创建遮罩层——仅覆盖选区
        self.overlay_window = OverlayWindow()
        self.overlay_window.setGeometry(selection_rect)
        self.overlay_window.show_loading()

        # 恢复悬浮球
        self.floating_ball.show_after_screenshot()

        # 后台线程翻译
        thread = threading.Thread(
            target=self._do_region_translate, args=(image,), daemon=True
        )
        thread.start()

    def _do_region_translate(self, image):
        """后台执行区域翻译"""
        print(f"[全屏翻译] 后台线程开始 v2, 图片={image.size}")
        try:
            t0 = time.time()
            results = self.translator.translate_fullscreen(image)
            print(f"[全屏翻译] 返回: {len(results) if results else 0} 条, 耗时={time.time()-t0:.1f}s")

            from PyQt6.QtCore import QMetaObject, Q_ARG, Qt as QtCore
            if results:
                QMetaObject.invokeMethod(
                    self.overlay_window, "show_translations",
                    QtCore.ConnectionType.QueuedConnection,
                    Q_ARG(list, results)
                )
            else:
                QMetaObject.invokeMethod(
                    self.overlay_window, "show_error",
                    QtCore.ConnectionType.QueuedConnection,
                    Q_ARG(str, "未检测到需要翻译的文字")
                )
        except TranslationError as e:
            print(f"[全屏翻译] TranslationError: {e}")
            from PyQt6.QtCore import QMetaObject, Q_ARG, Qt as QtCore
            QMetaObject.invokeMethod(
                self.overlay_window, "show_error",
                QtCore.ConnectionType.QueuedConnection,
                Q_ARG(str, str(e))
            )
        except Exception as e:
            print(f"[全屏翻译] 异常 [{type(e).__name__}]: {e}")
            from PyQt6.QtCore import QMetaObject, Q_ARG, Qt as QtCore
            QMetaObject.invokeMethod(
                self.overlay_window, "show_error",
                QtCore.ConnectionType.QueuedConnection,
                Q_ARG(str, f"翻译出错: {str(e)}")
            )

    def _retry_translation(self):
        """重试翻译"""
        if self._last_screenshot:
            self.result_window.show_loading()
            thread = threading.Thread(
                target=self._do_translate,
                args=(self._last_screenshot,),
                daemon=True
            )
            thread.start()

    def _open_settings(self):
        """打开设置对话框"""
        dialog = SettingsDialog(self.config, self.translator)
        dialog.exec()

        # 重新加载配置（用户可能保存了）
        self.config = load_config()
        self.translator.update_config(self.config)

    def _register_hotkey(self):
        """注册全局快捷键 Ctrl+Q → 全屏翻译"""
        try:
            import keyboard

            def hotkey_callback():
                """keyboard 回调在非 Qt 线程，通过 pyqtSignal 安全投递到主线程"""
                print("[热键] Ctrl+Q 被按下！")
                logger.info("热键 Ctrl+Q 触发")
                self._hotkey_signal.triggered.emit()

            keyboard.add_hotkey('ctrl+q', hotkey_callback)
            print("[热键] ✅ Ctrl+Q → 全屏翻译（已注册）")
            logger.info("全局快捷键 Ctrl+Q 已注册")
        except ImportError:
            logger.warning("未安装 keyboard 库，全局快捷键不可用")
            print("[热键] ❌ 未安装 keyboard 库")
        except Exception as e:
            logger.warning(f"热键注册异常: {e}")
            print(f"[热键] ❌ 注册失败: {e}")

    def _quit(self):
        """退出应用"""
        try:
            import keyboard
            keyboard.remove_all_hotkeys()
        except Exception:
            pass
        self.translator.close()
        self.app.quit()

    def run(self):
        """运行应用"""
        return self.app.exec()


def main():
    """程序入口"""
    # 高 DPI 支持
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = InstantTranslateApp()
    sys.exit(app.run())


if __name__ == "__main__":
    main()
