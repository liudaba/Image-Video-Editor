"""Logging mixin - thread-safe logging with smart auto-scroll and file persistence."""
from video_generator.diagnostics import log_swallowed
import logging
import os
import threading
import time
import traceback
import tkinter as tk
import sys
import queue

_MAX_LOG_LINES = 5000
_TRIM_LOG_LINES = 4000
_LOG_FLUSH_INTERVAL_MS = 50

_print_lock = threading.Lock()

_file_logger = None
_file_logger_lock = threading.Lock()


def _get_file_logger(base_dir):
    global _file_logger
    if _file_logger is not None:
        return _file_logger
    with _file_logger_lock:
        if _file_logger is not None:
            return _file_logger
        log_dir = os.path.join(base_dir, "logs")
        os.makedirs(log_dir, exist_ok=True)
        logger = logging.getLogger("videogen")
        logger.setLevel(logging.INFO)
        if logger.handlers:
            _file_logger = logger
            return _file_logger
        today = time.strftime("%Y-%m-%d", time.localtime())
        fh = logging.FileHandler(
            os.path.join(log_dir, f"app_{today}.log"),
            encoding="utf-8",
        )
        fh.setLevel(logging.INFO)
        fh.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
        fh.formatter.converter = time.localtime
        logger.addHandler(fh)
        _file_logger = logger
        return _file_logger


def safe_print_exc():
    """线程安全的 traceback.print_exc 替代函数"""
    with _print_lock:
        try:
            traceback.print_exc()
            sys.stderr.flush()
        except Exception as _diag_exc:
            log_swallowed("logging:safe_print_exc", _diag_exc, "warning")


class LoggingMixin:
    def _ensure_log_queue(self):
        if not hasattr(self, '_log_queue'):
            self._log_queue = queue.Queue(maxsize=10000)
            self._log_flush_scheduled = False
            self._user_scrolling = False
            self._log_line_count = 0

    def _flush_log_queue(self):
        """主线程批量消费日志队列，减少 UI 调度次数"""
        self._log_flush_scheduled = False
        if not hasattr(self, 'txt_log') or not self.txt_log:
            try:
                while True:
                    self._log_queue.get_nowait()
            except queue.Empty:
                pass
            return

        messages = []
        try:
            while True:
                messages.append(self._log_queue.get_nowait())
        except queue.Empty:
            # 队列排空属于正常退出条件，不应记录警告日志
            pass

        if not messages:
            return

        prev_state = None
        try:
            prev_state = self.txt_log.cget('state')
            self.txt_log.configure(state=tk.NORMAL)
            combined = '\n'.join(messages) + '\n'
            self.txt_log.insert(tk.END, combined)
            self._log_line_count += len(messages)

            if self._log_line_count > _MAX_LOG_LINES:
                delete_count = self._log_line_count - _TRIM_LOG_LINES
                self.txt_log.delete('1.0', f'{delete_count}.0')
                self._log_line_count = _TRIM_LOG_LINES

            if not self._user_scrolling:
                self.txt_log.see(tk.END)
        except Exception as _diag_exc:
            log_swallowed("logging:LoggingMixin._flush_log_queue", _diag_exc, "debug")
        finally:
            if prev_state is not None:
                try:
                    self.txt_log.configure(state=prev_state)
                except Exception as _diag_exc:
                    log_swallowed("logging:LoggingMixin._flush_log_queue", _diag_exc, "debug")

    def log(self, message):
        """线程安全日志 - Queue批量消费 + GUI智能滚动 + 控制台同步输出

        GUI日志：通过Queue批量刷新，减少root.after调度，智能滚动，行数上限保护
        控制台：完整输出所有日志，线程安全，顺序与GUI一致
        """
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        log_message = f"[{timestamp}] {message}"

        with _print_lock:
            try:
                print(log_message)
            except Exception as _diag_exc:
                log_swallowed("logging:LoggingMixin.log", _diag_exc, "warning")

        try:
            if hasattr(self, 'base_dir') and self.base_dir:
                fl = _get_file_logger(self.base_dir)
                if fl:
                    fl.info(message)
        except Exception as _diag_exc:
            log_swallowed("logging:LoggingMixin.log", _diag_exc, "debug")

        self._ensure_log_queue()
        try:
            self._log_queue.put_nowait(log_message)
        except queue.Full:
            try:
                self._log_queue.get_nowait()
                self._log_queue.put_nowait(log_message)
            except Exception as _diag_exc:
                log_swallowed("logging:LoggingMixin.log", _diag_exc, "debug")
        # 不在 log() 中直接调用 Tk（后台线程会触发）；由主线程定时轮询 _flush_log_queue

    def _log_exception(self, prefix, exc=None):
        """线程安全异常日志 - GUI显示摘要，控制台显示完整堆栈

        Args:
            prefix: 日志前缀
            exc: 异常对象，默认使用当前异常上下文
        """
        if exc is None:
            exc_info = traceback.format_exc()
            msg = prefix
        else:
            exc_info = traceback.format_exception(type(exc), exc, exc.__traceback__)
            exc_info = ''.join(exc_info)
            msg = f"{prefix}: {exc}"
        self.log(msg)
        with _print_lock:
            try:
                print(exc_info, flush=True)
            except Exception as _diag_exc:
                log_swallowed("logging:LoggingMixin._log_exception", _diag_exc, "warning")

    def _toggle_auto_scroll(self):
        if hasattr(self, '_auto_scroll_var'):
            auto = self._auto_scroll_var.get()
            self._user_scrolling = not auto
            if auto:
                if hasattr(self, 'txt_log') and self.txt_log:
                    self.txt_log.see(tk.END)

    def _on_log_scroll(self, event):
        if not hasattr(self, 'txt_log') or not self.txt_log:
            return

        try:
            yview = self.txt_log.yview()
            at_bottom = yview[1] >= 0.998

            if at_bottom:
                self._user_scrolling = False
                if hasattr(self, '_auto_scroll_var'):
                    self._auto_scroll_var.set(True)
            else:
                scrolling_up = False
                if event.delta:
                    scrolling_up = event.delta > 0
                elif event.num == 4:
                    scrolling_up = True

                if scrolling_up:
                    self._user_scrolling = True
                    if hasattr(self, '_auto_scroll_var'):
                        self._auto_scroll_var.set(False)
        except Exception as _diag_exc:
            log_swallowed("logging:LoggingMixin._on_log_scroll", _diag_exc, "debug")

    def _on_log_scrollbar(self, *args):
        if not hasattr(self, 'txt_log') or not self.txt_log:
            return

        try:
            yview = self.txt_log.yview()
            at_bottom = yview[1] >= 0.998
            if at_bottom:
                self._user_scrolling = False
                if hasattr(self, '_auto_scroll_var'):
                    self._auto_scroll_var.set(True)
            elif len(args) >= 2 and args[0] in ('moveto', 'scroll'):
                self._user_scrolling = True
                if hasattr(self, '_auto_scroll_var'):
                    self._auto_scroll_var.set(False)
        except Exception as _diag_exc:
            log_swallowed("logging:LoggingMixin._on_log_scrollbar", _diag_exc, "debug")

    def _setup_smart_scroll(self):
        """初始化智能滚动监听（在日志文本框创建后调用）"""
        if not hasattr(self, 'txt_log') or not self.txt_log:
            return

        self._ensure_log_queue()

        # 主线程定时轮询日志队列：后台线程只入队，不直接操作 Tkinter
        self._log_poller_active = True
        if hasattr(self, 'root') and self.root:
            try:
                self.root.after(_LOG_FLUSH_INTERVAL_MS, self._log_flush_tick)
            except Exception as _diag_exc:
                log_swallowed("logging:LoggingMixin._setup_smart_scroll", _diag_exc, "debug")

        self.txt_log.bind('<MouseWheel>', self._on_log_scroll)
        self.txt_log.bind('<Button-4>', self._on_log_scroll)
        self.txt_log.bind('<Button-5>', self._on_log_scroll)

        if hasattr(self, '_log_scrollbar') and self._log_scrollbar:
            self._log_scrollbar.config(command=self._smart_yview)

    def _log_flush_tick(self):
        """主线程轮询回调：消费日志队列并在下一周期继续调度"""
        if not getattr(self, '_log_poller_active', True):
            return
        try:
            self._flush_log_queue()
        finally:
            if getattr(self, '_log_poller_active', True) and hasattr(self, 'root') and self.root:
                try:
                    self.root.after(_LOG_FLUSH_INTERVAL_MS, self._log_flush_tick)
                except Exception as _diag_exc:
                    log_swallowed("logging:LoggingMixin._log_flush_tick", _diag_exc, "debug")

    def _smart_yview(self, *args):
        """智能滚动条命令：拖动时检测用户是否在底部"""
        if hasattr(self, 'txt_log') and self.txt_log:
            self.txt_log.yview(*args)
            self._on_log_scrollbar(*args)
