import os
import re
import shutil
from typing import Optional, Tuple
from PIL import Image
from pypdf import PdfReader

from app.extensions import db
from app.constants import InvoiceMatchStatus
from app.models.commerce import Invoice
from app.repositories.product_repository import ProductRepository
from app.services.audit_service import AuditService


class InvoiceService:
    @staticmethod
    def extract_text_from_file(file_path: str, file_ext: str) -> Tuple[str, str]:
        """Extract text from PDF or image using pypdf/Tesseract with graceful fallback."""
        ext = file_ext.lower().lstrip(".")
        if ext == "pdf":
            try:
                reader = PdfReader(file_path)
                text = "\n".join((page.extract_text() or "") for page in reader.pages)
                return text.strip(), "pypdf" if text.strip() else "manual_fallback"
            except Exception:
                return "", "manual_fallback"
        elif ext in ("png", "jpg", "jpeg"):
            if not shutil.which("tesseract"):
                return "", "manual_fallback"
            try:
                import pytesseract
                img = Image.open(file_path)
                text = pytesseract.image_to_string(img)
                return text.strip(), "tesseract_ocr" if text.strip() else "manual_fallback"
            except Exception:
                # Tesseract binary may be absent on host OS; fall back cleanly
                return "", "manual_fallback"
        return "", "manual_fallback"

    @staticmethod
    def parse_fields_from_text(raw_text: str) -> dict:
        fields = {
            "invoice_number": None,
            "serial_number": None,
            "amount": None,
        }
        if not raw_text:
            return fields
        inv_match = re.search(r"Invoice\s+(?:Number|No|#)\s*[:\-]?\s*([A-Z0-9\-]+)", raw_text, re.I)
        if inv_match:
            fields["invoice_number"] = inv_match.group(1).strip()

        ser_match = re.search(r"(?:Serial\s*(?:Number|No)?\s*[:\-]?\s*|ATL-)[A-Z0-9\-]+", raw_text, re.I)
        if ser_match:
            val = ser_match.group(0)
            if ":" in val:
                val = val.split(":", 1)[1]
            fields["serial_number"] = val.strip().upper()

        amt_match = re.search(r"(?:Amount|Total|USD|\$)\s*[:\-]?\s*([0-9,]+\.\d{2})", raw_text, re.I)
        if amt_match:
            try:
                fields["amount"] = float(amt_match.group(1).replace(",", ""))
            except ValueError:
                pass
        return fields

    @staticmethod
    def process_upload(
        user_id: int,
        file_path: str,
        original_filename: str,
        manual_serial: str = "",
        manual_invoice_number: str = "",
        manual_model: str = "",
        manual_seller: str = "",
        manual_date: str = "",
        manual_amount: Optional[float] = None,
    ) -> Tuple[Optional[Invoice], Optional[str]]:
        ext = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
        raw_text, ocr_method = InvoiceService.extract_text_from_file(file_path, ext)
        parsed = InvoiceService.parse_fields_from_text(raw_text)

        serial_val = (manual_serial or parsed.get("serial_number") or "").strip().upper()
        inv_num = (manual_invoice_number or parsed.get("invoice_number") or "").strip()
        amount_val = manual_amount if manual_amount is not None else parsed.get("amount")

        product = ProductRepository.get_by_serial(serial_val) if serial_val else None
        match_status = InvoiceMatchStatus.INSUFFICIENT_DATA
        notes = []

        if product and product.sale:
            sale = product.sale
            matches = 0
            mismatches = 0

            if inv_num:
                if inv_num.upper() == sale.invoice_number.upper():
                    matches += 1
                    notes.append("Invoice number matches registered sale.")
                else:
                    mismatches += 1
                    notes.append(f"Invoice number mismatch (uploaded '{inv_num}' vs registered '{sale.invoice_number}').")

            if serial_val:
                if serial_val == product.serial_number:
                    matches += 1
                    notes.append("Serial number matches registered product.")
                else:
                    mismatches += 1

            if amount_val is not None:
                if abs(float(amount_val) - float(sale.amount)) < 1.0:
                    matches += 1
                    notes.append("Amount matches sale record.")
                else:
                    mismatches += 1
                    notes.append(f"Amount mismatch (uploaded {amount_val} vs registered {sale.amount}).")

            if mismatches > 0 and (matches == 0 or mismatches > matches):
                match_status = InvoiceMatchStatus.MISMATCH
            elif mismatches > 0 and matches > 0:
                match_status = InvoiceMatchStatus.PARTIAL_MATCH
            elif matches >= 2:
                match_status = InvoiceMatchStatus.MATCH
            elif matches == 1:
                match_status = InvoiceMatchStatus.PARTIAL_MATCH
        else:
            notes.append("No registered sale record found for comparison, or serial not provided.")

        try:
            invoice = Invoice(
                product_id=product.id if product else None,
                uploaded_by_user_id=user_id,
                file_path=file_path,
                original_filename=original_filename,
                file_type=ext,
                extracted_invoice_number=inv_num or None,
                extracted_serial_number=serial_val or None,
                extracted_model=manual_model.strip() if manual_model else None,
                extracted_seller_name=manual_seller.strip() if manual_seller else None,
                extracted_purchase_date=manual_date.strip() if manual_date else None,
                extracted_amount=float(amount_val) if amount_val is not None else None,
                raw_ocr_text=raw_text[:2000] if raw_text else None,
                ocr_method=ocr_method,
                match_status=match_status,
                comparison_notes=" ".join(notes),
            )
            db.session.add(invoice)
            db.session.flush()
            AuditService.log(
                "INVOICE_UPLOADED",
                "Invoice",
                invoice.id,
                user_id,
                {"match_status": match_status, "ocr_method": ocr_method},
            )
            db.session.commit()
            return invoice, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to save invoice analysis: {exc}"
