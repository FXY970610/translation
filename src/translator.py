"""
翻译引擎模块
支持 OpenAI 兼容 API（含 Deepseek、通义千问等）和本地 Ollama
"""

import base64
import io
import json
import logging
import time
from typing import Optional

import httpx
from PIL import Image

from .config import AppConfig, LLMConfig

logger = logging.getLogger(__name__)


def image_to_base64(image: Image.Image, format: str = "PNG") -> str:
    """将 PIL Image 转为 base64 字符串"""
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


class TranslationError(Exception):
    """翻译错误"""
    pass


class Translator:
    """翻译引擎，支持多后端"""

    def __init__(self, config: AppConfig):
        self.config = config
        self._client = httpx.Client(timeout=config.llm.timeout)

    def update_config(self, config: AppConfig):
        """更新配置"""
        self.config = config
        self._client = httpx.Client(timeout=config.llm.timeout)

    def translate_image(self, image: Image.Image) -> str:
        """翻译图片中的文字"""
        b64 = image_to_base64(image)
        llm = self.config.llm

        prompt = self.config.translation.prompt_template.format(
            target_lang=self.config.translation.target_lang
        )

        if llm.provider == "ollama":
            return self._translate_ollama(b64, prompt)
        else:
            return self._translate_openai(b64, prompt)

    def translate_fullscreen(self, image: Image.Image) -> list[dict]:
        """全屏翻译：识别所有非目标语言文字，返回带坐标的翻译列表

        Returns:
            [{"original": str, "translation": str, "x": float, "y": float, "w": float, "h": float}, ...]
        """
        t_start = time.time()
        img_w, img_h = image.size
        print(f"[翻译器] 全屏翻译开始: 图片={img_w}x{img_h}, 大小≈{img_w * img_h * 3 // 1024}KB")
        logger.info(f"全屏翻译开始: 图片尺寸={img_w}x{img_h}, 文件大小≈{img_w * img_h * 3 // 1024}KB")

        # 缩小图片以减少 API 传输和推理时间（长边不超过 1600px）
        max_dim = 1600
        if max(img_w, img_h) > max_dim:
            ratio = max_dim / max(img_w, img_h)
            new_w, new_h = int(img_w * ratio), int(img_h * ratio)
            image = image.resize((new_w, new_h), Image.LANCZOS)
            print(f"[翻译器] 图片缩小: {img_w}x{img_h} → {new_w}x{new_h}")
            logger.info(f"图片缩小: {img_w}x{img_h} → {new_w}x{new_h}")

        # 保存压缩后的图片到项目目录，方便调试
        import os
        debug_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fullscreen_debug.jpg")
        image.save(debug_path, "JPEG", quality=85)
        print(f"[翻译器] 调试图片已保存: {debug_path}")

        # 用 JPEG 格式减少 Base64 体积（比 PNG 小很多）
        b64 = image_to_base64(image, format="JPEG")
        print(f"[翻译器] Base64 编码完成 (JPEG): 长度={len(b64)}")
        logger.debug(f"图片 Base64 编码完成: 长度={len(b64)}")

        target_lang = self.config.translation.target_lang
        source_lang = self.config.translation.source_lang
        print(f"[翻译器] 配置: source={source_lang}, target={target_lang}")
        logger.info(f"翻译配置: source_lang={source_lang}, target_lang={target_lang}")

        # 构建过滤条件
        lang_filter = ""
        if source_lang != "auto":
            lang_filter = f"Only translate text that is in {source_lang} language. "
        else:
            lang_filter = f"Do NOT translate text already in {target_lang}. "

        prompt = f"""Analyze this screenshot. Find ALL visible text.

{lang_filter}For each text block that needs translation to {target_lang}, provide a JSON object with:
- "original": the exact original text
- "translation": accurate translation to {target_lang}
- "x": approximate LEFT position as percentage of image width (0.0 to 100.0)
- "y": approximate TOP position as percentage of image height (0.0 to 100.0)
- "w": approximate WIDTH as percentage of image width (0.0 to 100.0)
- "h": approximate HEIGHT as percentage of image height (0.0 to 100.0)

IMPORTANT RULES:
1. Be precise with coordinate percentages
2. Include ALL visible text: menus, buttons, labels, titles, status bars, tooltips
3. (x + w) must NOT exceed 100, (y + h) must NOT exceed 100
4. Sort by reading order (top to bottom, left to right)

Return ONLY valid JSON array, NO other text:
[{{"original":"...","translation":"...","x":...,"y":...,"w":...,"h":...}}]

If no text needs translation, return: []"""

        # 对全屏翻译临时增大超时（全屏图片大，需要更多处理时间）
        llm = self.config.llm
        print(f"[翻译器] 开始调用 LLM API (provider={llm.provider}, model={llm.model}, timeout={llm.timeout}s)...")
        logger.debug("开始调用 LLM API...")
        original_timeout = llm.timeout
        if llm.timeout < 120:
            llm.timeout = 120
            print(f"[翻译器] 超时临时增大: {original_timeout}s → 120s")
            logger.info(f"超时临时增大: {original_timeout}s → 120s")

        try:
            fullscreen_response = self._call_llm(b64, prompt)
            elapsed = time.time() - t_start
            print(f"[翻译器] ✅ LLM 响应收到: {elapsed:.1f}s, 长度={len(fullscreen_response)}")
            logger.info(f"LLM API 响应收到: 耗时={elapsed:.1f}s, 响应长度={len(fullscreen_response)}")
            logger.debug(f"LLM 原始响应(前500字符): {fullscreen_response[:500]}")
        finally:
            llm.timeout = original_timeout

        # 解析 JSON 响应
        result = self._parse_fullscreen_response(fullscreen_response)
        elapsed = time.time() - t_start
        print(f"[翻译器] ✅ 解析完成: {len(result)} 条翻译, 总耗时={elapsed:.1f}s")
        logger.info(f"全屏翻译完成: 耗时={elapsed:.1f}s, 翻译条目数={len(result)}")
        for i, item in enumerate(result[:5]):
            logger.debug(f"  [{i}] {item.get('original','')[:30]} → {item.get('translation','')[:30]} @ ({item.get('x')}%,{item.get('y')}%)")
        if len(result) > 5:
            logger.debug(f"  ... 共 {len(result)} 条")

        return result

    def _call_llm(self, b64_image: str, prompt: str) -> str:
        """调用 LLM 并返回纯文本响应"""
        llm = self.config.llm
        logger.debug(f"调用 LLM: provider={llm.provider}, model={llm.model}, timeout={llm.timeout}s")
        if llm.provider == "ollama":
            return self._translate_ollama(b64_image, prompt)
        else:
            return self._translate_openai(b64_image, prompt)

    def _parse_fullscreen_response(self, response: str) -> list[dict]:
        """解析全屏翻译的 JSON 响应"""
        import re

        # 尝试从 markdown 代码块中提取 JSON
        text = response.strip()
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text, re.IGNORECASE)
        if json_match:
            text = json_match.group(1).strip()
            logger.debug("从 markdown 代码块提取 JSON")
        else:
            # 尝试找到第一个 [ 到最后一个 ]
            start = text.find('[')
            end = text.rfind(']')
            if start != -1 and end != -1 and end > start:
                text = text[start:end + 1]
                logger.debug("从文本中提取 JSON 数组")

        logger.debug(f"待解析 JSON(前300字符): {text[:300]}")

        try:
            data = json.loads(text)
            if isinstance(data, list):
                # 验证并规范化每个项
                result = []
                for item in data:
                    if isinstance(item, dict) and "translation" in item and item["translation"]:
                        result.append({
                            "original": str(item.get("original", "")),
                            "translation": str(item.get("translation", "")),
                            "x": float(item.get("x", 0)),
                            "y": float(item.get("y", 0)),
                            "w": max(float(item.get("w", 10)), 3),
                            "h": max(float(item.get("h", 3)), 2),
                        })
                return result
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            error_detail = f"LLM 返回格式异常: {str(e)[:150]}\n原始响应(前500字符): {response[:500]}"
            print(f"[翻译器] ❌ JSON 解析失败: {str(e)[:100]}")
            print(f"[翻译器] 原始响应前500字符: {response[:500]}")
            logger.error(error_detail)
            raise TranslationError(f"LLM 返回格式异常，无法解析文字位置: {str(e)[:100]}")

        return []

    def translate_fullscreen_v2(self, image: Image.Image, ocr_engine) -> list[dict]:
        """全屏翻译 v2：本地 OCR 定位 + LLM 批量纯文本翻译

        流程: OCR 检测文字位置 → 过滤 → 批量纯文本翻译 → 返回带精确坐标的翻译

        Returns:
            [{"original": str, "translation": str, "x": float, "y": float, "w": float, "h": float}, ...]
        """
        import re
        t_start = time.time()

        # 缩放图片以加速 OCR（4K → 长边 1600px，坐标归一化后无影响）
        # 区域翻译模式：用户已选区，图片通常不大，不压缩保持精度
        img_w, img_h = image.size
        print(f"[翻译器 v2] 图片: {img_w}x{img_h}")

        target_lang = self.config.translation.target_lang
        print(f"[翻译器 v2] 开始 OCR: {img_w}x{img_h}")

        # Step 1: OCR 检测文字 + 精确坐标
        boxes = ocr_engine.detect(image)
        if not boxes:
            print("[翻译器 v2] ⚠ 未检测到任何文字")
            return []

        # Step 2: 过滤 — 本地判断是否已是目标语言，中文直接跳过
        texts_to_translate = []
        skipped_chinese = 0
        for i, b in enumerate(boxes):
            text = b["text"]
            if self._is_target_language(text, target_lang):
                skipped_chinese += 1
                continue
            texts_to_translate.append((i, text))
        print(f"[翻译器 v2] 待翻译: {len(texts_to_translate)} 条 ({skipped_chinese} 条中文已跳过)")
        if texts_to_translate:
            sample = [t[1][:20] for t in texts_to_translate[:8]]
            print(f"[翻译器 v2] 示例文字: {sample}")

        # Step 3: 批量纯文本翻译，分块发送（每批 20 条，避免服务端超时）
        # 每批独立 try/except，单批失败不影响已成功的
        texts = [t[1] for t in texts_to_translate]
        chunk_size = 20
        all_translations = []
        failed_chunks = 0
        for chunk_start in range(0, len(texts), chunk_size):
            chunk = texts[chunk_start:chunk_start + chunk_size]
            chunk_idx = chunk_start // chunk_size + 1
            total_chunks = (len(texts) + chunk_size - 1) // chunk_size
            print(f"[翻译器] 翻译第 {chunk_idx}/{total_chunks} 批 ({len(chunk)} 条)...")
            try:
                chunk_translations = self._batch_translate_texts(chunk, target_lang)
                all_translations.extend(chunk_translations)
            except TranslationError as e:
                failed_chunks += 1
                print(f"[翻译器] ⚠ 第 {chunk_idx} 批失败: {str(e)[:80]}")
                logger.warning(f"批次 {chunk_idx} 翻译失败: {e}")
                # 失败批次填充 None，不影响坐标对齐
                all_translations.extend([None] * len(chunk))
        if failed_chunks:
            print(f"[翻译器] ⚠ {failed_chunks}/{total_chunks} 批翻译失败，使用部分结果")


        # Step 4: 组装结果 — OCR 坐标直接换算百分比（精确！）
        result = []
        for (idx, original), translation in zip(texts_to_translate, all_translations):
            if translation:  # 已为目标语言则跳过
                box = boxes[idx]
                result.append({
                    "original": original,
                    "translation": translation,
                    "x": box["x"] / img_w * 100.0,
                    "y": box["y"] / img_h * 100.0,
                    "w": box["w"] / img_w * 100.0,
                    "h": box["h"] / img_h * 100.0,
                })

        null_count = sum(1 for t in all_translations if not t)
        elapsed = time.time() - t_start
        print(f"[翻译器 v2] ✅ 完成: {len(result)} 条翻译, {null_count} 条无需翻译(已为目标语言), 总耗时={elapsed:.1f}s")
        logger.info(f"全屏翻译 v2 完成: {len(result)} 条, {null_count} 条null, 耗时={elapsed:.1f}s")
        return result

    @staticmethod
    def _is_target_language(text: str, target_lang: str) -> bool:
        """本地简单判断文本是否已是目标语言（避免无效 API 调用）

        中文判断基于 unicode 范围（0x4E00-0x9FFF），其他语言暂不做本地判断
        """
        if "中文" in target_lang or "Chinese" in target_lang or "chinese" in target_lang:
            # 统计中文字符比例，>30% 即认为是中文文本
            chinese_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
            return chinese_chars / max(len(text), 1) > 0.3
        return False

    def _batch_translate_texts(self, texts: list[str], target_lang: str) -> list[str | None]:
        """批量翻译纯文本（无图片），返回翻译列表（None=已为目标语言）

        一次 LLM 调用处理所有文本，速度快（通常 2-5s）
        """
        # 构建批量翻译 prompt
        texts_json = json.dumps(texts, ensure_ascii=False)
        prompt = f"""Translate the following texts to {target_lang}. Give the translation directly, no thinking, no explanation.
Return a JSON array in the EXACT same order:
[
  {{"original": "...", "translation": "..."}},
  ...
]
If a text is ALREADY in {target_lang}, set "translation" to null.
Return ONLY the JSON array, no other text.

Texts:
{texts_json}"""

        t0 = time.time()
        response = self._text_only_translate(prompt)
        elapsed = time.time() - t0
        print(f"[翻译器] 批量翻译 API 响应: {elapsed:.1f}s, 长度={len(response)}")

        # 解析 JSON
        import re
        text = response.strip()
        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text, re.IGNORECASE)
        if json_match:
            text = json_match.group(1).strip()
        else:
            start = text.find('[')
            end = text.rfind(']')
            if start != -1 and end != -1 and end > start:
                text = text[start:end + 1]

        try:
            data = json.loads(text)
            return [item.get("translation") if isinstance(item, dict) else None for item in data]
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            print(f"[翻译器] ❌ 批量翻译 JSON 解析失败: {e}")
            logger.error(f"批量翻译解析失败: {e}\n{response[:500]}")
            raise TranslationError(f"批量翻译格式异常: {str(e)[:100]}")

    def _text_only_translate(self, prompt: str) -> str:
        """纯文本 LLM 调用（不附带图片）"""
        llm = self.config.llm
        if llm.provider == "ollama":
            return self._ollama_text(llm, prompt)
        else:
            return self._openai_text(llm, prompt)

    def _openai_text(self, llm, prompt: str) -> str:
        """OpenAI 兼容纯文本翻译"""
        url = f"{llm.api_base.rstrip('/')}/chat/completions"

        headers = {"Content-Type": "application/json"}
        if llm.api_key:
            if llm.api_secret:
                headers["Authorization"] = f"Bearer {llm.api_key}:{llm.api_secret}"
            else:
                headers["Authorization"] = f"Bearer {llm.api_key}"

        payload = {
            "model": llm.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": llm.temperature,
            "max_tokens": llm.max_tokens,
        }

        try:
            resp = self._client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except httpx.HTTPStatusError as e:
            raise TranslationError(f"API 请求失败 ({e.response.status_code}): {e.response.text[:200]}")
        except httpx.ConnectError:
            raise TranslationError("无法连接到 API 服务器")
        except httpx.TimeoutException:
            raise TranslationError(f"API 请求超时 ({llm.timeout}s)")
        except Exception as e:
            raise TranslationError(f"翻译出错: {str(e)}")

    def _ollama_text(self, llm, prompt: str) -> str:
        """Ollama 纯文本翻译"""
        url = f"{llm.api_base.rstrip('/')}/api/chat"
        payload = {
            "model": llm.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": llm.temperature}
        }
        try:
            resp = self._client.post(url, json=payload)
            resp.raise_for_status()
            return resp.json()["message"]["content"].strip()
        except Exception as e:
            raise TranslationError(f"Ollama 出错: {str(e)}")

    def _translate_openai(self, b64_image: str, prompt: str) -> str:
        """使用 OpenAI 兼容 API 翻译"""
        llm = self.config.llm
        url = f"{llm.api_base.rstrip('/')}/chat/completions"

        headers = {
            "Content-Type": "application/json",
        }
        if llm.api_key:
            if llm.api_secret:
                # 讯飞 MaaS 平台：Bearer apikey:apisecret
                auth_val = f"{llm.api_key}:{llm.api_secret}"
                headers["Authorization"] = f"Bearer {auth_val}"
            else:
                headers["Authorization"] = f"Bearer {llm.api_key}"

        payload = {
            "model": llm.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{b64_image}",
                                "detail": "high"
                            }
                        }
                    ]
                }
            ],
            "temperature": llm.temperature,
            "max_tokens": llm.max_tokens,
        }

        try:
            resp = self._client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            return content
        except httpx.HTTPStatusError as e:
            raise TranslationError(f"API 请求失败 ({e.response.status_code}): {e.response.text[:200]}")
        except httpx.ConnectError:
            raise TranslationError("无法连接到 API 服务器，请检查网络或 API 地址配置")
        except httpx.TimeoutException:
            raise TranslationError(f"API 请求超时 (等待了 {llm.timeout} 秒)，请检查网络或增大超时时间")
        except KeyError:
            raise TranslationError("API 返回格式异常，请检查模型是否支持视觉功能")
        except Exception as e:
            raise TranslationError(f"翻译出错: {str(e)}")

    def _translate_ollama(self, b64_image: str, prompt: str) -> str:
        """使用 Ollama 本地 API 翻译"""
        llm = self.config.llm
        url = f"{llm.api_base.rstrip('/')}/api/chat"

        payload = {
            "model": llm.model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [b64_image]
                }
            ],
            "stream": False,
            "options": {
                "temperature": llm.temperature,
            }
        }

        try:
            resp = self._client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["message"]["content"].strip()
        except httpx.ConnectError:
            raise TranslationError("无法连接到 Ollama 服务，请确保 Ollama 已启动 (ollama serve)")
        except Exception as e:
            raise TranslationError(f"Ollama 翻译出错: {str(e)}")

    def test_connection(self) -> tuple[bool, str]:
        """测试 API 连接"""
        llm = self.config.llm
        try:
            if llm.provider == "ollama":
                url = f"{llm.api_base.rstrip('/')}/api/tags"
                resp = self._client.get(url)
                resp.raise_for_status()
                return True, "Ollama 连接成功"
            else:
                url = f"{llm.api_base.rstrip('/')}/models"
                headers = {}
                if llm.api_key:
                    if llm.api_secret:
                        headers["Authorization"] = f"Bearer {llm.api_key}:{llm.api_secret}"
                    else:
                        headers["Authorization"] = f"Bearer {llm.api_key}"
                resp = self._client.get(url, headers=headers)
                resp.raise_for_status()
                return True, "API 连接成功"
        except httpx.ConnectError:
            return False, "连接失败，请检查服务是否运行"
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 401:
                return False, "认证失败，请检查 API Key"
            return False, f"连接出错 ({e.response.status_code})"
        except Exception as e:
            return False, f"测试失败: {str(e)}"

    def close(self):
        """关闭连接"""
        self._client.close()
