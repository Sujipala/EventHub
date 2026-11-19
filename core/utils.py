"""Shared helpers: image validation/optimisation and small utilities."""
import io
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def process_image(upload, max_side: int = 1600, quality: int = 85):
    """
    Validate an uploaded image and return a re-encoded, size-limited JPEG.

    * rejects files larger than MAX_IMAGE_UPLOAD_SIZE
    * verifies the file is a real JPEG/PNG/WEBP (not just a renamed file)
    * applies EXIF orientation, strips metadata and downsizes huge images
    * gives the file a random name so user-supplied filenames are never used
    """
    if upload.size > settings.MAX_IMAGE_UPLOAD_SIZE:
        limit_mb = settings.MAX_IMAGE_UPLOAD_SIZE // (1024 * 1024)
        raise ValidationError(f"Image is too large. Maximum size is {limit_mb} MB.")
    try:
        upload.seek(0)
        probe = Image.open(upload)
        probe.verify()  # integrity check
        upload.seek(0)
        img = Image.open(upload)
        if img.format not in ALLOWED_FORMATS:
            raise ValidationError("Unsupported image type. Use JPEG, PNG or WEBP.")
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError("Upload a valid image file (JPEG, PNG or WEBP).")

    if img.mode not in ("RGB",):
        background = Image.new("RGB", img.size, (255, 255, 255))
        rgba = img.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        img = background
    img.thumbnail((max_side, max_side), Image.LANCZOS)

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=quality, optimize=True)
    return ContentFile(buffer.getvalue(), name=f"{uuid.uuid4().hex}.jpg")
