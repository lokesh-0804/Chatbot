import ast
import base64
import difflib
import hashlib
import io
import json
import math
import operator
import os
import re
import threading
import wave
from pathlib import Path

from django.conf import settings


class AIConfigurationError(Exception):
    pass


class AIServiceError(Exception):
    pass


_USAGE_LOCK = threading.Lock()
_USAGE_STATS = {
    "local": {"tokens": 0, "chunks": 0, "requests": 0, "errors": 0},
    "custom": {"tokens": 0, "chunks": 0, "requests": 0, "errors": 0},
}

LANGUAGE_NAMES = {
    "auto": "Auto-detect",
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "zh": "Chinese",
    "ar": "Arabic",
    "pt": "Portuguese",
    "ko": "Korean",
}


def has_ai_configuration():
    """Local AI engine is always available without external provider keys."""
    return True


def get_usage_stats():
    with _USAGE_LOCK:
        return {k: dict(v) for k, v in _USAGE_STATS.items()}


def reset_usage_stats():
    with _USAGE_LOCK:
        for metrics in _USAGE_STATS.values():
            metrics["tokens"] = 0
            metrics["chunks"] = 0
            metrics["requests"] = 0
            metrics["errors"] = 0


def _record_usage(provider, tokens, chunks):
    with _USAGE_LOCK:
        _USAGE_STATS[provider]["tokens"] += max(0, int(tokens))
        _USAGE_STATS[provider]["chunks"] += max(0, int(chunks))
        _USAGE_STATS[provider]["requests"] += 1


def _estimate_tokens(text):
    return max(1, len(text) // 4) if text else 0


def _count_context_chunks(context):
    if not context or not context.strip():
        return 0
    return len([block for block in context.split("\n\n") if block.strip()])


def choose_embedding_provider(texts):
    return "local"


def _custom_base_url():
    return os.environ.get("CUSTOM_AI_BASE_URL", "").strip().rstrip("/")


def _custom_api_key():
    return os.environ.get("CUSTOM_AI_API_KEY", "").strip()


def _custom_chat(messages, response_format=None):
    import httpx

    base_url = _custom_base_url()
    if not base_url:
        return None
    headers = {"Content-Type": "application/json"}
    api_key = _custom_api_key()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": os.environ.get("CUSTOM_AI_MODEL", "llama3.1"),
        "messages": messages,
        "temperature": 0.2,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    try:
        res = httpx.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60.0,
        )
        res.raise_for_status()
        data = res.json()
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        return content.strip() or None
    except Exception:
        return None


_FAQ_PATH = Path(__file__).resolve().parent.parent / "data" / "faq.json"


def _load_faq_entries():
    if not _FAQ_PATH.is_file():
        return []
    try:
        data = json.loads(_FAQ_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _detect_script_language(text, requested_language="auto"):
    if requested_language and requested_language != "auto":
        return requested_language
    if any("\u0b80" <= ch <= "\u0bff" for ch in text):
        return "ta"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    return "en"


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval_ast(node):
    if isinstance(node, ast.Expression):
        return _safe_eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        left = _safe_eval_ast(node.left)
        right = _safe_eval_ast(node.right)
        return _SAFE_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_safe_eval_ast(node.operand))
    raise ValueError("Unsupported expression")


def _solve_math_question(question):
    q = question.strip()
    q_lower = q.lower()

    # Percentage: e.g. "20% of 150" or "15 percent of 200"
    pct = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+(-?\d+(?:\.\d+)?)",
        q_lower,
    )
    if pct:
        p = float(pct.group(1))
        total = float(pct.group(2))
        result = (p / 100.0) * total
        return (
            f"**Step-by-step Percentage Solution:**\n"
            f"1. Convert percentage to decimal: `{p}% = {p} / 100 = {p / 100}`\n"
            f"2. Multiply by `{total}`: `{p / 100} × {total} = {round(result, 6):g}`\n\n"
            f"**Answer:** `{round(result, 6):g}`"
        )

    # Average: e.g. "average of 10, 20, 30"
    avg = re.search(r"(?:average|mean)\s+of\s+([0-9.,\s-]+)", q_lower)
    if avg:
        nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", avg.group(1))]
        if nums:
            total = sum(nums)
            result = total / len(nums)
            return (
                f"**Step-by-step Average Solution:**\n"
                f"1. Sum the {len(nums)} numbers: `{total:g}`\n"
                f"2. Divide by count ({len(nums)}): `{total:g} / {len(nums)} = {round(result, 6):g}`\n\n"
                f"**Answer:** `{round(result, 6):g}`"
            )

    # Simple linear algebra: e.g. "2x + 4 = 10" or "3x - 6 = 9"
    alg = re.search(
        r"(-?\d*)\s*x\s*([+-]\s*\d+)?\s*=\s*(-?\d+(?:\.\d+)?)",
        q_lower.replace(" ", ""),
    )
    if alg:
        a_str = alg.group(1)
        a = -1.0 if a_str == "-" else (1.0 if a_str in {"", "+"} else float(a_str))
        b = float(alg.group(2)) if alg.group(2) else 0.0
        c = float(alg.group(3))
        if a != 0:
            x_val = (c - b) / a
            return (
                f"**Step-by-step Algebra Solution:**\n"
                f"1. Start with `{a:g}x + ({b:g}) = {c:g}`\n"
                f"2. Isolate `x`: `{a:g}x = {c - b:g}`\n"
                f"3. Divide by `{a:g}`: `x = {round(x_val, 6):g}`\n\n"
                f"**Answer:** `x = {round(x_val, 6):g}`"
            )

    # Unit conversions
    conv = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(km|kilometers?|miles?|kg|g|grams?|c|celsius|f|fahrenheit)\s+(?:to|in)\s+(km|kilometers?|miles?|kg|g|grams?|c|celsius|f|fahrenheit)",
        q_lower,
    )
    if conv:
        val = float(conv.group(1))
        src, dst = conv.group(2), conv.group(3)
        if src.startswith("km") and dst.startswith("mile"):
            res = val * 0.621371
            return f"`{val:g} km` = **`{round(res, 4):g} miles`** (multiply by `0.621371`)."
        if src.startswith("mile") and dst.startswith("km"):
            res = val * 1.60934
            return f"`{val:g} miles` = **`{round(res, 4):g} km`** (multiply by `1.60934`)."
        if src == "kg" and dst.startswith("g"):
            return f"`{val:g} kg` = **`{val * 1000:g} g`** (multiply by `1000`)."
        if src.startswith("g") and dst == "kg":
            return f"`{val:g} g` = **`{val / 1000:g} kg`** (divide by `1000`)."
        if src.startswith("c") and dst.startswith("f"):
            res = (val * 9 / 5) + 32
            return f"`{val:g}°C` = **`{round(res, 2):g}°F`** (`({val:g} × 9/5) + 32`)."
        if src.startswith("f") and dst.startswith("c"):
            res = (val - 32) * 5 / 9
            return f"`{val:g}°F` = **`{round(res, 2):g}°C`** (`({val:g} - 32) × 5/9`)."

    # Arithmetic expression extraction: e.g. "what is 25 * 4 + 10?"
    expr_match = re.search(r"([-+*/().\d\s]{3,})", q)
    if expr_match and any(op in expr_match.group(1) for op in "+-*/"):
        expr = expr_match.group(1).strip()
        try:
            tree = ast.parse(expr, mode="eval")
            val = _safe_eval_ast(tree)
            return f"**Calculation:** `{expr}` = **`{round(val, 6):g}`**"
        except Exception:
            pass
    return None


def _match_faq(question):
    entries = _load_faq_entries()
    if not entries:
        return None
    q_lower = question.strip().lower()
    q_terms = re.findall(r"[a-zA-Z0-9_]{2,}", q_lower)
    q_term_set = set(q_terms)
    best_score = 0.0
    best_entry = None

    for entry in entries:
        eq = (entry.get("question") or "").lower()
        if eq and (eq in q_lower or (q_lower in eq and len(q_lower) >= 6)):
            return entry
        score = 0.0
        for kw in entry.get("keywords") or []:
            kw_l = kw.lower()
            if kw_l in q_lower:
                score += 3.0 if " " in kw_l else 2.0
            else:
                # Fuzzy match for misspelled words (e.g. "pythn" -> "python")
                for kw_word in kw_l.split():
                    if len(kw_word) >= 4 and difflib.get_close_matches(
                        kw_word, q_terms, n=1, cutoff=0.78
                    ):
                        score += 1.6
        eq_terms = [w for w in re.findall(r"[a-zA-Z0-9_]{3,}", eq)]
        score += len(q_term_set & set(eq_terms))
        if score > best_score:
            best_score = score
            best_entry = entry

    if best_score >= 1.6 and best_entry:
        return best_entry
    return None


def _resolve_follow_up(history, question):
    if not history:
        return None
    q_lower = question.strip().lower().rstrip("?!.")
    follow_ups = {
        "why",
        "how",
        "give an example",
        "example",
        "explain more",
        "elaborate",
        "tell me more",
        "more details",
    }
    if q_lower not in follow_ups:
        return None

    last_user = next(
        (text for role, text in reversed(history) if role == "user"), ""
    )
    last_assistant = next(
        (text for role, text in reversed(history) if role != "user"), ""
    )
    faq_entry = _match_faq(last_user) if last_user else None
    if q_lower in {"give an example", "example"} and faq_entry and faq_entry.get("example"):
        return f"**Example:** {faq_entry['example']}"
    if last_assistant:
        return (
            f"Following up on **{last_user or 'our previous topic'}**:\n\n"
            f"{last_assistant}\n\n"
            "If you'd like, ask a more specific question about any part of this!"
        )
    return None


def _local_rag_answer(
    history, question, context="", images=None, language="auto", timezone="UTC"
):
    q_lower = question.strip().lower()
    q_terms = set(re.findall(r"[a-zA-Z0-9_]{3,}", q_lower))

    if images:
        from chatbot.services.vision import extract_ocr_text

        ocr_blocks = []
        for idx, (img_bytes, mime) in enumerate(images, start=1):
            ocr = extract_ocr_text(img_bytes)
            if ocr:
                ocr_blocks.append(f"**Image {idx} OCR text:**\n```\n{ocr}\n```")
            else:
                ocr_blocks.append(
                    f"**Image {idx}** ({mime}, {len(img_bytes)} bytes) received. No printed text was detected via local OCR."
                )
        if not context:
            return "\n\n".join(ocr_blocks)

    if context.strip():
        blocks = [b.strip() for b in context.split("\n\n") if b.strip()]
        scored = []
        for block in blocks:
            b_terms = set(re.findall(r"[a-zA-Z0-9_]{3,}", block.lower()))
            overlap = len(q_terms & b_terms)
            scored.append((overlap, block))
        scored.sort(key=lambda item: item[0], reverse=True)
        top_blocks = [b for _, b in scored[:4]]
        return (
            "Based on the uploaded document excerpts:\n\n"
            + "\n\n".join(top_blocks)
        )

    if q_lower in {"hi", "hello", "hey", "vanakkam", "namaste"}:
        return (
            "Hello! I am **Atlas AI**. You can ask me about general knowledge, "
            "AI & Machine Learning, programming, math, or upload documents, images, and videos."
        )

    detected_lang = _detect_script_language(question, language)
    if detected_lang == "ta":
        if any(w in question for w in ["வணக்கம்", "நலம்", "எப்படி"]):
            return "வணக்கம்! நான் **Atlas AI**. இன்று உங்களுக்கு எவ்வாறு உதவ முடியும்?"
        return (
            "உங்கள் தமிழ் கேள்விக்கு நன்றி! ஆவணங்கள், படங்கள், அல்லது பொது அறிவு, "
            "நிரலாக்கம் (Python, React, Django) மற்றும் கணிதம் பற்றி கேளுங்கள்."
        )
    if detected_lang == "hi":
        if any(w in question for w in ["नमस्ते", "कैसे", "हैलो"]):
            return "नमस्ते! मैं **Atlas AI** हूँ। आज मैं आपकी किस प्रकार सहायता कर सकता हूँ?"
        return (
            "आपके हिंदी प्रश्न के लिए धन्यवाद! आप मुझसे सामान्य ज्ञान, AI/ML, "
            "प्रोग्रामिंग, गणित या अपलोड किए गए दस्तावेज़ों के बारे में पूछ सकते हैं।"
        )

    follow_up_answer = _resolve_follow_up(history, question)
    if follow_up_answer:
        return follow_up_answer

    from chatbot.services.datetime_service import answer_datetime_question

    dt_answer = answer_datetime_question(question, user_timezone=timezone)
    if dt_answer:
        return dt_answer

    math_answer = _solve_math_question(question)
    if math_answer:
        return math_answer

    from chatbot.services.web_search import live_web_search, should_search_web

    if should_search_web(question):
        web_answer = live_web_search(question)
        if web_answer:
            return web_answer

    faq_match = _match_faq(question)
    if faq_match:
        return faq_match["answer"]

    if not context.strip():
        web_answer = live_web_search(question)
        if web_answer:
            return web_answer

    return (
        "I'm not completely sure about that specific question in offline mode because "
        "it isn't in my built-in knowledge base or uploaded documents. "
        "Try rephrasing, uploading a reference file, or connecting an LLM endpoint via `CUSTOM_AI_BASE_URL`."
    )


def generate_answer(
    history,
    question,
    context="",
    images=None,
    language="auto",
    system_prompt="",
    timezone="UTC",
):
    chunk_count = _count_context_chunks(context)
    estimated_tokens = _estimate_tokens(question + context)

    if _custom_base_url():
        messages = []
        if system_prompt or context:
            messages.append(
                {
                    "role": "system",
                    "content": "\n\n".join(p for p in [system_prompt, context] if p),
                }
            )
        for role, text in history:
            messages.append(
                {"role": "user" if role == "user" else "assistant", "content": text}
            )
        if images:
            parts = [{"type": "text", "text": question}]
            for data, mime in images:
                b64 = base64.b64encode(data).decode("ascii")
                parts.append(
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
                )
            messages.append({"role": "user", "content": parts})
        else:
            messages.append({"role": "user", "content": question})
        custom_reply = _custom_chat(messages)
        if custom_reply:
            _record_usage("custom", estimated_tokens, chunk_count)
            return custom_reply

    answer = _local_rag_answer(
        history,
        question,
        context=context,
        images=images,
        language=language,
        timezone=timezone,
    )
    _record_usage("local", estimated_tokens, chunk_count)
    return answer


def stream_answer(
    history,
    question,
    context="",
    images=None,
    language="auto",
    system_prompt="",
    timezone="UTC",
):
    answer = generate_answer(
        history,
        question,
        context=context,
        images=images,
        language=language,
        system_prompt=system_prompt,
        timezone=timezone,
    )
    words = answer.split(" ")
    for idx, word in enumerate(words):
        yield word + (" " if idx < len(words) - 1 else "")


def _local_embed(text, dim=256):
    vec = [0.0] * dim
    tokens = re.findall(r"[a-zA-Z0-9_]+", (text or "").lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:2], "big") % dim
        sign = 1.0 if (digest[2] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed_texts(texts, provider=None, input_type="passage"):
    estimated_tokens = sum(_estimate_tokens(t) for t in texts)
    _record_usage("local", estimated_tokens, len(texts))
    return [_local_embed(text) for text in texts]


def transcribe_audio(data, mime_type):
    if not data:
        raise AIServiceError("No audio data provided.")
    _record_usage("local", max(1, len(data) // 100), 0)
    return "Audio received. Use the browser microphone for live speech-to-text, or configure CUSTOM_AI_BASE_URL for server-side Whisper."


def synthesize_speech(text, voice="Kore"):
    if not text or not text.strip():
        raise AIServiceError("Text is required for speech synthesis.")
    _record_usage("local", _estimate_tokens(text), 0)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 1600)
    return buffer.getvalue()


def analyze_nlp(text):
    lowered = text.lower()
    if any(w in lowered for w in ["schedule", "book", "meeting", "remind"]):
        intent = "schedule"
    elif "?" in text or lowered.startswith(("what", "how", "why", "when", "who", "where")):
        intent = "question"
    elif any(w in lowered for w in ["summarize", "summary", "explain"]):
        intent = "summarize"
    else:
        intent = "statement"

    entities = [
        {"text": match, "type": "PROPER_NOUN"}
        for match in re.findall(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b", text)
    ][:10]
    stopwords = {"the", "and", "for", "with", "that", "this", "from", "have", "what"}
    words = [
        w
        for w in re.findall(r"[a-zA-Z0-9]{3,}", lowered)
        if w not in stopwords
    ]
    keywords = list(dict.fromkeys(words))[:8]

    pos_words = {"good", "great", "excellent", "happy", "love", "thanks", "helpful"}
    neg_words = {"bad", "error", "fail", "broken", "hate", "wrong", "issue"}
    pos_hit = any(w in words for w in pos_words)
    neg_hit = any(w in words for w in neg_words)
    if pos_hit and neg_hit:
        sentiment = "mixed"
    elif pos_hit:
        sentiment = "positive"
    elif neg_hit:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    _record_usage("local", _estimate_tokens(text), 1)
    return {
        "intent": intent,
        "entities": entities,
        "keywords": keywords,
        "sentiment": sentiment,
    }


def translate_text(text, target_language, source_language="auto"):
    target_name = LANGUAGE_NAMES.get(target_language, target_language)
    if _custom_base_url():
        res = _custom_chat(
            [
                {
                    "role": "system",
                    "content": f"Translate the user text into {target_name}. Return only the translation.",
                },
                {"role": "user", "content": text},
            ]
        )
        if res:
            return res
    return f"[{target_name}] {text}"


def vector_store_path():
    return Path(settings.MEDIA_ROOT) / "chroma"
