"""Shared module-level state accessible across all mixins.

This module centralizes global variables and functions that are needed
by multiple mixin modules, avoiding circular imports.
"""
from video_generator.diagnostics import log_swallowed
from video_generator.ollama_client import set_ollama_available
from video_generator.config import Config

DEFAULT_MIN_SHOT_DURATION = Config.DEFAULT_MIN_SHOT_DURATION


def set_ollama_available_global(value):
    """Set Ollama availability (thread-safe)."""
    set_ollama_available(value)


PERFORMANCE_MONITOR_AVAILABLE = False
psutil = None
GPUtil = None


def lazy_import():
    """延迟加载性能监控依赖（psutil, GPUtil）"""
    global PERFORMANCE_MONITOR_AVAILABLE, psutil, GPUtil
    try:
        try:
            import psutil as _psutil
            psutil = _psutil
        except ImportError as _diag_exc:
            log_swallowed("app_state:lazy_import", _diag_exc, "debug")
        try:
            import GPUtil as _GPUtil
            GPUtil = _GPUtil
        except ImportError as _diag_exc:
            log_swallowed("app_state:lazy_import", _diag_exc, "debug")
        PERFORMANCE_MONITOR_AVAILABLE = psutil is not None and GPUtil is not None
    except Exception as _diag_exc:
        log_swallowed("app_state:lazy_import", _diag_exc, "warning")
