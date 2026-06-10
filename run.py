"""
即时翻译 - 主程序入口
悬浮球式即时翻译工具，支持截图翻译 + 大模型 API
"""

import sys
import os
import logging
import threading
import traceback

# ===== 日志文件设置（必须在最前面）=====
def setup_logging():
    """配置日志输出到文件，方便排查启动问题"""
    try:
        if getattr(sys, 'frozen', False):
            # 打包后：日志写到 exe 同目录
            base_dir = os.path.dirname(sys.executable)
        else:
            # 开发环境：日志写到项目根目录
            base_dir = os.path.dirname(os.path.abspath(__file__))
            base_dir = os.path.dirname(base_dir)  # 上一级目录

        log_path = os.path.join(base_dir, 'InstantTranslate.log')
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
            handlers=[
                logging.FileHandler(log_path, encoding='utf-8'),
            ],
            force=True,  # Python 3.8+ 强制重新配置
        )
        return log_path
    except Exception:
        return None


log_file = setup_logging()
logger = logging.getLogger(__name__)

# 全局异常钩子
def global_excepthook(exc_type, exc_value, exc_tb):
    """捕获未处理的异常，写入日志"""
    error_msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
    logging.critical(f"未捕获的异常:\n{error_msg}")
    # 尝试用 Windows 消息框提示用户
    try:
        import ctypes
        log_msg = f"程序启动失败:\n{exc_value}\n\n详情请查看日志文件:\n{log_file}" if log_file else str(exc_value)
        ctypes.windll.user32.MessageBoxW(
            0,
            log_msg,
            "即时翻译 - 错误",
            0x10  # MB_ICONERROR
        )
    except Exception:
        pass
    sys.exit(1)


sys.excepthook = global_excepthook


def main():
    """程序入口"""
    logger.info("=" * 50)
    logger.info("即时翻译程序启动")
    logger.info(f"Python 版本: {sys.version}")
    logger.info(f"可执行文件: {sys.executable}")

    # 高 DPI 支持（必须在 QApplication 创建前调用）
    try:
        from PyQt6.QtCore import QApplication, Qt
        if hasattr(QApplication, 'setHighDpiScaleFactorRoundingPolicy'):
            QApplication.setHighDpiScaleFactorRoundingPolicy(
                Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
            )
            logger.info("高 DPI 支持已启用")
    except Exception as e:
        logger.warning(f"高 DPI 设置失败: {e}")

    try:
        from src.main import InstantTranslateApp
        app = InstantTranslateApp()
        sys.exit(app.run())
    except Exception as e:
        logger.exception("主循环异常")
        global_excepthook(type(e), e, e.__traceback__)
        sys.exit(1)


if __name__ == "__main__":
    main()
