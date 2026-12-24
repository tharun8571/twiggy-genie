"""Crop the 8x6 dish grid image into 46 WebP photos, upload to Cloudinary, and update food-images.json."""

import io
import json
import re
import sys
from pathlib import Path

import cloudinary
import cloudinary.uploader
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings

SOURCE_IMAGE = Path(
    r"C:\Users\Tharun\.gemini\antigravity\brain\c034900b-09c6-493b-a2ee-4ba9a8656123\.user_uploaded\media_1798052224985_b4464509.jpg"
)
MANIFEST_PATH = BACKEND_DIR.parent / "web" / "data" / "food-images.json"

GRID_DISHES = [
    ["Aloo Paratha", "Bhel Puri", "Butter Chicken", "Chettinad Chicken", "Chicken 65", "Chicken Kathi Roll", "Chilli Paneer", "Chocolate Brownie"],
    ["Chole Bhature", "Dal Makhani", "Egg Fried Rice", "Filter Coffee", "Fruit Custard", "Ghee Roast Dosa", "Gulab Jamun", "Hakka Noodles"],
    ["Hyderabadi Chicken Biryani", "Idli Sambar", "Jowar Bhakri Thali", "Kaju Katli", "Masala Chai", "Masala Dosa", "Medu Vada", "Misal Pav"],
    ["Mutton Biryani", "Mysore Masala Dosa", "Onion Uttapam", "Palak Paneer", "Paneer Butter Masala", "Paneer Tikka", "Pani Puri", "Pav Bhaji"],
    ["Peanut Chikki", "Poha", "Rasmalai", "Rava Dosa", "Samosa Chaat", "Schezwan Fried Rice", "Spring Rolls", "Tandoori Chicken"],
    ["Vada Pav", "Veg Biryani", "Veg Manchurian", "Veg Noodles", "Veg Pulao", "Veg Thali"],
]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def main() -> None:
    settings = get_settings()
    cloudinary.config(
        cloud_name=settings.CLOUDINARY_CLOUD_NAME,
        api_key=settings.CLOUDINARY_API_KEY,
        api_secret=settings.CLOUDINARY_API_SECRET,
        secure=True,
    )

    img = Image.open(SOURCE_IMAGE).convert("RGB")
    w, h = img.size
    cell_w = w / 8.0
    cell_h = h / 6.0

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    base_dishes = manifest.setdefault("base_dishes", {})

    uploaded = 0
    for r_idx, row in enumerate(GRID_DISHES):
        for c_idx, dish_name in enumerate(row):
            left = int(c_idx * cell_w + cell_w * 0.03)
            right = int((c_idx + 1) * cell_w - cell_w * 0.03)
            top = int(r_idx * cell_h + cell_h * 0.03)
            # Trim bottom 18% to remove the text label
            bottom = int((r_idx + 1) * cell_h - cell_h * 0.18)

            crop = img.crop((left, top, right, bottom))
            buf = io.BytesIO()
            crop.save(buf, format="WEBP", quality=85, method=6)
            buf.seek(0)

            public_id = f"twiggy-genie/base_dishes/{slugify(dish_name)}"
            res = cloudinary.uploader.upload(
                buf,
                public_id=public_id,
                format="webp",
                overwrite=True,
                unique_filename=False,
            )
            base_dishes[dish_name] = {
                "public_id": res["public_id"],
                "secure_url": res["secure_url"],
                "format": "webp",
            }
            uploaded += 1

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Cropped and uploaded {uploaded} base dishes to Cloudinary as WebP.")


if __name__ == "__main__":
    main()
