"""P2.2: 大分辨率/长视频分段编码 + FFmpeg concat，降低 MoviePy 峰值内存。

MoviePy 一次性 write_videofile 会在内存中同时维持完整合成树与编码管线，
1080p 以上长视频容易出现 OOM。分段渲染将时间轴切为固定长度片段逐段落盘，
每段结束后立即释放子片段引用，最后用 FFmpeg concat demuxer 无损合并。

该模块仅在满足条件时启用；任何异常都会回退到调用方的单次渲染路径。
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from typing import Callable, Optional

logger = logging.getLogger("videogen.segment_renderer")

SEGMENT_SECONDS = 20.0
MIN_PIXELS_FOR_SEGMENT = 1280 * 720
MIN_DURATION_FOR_SEGMENT = 25.0


def should_segment(width: int, height: int, duration: float) -> bool:
    """高分辨率且较长时间的视频启用分段编码。"""
    if not duration or duration <= 0:
        return False
    return (width * height >= MIN_PIXELS_FOR_SEGMENT) and (duration >= MIN_DURATION_FOR_SEGMENT)


def _ffmpeg_binary() -> Optional[str]:
    env = os.environ.get("FFMPEG_BINARY") or os.environ.get("ImageIO_FFMPEG_EXE")
    if env and os.path.isfile(env):
        return env
    return shutil.which("ffmpeg")


def _subclip(clip, start: float, end: float):
    fn = getattr(clip, "subclipped", None) or getattr(clip, "subclip", None)
    if fn is None:
        raise RuntimeError("当前 MoviePy 版本不支持 subclip/subclipped")
    return fn(start, end)


def _run_ffmpeg(args: list) -> None:
    ffmpeg = _ffmpeg_binary()
    if not ffmpeg:
        raise RuntimeError("FFmpeg 不可用")
    proc = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800,
    )
    if proc.returncode != 0:
        raise RuntimeError("FFmpeg 合并失败: " + proc.stderr.decode("utf-8", "replace")[-500:])


def render_clip_segmented(
    clip,
    output_path: str,
    *,
    fps: int = 30,
    codec: str = "libx264",
    audio_codec: str = "aac",
    preset: str = "medium",
    ffmpeg_params: Optional[list] = None,
    logger_obj=None,
    segment_seconds: float = SEGMENT_SECONDS,
    progress_callback: Optional[Callable[[int, int], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> None:
    """分段写入视频片段并无损合并（含音频）。失败时向上抛异常，由调用方回退。"""
    if not _ffmpeg_binary():
        raise RuntimeError("FFmpeg 不可用，跳过分段渲染")
    duration = float(getattr(clip, "duration", 0) or 0)
    if duration <= segment_seconds:
        raise RuntimeError("时长过短，无需分段渲染")

    ffmpeg_params = list(ffmpeg_params or [])
    # 分段文件不需要 faststart，合并时统一加
    seg_params = [p for p in ffmpeg_params if p != "-movflags" and p != "+faststart"]

    def log(msg):
        if logger_obj is not None:
            try:
                logger_obj(msg)
            except Exception:
                pass
        logger.info(msg)

    temp_dir = tempfile.mkdtemp(prefix="vg_segment_")
    try:
        segments = []
        total = int((duration + segment_seconds - 1e-6) // segment_seconds)
        log(f"   🧩 分段编码模式: {total} 段 × {segment_seconds:.0f}s（降低峰值内存）")

        for idx in range(total):
            if cancel_check is not None and cancel_check():
                raise RuntimeError("__RENDER_CANCELLED__")
            start = idx * segment_seconds
            end = min(duration, (idx + 1) * segment_seconds)
            if end - start <= 0.01:
                continue
            seg_path = os.path.join(temp_dir, "seg_%04d.mp4" % idx)
            sub = _subclip(clip, start, end)
            try:
                sub.write_videofile(
                    seg_path, fps=fps, codec=codec, audio=False,
                    preset=preset, ffmpeg_params=seg_params, logger=None,
                )
            finally:
                try:
                    sub.close()
                except Exception:
                    pass
            segments.append(seg_path)
            if progress_callback:
                progress_callback(len(segments), total)
            log(f"      ✅ 片段 {len(segments)}/{total} 完成")

        if not segments:
            raise RuntimeError("未生成任何视频片段")

        concat_list = os.path.join(temp_dir, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as f:
            for seg in segments:
                safe_seg = seg.replace("\\", "/").replace("'", "'\\''")
                f.write("file '%s'\n" % safe_seg)

        audio_path = None
        audio_clip = getattr(clip, "audio", None)
        if audio_clip is not None:
            audio_path = os.path.join(temp_dir, "audio.m4a")
            try:
                audio_clip.write_audiofile(audio_path, codec=audio_codec, logger=None)
            except Exception as exc:
                # 音轨提取失败时不能静默输出无声视频，交由上层回退到单次编码
                raise RuntimeError(f"分段渲染音频提取失败: {exc}") from exc

        merge_args = ["-f", "concat", "-safe", "0", "-i", concat_list]
        if audio_path and os.path.exists(audio_path):
            merge_args += ["-i", audio_path, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-shortest"]
        else:
            merge_args += ["-c", "copy"]
        merge_args += ["-movflags", "+faststart", output_path]
        _run_ffmpeg(merge_args)
        log("   🧩 分段合并完成")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
