import os
import secrets
import string
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename


def generate_activation_secret(length: int = 12) -> str:
    """Generate a high-entropy one-time activation secret (e.g. XXXX-XXXX-XXXX)."""
    alphabet = string.ascii_uppercase + string.digits
    # Exclude visually ambiguous characters 0/O, 1/I/L
    safe_alphabet = "".join(c for c in alphabet if c not in "0O1IL")
    raw = "".join(secrets.choice(safe_alphabet) for _ in range(length))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}"


def hash_secret(plain_secret: str) -> str:
    normalized = normalize_secret(plain_secret)
    return generate_password_hash(normalized)


def verify_secret(plain_secret: str, secret_hash: str) -> bool:
    if not plain_secret or not secret_hash:
        return False
    return check_password_hash(secret_hash, normalize_secret(plain_secret))


def normalize_secret(secret_str: str) -> str:
    return secret_str.strip().upper().replace(" ", "")


def normalize_serial(serial_str: str) -> str:
    return serial_str.strip().upper().replace(" ", "")


def allowed_file(filename: str, allowed_extensions: set) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_extensions


def save_uploaded_file(file_storage, upload_root: str, subfolder: str, allowed_extensions: set):
    """Validate and safely save an uploaded file inside upload_root/subfolder."""
    if not file_storage or not file_storage.filename:
        return None, "No file selected."
    original_name = file_storage.filename
    if not allowed_file(original_name, allowed_extensions):
        return None, "Unsupported file type. Allowed: PDF, PNG, JPG, JPEG."
    safe_name = secure_filename(original_name)
    if not safe_name:
        return None, "Invalid filename."
    ext = safe_name.rsplit(".", 1)[1].lower()
    unique_name = f"{secrets.token_hex(12)}_{safe_name}"
    target_dir = os.path.abspath(os.path.join(upload_root, subfolder))
    os.makedirs(target_dir, exist_ok=True)
    target_path = os.path.abspath(os.path.join(target_dir, unique_name))
    # Prevent path traversal
    if not target_path.startswith(target_dir + os.sep):
        return None, "Invalid file path."
    file_storage.save(target_path)
    return target_path, None


def mask_email(email: str) -> str:
    if not email or "@" not in email:
        return "Protected Owner"
    local, domain = email.split("@", 1)
    masked_local = local[0] + "***" if len(local) > 1 else "***"
    return f"{masked_local}@{domain}"


def mask_name(name: str) -> str:
    if not name:
        return "Protected Owner"
    parts = name.strip().split()
    return " ".join(p[0] + "***" if len(p) > 1 else p for p in parts)
