# -*- coding: utf-8 -*-
"""分镜提示词文本解析（纯函数，便于单测与复用）"""
import re

_LINE_MARKER_RE = re.compile(r'(?:^|[\r\n])\s*\[(\d+)\]\s*')
_INLINE_MARKER_RE = re.compile(r'\[(\d+)\]\s*')
_NUM_MARKER_RE = re.compile(r'(?:^|[\r\n])\s*(\d+)[.\)]\s*')


def parse_batch_prompt_entries(raw_output, expected_count=0):
    """解析批量提示词输出中的 [N] 标记，返回 [(序号, 起始, 内容起始), ...]。

    同时兼容多行输出和单行多个 [N] 输出。仅在行首标记数量不足时才升级为全文匹配，
    避免把正文里的 [N] 误当成分隔符。
    """
    text = raw_output or ""
    entries = [
        (int(m.group(1)), m.start(), m.end())
        for m in _LINE_MARKER_RE.finditer(text)
    ]
    if expected_count <= 0 or len(entries) < expected_count:
        inline_entries = [
            (int(m.group(1)), m.start(), m.end())
            for m in _INLINE_MARKER_RE.finditer(text)
        ]
        if len(inline_entries) > len(entries):
            entries = inline_entries
    if not entries:
        entries = [
            (int(m.group(1)), m.start(), m.end())
            for m in _NUM_MARKER_RE.finditer(text)
        ]
    if not entries:
        entries = [
            (int(m.group(1)), m.start(), m.end())
            for m in _INLINE_MARKER_RE.finditer(text)
        ]
    return entries
