import os
import qrcode
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas


def generate_qr_image(payload: str, output_dir: str, filename_stem: str) -> str:
    """Generate a PNG QR code for a product serial/lookup URL."""
    qr_dir = os.path.join(output_dir, "qr")
    os.makedirs(qr_dir, exist_ok=True)
    safe_stem = "".join(c for c in filename_stem if c.isalnum() or c in "-_")
    file_path = os.path.join(qr_dir, f"{safe_stem}.png")

    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF")
    img.save(file_path)
    return file_path


def generate_invoice_pdf(sale, product, seller, output_dir: str) -> str:
    """Generate a simulated retail sales invoice PDF linked to exact product serial."""
    inv_dir = os.path.join(output_dir, "invoices")
    os.makedirs(inv_dir, exist_ok=True)
    safe_inv = "".join(c for c in sale.invoice_number if c.isalnum() or c in "-_")
    file_path = os.path.join(inv_dir, f"invoice_{safe_inv}.pdf")

    c = canvas.Canvas(file_path, pagesize=A4)
    width, height = A4

    # Header bar
    c.setFillColor(colors.HexColor("#1D4ED8"))
    c.rect(0, height - 80, width, 80, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, height - 48, "AuthentiLock - Simulated Retail Invoice")
    c.setFont("Helvetica", 10)
    c.drawString(40, height - 66, "Authorized Seller Proof of Sale (Engineering Prototype)")

    c.setFillColor(colors.HexColor("#0F172A"))
    y = height - 120
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y, f"Invoice Number: {sale.invoice_number}")
    c.setFont("Helvetica", 11)
    y -= 22
    c.drawString(40, y, f"Sale Date: {sale.sale_date.strftime('%Y-%m-%d')}")
    y -= 20
    c.drawString(40, y, f"Seller: {seller.business_name} (License: {seller.license_number})")
    y -= 20
    c.drawString(40, y, f"Customer Name: {sale.customer_name_recorded}")
    if sale.customer_email_recorded:
        y -= 20
        c.drawString(40, y, f"Customer Email: {sale.customer_email_recorded}")

    y -= 35
    c.setFillColor(colors.HexColor("#EFF6FF"))
    c.rect(40, y - 95, width - 80, 105, fill=1, stroke=1)
    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont("Helvetica-Bold", 12)
    c.drawString(55, y - 18, "Product Details")
    c.setFont("Helvetica", 11)
    c.drawString(55, y - 40, f"Serial Number: {product.serial_number}")
    c.drawString(55, y - 58, f"Model: {product.product_model.model_name} ({product.product_model.model_code})")
    c.drawString(55, y - 76, f"Manufacturer: {product.manufacturer.company_name}")
    c.drawString(55, y - 94, f"Purchase Amount: {sale.currency} {sale.amount:,.2f}")

    y -= 135
    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(40, y, "Note: Hidden one-time activation secret is sealed inside packaging and is never printed on seller invoices.")
    c.showPage()
    c.save()
    return file_path


def generate_certificate_pdf(certificate, product, owner, warranty, output_dir: str, verify_url: str) -> str:
    """Generate a downloadable PDF Digital Authenticity Certificate."""
    cert_dir = os.path.join(output_dir, "certificates")
    os.makedirs(cert_dir, exist_ok=True)
    safe_num = "".join(c for c in certificate.certificate_number if c.isalnum() or c in "-_")
    file_path = os.path.join(cert_dir, f"cert_{safe_num}.pdf")

    # Generate small QR for certificate validation URL
    qr_path = generate_qr_image(verify_url, output_dir, f"cert_{safe_num}")

    c = canvas.Canvas(file_path, pagesize=A4)
    width, height = A4

    # Border frame
    c.setStrokeColor(colors.HexColor("#1D4ED8"))
    c.setLineWidth(3)
    c.rect(25, 25, width - 50, height - 50, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#1D4ED8"))
    c.rect(25, height - 115, width - 50, 90, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 22)
    c.drawString(50, height - 68, "AuthentiLock Digital Authenticity Certificate")
    c.setFont("Helvetica", 11)
    c.drawString(50, height - 90, f"Certificate ID: {certificate.certificate_number}   |   Status: {certificate.status}")

    c.setFillColor(colors.HexColor("#0F172A"))
    y = height - 160
    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, y, "Verified Product & Registered Ownership Summary")
    c.setFont("Helvetica", 11)
    lines = [
        f"Product Name: {product.product_model.model_name} ({product.product_model.model_code})",
        f"Serial Number: {product.serial_number}",
        f"Manufacturer: {product.manufacturer.company_name}",
        f"Batch Code: {product.batch.batch_code}",
        f"Registered Owner: {owner.full_name} ({owner.email})",
        f"Issued At: {certificate.issued_at.strftime('%Y-%m-%d %H:%M UTC')}",
    ]
    if warranty:
        lines.append(
            f"Warranty Coverage: {warranty.start_date} to {warranty.end_date} ({'Active' if warranty.is_currently_valid else 'Inactive'})"
        )
    for line in lines:
        y -= 26
        c.drawString(50, y, line)

    if os.path.exists(qr_path):
        c.drawImage(qr_path, width - 170, height - 340, width=110, height=110)
        c.setFont("Helvetica", 8)
        c.drawString(width - 170, height - 352, "Scan to verify certificate")

    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(colors.HexColor("#64748B"))
    c.drawString(50, 55, "Verified against AuthentiLock registered records (Software Prototype). Superseded automatically upon ownership transfer.")
    c.showPage()
    c.save()
    return file_path
