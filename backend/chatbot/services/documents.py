import csv
import hashlib
import io
import zipfile
from pathlib import Path

import openpyxl
import pymupdf
import xlrd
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


def _read_tabular_rows(suffix, data, max_rows):
    """Return (columns, rows_list) from CSV, XLSX, or XLS without pandas."""
    if suffix == ".csv":
        try:
            text = data.decode("utf-8-sig")
            reader = csv.reader(io.StringIO(text))
            all_rows = []
            for idx, row in enumerate(reader):
                all_rows.append(row)
                if idx >= max_rows:
                    break
        except (UnicodeDecodeError, csv.Error) as exc:
            raise ValidationError("The uploaded dataset could not be read.") from exc
    elif suffix == ".xlsx":
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            ws = wb.active
            all_rows = []
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                all_rows.append(list(row))
                if idx >= max_rows:
                    break
            wb.close()
        except Exception as exc:
            raise ValidationError("The uploaded dataset could not be read.") from exc
    else:
        try:
            book = xlrd.open_workbook(file_contents=data)
            sheet = book.sheet_by_index(0)
            limit = min(sheet.nrows, max_rows + 1)
            all_rows = [sheet.row_values(r) for r in range(limit)]
        except (ValueError, OSError, xlrd.biffh.XLRDError) as exc:
            raise ValidationError("The uploaded dataset could not be read.") from exc

    if not all_rows:
        raise ValidationError("The uploaded dataset is empty.")
    columns = [str(col) if col is not None else "" for col in all_rows[0]]
    return columns, all_rows[1:]


def _dataset_text_from_rows(columns, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(columns)
    writer.writerows(rows[:5000])
    return buf.getvalue()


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
        columns, rows = _read_tabular_rows(suffix, data, 5000)
        text = _dataset_text_from_rows(columns, rows)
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
    columns, data_rows = _read_tabular_rows(suffix, data, MAX_DATASET_ROWS + 1)
    if len(data_rows) > MAX_DATASET_ROWS:
        raise ValidationError("Dataset analysis supports up to 100,000 rows.")
    if len(columns) > MAX_DATASET_COLUMNS:
        raise ValidationError("Datasets may have no more than 200 columns.")

    missing_values = dict.fromkeys(columns, 0)
    numeric_counts = dict.fromkeys(columns, 0)
    numeric_sums = dict.fromkeys(columns, 0.0)
    preview = []

    for row_idx, row in enumerate(data_rows):
        padded = list(row) + [None] * max(0, len(columns) - len(row))
        record = {}
        for col_name, cell in zip(columns, padded):
            if cell is None or (isinstance(cell, str) and not cell.strip()):
                missing_values[col_name] += 1
                record[col_name] = ""
            else:
                record[col_name] = cell
                try:
                    num = float(cell)
                    numeric_counts[col_name] += 1
                    numeric_sums[col_name] += num
                except (TypeError, ValueError):
                    pass
        if row_idx < 10:
            preview.append(record)

    numeric_summary = {
        column: {
            "count": numeric_counts[column],
            "sum": numeric_sums[column],
            "average": numeric_sums[column] / numeric_counts[column],
        }
        for column in columns
        if numeric_counts[column]
    }
    rows = len(data_rows)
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
