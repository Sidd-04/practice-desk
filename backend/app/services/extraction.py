import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import fitz  # PyMuPDF
import numpy as np
import pytesseract
from pytesseract import Output

from app.config import get_settings
from app.models import Document

settings = get_settings()
if settings.TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD


@dataclass
class ExtractedPageData:
    page_number: int  # 1-based
    width: float
    height: float
    is_scanned: bool
    ocr_used: bool
    transcription: str
    layout_json: dict[str, Any] = field(default_factory=dict)
    warnings_json: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ExtractionResult:
    page_count: int
    pages: list[ExtractedPageData]
    invoice: dict[str, Any] | None = None


def _parse_number(raw: str | None) -> float | None:
    if raw is None:
        return None
    cleaned = re.sub(r"[^\d.\-]", "", raw.replace(",", ""))
    if not cleaned or cleaned in ("-", ".", "-."):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _preprocess_image_for_ocr(img_bgr: np.ndarray) -> tuple[np.ndarray, int]:
    """
    Detect rotation if possible via Tesseract OSD, rotate upright,
    then grayscale + denoise + adaptive threshold for clean OCR.
    Returns (preprocessed_gray_or_bin, rotation_angle_applied).
    """
    rotation_applied = 0
    try:
        osd = pytesseract.image_to_osd(img_bgr, output_type=Output.DICT)
        rotate_deg = int(osd.get("rotate", 0))
        if rotate_deg == 90:
            img_bgr = cv2.rotate(img_bgr, cv2.ROTATE_90_CLOCKWISE)
            rotation_applied = 90
        elif rotate_deg == 180:
            img_bgr = cv2.rotate(img_bgr, cv2.ROTATE_180)
            rotation_applied = 180
        elif rotate_deg == 270:
            img_bgr = cv2.rotate(img_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
            rotation_applied = 270
    except Exception:
        # OSD can fail on sparse/small images; proceed without rotation
        pass

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray, h=10)
    thresh = cv2.adaptiveThreshold(
        denoised,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )
    return thresh, rotation_applied


def _ocr_image_array(
    img_bgr: np.ndarray, doc_id: str, page_number: int
) -> tuple[str, dict[str, Any], list[dict[str, Any]], float, float]:
    """Run OpenCV preprocessing + Tesseract OCR and return transcription, layout, warnings, w, h."""
    processed, rotation_applied = _preprocess_image_for_ocr(img_bgr)
    h, w = processed.shape[:2]

    data = pytesseract.image_to_data(processed, output_type=Output.DICT)
    lines_map: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    warnings: list[dict[str, Any]] = []

    n_boxes = len(data.get("text", []))
    for i in range(n_boxes):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0

        x, y, bw, bh = (
            int(data["left"][i]),
            int(data["top"][i]),
            int(data["width"][i]),
            int(data["height"][i]),
        )
        bbox = [x, y, x + bw, y + bh]
        key = (
            int(data["block_num"][i]),
            int(data["par_num"][i]),
            int(data["line_num"][i]),
        )
        lines_map.setdefault(key, []).append(
            {"text": text, "conf": conf, "bbox": bbox}
        )

    # Sort lines top-to-bottom, left-to-right
    line_records: list[dict[str, Any]] = []
    for key, words in lines_map.items():
        words.sort(key=lambda item: item["bbox"][0])
        line_text = " ".join(item["text"] for item in words)
        x0 = min(item["bbox"][0] for item in words)
        y0 = min(item["bbox"][1] for item in words)
        x1 = max(item["bbox"][2] for item in words)
        y1 = max(item["bbox"][3] for item in words)
        valid_confs = [item["conf"] for item in words if item["conf"] >= 0]
        avg_conf = sum(valid_confs) / len(valid_confs) if valid_confs else 0.0

        line_records.append(
            {
                "text": line_text,
                "bbox": [x0, y0, x1, y1],
                "avg_conf": round(avg_conf, 2),
            }
        )

        # Flag low-confidence or ambiguous/handwritten-like lines for review
        if avg_conf < 60.0 and len(line_text) >= 2:
            warnings.append(
                {
                    "type": "ambiguous_or_handwritten_region",
                    "severity": "warning",
                    "document_id": doc_id,
                    "page_number": page_number,
                    "bbox": [x0, y0, x1, y1],
                    "text_anchor": line_text[:120],
                    "confidence": round(avg_conf, 2),
                    "message": (
                        f"Low OCR confidence ({avg_conf:.1f}%) on page {page_number}; "
                        "region may be handwritten, smudged, or ambiguous. Verify manually."
                    ),
                }
            )

    line_records.sort(key=lambda r: (round(r["bbox"][1] / 12), r["bbox"][0]))
    transcription = "\n".join(r["text"] for r in line_records)

    if not transcription.strip():
        warnings.append(
            {
                "type": "unreadable_page",
                "severity": "warning",
                "document_id": doc_id,
                "page_number": page_number,
                "bbox": [0, 0, w, h],
                "text_anchor": "",
                "message": f"No legible text detected on page {page_number}.",
            }
        )

    layout = {
        "rotation_applied": rotation_applied,
        "lines": line_records,
        "tables": [],
    }
    return transcription, layout, warnings, float(w), float(h)


def _extract_pdf_page(
    page: fitz.Page, doc_id: str, page_number: int
) -> ExtractedPageData:
    rect = page.rect
    width, height = float(rect.width), float(rect.height)
    raw_text = page.get_text("text") or ""

    # Heuristic: if very little selectable text, treat as scanned and run OCR
    if len(raw_text.strip()) < 30:
        pix = page.get_pixmap(dpi=250)
        img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, pix.n
        )
        if pix.n == 4:
            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGBA2BGR)
        elif pix.n == 3:
            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        else:
            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_GRAY2BGR)

        transcription, layout, warnings, ocr_w, ocr_h = _ocr_image_array(
            img_bgr, doc_id, page_number
        )
        return ExtractedPageData(
            page_number=page_number,
            width=ocr_w,
            height=ocr_h,
            is_scanned=True,
            ocr_used=True,
            transcription=transcription,
            layout_json=layout,
            warnings_json=warnings,
        )

    # Selectable-text PDF: preserve reading order, horizontal row grouping & bounding boxes
    text_dict = page.get_text("dict")
    raw_spans: list[dict[str, Any]] = []
    for block in text_dict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            line_text = "".join(s.get("text", "") for s in spans).strip()
            if not line_text:
                continue
            bbox = [round(float(v), 2) for v in line.get("bbox", [0, 0, 0, 0])]
            raw_spans.append({"text": line_text, "bbox": bbox})

    # Group spans that share the same visual row (within 4pt vertically)
    raw_spans.sort(key=lambda s: (s["bbox"][1], s["bbox"][0]))
    rows_grouped: list[list[dict[str, Any]]] = []
    for sp in raw_spans:
        if rows_grouped and abs(sp["bbox"][1] - rows_grouped[-1][0]["bbox"][1]) <= 4.0:
            rows_grouped[-1].append(sp)
        else:
            rows_grouped.append([sp])

    line_records: list[dict[str, Any]] = []
    for grp in rows_grouped:
        grp.sort(key=lambda s: s["bbox"][0])
        cells = [s["text"] for s in grp]
        joined = " | ".join(cells) if len(cells) > 1 else cells[0]
        x0 = min(s["bbox"][0] for s in grp)
        y0 = min(s["bbox"][1] for s in grp)
        x1 = max(s["bbox"][2] for s in grp)
        y1 = max(s["bbox"][3] for s in grp)
        line_records.append(
            {
                "text": joined,
                "cells": cells,
                "bbox": [x0, y0, x1, y1],
            }
        )

    transcription = "\n".join(r["text"] for r in line_records)

    # Extract tables using PyMuPDF table finder
    tables_out: list[dict[str, Any]] = []
    try:
        tab_finder = page.find_tables()
        for tab in tab_finder.tables:
            extracted_rows = tab.extract() or []
            if extracted_rows:
                tables_out.append(
                    {
                        "bbox": [round(float(v), 2) for v in tab.bbox],
                        "headers": extracted_rows[0] if extracted_rows else [],
                        "rows": extracted_rows[1:] if len(extracted_rows) > 1 else [],
                    }
                )
    except Exception:
        pass

    return ExtractedPageData(
        page_number=page_number,
        width=width,
        height=height,
        is_scanned=False,
        ocr_used=False,
        transcription=transcription,
        layout_json={"lines": line_records, "tables": tables_out},
        warnings_json=[],
    )


def _find_field_with_anchor(
    pages: list[ExtractedPageData],
    doc_id: str,
    patterns: list[str],
) -> dict[str, Any] | None:
    for p in pages:
        for line in p.layout_json.get("lines", []):
            candidates = line.get("cells") or [line["text"]]
            for cell_text in candidates + [line["text"]]:
                for pat in patterns:
                    m = re.search(pat, cell_text, re.IGNORECASE)
                    if m:
                        val = m.group(1).strip()
                        if val:
                            return {
                                "value": val,
                                "document_id": doc_id,
                                "page_number": p.page_number,
                                "bbox": line["bbox"],
                                "text_anchor": line["text"][:160],
                            }
    return None


def _looks_like_invoice(pages: list[ExtractedPageData]) -> bool:
    sample = "\n".join(p.transcription[:2500] for p in pages[:3]).lower()
    keywords = (
        "invoice", "tax invoice", "bill", "credit note",
        "qty", "rate", "unit price", "total", "gstin", "amount", "taxable",
    )
    hits = sum(1 for kw in keywords if kw in sample)
    return hits >= 2


def _parse_invoice_structure(
    pages: list[ExtractedPageData], doc_id: str
) -> dict[str, Any] | None:
    if not _looks_like_invoice(pages):
        return None

    vendor_anchor = _find_field_with_anchor(
        pages,
        doc_id,
        [
            r"(?:legal\s*name|vendor|supplier|seller|from)\s*[:\-]\s*([^|]+)",
        ],
    )
    # Fallback: first prominent non-generic header line on page 1
    if not vendor_anchor and pages:
        for line in pages[0].layout_json.get("lines", [])[:8]:
            t = line["text"].strip()
            if (
                len(t) > 3
                and not re.search(r"^(tax\s*invoice|invoice|bill\s*to|date|gstin)", t, re.I)
            ):
                vendor_anchor = {
                    "value": t,
                    "document_id": doc_id,
                    "page_number": 1,
                    "bbox": line["bbox"],
                    "text_anchor": t[:160],
                }
                break

    inv_num_anchor = _find_field_with_anchor(
        pages,
        doc_id,
        [
            r"(?:document\s*no\.?|invoice\s*(?:no|number|#)|inv\s*(?:no|#)|bill\s*(?:no|#)|credit\s*note\s*(?:no|#))\s*[:\.\-]?\s*([A-Za-z0-9\-\/]{2,})",
        ],
    )
    inv_date_anchor = _find_field_with_anchor(
        pages,
        doc_id,
        [
            r"(?:invoice\s*date|date|dated)\s*[:\-]?\s*(\d{1,4}[\-\/\.]\w{1,9}[\-\/\.]\d{2,4})",
            r"\b(\d{1,2}\s+(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\s+\d{4})\b",
        ],
    )

    full_text = "\n".join(p.transcription for p in pages)
    currency = None
    if "INR" in full_text or "₹" in full_text or "Rs." in full_text or "Rs " in full_text:
        currency = "INR"
    elif "USD" in full_text or "$" in full_text:
        currency = "USD"
    elif "EUR" in full_text or "€" in full_text:
        currency = "EUR"

    # Extract line items from tables first, then regex fallback on aligned lines
    line_items: list[dict[str, Any]] = []
    for p in pages:
        page_had_tbl_rows = False
        for tbl in p.layout_json.get("tables", []):
            headers = [str(h or "").lower().strip() for h in tbl.get("headers", [])]
            has_desc = any("desc" in h or "item" in h or "particular" in h for h in headers)
            has_amt = any("amount" in h or "total" in h or "value" in h for h in headers)
            if not (has_desc or has_amt):
                continue
            for row in tbl.get("rows", []):
                cells = [str(c or "").strip() for c in row]
                if not any(cells):
                    continue
                joined = " ".join(cells)
                if re.search(r"^(sub\s*total|grand\s*total|total|tax|cgst|sgst|igst)\b", joined, re.I):
                    continue
                nums = [_parse_number(c) for c in cells]
                numeric_vals = [n for n in nums if n is not None]
                desc = next((c for c in cells if c and _parse_number(c) is None), joined)
                qty = numeric_vals[0] if len(numeric_vals) >= 3 else None
                unit_price = numeric_vals[1] if len(numeric_vals) >= 3 else None
                amount = numeric_vals[-1] if numeric_vals else None
                if desc and amount is not None:
                    page_had_tbl_rows = True
                    line_items.append(
                        {
                            "description": desc,
                            "quantity": qty,
                            "unit_price": unit_price,
                            "amount": amount,
                            "document_id": doc_id,
                            "page_number": p.page_number,
                            "bbox": tbl.get("bbox"),
                            "text_anchor": joined[:160],
                        }
                    )

        # Fallback: line-by-line or multi-cell row pattern when no bordered table rows found
        if not page_had_tbl_rows:
            for line in p.layout_json.get("lines", []):
                t = line["text"].strip()
                if re.search(r"\b(sub\s*total|grand\s*total|net\s*taxable|amount\s*due|cgst|sgst|igst|invoice)\b", t, re.I):
                    continue
                cells = line.get("cells") or []
                # Multi-cell borderless table row (e.g. SKU | Description | HSN | Qty UOM | Rate | GST% | Amount)
                if len(cells) >= 4:
                    last_amt = _parse_number(cells[-1])
                    if last_amt is not None and not cells[-1].strip().endswith("%"):
                        # Find quantity (e.g. "45 KG" or "10") and unit price
                        qty_val = None
                        rate_val = None
                        desc_parts = []
                        for c in cells[:-1]:
                            c_str = c.strip()
                            if c_str.endswith("%"):
                                continue
                            m_qty = re.match(r"^(\d+(?:\.\d+)?)\s*(?:KG|EA|M|PCS|NOS|BOX|LTR|UNITS?)?$", c_str, re.I)
                            if m_qty and qty_val is None and not re.match(r"^\d{4,8}$", c_str):
                                qty_val = _parse_number(m_qty.group(1))
                                continue
                            num_c = _parse_number(c_str)
                            if num_c is not None and "." in c_str and rate_val is None:
                                rate_val = num_c
                                continue
                            if not re.match(r"^\d{4,8}$", c_str):  # skip HSN-like pure integer codes
                                desc_parts.append(c_str)
                        desc_str = " - ".join(desc_parts) if desc_parts else cells[0]
                        line_items.append(
                            {
                                "description": desc_str,
                                "quantity": qty_val,
                                "unit_price": rate_val,
                                "amount": last_amt,
                                "document_id": doc_id,
                                "page_number": p.page_number,
                                "bbox": line["bbox"],
                                "text_anchor": t[:160],
                            }
                        )
                        continue

                # Single-line space-separated fallback: description ... qty  unit_price  amount
                m3 = re.match(
                    r"^(.+?)\s+(\d+(?:\.\d+)?)\s+(?:₹|Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d+)?)\s+(?:₹|Rs\.?|INR|\$)?\s*([\d,]+(?:\.\d+)?)$",
                    t,
                )
                if m3:
                    line_items.append(
                        {
                            "description": m3.group(1).strip(),
                            "quantity": _parse_number(m3.group(2)),
                            "unit_price": _parse_number(m3.group(3)),
                            "amount": _parse_number(m3.group(4)),
                            "document_id": doc_id,
                            "page_number": p.page_number,
                            "bbox": line["bbox"],
                            "text_anchor": t[:160],
                        }
                    )

    total_anchor = _find_field_with_anchor(
        pages,
        doc_id,
        [
            r"(?:grand\s*total|invoice\s*total|total\s*amount|amount\s*due(?:\s*as\s*printed)?|net\s*payable|total)\s*(?:[:\-\|]\s*)?(?:₹|Rs\.?|INR|\$|EUR)?\s*([\d,]+(?:\.\d+)?)",
        ],
    )
    displayed_total = _parse_number(total_anchor["value"]) if total_anchor else None

    line_amounts = [item["amount"] for item in line_items if item.get("amount") is not None]
    computed_line_sum = round(sum(line_amounts), 2) if line_amounts else None

    warnings: list[dict[str, Any]] = []
    total_mismatch = False
    if displayed_total is not None and computed_line_sum is not None:
        diff = round(abs(displayed_total - computed_line_sum), 2)
        if diff > 1.0:
            total_mismatch = True
            warnings.append(
                {
                    "type": "total_mismatch",
                    "severity": "warning",
                    "document_id": doc_id,
                    "page_number": total_anchor["page_number"] if total_anchor else 1,
                    "bbox": total_anchor["bbox"] if total_anchor else None,
                    "text_anchor": total_anchor["text_anchor"] if total_anchor else "",
                    "displayed_total": displayed_total,
                    "computed_line_sum": computed_line_sum,
                    "difference": diff,
                    "message": (
                        f"Invoice displayed total ({displayed_total}) differs from sum of "
                        f"extracted line items ({computed_line_sum}) by {diff}."
                    ),
                }
            )

    return {
        "vendor_name": vendor_anchor["value"] if vendor_anchor else None,
        "vendor_source": vendor_anchor,
        "invoice_number": inv_num_anchor["value"] if inv_num_anchor else None,
        "invoice_number_source": inv_num_anchor,
        "invoice_date": inv_date_anchor["value"] if inv_date_anchor else None,
        "invoice_date_source": inv_date_anchor,
        "currency": currency,
        "line_items": line_items,
        "displayed_total": displayed_total,
        "displayed_total_source": total_anchor,
        "computed_line_sum": computed_line_sum,
        "total_mismatch": total_mismatch,
        "warnings": warnings,
    }


def extract_document_pipeline(doc: Document) -> ExtractionResult:
    """
    Generic extraction pipeline supporting selectable-text PDFs,
    scanned PDFs, PNG, and JPEG images.
    """
    file_path = Path(doc.storage_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Stored file missing: {doc.storage_path}")

    doc_id = str(doc.id)
    pages: list[ExtractedPageData] = []

    if doc.content_type == "application/pdf":
        try:
            pdf = fitz.open(str(file_path))
        except Exception as exc:
            raise ValueError(f"Corrupted or unreadable PDF: {exc}") from exc

        if pdf.page_count == 0:
            raise ValueError("PDF contains 0 pages")

        try:
            for idx in range(pdf.page_count):
                page_data = _extract_pdf_page(pdf[idx], doc_id, idx + 1)
                pages.append(page_data)
        finally:
            pdf.close()

    elif doc.content_type in ("image/png", "image/jpeg"):
        raw = np.fromfile(str(file_path), dtype=np.uint8)
        img_bgr = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if img_bgr is None:
            raise ValueError("Corrupted or unreadable image file")
        transcription, layout, warnings, w, h = _ocr_image_array(img_bgr, doc_id, 1)
        pages.append(
            ExtractedPageData(
                page_number=1,
                width=w,
                height=h,
                is_scanned=True,
                ocr_used=True,
                transcription=transcription,
                layout_json=layout,
                warnings_json=warnings,
            )
        )
    else:
        raise ValueError(f"Unsupported content type: {doc.content_type}")

    invoice_data = _parse_invoice_structure(pages, doc_id)
    return ExtractionResult(page_count=len(pages), pages=pages, invoice=invoice_data)
