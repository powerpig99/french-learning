"""Stage 1: Audio/subtitle extraction, pluggable ASR (mlx_local / colab_cli), and chunking."""

from __future__ import annotations

import json
import os
import signal
import subprocess
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from rich.console import Console

from fr_media.config import PipelineConfig
from fr_media.models import (
    ChunkBoundary,
    TranscriptSegment,
    WhisperXDocument,
    WordTimestamp,
)

console = Console()

TEXT_SUBTITLE_CODECS = {"subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text"}
FRENCH_LANG_CODES = {"fr", "fra", "fre", "french", "français", "francais"}


def _run_cmd(cmd: list[str], *, check: bool = True, redact_secrets: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        err = proc.stderr or proc.stdout or f"exit code {proc.returncode}"
        for secret in redact_secrets or []:
            if secret:
                err = err.replace(secret, "***REDACTED***")
        safe_cmd = " ".join(
            "***REDACTED***" if any(s and s in part for s in (redact_secrets or [])) else part
            for part in cmd
        )
        raise RuntimeError(f"Command failed ({proc.returncode}): {safe_cmd}\n{err.strip()}")
    return proc


def probe_media(video_path: Path) -> dict[str, Any]:
    proc = _run_cmd(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]
    )
    return json.loads(proc.stdout)


def has_video_stream(probe_meta: dict[str, Any]) -> bool:
    """Return True if probe metadata contains a real video stream (ignoring attached album art)."""
    for stream in probe_meta.get("streams", []):
        if stream.get("codec_type") != "video":
            continue
        disp = stream.get("disposition") or {}
        if int(disp.get("attached_pic", 0)):
            continue
        return True
    return False


def extract_audio_and_embedded_srt(
    video_path: Path,
    work_dir: Path,
    *,
    start_offset_sec: float = 0.0,
    external_srt: Path | None = None,
    force: bool = False,
) -> tuple[Path, Path | None, float]:
    """Extract 16kHz mono lossless FLAC and (if needed) embedded French text subtitles."""
    work_dir.mkdir(parents=True, exist_ok=True)
    audio_flac = work_dir / "audio_16k.flac"
    meta = probe_media(video_path)
    duration_sec = float(meta.get("format", {}).get("duration", 0.0) or 0.0)

    if force or not audio_flac.exists():
        audio_stream_idx = find_french_audio_stream(meta)
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        if start_offset_sec > 0:
            cmd += ["-ss", f"{start_offset_sec:.3f}"]
        cmd += ["-i", str(video_path)]
        if audio_stream_idx is not None:
            console.print(f"[cyan]Selected French audio stream #0:{audio_stream_idx}[/cyan]")
            cmd += ["-map", f"0:{audio_stream_idx}"]
        cmd += [
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "flac",
            str(audio_flac),
        ]
        _run_cmd(cmd)

    resolved_srt: Path | None = external_srt if (external_srt and external_srt.exists()) else None
    if resolved_srt is None:
        embedded_srt = work_dir / "embedded.fr.srt"
        if embedded_srt.exists() and not force:
            resolved_srt = embedded_srt
        else:
            sub_stream_idx = _find_french_text_subtitle_stream(meta)
            if sub_stream_idx is not None:
                _run_cmd(
                    [
                        "ffmpeg",
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(video_path),
                        "-map",
                        f"0:{sub_stream_idx}",
                        "-c:s",
                        "srt",
                        str(embedded_srt),
                    ]
                )
                resolved_srt = embedded_srt
    return audio_flac, resolved_srt, duration_sec


def find_french_audio_stream(probe_meta: dict[str, Any]) -> int | None:
    """Return stream index of the best French dialogue audio track in multi-audio containers.

    Avoids extracting non-French default dubs (e.g. ITA/ENG default tracks in multi-audio MKVs)
    while demoting audio-description and commentary tracks. Returns None when no French-tagged
    audio stream is present (falling back cleanly to ffmpeg's default audio selection).
    """
    candidates: list[tuple[int, int]] = []
    for stream in probe_meta.get("streams", []):
        if stream.get("codec_type") != "audio":
            continue
        tags = {k.lower(): str(v).lower() for k, v in (stream.get("tags") or {}).items()}
        lang = tags.get("language", "")
        title = tags.get("title", "")
        title_words = set(title.replace("-", " ").replace("_", " ").split())
        is_fr = (
            lang in FRENCH_LANG_CODES
            or "french" in title
            or "français" in title
            or "francais" in title
            or bool(title_words & {"vf", "vff", "vfq"})
        )
        if not is_fr:
            continue
        disp = stream.get("disposition") or {}
        is_ad = (
            int(disp.get("visual_impaired", 0))
            or "audio description" in title
            or "audiodescription" in title
            or "ad" in title_words
        )
        is_comment = int(disp.get("comment", 0)) or "comment" in title
        is_orig = "original" in title or "vo" in title_words
        is_default = int(disp.get("default", 0))
        priority = (
            (100 if is_ad else 0)
            + (50 if is_comment else 0)
            + (0 if is_orig else 5)
            + (0 if is_default else 1)
        )
        candidates.append((priority, int(stream["index"])))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]


def _find_french_text_subtitle_stream(probe_meta: dict[str, Any]) -> int | None:
    """Return stream index of best embedded French text subtitle track (skipping bitmap PGS/VobSub)."""
    candidates: list[tuple[int, int]] = []
    for stream in probe_meta.get("streams", []):
        if stream.get("codec_type") != "subtitle":
            continue
        tags = {k.lower(): str(v).lower() for k, v in (stream.get("tags") or {}).items()}
        lang = tags.get("language", "")
        title = tags.get("title", "")
        is_fr = lang in FRENCH_LANG_CODES or "french" in title or "français" in title or "francais" in title
        if not is_fr:
            continue
        codec = (stream.get("codec_name") or "").lower()
        if codec not in TEXT_SUBTITLE_CODECS:
            console.print(
                f"[yellow]Skipping embedded French subtitle stream #{stream.get('index')} "
                f"(bitmap codec '{codec}'); supply an external .srt if available.[/yellow]"
            )
            continue
        disp = stream.get("disposition") or {}
        forced = int(disp.get("forced", 0)) or ("forced" in title)
        sdh = "sdh" in title or "cc" in title or "malentendant" in title
        # Prefer full dialogue (non-forced, non-SDH) tracks first
        priority = (1 if forced else 0) * 10 + (1 if sdh else 0)
        candidates.append((priority, int(stream["index"])))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][1]


def _find_widest_silence_cut(
    ordered: list[TranscriptSegment],
    target_time: float,
    search_window_sec: float,
    min_cut_time: float = 0.0,
) -> float:
    best_gap = -1.0
    best_dist = float("inf")
    best_cut = target_time
    lo = max(min_cut_time, target_time - search_window_sec)
    hi = target_time + search_window_sec
    for left, right in zip(ordered, ordered[1:]):
        mid = (left.end + right.start) / 2.0
        if lo <= mid <= hi:
            gap = max(0.0, right.start - left.end)
            dist = abs(mid - target_time)
            if gap > best_gap + 1e-6 or (abs(gap - best_gap) <= 1e-6 and dist < best_dist):
                best_gap = gap
                best_dist = dist
                best_cut = mid
    return round(best_cut, 3)


def assign_chunks(
    segments: list[TranscriptSegment],
    duration_sec: float,
    chunk_minutes: int = 10,
    search_window_sec: float = 30.0,
    max_acts: int | None = None,
) -> tuple[list[TranscriptSegment], list[ChunkBoundary]]:
    """
    Assign 1-indexed chunk_idx to each segment, cutting on the widest silence gap near each boundary.
    When `max_acts` is set (>= 1) and the title exceeds `chunk_minutes * max_acts`, act length adapts
    automatically so 90–150m feature films yield <= max_acts balanced acts instead of 12–15 tiny acts.
    """
    if not segments:
        return [], []
    ordered = sorted(segments, key=lambda s: (s.start, s.end))
    base_step = max(60.0, float(chunk_minutes) * 60.0)
    effective_end = max(duration_sec, ordered[-1].end)
    cap_acts = max_acts if (max_acts is not None and max_acts > 0) else None

    if cap_acts == 1 or effective_end <= base_step + search_window_sec:
        for seg in ordered:
            seg.chunk_idx = 1
        return ordered, [
            ChunkBoundary(
                chunk_idx=1,
                start=round(ordered[0].start, 3),
                end=round(effective_end, 3),
                segment_count=len(ordered),
            )
        ]

    cut_points: list[float] = []
    if cap_acts is not None and effective_end > base_step * cap_acts - search_window_sec:
        adaptive_step = effective_end / float(cap_acts)
        prev_cut = 0.0
        for act_i in range(1, cap_acts):
            target = adaptive_step * act_i
            cut = _find_widest_silence_cut(
                ordered, target, search_window_sec, min_cut_time=prev_cut + 1.0
            )
            cut_points.append(cut)
            prev_cut = cut
    else:
        next_target = base_step
        while next_target < effective_end - search_window_sec:
            if cap_acts is not None and len(cut_points) >= cap_acts - 1:
                break
            prev_cut = cut_points[-1] if cut_points else 0.0
            best_cut = _find_widest_silence_cut(
                ordered, next_target, search_window_sec, min_cut_time=prev_cut + 1.0
            )
            cut_points.append(best_cut)
            next_target = best_cut + base_step

    boundaries_times = [0.0, *cut_points, round(effective_end, 3)]
    chunk_counts: dict[int, int] = {i: 0 for i in range(1, len(boundaries_times))}
    for seg in ordered:
        mid = (seg.start + seg.end) / 2.0
        cidx = 1
        for i, cut in enumerate(cut_points, start=1):
            if mid >= cut:
                cidx = i + 1
        seg.chunk_idx = cidx
        chunk_counts[cidx] = chunk_counts.get(cidx, 0) + 1

    raw_chunks = [
        (i, boundaries_times[i - 1], boundaries_times[i], chunk_counts.get(i, 0))
        for i in range(1, len(boundaries_times))
        if chunk_counts.get(i, 0) > 0
    ]
    remap = {old_idx: new_idx for new_idx, (old_idx, _, _, _) in enumerate(raw_chunks, start=1)}
    for seg in ordered:
        seg.chunk_idx = remap[seg.chunk_idx]

    chunks = [
        ChunkBoundary(
            chunk_idx=remap[old_idx],
            start=start_t,
            end=end_t,
            segment_count=cnt,
        )
        for old_idx, start_t, end_t, cnt in raw_chunks
    ]
    return ordered, chunks


def _load_hf_token(cfg: PipelineConfig) -> str | None:
    load_dotenv(cfg.root_dir / ".env", override=False)
    token = os.environ.get("HF_TOKEN", "").strip()
    return token or None


def _maybe_diarize_local(
    audio_path: Path,
    segments: list[TranscriptSegment],
    cfg: PipelineConfig,
    start_offset_sec: float,
) -> bool:
    """Optionally attach speaker IDs via pyannote with automatic MPS -> CPU fallback."""
    mode = cfg.asr.diarize
    if mode is False:
        return False

    hf_token = _load_hf_token(cfg)
    if not hf_token:
        if mode is True:
            console.print("[yellow]asr.diarize=true but HF_TOKEN is not set in .env; continuing without diarization.[/yellow]")
        return False

    try:
        import torch
        from pyannote.audio import Pipeline
    except ImportError:
        if mode is True:
            console.print(
                "[yellow]pyannote.audio is not installed (install optional extra `[diarize]`); "
                "continuing without diarization.[/yellow]"
            )
        return False

    pipeline = Pipeline.from_pretrained("pyannote/speaker-diarization-3.1", use_auth_token=hf_token)
    preferred = cfg.asr.mlx_local.diarize_device
    devices_to_try = [preferred, "cpu"] if preferred != "cpu" else ["cpu"]

    diarization = None
    for dev in devices_to_try:
        try:
            if dev == "mps" and not torch.backends.mps.is_available():
                continue
            pipeline.to(torch.device(dev))
            diarization = pipeline(str(audio_path))
            break
        except Exception as exc:
            console.print(f"[yellow]pyannote on '{dev}' failed ({exc}); falling back to CPU.[/yellow]")

    if diarization is None:
        return False

    turns: list[tuple[float, float, str]] = [
        (turn.start + start_offset_sec, turn.end + start_offset_sec, str(speaker))
        for turn, _, speaker in diarization.itertracks(yield_label=True)
    ]
    for seg in segments:
        best_speaker: str | None = None
        best_overlap = 0.0
        for t_start, t_end, spk in turns:
            overlap = min(seg.end, t_end) - max(seg.start, t_start)
            if overlap > best_overlap:
                best_overlap = overlap
                best_speaker = spk
        if best_speaker is not None:
            seg.speaker = best_speaker
            for w in seg.words:
                w.speaker = best_speaker
    return True


def run_mlx_local(
    episode_id: str,
    audio_path: Path,
    duration_sec: float,
    cfg: PipelineConfig,
    work_dir: Path,
    *,
    start_offset_sec: float = 0.0,
) -> WhisperXDocument:
    """Run local Apple Silicon MLX Whisper transcription (+ optional diarization) into whisperx.json."""
    try:
        import mlx_whisper
    except ImportError as exc:
        raise RuntimeError(
            "mlx-whisper is not installed. Run `uv sync --extra mlx` inside media-track/."
        ) from exc

    console.print(
        f"[cyan]Running mlx-whisper ({cfg.asr.mlx_local.hf_repo}, lang={cfg.asr.language}) on {audio_path.name}...[/cyan]"
    )
    result = mlx_whisper.transcribe(
        str(audio_path),
        path_or_hf_repo=cfg.asr.mlx_local.hf_repo,
        language=cfg.asr.language,
        word_timestamps=True,
        condition_on_previous_text=False,
    )

    segments: list[TranscriptSegment] = []
    seg_counter = 0
    for raw_seg in result.get("segments", []):
        text = (raw_seg.get("text") or "").strip()
        if not text or not any(ch.isalnum() for ch in text):
            continue
        no_speech = raw_seg.get("no_speech_prob")
        avg_lp = raw_seg.get("avg_logprob")
        if no_speech is not None and avg_lp is not None and no_speech > 0.85 and avg_lp < -1.2:
            continue
        seg_counter += 1
        words: list[WordTimestamp] = []
        for w in raw_seg.get("words") or []:
            w_text = (w.get("word") or "").strip()
            if not w_text:
                continue
            words.append(
                WordTimestamp(
                    word=w_text,
                    start=round(float(w["start"]) + start_offset_sec, 3) if w.get("start") is not None else None,
                    end=round(float(w["end"]) + start_offset_sec, 3) if w.get("end") is not None else None,
                    score=float(w["probability"]) if w.get("probability") is not None else None,
                )
            )
        seg_start = round(float(raw_seg.get("start", 0.0)) + start_offset_sec, 3)
        seg_end = round(float(raw_seg.get("end", 0.0)) + start_offset_sec, 3)
        if seg_end <= seg_start:
            continue
        segments.append(
            TranscriptSegment(
                seg_id=f"{episode_id}_s{seg_counter:04d}",
                chunk_idx=1,
                start=seg_start,
                end=seg_end,
                text=text,
                avg_logprob=float(avg_lp) if avg_lp is not None else None,
                no_speech_prob=float(no_speech) if no_speech is not None else None,
                words=words,
            )
        )

    diarized = _maybe_diarize_local(audio_path, segments, cfg, start_offset_sec)
    ordered, chunks = assign_chunks(
        segments, duration_sec, chunk_minutes=cfg.asr.chunk_minutes, max_acts=cfg.asr.max_acts
    )
    doc = WhisperXDocument(
        episode_id=episode_id,
        backend="mlx_local",
        model=cfg.asr.mlx_local.hf_repo,
        language=cfg.asr.language,
        diarized=diarized,
        aligned=any(bool(s.words) for s in ordered),
        duration_sec=round(duration_sec, 3),
        start_offset_sec=start_offset_sec,
        chunks=chunks,
        segments=ordered,
    )
    out_path = work_dir / "whisperx.json"
    out_path.write_text(doc.model_dump_json(indent=2), encoding="utf-8")
    return doc


def run_colab_batch(
    jobs: list[tuple[str, Path, Path, float]],
    cfg: PipelineConfig,
    *,
    gpu_override: str | None = None,
) -> list[WhisperXDocument]:
    """
    Run WhisperX on a single warm Colab GPU session via google-colab-cli.
    Each job tuple is (episode_id, local_audio_flac, local_work_dir, start_offset_sec).
    Always tears down the remote runtime on exit or signal.
    """
    colab_cfg = cfg.asr.colab_cli
    session = colab_cfg.session_name
    gpu = gpu_override or colab_cfg.gpu
    worker_script = cfg.workers_dir / "colab_whisperx.py"
    if not worker_script.exists():
        raise FileNotFoundError(f"Missing Colab worker script: {worker_script}")

    hf_token = _load_hf_token(cfg)
    redact = [hf_token] if hf_token else []
    diarize_flag = "1" if (cfg.asr.diarize is True or (cfg.asr.diarize == "auto" and hf_token)) else "0"

    stopped = False

    def _stop_session() -> None:
        nonlocal stopped
        if stopped:
            return
        stopped = True
        console.print(f"[yellow]Stopping Colab session '{session}'...[/yellow]")
        subprocess.run(["colab", "stop", "-s", session], capture_output=True, text=True)

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _signal_handler(signum: int, _frame: Any) -> None:
        _stop_session()
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    docs: list[WhisperXDocument] = []
    try:
        console.print(f"[cyan]Creating Colab {gpu} session '{session}'...[/cyan]")
        _run_cmd(["colab", "new", "-s", session, "--gpu", gpu])

        if colab_cfg.cache_models_on_drive:
            console.print("[cyan]Mounting Google Drive for persistent HF weight cache...[/cyan]")
            _run_cmd(["colab", "drivemount", "-s", session])

        console.print("[cyan]Installing whisperx on Colab runtime...[/cyan]")
        _run_cmd(["colab", "install", "-s", session, "whisperx"])

        for ep_id, local_flac, work_dir, start_offset in jobs:
            remote_audio = f"/content/{ep_id}_audio_16k.flac"
            remote_json = f"/content/{ep_id}_whisperx.json"
            local_json = work_dir / "whisperx.json"

            console.print(f"[cyan]Uploading {local_flac.name} for {ep_id}...[/cyan]")
            _run_cmd(["colab", "upload", "-s", session, str(local_flac), remote_audio])

            env_args = [
                "--env", f"EPISODE_ID={ep_id}",
                "--env", f"AUDIO_PATH={remote_audio}",
                "--env", f"OUTPUT_JSON={remote_json}",
                "--env", f"WHISPER_MODEL={cfg.asr.model}",
                "--env", f"LANGUAGE={cfg.asr.language}",
                "--env", f"COMPUTE_TYPE={colab_cfg.compute_type}",
                "--env", f"DIARIZE={diarize_flag}",
                "--env", f"START_OFFSET_SEC={start_offset}",
            ]
            if colab_cfg.cache_models_on_drive:
                env_args += [
                    "--env", f"HF_HOME={colab_cfg.drive_cache_dir}",
                    "--env", f"DRIVE_ENV_PATH={colab_cfg.drive_env_path}",
                ]
            if diarize_flag == "1" and hf_token:
                env_args += ["--env", f"HF_TOKEN={hf_token}"]

            console.print(
                f"[cyan]Executing workers/colab_whisperx.py for {ep_id} "
                f"(timeout={colab_cfg.exec_timeout_sec}s)...[/cyan]"
            )
            _run_cmd(
                [
                    "colab",
                    "exec",
                    "-s",
                    session,
                    "--timeout",
                    str(colab_cfg.exec_timeout_sec),
                    *env_args,
                    "-f",
                    str(worker_script),
                ],
                redact_secrets=redact,
            )

            _run_cmd(["colab", "download", "-s", session, remote_json, str(local_json)])
            raw_doc = WhisperXDocument.model_validate_json(local_json.read_text(encoding="utf-8"))
            ordered, chunks = assign_chunks(
                raw_doc.segments,
                raw_doc.duration_sec,
                chunk_minutes=cfg.asr.chunk_minutes,
                max_acts=cfg.asr.max_acts,
            )
            raw_doc.segments = ordered
            raw_doc.chunks = chunks
            local_json.write_text(raw_doc.model_dump_json(indent=2), encoding="utf-8")
            docs.append(raw_doc)
    finally:
        _stop_session()
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)

    return docs
