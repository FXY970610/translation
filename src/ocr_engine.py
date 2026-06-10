"""
OCR 引擎 — 本地文字检测和像素级定位
基于 RapidOCR（ONNX 运行时），轻量快速，不挑 Python 版本
"""

import logging
import time

from PIL import Image

logger = logging.getLogger(__name__)


class OCREngine:
    """RapidOCR 封装，文字检测 + 精确像素坐标"""

    def __init__(self):
        self._ocr = None

    def _ensure_loaded(self):
        """延迟加载 OCR 模型（首次下载模型 ~几十MB，后续缓存）"""
        if self._ocr is None:
            print("[OCR] 正在加载 RapidOCR 模型...")
            logger.info("加载 RapidOCR 模型...")
            from rapidocr_onnxruntime import RapidOCR
            # 性能优化：限制检测边长 + 提高阈值减少碎片文本框
            self._ocr = RapidOCR(
                params={
                    "det_db_thresh": 0.2,       # 降低检测阈值
                    "det_db_box_thresh": 0.4,   # 降低框过滤阈值
                    "det_limit_side_len": 1280,
                }
            )
            print("[OCR] ✅ RapidOCR 模型加载完成")
            logger.info("RapidOCR 模型加载完成")

    def detect(self, image: Image.Image) -> list[dict]:
        """检测图中所有文字，返回像素坐标列表

        Returns:
            [{"text": str, "x": int, "y": int, "w": int, "h": int}, ...]
            x/y/w/h 为像素坐标，相对于输入图片
        """
        import numpy as np

        self._ensure_loaded()

        t0 = time.time()
        img_array = np.array(image.convert('RGB'))
        results, _ = self._ocr(img_array)

        boxes = []
        if results:
            for line in results:
                # RapidOCR 返回: [poly, text, score] 或其变体
                # 兼容 score 为 str/float/None 等情况
                try:
                    bbox = line[0]
                    text = str(line[1]) if line[1] else ""
                    confidence = float(line[2]) if line[2] is not None else 0.0
                except (ValueError, TypeError, IndexError) as e:
                    logger.debug(f"跳过格式异常行: {e}, 内容={line}")
                    continue

                # 过滤低置信度、碎片文本
                if confidence < 0.4:
                    continue
                if len(text.strip()) < 2:
                    continue

                x1 = min(p[0] for p in bbox)
                y1 = min(p[1] for p in bbox)
                x2 = max(p[0] for p in bbox)
                y2 = max(p[1] for p in bbox)

                boxes.append({
                    "text": text,
                    "x": int(x1),
                    "y": int(y1),
                    "w": int(x2 - x1),
                    "h": int(y2 - y1),
                })

        elapsed = time.time() - t0
        print(f"[OCR] 检测完成: {len(boxes)} 个文本框, 耗时={elapsed:.1f}s")
        logger.info(f"OCR 结果: {len(boxes)} 个文本框, 耗时={elapsed:.1f}s")
        return boxes
