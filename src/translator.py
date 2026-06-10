"""
翻译引擎模块
支持 OpenAI 兼容 API（含 Deepseek、通义千问等）和本地 Ollama
"""

import base64
import io
import json
import time
from typing import Optional

import httpx
from PIL import Image

from .config import AppConfig, LLMConfig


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
