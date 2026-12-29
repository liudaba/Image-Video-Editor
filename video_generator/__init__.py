# -*- coding: utf-8 -*-
"""video_generator 子包 - 统一导出接口"""

from .config import Config, get_http_session
from .cache import SmartCache, prompt_cache, image_cache
from .ollama_client import (
    LLMConfig,
    call_ollama_model,
    call_ollama_single,
    warmup_model,
    is_ollama_available,
    is_llm_available,
    set_ollama_available,
    check_ollama_available,
    get_available_models,
    try_start_ollama_service,
    restart_ollama_service,
)
from .templates import PromptTemplates
from .enhanced_content_recognition import (
    get_enhanced_recognizer, EnhancedContentRecognizer,
    COUNTRY_MAPPING, REGION_MAPPING, CITY_MAPPING,
    ORGANIZATION_MAPPING, MILITARY_MAPPING, CONTENT_TYPE_KEYWORDS,
)

try:
    from .prompts_arv import ARVPromptTemplates
    ARV_PROMPTS_AVAILABLE = True
except ImportError:
    ARV_PROMPTS_AVAILABLE = False
    ARVPromptTemplates = None

# P3.2: 显式声明对外再导出接口，避免静态检查将 API 再导出误判为未使用导入
__all__ = [
    "Config", "get_http_session", "SmartCache", "prompt_cache", "image_cache",
    "LLMConfig", "call_ollama_model", "call_ollama_single", "warmup_model",
    "is_ollama_available", "is_llm_available", "set_ollama_available",
    "check_ollama_available", "get_available_models", "try_start_ollama_service",
    "restart_ollama_service", "PromptTemplates", "get_enhanced_recognizer",
    "EnhancedContentRecognizer", "COUNTRY_MAPPING", "REGION_MAPPING", "CITY_MAPPING",
    "ORGANIZATION_MAPPING", "MILITARY_MAPPING", "CONTENT_TYPE_KEYWORDS",
    "ARVPromptTemplates", "ARV_PROMPTS_AVAILABLE",
]
