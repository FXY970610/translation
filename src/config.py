"""
配置管理模块
管理应用的所有配置项，包括 API 设置、翻译偏好等
"""

import json
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """大模型 API 配置"""
    provider: str = "openai"  # openai, ollama, custom
    api_base: str = "https://api.openai.com/v1"
    api_key: str = ""
    api_secret: str = ""  # 讯飞 MaaS 等需要 API Secret 的平台使用
    model: str = "gpt-4o"
    temperature: float = 0.3
    max_tokens: int = 2000
    timeout: int = 30


class TranslationConfig(BaseModel):
    """翻译配置"""
    source_lang: str = "auto"  # 源语言，auto 为自动检测
    target_lang: str = "中文"  # 目标语言
    prompt_template: str = (
        "请将以下图片中的文字翻译为{target_lang}。"
        "如果图片中没有文字，请回复'未检测到文字'。"
        "只输出翻译结果，不要添加额外解释。"
        "如果原文是{target_lang}，请直接输出原文。"
    )


class UIConfig(BaseModel):
    """界面配置"""
    ball_size: int = 52
    ball_opacity: float = 0.85
    show_on_startup: bool = True
    minimize_to_tray: bool = True
    hotkey: str = "ctrl+shift+t"  # 全局快捷键


class AppConfig(BaseModel):
    """应用总配置"""
    llm: LLMConfig = Field(default_factory=LLMConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    ui: UIConfig = Field(default_factory=UIConfig)


def get_config_dir() -> Path:
    """获取配置文件目录"""
    if os.name == 'nt':
        # Windows: %APPDATA%/InstantTranslate
        config_dir = Path(os.environ.get('APPDATA', '')) / 'InstantTranslate'
    else:
        config_dir = Path.home() / '.config' / 'instant-translate'
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_config_path() -> Path:
    """获取配置文件路径"""
    return get_config_dir() / 'config.json'


def load_config() -> AppConfig:
    """加载配置文件"""
    config_path = get_config_path()
    if config_path.exists():
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return AppConfig(**data)
        except Exception:
            pass
    return AppConfig()


def save_config(config: AppConfig) -> None:
    """保存配置文件"""
    config_path = get_config_path()
    with open(config_path, 'w', encoding='utf-8') as f:
        json.dump(config.model_dump(), f, ensure_ascii=False, indent=2)
