"""客户端诊断与线程安全调度基础设施（P1 稳定性与可观测性）

设计目标：
1. 消除静默 `except ...: pass`，所有被吞掉的异常按 debug/warning 级别落到滚动日志，
   不阻塞 UI、不污染控制台，便于复现「点了没反应」类故障。
2. 提供统一的跨线程 Tk 调度器 `ui_call`，避免后台线程直接操作 Tkinter。
3. 提供共享状态锁 `StateGuard`，把后台线程与 UI 线程的分镜数据/状态访问收敛到同一把锁。
"""
from __future__ import annotations

import logging
import os
import sys
import tempfile
import threading
from logging.handlers import RotatingFileHandler
from typing import Any, Callable, Optional

_LOGGER_NAME = "videogen.client.diagnostics"
_logger: Optional[logging.Logger] = None
_logger_lock = threading.Lock()


def _default_log_dir() -> str:
    env = os.environ.get("VIDEOGEN_LOG_DIR")
    if env:
        return env
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for candidate in (os.path.join(base, "logs"), tempfile.gettempdir()):
        try:
            os.makedirs(candidate, exist_ok=True)
            probe = os.path.join(candidate, ".videogen_probe")
            with open(probe, "wb"):
                pass
            os.remove(probe)
            return candidate
        except OSError:
            continue
    return tempfile.gettempdir()


def get_diagnostics_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    with _logger_lock:
        if _logger is not None:
            return _logger
        lg = logging.getLogger(_LOGGER_NAME)
        lg.setLevel(logging.DEBUG)
        lg.propagate = False
        if not lg.handlers:
            try:
                path = os.path.join(_default_log_dir(), "videogen_diagnostics.log")
                handler = RotatingFileHandler(
                    path, maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8"
                )
                handler.setFormatter(
                    logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(message)s")
                )
                lg.addHandler(handler)
            except OSError:
                lg.addHandler(logging.NullHandler())
        _logger = lg
        return lg


def log_swallowed(scope: str, exc: BaseException, level: str = "debug") -> None:
    """记录被捕获但未向用户抛出的异常；scope 形如 'module:Class.method'。"""
    try:
        lg = get_diagnostics_logger()
        msg = "%s | %s: %s" % (scope, type(exc).__name__, exc)
        if level == "warning":
            lg.warning(msg, exc_info=True)
        elif level == "error":
            lg.error(msg, exc_info=True)
        else:
            lg.debug(msg)
    except Exception:
        # 诊断设施本身绝不能影响业务流程
        pass


class StateGuard:
    """保护跨线程共享状态的可重入锁 + 不可变快照工具。"""

    def __init__(self):
        self._lock = threading.RLock()

    def __enter__(self):
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        self._lock.release()
        return False

    @staticmethod
    def snapshot_shots(shots_data) -> list:
        """生成分镜数据的浅拷贝快照，避免后台线程遍历时 UI 线程修改同一列表。"""
        if shots_data is None:
            return []
        return list(shots_data)


def ui_call(root: Any, fn: Callable, *args: Any, **kwargs: Any) -> bool:
    """线程安全地把回调投递到 Tk 主线程执行。

    - 已在主线程调用：直接执行，避免死锁与事件队列积压。
    - 后台线程调用：通过 root.after(0, ...) 投递。
    - Tk 窗口已销毁或 root 不可用：返回 False，不抛异常。
    """
    if root is None or fn is None:
        return False
    try:
        in_main = threading.current_thread() is getattr(root, "_main_thread", None)
        if in_main or threading.current_thread().name == "MainThread":
            fn(*args, **kwargs)
            return True
        try:
            root.after(0, lambda: fn(*args, **kwargs))
            return True
        except Exception as exc:
            log_swallowed("diagnostics:ui_call", exc, "debug")
            return False
    except Exception as exc:
        log_swallowed("diagnostics:ui_call", exc, "debug")
        return False


class TaskState:
    """统一的后台任务状态机（替代散落的 task_running 布尔标志）。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._running = False
        self._cancel_requested = False
        self._generation_id = 0

    @property
    def running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def cancel_requested(self) -> bool:
        with self._lock:
            return self._cancel_requested

    @property
    def generation_id(self) -> int:
        with self._lock:
            return self._generation_id

    def acquire(self) -> Optional[int]:
        """尝试开始任务，返回 generation_id；已在运行返回 None。"""
        with self._lock:
            if self._running:
                return None
            self._running = True
            self._cancel_requested = False
            self._generation_id += 1
            return self._generation_id

    def release(self) -> None:
        with self._lock:
            self._running = False
            self._cancel_requested = False

    def request_cancel(self) -> None:
        with self._lock:
            self._cancel_requested = True

    def clear_cancel(self) -> None:
        with self._lock:
            self._cancel_requested = False

    def is_current(self, generation_id: int) -> bool:
        with self._lock:
            return self._running and self._generation_id == generation_id
