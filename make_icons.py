import struct
import zlib
from pathlib import Path


def chunk(stream, kind, data):
    stream.write(struct.pack(">I", len(data)))
    stream.write(kind)
    stream.write(data)
    stream.write(struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))


def png(path, size):
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            dx = x - size / 2
            dy = y - size / 2
            if dx * dx + dy * dy < (size * 0.31) ** 2:
                rows.extend((255, 190, 115))
            else:
                rows.extend((58, 49, 90))
    with path.open("wb") as stream:
        stream.write(b"\x89PNG\r\n\x1a\n")
        chunk(stream, b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        chunk(stream, b"IDAT", zlib.compress(bytes(rows), 9))
        chunk(stream, b"IEND", b"")


icons = Path(__file__).resolve().parent / "icons"
icons.mkdir(exist_ok=True)
png(icons / "icon-192.png", 192)
png(icons / "icon-512.png", 512)
print("Icons created")
