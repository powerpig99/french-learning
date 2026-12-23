#!/usr/bin/env python3
"""
Self-contained CUDA WhisperX worker executed inside a Colab GPU runtime via:
    colab exec -s <session> --timeout 1800 -f workers/colab_whisperx.py

Configuration is passed exclusively via environment variables (no hardcoded tokens):
    EPISODE_ID       - Episode identifier
    AUDIO_PATH       - Remote path to uploaded 16kHz mono audio_16k.flac
    OUTPUT_JSON      - Remote path where normalized whisperx JSON will be saved
    WHISPER_MODEL    - e.g. large-v3 or large-v3-turbo
    LANGUAGE         - e.g. fr
    COMPUTE_TYPE     - e.g. float16
    DIARIZE          - "1" to run pyannote speaker diarization, "0" otherwise
    START_OFFSET_SEC - Optional float offset already trimmed locally
    HF_HOME          - Optional persistent Google Drive cache path
    DRIVE_ENV_PATH   - Optional private Drive .env containing HF_TOKEN=...
    HF_TOKEN         - Optional token injected via colab exec --env
"""

from __future__ import annotations

import gc
import json
import os
from pathlib import Path


def _load_hf_token() -> str | None:
    token = os.environ.get("HF_TOKEN", "").strip()
    if token:
        return token
    env_path = os.environ.get("DRIVE_ENV_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        for raw_line in Path(env_path).read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "HF_TOKEN":
                return v.strip().strip('"').strip("'")
    return None


def main() -> None:
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        Path(hf_home).mkdir(parents=True, exist_ok=True)
        os.environ["HF_HOME"] = hf_home

    import torch
    import whisperx

    episode_id = os.environ["EPISODE_ID"]
    audio_path = os.environ["AUDIO_PATH"]
    output_json = os.environ["OUTPUT_JSON"]
    model_name = os.environ.get("WHISPER_MODEL", "large-v3")
    language = os.environ.get("LANGUAGE", "fr")
    compute_type = os.environ.get("COMPUTE_TYPE", "float16")
    diarize_flag = os.environ.get("DIARIZE", "0") == "1"
    start_offset = float(os.environ.get("START_OFFSET_SEC", "0.0"))

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu" and compute_type == "float16":
        compute_type = "int8"

    print(f"[colab_whisperx] episode={episode_id} device={device} model={model_name} diarize={diarize_flag}")

    audio = whisperx.load_audio(audio_path)
    duration_sec = round(len(audio) / 16000.0, 3)

    model = whisperx.load_model(model_name, device, compute_type=compute_type, language=language)
    result = model.transcribe(audio, batch_size=16, language=language)
    del model
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()

    aligned = False
    try:
        align_model, metadata = whisperx.load_align_model(language_code=language, device=device)
        result = whisperx.align(
            result["segments"],
            align_model,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
        aligned = True
        del align_model
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()
    except Exception as exc:
        print(f"[colab_whisperx] alignment fallback warning: {exc}")

    diarized = False
    if diarize_flag:
        hf_token = _load_hf_token()
        if hf_token:
            try:
                diarize_model = whisperx.diarize.DiarizationPipeline(
                    use_auth_token=hf_token,
                    device=device,
                )
                diarize_segments = diarize_model(audio)
                result = whisperx.assign_word_speakers(diarize_segments, result)
                diarized = True
            except Exception as exc:
                print(f"[colab_whisperx] diarization skipped due to runtime error: {exc}")
        else:
            print("[colab_whisperx] DIARIZE=1 requested but no HF_TOKEN found; continuing without diarization.")

    segments_out = []
    for idx, seg in enumerate(result.get("segments", []), start=1):
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        words_out = []
        for w in seg.get("words", []) or []:
            w_text = (w.get("word") or "").strip()
            if not w_text:
                continue
            words_out.append(
                {
                    "word": w_text,
                    "start": round(float(w["start"]) + start_offset, 3) if w.get("start") is not None else None,
                    "end": round(float(w["end"]) + start_offset, 3) if w.get("end") is not None else None,
                    "score": float(w["score"]) if w.get("score") is not None else None,
                    "speaker": w.get("speaker"),
                }
            )
        segments_out.append(
            {
                "seg_id": f"{episode_id}_s{idx:04d}",
                "chunk_idx": 1,
                "start": round(float(seg.get("start", 0.0)) + start_offset, 3),
                "end": round(float(seg.get("end", 0.0)) + start_offset, 3),
                "text": text,
                "speaker": seg.get("speaker"),
                "avg_logprob": float(seg["avg_logprob"]) if seg.get("avg_logprob") is not None else None,
                "no_speech_prob": float(seg["no_speech_prob"]) if seg.get("no_speech_prob") is not None else None,
                "words": words_out,
            }
        )

    payload = {
        "schema_version": "1.0",
        "episode_id": episode_id,
        "backend": "colab_cli",
        "model": model_name,
        "language": language,
        "diarized": diarized,
        "aligned": aligned,
        "duration_sec": round(duration_sec + start_offset, 3),
        "start_offset_sec": start_offset,
        "chunks": [],
        "segments": segments_out,
    }
    Path(output_json).parent.mkdir(parents=True, exist_ok=True)
    Path(output_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[colab_whisperx] wrote {len(segments_out)} segments to {output_json}")


if __name__ == "__main__":
    main()
