import hashlib
import io
import zipfile
from pathlib import Path

import pandas as pd
import pymupdf
import xlrd.biffh
from docx import Document as WordDocument
from docx.opc.exceptions import PackageNotFoundError
from PIL import Image, UnidentifiedImageError
from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError

from chatbot.models import Document

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_EXTRACTED_CHARACTERS = 2_000_000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DATASET_ROWS = 100_000
MAX_DATASET_COLUMNS = 200
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".avi", ".mkv"}
DOCUMENT_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".json", ".csv", ".xlsx", ".xls"}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | DOCUMENT_EXTENSIONS


def _validate_upload(name, data):
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValidationError("Unsupported file type.")
    max_bytes = MAX_VIDEO_BYTES if suffix in VIDEO_EXTENSIONS else MAX_UPLOAD_BYTES
    if not data or len(data) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"Files must be between 1 byte and {limit_mb} MB.")

    if suffix in VIDEO_EXTENSIONS:
        mime_map = {
            ".mp4": "video/mp4",
            ".webm": "video/webm",
            ".mov": "video/quicktime",
            ".avi": "video/x-msvideo",
            ".mkv": "video/x-matroska",
        }
        return Document.Kind.VIDEO, mime_map[suffix]

    if suffix in IMAGE_EXTENSIONS:
        try:
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
                image_format = image.format
                image_size = image.size
        except (
            UnidentifiedImageError,
            OSError,
            Image.DecompressionBombError,
        ) as exc:
            raise ValidationError("The uploaded image is invalid.") from exc
        if image_size[0] * image_size[1] > 20_000_000:
            raise ValidationError("Images must contain no more than 20 megapixels.")
        expected = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
        if image_format != expected[suffix]:
            raise ValidationError("The image content does not match its file extension.")
        return Document.Kind.IMAGE, f"image/{'jpeg' if image_format == 'JPEG' else image_format.lower()}"

    if suffix == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise ValidationError("The uploaded file is not a valid PDF.")
        return Document.Kind.DOCUMENT, "application/pdf"
    if suffix in {".docx", ".xlsx"}:
        required_part = (
            "word/document.xml" if suffix == ".docx" else "xl/workbook.xml"
        )
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if required_part not in archive.namelist():
                    raise ValidationError("The uploaded Office file is invalid.")
                members = archive.infolist()
                if (
                    len(members) > 5000
                    or sum(member.file_size for member in members)
                    > MAX_ARCHIVE_UNCOMPRESSED_BYTES
                ):
                    raise ValidationError("The Office file expands beyond the size limit.")
        except zipfile.BadZipFile as exc:
            raise ValidationError("The uploaded Office file is invalid.") from exc
        mime_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            if suffix == ".docx"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        return Document.Kind.DOCUMENT, mime_type
    if suffix == ".xls":
        if not data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise ValidationError("The uploaded file is not a valid XLS workbook.")
        return Document.Kind.DOCUMENT, "application/vnd.ms-excel"
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("Text and CSV files must use UTF-8 encoding.") from exc
    return Document.Kind.DOCUMENT, "text/csv" if suffix == ".csv" else "text/plain"


def _dataset_text(frame):
    return frame.head(5000).to_csv(index=False)


def _preview_records(frame):
    preview = []
    for row in frame.head(10).fillna("").to_dict(orient="records"):
        preview.append(
            {
                str(key): value.item() if hasattr(value, "item") else value
                for key, value in row.items()
            }
        )
    return preview


def _extract_text(name, data):
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        from chatbot.services.vision import extract_ocr_text

        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if len(pdf) > 500:
                    raise ValidationError("PDF files must contain no more than 500 pages.")
                pages_text = []
                for index, page in enumerate(pdf):
                    page_text = (page.get_text() or "").strip()
                    if len(page_text) < 30:
                        # Fallback to OCR for scanned or image-based PDF pages.
                        pix = page.get_pixmap(dpi=150)
                        ocr_text = extract_ocr_text(pix.tobytes("png"))
                        if ocr_text:
                            page_text = ocr_text
                    pages_text.append(f"[Page {index + 1}]\n{page_text}")
                text = "\n\n".join(pages_text)
        except pymupdf.FileDataError as exc:
            raise ValidationError("The uploaded PDF could not be read.") from exc
        if len(text) > MAX_EXTRACTED_CHARACTERS:
            raise ValidationError("Extracted document text exceeds 2 million characters.")
        return text
    if suffix == ".docx":
        try:
            doc = WordDocument(io.BytesIO(data))
        except (PackageNotFoundError, KeyError, ValueError) as exc:
            raise ValidationError("The uploaded DOCX could not be read.") from exc
        paragraphs = [paragraph.text for paragraph in doc.paragraphs if paragraph.text]
        for table in doc.tables:
            paragraphs.extend(
                " | ".join(cell.text for cell in row.cells) for row in table.rows
            )
        text = "\n".join(paragraphs)
        if len(text) > MAX_EXTRACTED_CHARACTERS:
            raise ValidationError("Extracted document text exceeds 2 million characters.")
        return text
    if suffix in {".csv", ".xlsx", ".xls"}:
        try:
            if suffix == ".csv":
                frame = pd.read_csv(io.BytesIO(data), nrows=5000)
            else:
                frame = pd.read_excel(io.BytesIO(data), nrows=5000)
        except (
            pd.errors.ParserError,
            pd.errors.EmptyDataError,
            ValueError,
            OSError,
            xlrd.biffh.XLRDError,
        ) as exc:
            raise ValidationError("The uploaded dataset could not be read.") from exc
        text = _dataset_text(frame)
        if len(text) > MAX_EXTRACTED_CHARACTERS:
            raise ValidationError(
                "Dataset preview text exceeds 2 million characters; analyze it in smaller files."
            )
        return text
    if suffix in {".txt", ".md", ".json"}:
        text = data.decode("utf-8-sig")
        if len(text) > MAX_EXTRACTED_CHARACTERS:
            raise ValidationError("Extracted document text exceeds 2 million characters.")
        return text
    if suffix in IMAGE_EXTENSIONS:
        from chatbot.services.vision import extract_ocr_text

        return extract_ocr_text(data)[:MAX_EXTRACTED_CHARACTERS]
    return ""


def save_upload(owner, uploaded_file, conversation=None, user=None):
    suffix = Path(uploaded_file.name).suffix.lower()
    max_bytes = MAX_VIDEO_BYTES if suffix in VIDEO_EXTENSIONS else MAX_UPLOAD_BYTES
    if uploaded_file.size > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValidationError(f"Files must be no larger than {limit_mb} MB.")
    data = uploaded_file.read(max_bytes + 1)
    name = Path(uploaded_file.name).name
    kind, content_type = _validate_upload(name, data)
    digest = hashlib.sha256(data).hexdigest()

    if user is not None:
        existing = Document.objects.filter(user=user, sha256=digest)
    else:
        existing = Document.objects.filter(owner=owner, sha256=digest)
    if conversation:
        existing = existing.filter(conversation=conversation)
    else:
        existing = existing.filter(conversation__isnull=True)
    if duplicate := existing.first():
        return duplicate, False

    extracted_text = _extract_text(name, data)
    document = Document(
        owner=owner,
        user=user,
        conversation=conversation,
        original_name=name[:255],
        sha256=digest,
        content_type=content_type,
        kind=kind,
        size=len(data),
        extracted_text=extracted_text,
    )
    document.file.save(name[:255], ContentFile(data), save=False)
    document.save()
    return document, True


def analyze_dataset(document):
    if document.analysis_cache is not None:
        return document.analysis_cache
    suffix = Path(document.original_name).suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise ValidationError("Dataset analysis is available for CSV and Excel files.")
    with document.file.open("rb") as source:
        data = source.read(MAX_UPLOAD_BYTES + 1)
    if suffix == ".csv":
        rows = 0
        columns = None
        column_keys = None
        preview = []
        missing_values = {}
        numeric_counts = {}
        numeric_sums = {}
        try:
            chunks = pd.read_csv(io.BytesIO(data), chunksize=5000, low_memory=False)
            for frame in chunks:
                if columns is None:
                    column_keys = list(frame.columns)
                    columns = [str(column) for column in column_keys]
                    if len(columns) > MAX_DATASET_COLUMNS:
                        raise ValidationError("Datasets may have no more than 200 columns.")
                    missing_values = dict.fromkeys(columns, 0)
                    numeric_counts = dict.fromkeys(columns, 0)
                    numeric_sums = dict.fromkeys(columns, 0.0)
                rows += len(frame)
                if rows > MAX_DATASET_ROWS:
                    raise ValidationError("CSV analysis supports up to 100,000 rows.")
                missing = frame.isna().sum()
                for name, column in zip(columns, column_keys):
                    missing_values[name] += int(missing[column])
                    numeric = pd.to_numeric(frame[column], errors="coerce")
                    numeric_counts[name] += int(numeric.count())
                    numeric_sums[name] += float(numeric.sum())
                if len(preview) < 10:
                    preview.extend(_preview_records(frame.head(10 - len(preview))))
        except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
            raise ValidationError("The uploaded CSV could not be analyzed.") from exc
        columns = columns or []
        numeric_summary = {
            column: {
                "count": numeric_counts[column],
                "sum": numeric_sums[column],
                "average": numeric_sums[column] / numeric_counts[column]
                if numeric_counts[column]
                else None,
            }
            for column in columns
            if numeric_counts[column]
        }
    else:
        try:
            frame = pd.read_excel(io.BytesIO(data), nrows=MAX_DATASET_ROWS + 1)
        except (ValueError, OSError, xlrd.biffh.XLRDError) as exc:
            raise ValidationError("The uploaded Excel file could not be analyzed.") from exc
        if frame.shape[0] > MAX_DATASET_ROWS:
            raise ValidationError("Excel analysis supports up to 100,000 rows.")
        if frame.shape[1] > MAX_DATASET_COLUMNS:
            raise ValidationError("Datasets may have no more than 200 columns.")
        column_keys = list(frame.columns)
        columns = [str(column) for column in column_keys]
        missing_values = {
            name: int(frame[column].isna().sum())
            for name, column in zip(columns, column_keys)
        }
        numeric_summary = {}
        for name, column in zip(columns, column_keys):
            numeric = pd.to_numeric(frame[column], errors="coerce")
            count = int(numeric.count())
            if count:
                total = float(numeric.sum())
                numeric_summary[name] = {
                    "count": count,
                    "sum": total,
                    "average": total / count,
                }
        rows = len(frame)
        preview = _preview_records(frame)
    result = {
        "rows": rows,
        "columns": len(columns),
        "column_names": columns,
        "preview": preview,
        "missing_values": missing_values,
        "numeric_summary": numeric_summary,
    }
    document.analysis_cache = result
    document.save(update_fields=["analysis_cache"])
    return result
