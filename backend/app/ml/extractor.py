import json
import logging
from typing import List, Dict, Any, Optional
from app.schemas.analysis import MeetingAnalysisExtract, VisualGraph
from app.ml.models import SegmentResult, TopicChunk
from app.ml.llm_provider import get_llm_provider, BaseLLMProvider, GeminiProvider
from app.ml.validator import validate_graph, repair_graph, repair_raw_graph_dict

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are MeetWhisper's Chief Speech Intelligence & Graph Architect.
Your task is to analyze speaker-diarized meeting transcripts and produce comprehensive, highly structured intelligence with exact click-to-verify audio timestamps.

CRITICAL REQUIREMENTS:
1. EXECUTIVE SUMMARY: High-density, professional synthesis of the meeting's objective, main debates, key outcomes, and next milestones.
2. DECISIONS: Explicit or implicit agreements reached. Must include statement, context, speaker, and valid [timestamp_start, timestamp_end] from the transcript.
3. ACTION ITEMS: Specific tasks assigned. Must include task, owner (or 'Unassigned'), deadline (if mentioned, otherwise null), and [timestamp_start, timestamp_end].
4. OPEN QUESTIONS: Unresolved issues, risks, or pending inquiries with raised_by and timestamps.
5. TOPIC SEGMENTS: Logical sections of the meeting with clear titles and summaries.
6. VISUAL GRAPH:
   - For collaborative meetings/debates/reviews: use 'flowchart' with sequential discussion flow, branch points, and decision milestones.
   - For single-speaker lectures/speeches/tutorials: use 'mindmap' with a central topic node branching into subtopics.
   - Every node must have: 'id' (e.g. 'node_1'), 'label' (concise, clear), 'node_type' ('topic'|'decision'|'action'|'question'|'insight'|'milestone'|'root'), 'timestamp_start', 'timestamp_end', and optional 'speaker'.
   - Every edge must have: 'id' (e.g. 'edge_1_2'), 'source', 'target', and optional 'label'.
   - STRICT INTEGRITY: All edge sources and targets MUST exist in the nodes array. No dangling edges or empty labels.

OUTPUT FORMAT: Strictly valid JSON matching the schema with no surrounding Markdown or explanation.
"""


def format_transcript_prompt(
    meeting_title: str,
    segments: List[SegmentResult],
    topic_chunks: List[TopicChunk],
    output_mode: str = "both"
) -> str:
    transcript_text = "\n".join(
        f"[{seg.start_time:.2f}s - {seg.end_time:.2f}s] {seg.speaker}: {seg.text}"
        for seg in segments
    )

    chunks_summary = ""
    if topic_chunks:
        chunks_summary = "\nPRE-COMPUTED TOPIC BOUNDARIES (from acoustic & semantic embeddings):\n" + "\n".join(
            f"- [{tc.start_time:.1f}s - {tc.end_time:.1f}s] {tc.title}: {tc.summary}"
            for tc in topic_chunks
        )

    mode_instruction = ""
    if output_mode == "flowchart":
        mode_instruction = "FOCUS: Generate a comprehensive visual flowchart with granular discussion nodes and directed relationship edges. Executive summary can be concise."
    elif output_mode == "notes":
        mode_instruction = "FOCUS: Generate thorough structured notes, executive summary, explicit decisions, detailed action items with owners and deadlines, and open questions. The graph field can be minimal."
    else:
        mode_instruction = "FOCUS: Generate both thorough structured notes (summary, decisions, actions) and a rich, fully-connected visual flowchart."

    return f"""Meeting Title: {meeting_title}
MODE: {output_mode.upper()}
{mode_instruction}

DIARIZED TRANSCRIPT:
{transcript_text}
{chunks_summary}

Please analyze this transcript and return the complete JSON extraction containing executive_summary, decisions, action_items, open_questions, topic_segments, graph_type, and graph (nodes and edges).
"""


async def extract_video_segments_with_gemini(
    video_path: str,
    mime_type: str,
    meeting_title: str,
    duration_seconds: float,
    provider: Optional[BaseLLMProvider] = None,
) -> List[SegmentResult]:
    """
    Use Gemini multimodal video understanding to extract chronological, timestamped
    descriptions of visual scenes, on-screen text, actions, and any speech when
    audio-only transcription yielded little or no spoken dialogue.
    """
    llm = provider or get_llm_provider()
    if not isinstance(llm, GeminiProvider):
        return []

    dur = max(1.0, float(duration_seconds or 60.0))
    system_prompt = (
        "You are MeetWhisper's Visual Video Analyst. Watch the uploaded video carefully "
        "(visuals, slides, screen recordings, animations, diagrams, text overlays, and any audio) "
        "and produce a chronological timeline of timestamped segments describing everything happening in the video. "
        "Return ONLY valid JSON: {\"segments\": [{\"speaker\": \"Visual Scene\", \"start_time\": 0.0, \"end_time\": 5.0, \"text\": \"...\"}]}"
    )
    prompt = (
        f"Video Title: {meeting_title}\n"
        f"Approximate Duration: {dur:.1f} seconds\n\n"
        "Break down the entire video into 4 to 20 clear, chronological timestamped segments from 0.0s to the end. "
        "Include specific details visible on screen (labels, steps, UI actions, code/diagrams, numbers, or spoken words) "
        "so a summary, flowchart, and Q&A can be generated accurately."
    )

    try:
        raw = await llm.generate_json_from_video(
            video_path=video_path,
            mime_type=mime_type,
            prompt=prompt,
            system_prompt=system_prompt,
        )
    except Exception as e:
        logger.warning("Gemini video scene extraction failed: %s", e)
        return []

    items = raw.get("segments") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return []

    segments: List[SegmentResult] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        start = max(0.0, float(item.get("start_time") or 0.0))
        end = max(start + 0.5, float(item.get("end_time") or (start + 5.0)))
        speaker = str(item.get("speaker") or "Visual Scene").strip() or "Visual Scene"
        segments.append(
            SegmentResult(
                speaker=speaker,
                start_time=round(start, 2),
                end_time=round(end, 2),
                text=text,
                confidence=0.95,
            )
        )
    return segments


async def extract_meeting_intelligence(
    meeting_title: str,
    transcript_segments: List[SegmentResult],
    topic_segments: List[TopicChunk],
    provider: Optional[BaseLLMProvider] = None,
    output_mode: str = "both",
    max_retries: int = 2,
    video_path: Optional[str] = None,
    video_mime_type: Optional[str] = None,
) -> MeetingAnalysisExtract:
    llm = provider or get_llm_provider()
    base_prompt = format_transcript_prompt(meeting_title, transcript_segments, topic_segments, output_mode=output_mode)
    current_prompt = base_prompt

    last_error: Optional[str] = None

    for attempt in range(max_retries + 1):
        try:
            logger.info("Extracting meeting intelligence (attempt %d/%d)...", attempt + 1, max_retries + 1)
            if video_path and isinstance(llm, GeminiProvider):
                try:
                    raw_data = await llm.generate_json_from_video(
                        video_path=video_path,
                        mime_type=video_mime_type or "video/mp4",
                        prompt=current_prompt,
                        system_prompt=SYSTEM_PROMPT,
                    )
                except Exception as video_err:
                    logger.warning(
                        "Gemini direct video intelligence failed (%s); falling back to transcript prompt.",
                        video_err,
                    )
                    raw_data = await llm.generate_json(prompt=current_prompt, system_prompt=SYSTEM_PROMPT)
            else:
                raw_data = await llm.generate_json(prompt=current_prompt, system_prompt=SYSTEM_PROMPT)

            # 1. Pre-sanitize and repair raw graph dict from LLM
            raw_graph = raw_data.get("graph", {})
            repaired_graph_dict, pre_repairs = repair_raw_graph_dict(raw_graph)
            raw_data["graph"] = repaired_graph_dict

            visual_graph = VisualGraph(**repaired_graph_dict)

            # 2. Validate graph integrity
            is_valid, validation_errors = validate_graph(visual_graph)

            if not is_valid:
                logger.warning("Graph validation failed on attempt %d: %s", attempt + 1, validation_errors)
                # Attempt deterministic repair
                repaired_graph, actions = repair_graph(visual_graph)
                repaired_valid, rep_errors = validate_graph(repaired_graph)

                if repaired_valid:
                    logger.info("Graph successfully repaired: %s", actions)
                    raw_data["graph"] = repaired_graph.model_dump()
                else:
                    if attempt < max_retries:
                        current_prompt = (
                            f"{base_prompt}\n\nPREVIOUS GENERATION HAD GRAPH INTEGRITY ERRORS:\n"
                            + "\n".join(f"- {err}" for err in validation_errors)
                            + "\nPlease fix these errors and regenerate the entire JSON strictly adhering to valid node and edge IDs."
                        )
                        continue
                    else:
                        # Fallback to repaired graph even if partially trimmed
                        raw_data["graph"] = repaired_graph.model_dump()

            extract = MeetingAnalysisExtract(**raw_data)
            return extract

        except Exception as e:
            logger.warning("Extraction attempt %d failed: %s", attempt + 1, e)
            last_error = str(e)
            if attempt < max_retries:
                current_prompt = (
                    f"{base_prompt}\n\nPREVIOUS ATTEMPT FAILED WITH ERROR: {str(e)}\n"
                    "Ensure output is strictly valid JSON conforming to the MeetingAnalysisExtract schema."
                )

    # Never silently substitute fake output when a real provider fails
    logger.error("All extraction retries exhausted (%s).", last_error)
    raise RuntimeError(f"AI extraction failed after {max_retries + 1} attempts: {last_error}")
