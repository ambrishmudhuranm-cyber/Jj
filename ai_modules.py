import re
import struct


BLOCKLIST = (
    "spam", "scam", "fraud", "hate", "harass", "threat", "illegal",
)


def nlp_analyze(text):
    text = str(text or "")
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    hits = sorted({word for word in words if word in BLOCKLIST})
    unique = set(words)
    return {
        "wordCount": len(words),
        "uniqueWordCount": len(unique),
        "riskHits": hits,
        "riskScore": min(100, len(hits) * 20),
        "sentiment": "negative" if hits else "neutral",
        "languageHint": "latin" if re.search(r"[A-Za-z]", text) else "other",
    }


def png_dimensions(content):
    if len(content) >= 24 and content.startswith(b"\x89PNG\r\n\x1a\n"):
        return struct.unpack(">II", content[16:24])
    return None


def jpeg_dimensions(content):
    if not content.startswith(b"\xff\xd8"):
        return None
    i = 2
    while i + 9 < len(content):
        if content[i] != 0xff:
            i += 1
            continue
        marker = content[i + 1]
        i += 2
        if marker in (0xd8, 0xd9):
            continue
        if i + 2 > len(content):
            return None
        length = struct.unpack(">H", content[i:i + 2])[0]
        if marker in range(0xc0, 0xc4) or marker in range(0xc5, 0xc8) or marker in range(0xc9, 0xcc) or marker in range(0xcd, 0xd0):
            if i + 7 < len(content):
                height, width = struct.unpack(">HH", content[i + 3:i + 7])
                return width, height
        i += length
    return None


def computer_vision_analyze(filename, mime_type, content):
    dimensions = png_dimensions(content) if (mime_type or "").startswith("image/png") else jpeg_dimensions(content) if (mime_type or "").startswith("image/jpeg") else None
    if dimensions:
        width, height = dimensions
        landscape = width >= height
        return {
            "method": "format-and-metadata heuristic",
            "dimensions": {"width": width, "height": height},
            "orientation": "landscape" if landscape else "portrait",
            "estimatedPixels": width * height,
            "safetyStatus": "review-required",
        }
    return {
        "method": "metadata-only heuristic",
        "filename": filename,
        "dimensions": None,
        "orientation": "unknown",
        "safetyStatus": "review-required",
    }
