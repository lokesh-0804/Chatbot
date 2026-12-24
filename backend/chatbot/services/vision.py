from functools import lru_cache

from chatbot.services.gemini import generate_answer


@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR()
    except Exception:
        return None


def extract_ocr_text(image_bytes):
    """Extract printed text from an image using RapidOCR when available."""
    engine = _ocr_engine()
    if engine is None or not image_bytes:
        return ""
    try:
        result, _ = engine(image_bytes)
    except Exception:
        return ""
    if not result:
        return ""
    lines = [entry[1].strip() for entry in result if len(entry) >= 2 and entry[1].strip()]
    return "\n".join(lines)


def analyze_video_file(file_path, question="", interval_seconds=5, max_frames=8):
    """Extract video metadata and sample frames with OpenCV, then summarize via AI vision."""
    try:
        import cv2
    except ImportError as exc:
        raise ValueError(
            "Video frame extraction requires OpenCV (available in full local deployments)."
        ) from exc

    capture = cv2.VideoCapture(str(file_path))
    if not capture.isOpened():
        raise ValueError("Unable to open the uploaded video file.")

    try:
        fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = round(frame_count / fps, 2) if fps > 0 and frame_count > 0 else 0.0

        step = max(1, int((fps or 24.0) * max(1, interval_seconds)))
        if frame_count > 0 and frame_count // step > max_frames:
            step = max(1, frame_count // max_frames)

        sampled_frames = []
        timestamps = []
        index = 0
        while len(sampled_frames) < max_frames:
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = capture.read()
            if not ok:
                break
            ok_encode, buffer = cv2.imencode(
                ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
            )
            if ok_encode:
                sampled_frames.append((buffer.tobytes(), "image/jpeg"))
                timestamps.append(round(index / (fps or 24.0), 1))
            index += step
            if frame_count > 0 and index >= frame_count:
                break
    finally:
        capture.release()

    metadata = {
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "frame_count": frame_count,
        "duration_seconds": duration,
        "sampled_timestamps": timestamps,
    }

    if not sampled_frames:
        raise ValueError("No readable video frames could be extracted.")

    prompt = (
        f"You are analyzing {len(sampled_frames)} sampled frames from a video "
        f"(duration: {duration}s, resolution: {width}x{height}, timestamps: {timestamps}s). "
        "Identify objects, scenes, actions, and any visible text, then provide a clear contextual summary."
    )
    if question and question.strip():
        prompt += f"\n\nUser question: {question.strip()}"

    summary = generate_answer([], prompt, images=sampled_frames[:4])
    return {"metadata": metadata, "summary": summary}
