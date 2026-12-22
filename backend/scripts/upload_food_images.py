"""Download permitted food photos, convert to WebP, and upload to Cloudinary."""

import io
import json
import sys
from pathlib import Path

import cloudinary
import cloudinary.api
import cloudinary.uploader
import httpx
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings

MANIFEST_PATH = BACKEND_DIR.parent / "web" / "data" / "food-images.json"


def convert_to_webp(raw_bytes: bytes, max_width: int = 800, quality: int = 82) -> bytes:
    """Validate image bytes, resize if oversized, and convert to WebP."""
    with Image.open(io.BytesIO(raw_bytes)) as img:
        img = img.convert("RGB")
        if img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="WEBP", quality=quality, method=6)
        return out.getvalue()


def run_pipeline() -> None:
    settings = get_settings()
    if not (settings.CLOUDINARY_CLOUD_NAME and settings.CLOUDINARY_API_KEY and settings.CLOUDINARY_API_SECRET):
        raise SystemExit("Cloudinary credentials missing in backend/.env")

    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    uploaded = 0
    skipped = 0
    failed = 0

    for section in ("categories", "restaurants", "dishes"):
        entries = manifest.get(section, {})
        for key, item in entries.items():
            if item.get("secure_url") and "res.cloudinary.com" in item["secure_url"]:
                skipped += 1
                continue
            src_url = item.get("image") or item.get("source_url")
            if not src_url:
                continue
            public_id = f"twiggy-genie/{section}/{key}"
            try:
                resp = httpx.get(src_url, timeout=20.0, follow_redirects=True)
                resp.raise_for_status()
                webp_bytes = convert_to_webp(resp.content)
                result = cloudinary.uploader.upload(
                    io.BytesIO(webp_bytes),
                    public_id=public_id,
                    format="webp",
                    overwrite=False,
                    unique_filename=False,
                )
                item["public_id"] = result["public_id"]
                item["secure_url"] = result["secure_url"]
                item["format"] = "webp"
                item["upload_status"] = "uploaded"
                uploaded += 1
            except Exception as exc:
                item["upload_status"] = f"failed: {type(exc).__name__}"
                failed += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Cloudinary pipeline complete: uploaded={uploaded}, skipped={skipped}, failed={failed}")


if __name__ == "__main__":
    run_pipeline()
