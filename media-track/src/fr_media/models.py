"""Shared Pydantic contracts for inter-stage JSON and agent_handoff tasks."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Stage 1: Normalized ASR / Alignment / Diarization Contract
# ---------------------------------------------------------------------------


class WordTimestamp(BaseModel):
    word: str
    start: float | None = None
    end: float | None = None
    score: float | None = None
    speaker: str | None = None


class ChunkBoundary(BaseModel):
    chunk_idx: int
    start: float
    end: float
    segment_count: int = 0


class TranscriptSegment(BaseModel):
    seg_id: str
    chunk_idx: int = 1
    start: float
    end: float
    text: str
    speaker: str | None = None
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    words: list[WordTimestamp] = Field(default_factory=list)


class WhisperXDocument(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    backend: Literal["mlx_local", "colab_cli"]
    model: str
    language: str = "fr"
    diarized: bool = False
    aligned: bool = False
    duration_sec: float
    start_offset_sec: float = 0.0
    chunks: list[ChunkBoundary] = Field(default_factory=list)
    segments: list[TranscriptSegment] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 2: Subtitle Sync, Pairing & Spoken-vs-Written Diffing
# ---------------------------------------------------------------------------

DiffType = Literal[
    "clean_match",
    "spoken_reduction",
    "subtitle_compression",
    "asr_error",
    "idiom_swap",
]


class AlignedLine(BaseModel):
    line_id: str
    seg_id: str
    chunk_idx: int
    start: float
    end: float
    speaker: str | None = None
    asr_text: str
    srt_text: str = ""
    similarity: float = 0.0
    diff_type: DiffType = "clean_match"
    adjudicated_verbatim: str
    standard_written: str
    reduction_notes: list[str] = Field(default_factory=list)


class AlignedEpisodeDocument(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    srt_source: str | None = None
    srt_drift_ms: float | None = None
    ffsubsync_applied: bool = False
    lines: list[AlignedLine] = Field(default_factory=list)


class DiffTaskItem(BaseModel):
    line_id: str
    chunk_idx: int
    start: float
    end: float
    speaker: str | None = None
    prev_context: str = ""
    next_context: str = ""
    asr_text: str
    srt_text: str
    similarity: float


class TaskShardRef(BaseModel):
    shard_idx: int
    label: str
    item_count: int
    prompt_file: str
    request_path: str
    response_path: str


class ShardedTaskManifest(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage2_diff", "stage3_mwe"]
    episode_id: str
    total_items: int
    shard_threshold: int
    expected_merged_response_path: str
    shards: list[TaskShardRef] = Field(default_factory=list)


class DiffTaskBatch(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage2_diff"] = "stage2_diff"
    episode_id: str
    shard_idx: int | None = None
    total_shards: int | None = None
    prompt_file: str
    expected_response_path: str
    items: list[DiffTaskItem]


class DiffAdjudicationItem(BaseModel):
    line_id: str
    diff_type: DiffType
    adjudicated_verbatim: str
    standard_written: str
    reduction_notes: list[str] = Field(default_factory=list)


class DiffTaskResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    items: list[DiffAdjudicationItem]


# ---------------------------------------------------------------------------
# Stage 3: Lemmatization, MWE Extraction & Dual-Mode i+1 Scoring
# ---------------------------------------------------------------------------


class MweTaskItem(BaseModel):
    line_id: str
    chunk_idx: int
    adjudicated_verbatim: str
    standard_written: str
    unknown_count: int
    known_ratio: float


class MweTaskBatch(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage3_mwe"] = "stage3_mwe"
    episode_id: str
    mode: Literal["bridge_a1_a2", "strict_i_plus_1"]
    shard_idx: int | None = None
    total_shards: int | None = None
    prompt_file: str
    expected_response_path: str
    items: list[MweTaskItem]


class ExtractedMwe(BaseModel):
    line_id: str
    expression: str
    canonical_mwe: str
    is_spoken_chunk: bool = False
    note: str = ""


class MweTaskResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    items: list[ExtractedMwe] = Field(default_factory=list)


class CardCandidate(BaseModel):
    card_id: str
    line_id: str
    chunk_idx: int
    start: float
    end: float
    speaker: str | None = None
    sentence_verbatim: str
    sentence_standard: str
    target_lemma: str
    target_pos: str
    secondary_unknowns: list[str] = Field(default_factory=list)
    unknown_count: int = 1
    freqlemfilms2: float = 0.0
    ep_count: int = 1
    roi_score: float = 0.0
    is_mwe: bool = False
    has_spoken_reduction: bool = False
    reduction_notes: list[str] = Field(default_factory=list)
    tier: Literal["card_candidate", "guide_only"] = "card_candidate"
    approved: bool = False


class CandidatesDocument(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    mode: Literal["bridge_a1_a2", "strict_i_plus_1"]
    candidates: list[CardCandidate] = Field(default_factory=list)
    guide_only: list[CardCandidate] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 4: Companion Guide, Glosses & Curation
# ---------------------------------------------------------------------------


class GuideTaskCard(BaseModel):
    card_id: str
    line_id: str
    chunk_idx: int = 1
    sentence_verbatim: str
    sentence_standard: str
    target_lemma: str
    target_pos: str
    secondary_unknowns: list[str] = Field(default_factory=list)
    is_mwe: bool = False
    has_spoken_reduction: bool = False
    reduction_notes: list[str] = Field(default_factory=list)


class GuideTaskLine(BaseModel):
    line_id: str
    chunk_idx: int = 1
    start: float
    end: float
    speaker: str | None = None
    adjudicated_verbatim: str
    standard_written: str
    diff_type: DiffType
    reduction_notes: list[str] = Field(default_factory=list)


class GuideFootnoteInput(BaseModel):
    line_id: str
    chunk_idx: int = 1
    sentence_verbatim: str
    target_lemma: str
    target_pos: str


class GuideTaskPayload(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage4_guide"] = "stage4_guide"
    episode_id: str
    chunk_idx: int = 0
    learner_mode: Literal["bridge_a1_a2", "strict_i_plus_1"]
    prompt_file: str
    expected_response_path: str
    lines: list[GuideTaskLine]
    candidates: list[GuideTaskCard]
    guide_only: list[GuideFootnoteInput] = Field(default_factory=list)


class CardEnrichment(BaseModel):
    card_id: str
    sentence_verbatim_html: str
    sentence_translation: str = ""
    target_display: str
    gloss: str
    phonetic_note: str = ""
    voice_gender: Literal["F", "M"] = "F"


class ActSummary(BaseModel):
    chunk_idx: int
    title: str
    summary: str


class GrammarNote(BaseModel):
    title: str
    explanation: str
    example_verbatim: str = ""
    example_standard: str = ""


class GuideFootnote(BaseModel):
    expression: str
    line_id: str = ""
    meaning: str


class GuideTaskResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    chunk_idx: int = 0
    scene_title: str
    scene_summary: str
    act_summaries: list[ActSummary] = Field(default_factory=list)
    card_enrichments: list[CardEnrichment] = Field(default_factory=list)
    grammar_notes: list[GrammarNote] = Field(default_factory=list)
    footnotes: list[GuideFootnote] = Field(default_factory=list)


class GuideActSpan(BaseModel):
    chunk_idx: int
    span: str = ""
    line_count: int = 0
    card_count: int = 0


class GuideOverviewPayload(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage4_guide_overview"] = "stage4_guide_overview"
    episode_id: str
    chunk_idx: int = 0
    learner_mode: Literal["bridge_a1_a2", "strict_i_plus_1"]
    prompt_file: str
    expected_response_path: str
    act_spans: list[GuideActSpan] = Field(default_factory=list)
    lines: list[GuideTaskLine] = Field(default_factory=list)
    guide_only: list[GuideFootnoteInput] = Field(default_factory=list)


class GuideOverviewResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    chunk_idx: int = 0
    scene_title: str
    scene_summary: str
    act_summaries: list[ActSummary] = Field(default_factory=list)
    grammar_notes: list[GrammarNote] = Field(default_factory=list)
    footnotes: list[GuideFootnote] = Field(default_factory=list)


class GuideCardShardItem(GuideTaskCard):
    speaker: str | None = None
    prev_context: str = ""
    next_context: str = ""


class GuideCardShardPayload(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage4_guide_cards"] = "stage4_guide_cards"
    episode_id: str
    chunk_idx: int = 0
    shard_idx: int
    total_shards: int
    learner_mode: Literal["bridge_a1_a2", "strict_i_plus_1"]
    prompt_file: str
    expected_response_path: str
    candidates: list[GuideCardShardItem] = Field(default_factory=list)


class GuideCardShardResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    chunk_idx: int = 0
    shard_idx: int | None = None
    card_enrichments: list[CardEnrichment] = Field(default_factory=list)


class Stage4GuideManifest(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage4_guide"] = "stage4_guide"
    episode_id: str
    chunk_idx: int = 0
    total_cards: int
    shard_threshold: int
    expected_merged_response_path: str
    overview: TaskShardRef
    card_shards: list[TaskShardRef] = Field(default_factory=list)


class ApprovedCard(CardCandidate):
    sentence_verbatim_html: str = ""
    sentence_translation: str = ""
    target_display: str = ""
    gloss: str = ""
    phonetic_note: str = ""
    voice_gender: Literal["F", "M"] = "F"
    source_meta: str = ""
    audio_file: str = ""
    slow_audio_file: str = ""
    screenshot_file: str = ""


class ApprovedCardsDocument(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    chunk_idx: int = 0
    cards: list[ApprovedCard] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 2 (subtitle-free audio): proofreading gate & durable corrections
# ---------------------------------------------------------------------------


class TranscriptCorrection(BaseModel):
    seg_id: str
    line_id: str = ""
    start: float = 0.0
    asr_text: str
    diff_type: DiffType = "asr_error"
    adjudicated_verbatim: str = ""
    standard_written: str = ""
    reduction_notes: list[str] = Field(default_factory=list)
    drop: bool = False
    keep: bool = False  # restore a segment removed by the ASR filters
    origin: Literal["proofread", "hand_edit", "adjudication"] = "proofread"


class TranscriptCorrections(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    reviewed: bool = False
    corrections: list[TranscriptCorrection] = Field(default_factory=list)


class ProofreadLine(BaseModel):
    line_id: str
    chunk_idx: int
    start: float
    end: float
    speaker: str | None = None
    text: str
    suspected_spoken_reduction: bool = False
    avg_logprob: float | None = None


class FilteredSegment(BaseModel):
    line_id: str = ""
    seg_id: str
    start: float
    end: float
    text: str
    reason: str


class ProofreadTask(BaseModel):
    schema_version: str = "1.0"
    stage: Literal["stage2_proofread"] = "stage2_proofread"
    episode_id: str
    prompt_file: str
    expected_response_path: str
    source_media: str = ""
    lines: list[ProofreadLine]
    filtered_segments: list[FilteredSegment] = Field(default_factory=list)


class ProofreadItem(BaseModel):
    line_id: str
    diff_type: DiffType = "asr_error"
    adjudicated_verbatim: str = ""
    standard_written: str = ""
    reduction_notes: list[str] = Field(default_factory=list)
    drop: bool = False  # listing a filtered line_id without drop restores it


class ProofreadResponse(BaseModel):
    schema_version: str = "1.0"
    episode_id: str
    reviewed: bool
    items: list[ProofreadItem] = Field(default_factory=list)
