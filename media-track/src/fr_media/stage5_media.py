"""Stage 5a: Boundary-clamped ffmpeg audio slicing, WebP frames, edge-tts SlowAudio, and condensed audio."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from rich.console import Console

from fr_media.backup import atomic_write_text
from fr_media.config import PipelineConfig
from fr_media.episode_settings import infer_settings
from fr_media.models import (
    AlignedEpisodeDocument,
    AlignedLine,
    ApprovedCard,
    ApprovedCardsDocument,
    WhisperXDocument,
)
from fr_media.stage1_asr import find_french_audio_stream, has_video_stream, probe_media
from fr_media.stage4_guide import scope_suffix

console = Console()

# Reused verified French liaison, homograph & spoken-contraction TTS overrides
TTS_LIAISON_PATCHES: list[tuple[str, str]] = [
    ("Comment allez-vous", "Comment tallez-vous"),
    ("comment allez-vous", "comment tallez-vous"),
    ("aperçoit-on", "aperçoit ton"),
    (" → ", " ... "),
    (" -> ", " ... "),
]

# Spoken tu-elision regex patches so fr-FR-*Neural never spells out 'T';
# negative lookbehind preserves standard reflexive 'tu t'es' (e.g. "Tu t'es surpassé").
TTS_CONTRACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bT['’]as\b"), "Ta"),
    (re.compile(r"\bt['’]as\b"), "ta"),
    (re.compile(r"(?<!\b[Tt]u\s)\bT['’]es\b"), "Té"),
    (re.compile(r"(?<!\b[Tt]u\s)\bt['’]es\b"), "té"),
    (re.compile(r"\bT['’]auras\b"), "Toras"),
    (re.compile(r"\bt['’]auras\b"), "toras"),
]


def prepare_tts_text(text: str) -> str:
    out = (text or "").strip()
    for src, dst in TTS_LIAISON_PATCHES:
        out = out.replace(src, dst)
    for pat, dst in TTS_CONTRACTION_PATTERNS:
        out = pat.sub(dst, out)
    return out


def _run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd)}\n{proc.stderr.strip()}")


def compute_clamped_clip_bounds(
    idx: int,
    lines: list[AlignedLine],
    duration_sec: float,
    *,
    pad_before: float = 0.15,
    pad_after: float = 0.20,
    min_neighbor_guard: float = 0.03,
) -> tuple[float, float]:
    """
    Compute (clip_start, clip_end) around lines[idx] with lead-in/tail padding
    clamped strictly away from neighboring speech segments so rapid dialogue never bleeds.
    """
    cur = lines[idx]
    max_dur = max(duration_sec, cur.end)

    # Left bound
    if idx > 0:
        prev_end = lines[idx - 1].end
        gap_left = cur.start - prev_end
        if gap_left <= 0:
            left_pad = 0.0
        elif gap_left > min_neighbor_guard:
            left_pad = min(pad_before, gap_left - min_neighbor_guard)
        else:
            left_pad = gap_left / 2.0
    else:
        left_pad = pad_before
    clip_start = max(0.0, cur.start - left_pad)

    # Right bound
    if idx + 1 < len(lines):
        next_start = lines[idx + 1].start
        gap_right = next_start - cur.end
        if gap_right <= 0:
            right_pad = 0.0
        elif gap_right > min_neighbor_guard:
            right_pad = min(pad_after, gap_right - min_neighbor_guard)
        else:
            right_pad = gap_right / 2.0
    else:
        right_pad = pad_after
    clip_end = min(max_dur, cur.end + right_pad)

    if clip_end <= clip_start + 0.05:
        clip_end = min(max_dur, clip_start + 0.15)
    return round(clip_start, 3), round(clip_end, 3)


def slice_audio_clip(
    source_media: Path,
    out_mp3: Path,
    start: float,
    end: float,
    *,
    fade_ms: int = 25,
    bitrate: str = "128k",
    audio_stream_idx: int | None = None,
) -> Path:
    """Slice an EBU R128 loudness-normalized MP3 dialogue clip with micro-fades."""
    dur = max(0.08, end - start)
    fade_sec = min(fade_ms / 1000.0, dur / 4.0)
    fade_out_start = max(0.0, dur - fade_sec)
    af = (
        f"afade=t=in:st=0:d={fade_sec:.3f},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_sec:.3f},"
        f"loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "-ss",
        f"{start:.3f}",
        "-t",
        f"{dur:.3f}",
        "-i",
        str(source_media),
    ]
    if audio_stream_idx is not None:
        cmd += ["-map", f"0:{audio_stream_idx}"]
    cmd += [
        "-vn",
        "-af",
        af,
        "-c:a",
        "libmp3lame",
        "-b:a",
        bitrate,
        str(out_mp3),
    ]
    _run_ffmpeg(cmd)
    return out_mp3


def _ffmpeg_has_libwebp() -> bool:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True
    )
    return "libwebp" in (proc.stdout or "")


def extract_midpoint_screenshot(
    source_video: Path,
    out_webp: Path,
    start: float,
    end: float,
    *,
    width_px: int = 640,
    quality: int = 75,
) -> Path:
    mid = max(0.0, (start + end) / 2.0)
    out_webp.parent.mkdir(parents=True, exist_ok=True)
    if _ffmpeg_has_libwebp():
        _run_ffmpeg(
            [
                "-ss",
                f"{mid:.3f}",
                "-i",
                str(source_video),
                "-frames:v",
                "1",
                "-vf",
                f"scale={width_px}:-2",
                "-c:v",
                "libwebp",
                "-quality",
                str(quality),
                str(out_webp),
            ]
        )
        return out_webp

    cwebp_bin = shutil.which("cwebp")
    if cwebp_bin:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_png = Path(tmp.name)
        try:
            _run_ffmpeg(
                [
                    "-ss",
                    f"{mid:.3f}",
                    "-i",
                    str(source_video),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"scale={width_px}:-2",
                    str(tmp_png),
                ]
            )
            proc = subprocess.run(
                [cwebp_bin, "-quiet", "-q", str(quality), str(tmp_png), "-o", str(out_webp)],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"cwebp failed: {proc.stderr.strip()}")
            return out_webp
        finally:
            tmp_png.unlink(missing_ok=True)

    # Portable fallback to compact JPEG if neither libwebp nor cwebp is available
    out_jpg = out_webp.with_suffix(".jpg")
    _run_ffmpeg(
        [
            "-ss",
            f"{mid:.3f}",
            "-i",
            str(source_video),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width_px}:-2",
            "-q:v",
            "4",
            str(out_jpg),
        ]
    )
    return out_jpg


async def _synthesize_edge_tts_jobs(
    jobs: list[tuple[str, str, str, Path]], fallback_voice: str | None = None
) -> tuple[int, int]:
    import edge_tts

    sem = asyncio.Semaphore(4)
    total = len(jobs)
    done = 0
    fallbacks = 0
    t0 = time.time()
    failed: list[tuple[str, str, str, Path]] = []

    async def _try_save(
        text: str,
        voice: str,
        rate: str,
        out_path: Path,
        *,
        attempts: int,
        base_delay: float,
        timeout_sec: float,
    ) -> bool:
        nonlocal done, fallbacks
        if out_path.exists() and out_path.stat().st_size > 500:
            done += 1
            return True
        spoken = prepare_tts_text(text)
        tmp_path = out_path.with_suffix(".mp3.tmp")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(attempts):
            used_fallback = bool(attempt >= attempts - 1 and fallback_voice and fallback_voice != voice)
            active_voice = fallback_voice if used_fallback and fallback_voice else voice
            try:
                comm = edge_tts.Communicate(
                    text=spoken, voice=active_voice, rate=rate, max_retries=0
                )
                await asyncio.wait_for(comm.save(str(tmp_path)), timeout=timeout_sec)
                if tmp_path.exists() and tmp_path.stat().st_size > 500:
                    tmp_path.replace(out_path)
                    done += 1
                    if used_fallback:
                        fallbacks += 1
                    if done % 10 == 0 or done == total:
                        fb_note = f", fallback={fallbacks}" if fallbacks else ""
                        console.print(
                            f"  [dim][SlowAudio {done}/{total}{fb_note} · {time.time() - t0:.1f}s][/dim]"
                        )
                    await asyncio.sleep(0.1)
                    return True
            except Exception:
                tmp_path.unlink(missing_ok=True)
                if attempt < attempts - 1:
                    await asyncio.sleep(base_delay * (attempt + 1))
        return False

    async def _one(text: str, voice: str, rate: str, out_path: Path) -> None:
        if out_path.exists() and out_path.stat().st_size > 500:
            await _try_save(text, voice, rate, out_path, attempts=1, base_delay=0.0, timeout_sec=10.0)
            return
        async with sem:
            ok = await _try_save(
                text, voice, rate, out_path, attempts=3, base_delay=0.5, timeout_sec=10.0
            )
            if not ok:
                failed.append((text, voice, rate, out_path))

    await asyncio.gather(*(_one(t, v, r, p) for t, v, r, p in jobs))

    if failed:
        console.print(
            f"  [yellow][SlowAudio retry] {len(failed)} clip(s) hit transient TTS throttle; cooling down 3s then retrying sequentially...[/yellow]"
        )
        await asyncio.sleep(3.0)
        still_failed: list[str] = []
        for text, voice, rate, out_path in failed:
            ok = await _try_save(
                text, voice, rate, out_path, attempts=4, base_delay=1.5, timeout_sec=12.0
            )
            if not ok:
                still_failed.append(out_path.name)
        if still_failed:
            raise RuntimeError(
                f"SlowAudio Edge TTS failed after sequential retry for {len(still_failed)} clip(s): {still_failed[:10]}"
            )

    return done, fallbacks


def synthesize_slow_audio(
    cards: list[ApprovedCard],
    media_dir: Path,
    cfg: PipelineConfig,
    *,
    mode_override: str | None = None,
) -> int:
    """Synthesize slow French reference MP3s via edge-tts for cards flagged with spoken reductions (or all)."""
    tts_cfg = cfg.media.slow_tts
    active_mode = mode_override or tts_cfg.mode
    if (not tts_cfg.enabled and mode_override is None) or active_mode == "off":
        return 0

    jobs: list[tuple[str, str, str, Path]] = []
    for card in cards:
        need_slow = active_mode == "all" or (active_mode == "spoken_reduction" and card.has_spoken_reduction)
        if not need_slow:
            continue
        voice = tts_cfg.voice_m if card.voice_gender == "M" else tts_cfg.voice_f
        slow_name = f"{card.card_id}_slow.mp3"
        out_path = media_dir / slow_name
        spoken_text = card.sentence_standard or card.sentence_verbatim
        card.slow_audio_file = slow_name
        if not (out_path.exists() and out_path.stat().st_size > 500):
            jobs.append((spoken_text, voice, tts_cfg.slow_rate, out_path))

    if jobs:
        console.print(f"[cyan]Synthesizing {len(jobs)} SlowAudio clip(s) via edge-tts ({tts_cfg.slow_rate})...[/cyan]")
        asyncio.run(_synthesize_edge_tts_jobs(jobs, fallback_voice=tts_cfg.voice_f))
    return len(jobs)


def merge_speech_intervals(
    intervals: list[tuple[float, float]],
    duration_sec: float,
    *,
    merge_gap_ms: int = 400,
    pad_ms: int = 150,
) -> list[tuple[float, float]]:
    if not intervals:
        return []
    gap_sec = merge_gap_ms / 1000.0
    pad_sec = pad_ms / 1000.0
    sorted_iv = sorted(intervals)
    merged: list[list[float]] = []
    for s, e in sorted_iv:
        ps = max(0.0, s - pad_sec)
        pe = min(max(duration_sec, e), e + pad_sec)
        if not merged or ps - merged[-1][1] > gap_sec:
            merged.append([ps, pe])
        else:
            merged[-1][1] = max(merged[-1][1], pe)
    return [(round(s, 3), round(e, 3)) for s, e in merged if e > s + 0.05]


def build_condensed_audio(
    source_media: Path,
    segments_intervals: list[tuple[float, float]],
    duration_sec: float,
    out_mp3: Path,
    cfg: PipelineConfig,
    *,
    audio_stream_idx: int | None = None,
) -> Path | None:
    """Concatenate speech-only intervals into a loudness-normalized condensed.mp3."""
    blocks = merge_speech_intervals(
        segments_intervals,
        duration_sec,
        merge_gap_ms=cfg.media.condensed_merge_gap_ms,
        pad_ms=cfg.media.condensed_pad_ms,
    )
    if not blocks:
        return None

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="fr_condensed_"))
    try:
        list_lines: list[str] = []
        for idx, (s, e) in enumerate(blocks, start=1):
            blk = tmp_dir / f"b_{idx:05d}.wav"
            cmd = [
                "-ss",
                f"{s:.3f}",
                "-t",
                f"{max(0.05, e - s):.3f}",
                "-i",
                str(source_media),
            ]
            if audio_stream_idx is not None:
                cmd += ["-map", f"0:{audio_stream_idx}"]
            cmd += [
                "-vn",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(blk),
            ]
            _run_ffmpeg(cmd)
            list_lines.append(f"file '{blk.as_posix()}'")
        concat_file = tmp_dir / "concat.txt"
        concat_file.write_text("\n".join(list_lines) + "\n", encoding="utf-8")
        _run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-af",
                "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:a",
                "libmp3lame",
                "-b:a",
                cfg.media.audio_bitrate,
                str(out_mp3),
            ]
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return out_mp3


VIDEO_MEDIA_EXTS = ("*.mkv", "*.mp4", "*.mov", "*.webm", "*.m4v")
AUDIO_MEDIA_EXTS = ("*.m4a", "*.mp3", "*.wav", "*.flac", "*.ogg", "*.opus", "*.aac")


def _find_source_video(episode_dir: Path) -> Path | None:
    """Locate source video or audio-only media file inside episodes/<ep>/raw/."""
    raw_dir = episode_dir / "raw"
    if not raw_dir.exists():
        return None
    for ext in (*VIDEO_MEDIA_EXTS, *AUDIO_MEDIA_EXTS):
        hits = [p for p in sorted(raw_dir.glob(ext)) if p.exists()]
        if hits:
            return hits[0]
    return None


def build_chunk_media(
    episode_id: str,
    chunk_idx: int,
    cfg: PipelineConfig,
    *,
    source_video: Path | None = None,
    build_condensed: bool = True,
    force: bool = False,
    slow_tts_mode: str | None = None,
) -> tuple[ApprovedCardsDocument, dict[str, str], Path | None]:
    """
    Slice boundary-clamped native audio for all lines in the scope (chunk_idx=0 for whole episode),
    midpoint WebP frames for approved cards (skipped automatically for audio-only media),
    SlowAudio via edge-tts, and optional condensed.mp3.
    """
    ep_dir = cfg.episode_dir(episode_id)
    work_dir = ep_dir / "work"
    curation_dir = ep_dir / "curation"
    output_dir = ep_dir / "output"
    media_dir = output_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    video_path = source_video or _find_source_video(ep_dir)
    audio_source = video_path if (video_path and video_path.exists()) else (work_dir / "audio_16k.flac")
    if not audio_source.exists():
        raise FileNotFoundError(f"No video or audio source found in {ep_dir}")

    audio_stream_idx: int | None = None
    has_video = False
    if video_path and video_path.exists():
        media_meta = probe_media(video_path)
        has_video = has_video_stream(media_meta)
        if audio_source == video_path:
            audio_stream_idx = find_french_audio_stream(media_meta)
            if audio_stream_idx is not None:
                console.print(f"[cyan]Stage 5 slicing French audio stream #0:{audio_stream_idx}[/cyan]")
        if not has_video:
            console.print(f"[cyan]Audio-only source detected ({video_path.name}) — skipping video frame extraction.[/cyan]")

    suf = scope_suffix(chunk_idx)
    wx_doc = WhisperXDocument.model_validate_json((work_dir / "whisperx.json").read_text(encoding="utf-8"))
    aligned = AlignedEpisodeDocument.model_validate_json((work_dir / "aligned_lines.json").read_text(encoding="utf-8"))
    approved_path = curation_dir / f"approved_cards_{suf}.json"
    if not approved_path.exists():
        raise FileNotFoundError(f"Missing approved cards: {approved_path}. Run `fr-pipe curate` first.")
    approved_doc = ApprovedCardsDocument.model_validate_json(approved_path.read_text(encoding="utf-8"))

    # Slice native audio for every line in the scope (clamped against episode-ordered neighbors)
    line_audio_map: dict[str, str] = {}
    all_lines = aligned.lines
    scope_indices = (
        list(range(len(all_lines)))
        if chunk_idx == 0
        else [i for i, ln in enumerate(all_lines) if ln.chunk_idx == chunk_idx]
    )
    slice_jobs: list[tuple[Path, float, float]] = []
    for idx in scope_indices:
        ln = all_lines[idx]
        mp3_name = f"{ln.line_id}.mp3"
        out_mp3 = media_dir / mp3_name
        line_audio_map[ln.line_id] = mp3_name
        if force or not out_mp3.exists():
            s, e = compute_clamped_clip_bounds(
                idx,
                all_lines,
                wx_doc.duration_sec,
                pad_before=cfg.media.clip_pad_before_sec,
                pad_after=cfg.media.clip_pad_after_sec,
                min_neighbor_guard=cfg.media.min_neighbor_guard_sec,
            )
            slice_jobs.append((out_mp3, s, e))

    scope_label = "full episode" if chunk_idx == 0 else f"chunk {chunk_idx:02d}"
    console.print(
        f"[cyan]Dialogue clips ({scope_label}): {len(slice_jobs)} to slice, "
        f"{len(scope_indices) - len(slice_jobs)} cached...[/cyan]"
    )
    if slice_jobs:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                pool.submit(
                    slice_audio_clip,
                    audio_source,
                    out_mp3,
                    s,
                    e,
                    fade_ms=cfg.media.fade_ms,
                    bitrate=cfg.media.audio_bitrate,
                    audio_stream_idx=audio_stream_idx,
                )
                for out_mp3, s, e in slice_jobs
            ]
            for fut in futs:
                fut.result()

    # Attach native audio + extract midpoint screenshots for approved cards (video sources only)
    shot_jobs: list[tuple[ApprovedCard, Path]] = []
    for card in approved_doc.cards:
        if card.line_id in line_audio_map:
            card.audio_file = line_audio_map[card.line_id]
        else:
            mp3_name = f"{card.card_id}.mp3"
            out_mp3 = media_dir / mp3_name
            if force or not out_mp3.exists():
                slice_audio_clip(
                    audio_source,
                    out_mp3,
                    max(0.0, card.start - cfg.media.clip_pad_before_sec),
                    min(wx_doc.duration_sec, card.end + cfg.media.clip_pad_after_sec),
                    fade_ms=cfg.media.fade_ms,
                    bitrate=cfg.media.audio_bitrate,
                    audio_stream_idx=audio_stream_idx,
                )
            card.audio_file = mp3_name

        if has_video and video_path is not None:
            webp_name = f"{card.card_id}.webp"
            out_webp = media_dir / webp_name
            if force or not out_webp.exists():
                shot_jobs.append((card, out_webp))
            else:
                card.screenshot_file = webp_name

    if shot_jobs and video_path is not None:
        console.print(f"[cyan]Extracting {len(shot_jobs)} midpoint WebP scene frame(s)...[/cyan]")
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                (
                    card,
                    pool.submit(
                        extract_midpoint_screenshot,
                        video_path,
                        out_webp,
                        card.start,
                        card.end,
                        width_px=cfg.media.screenshot_width_px,
                        quality=cfg.media.webp_quality,
                    ),
                )
                for card, out_webp in shot_jobs
            ]
            for card, fut in futs:
                card.screenshot_file = fut.result().name

    if slow_tts_mode is None and cfg.media.slow_tts.enabled:
        slow_tts_mode = infer_settings(episode_id, cfg).slow_tts_mode
    synthesize_slow_audio(approved_doc.cards, media_dir, cfg, mode_override=slow_tts_mode)
    atomic_write_text(approved_path, approved_doc.model_dump_json(indent=2))

    condensed_path: Path | None = None
    if build_condensed:
        condensed_path = output_dir / "condensed.mp3"
        if force or not condensed_path.exists():
            console.print("[cyan]Building condensed dialogue track (output/condensed.mp3)...[/cyan]")
            intervals = [(ln.start, ln.end) for ln in aligned.lines]
            condensed_path = build_condensed_audio(
                audio_source,
                intervals,
                wx_doc.duration_sec,
                condensed_path,
                cfg,
                audio_stream_idx=audio_stream_idx,
            )

    return approved_doc, line_audio_map, condensed_path
