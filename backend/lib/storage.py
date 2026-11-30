import os
import secrets
from typing import Optional

from lib.db import db

MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}


def quota_bytes() -> int:
    return int(float(os.environ.get("STORAGE_QUOTA_MB", "300")) * 1024 * 1024)


async def used_bytes() -> int:
    rows = await db.pdf_files.aggregate([{"$group": {"_id": None, "n": {"$sum": "$size"}}}]).to_list(1)
    return int(rows[0]["n"]) if rows else 0


def image_ext(data: bytes) -> Optional[str]:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


async def save_file(data: bytes, ext: str) -> str:
    name = f"{secrets.token_hex(16)}.{ext}"
    await db.pdf_files.insert_one({"name": name, "size": len(data), "data": data})
    return name


async def save_pdf(data: bytes) -> str:
    return await save_file(data, "pdf")


async def read_pdf(name: Optional[str]) -> Optional[bytes]:
    if not name:
        return None
    doc = await db.pdf_files.find_one({"name": name}, {"_id": 0, "data": 1})
    return bytes(doc["data"]) if doc else None


async def delete_file(name: Optional[str]) -> None:
    if name:
        await db.pdf_files.delete_one({"name": name})
