"""
Moteur de compression.
Utilise :
  - zlib, lzma (stdlib)
  - zstandard (librairie)
  - algorithmes pure Python (RLE, Huffman, LZ77) pour les autres techniques
"""

import time
import zlib
import lzma
from pathlib import Path
from typing import Tuple, Dict, Any

from .pure_compressors import (
    rle_compress, rle_decompress,
    huffman_compress, huffman_decompress,
    lz77_compress, lz77_decompress,
    TECHNIQUES,
)

try:
    import zstandard as zstd
    HAS_ZSTD = True
except ImportError:
    HAS_ZSTD = False


# Techniques pure Python : (compresseur, décompresseur)
_PURE = {
    "rle": (rle_compress, rle_decompress),
    "huffman": (huffman_compress, huffman_decompress),
    "lz77": (lz77_compress, lz77_decompress),
}


def _pack_pure(original: bytes, compressed: bytes) -> bytes:
    """1er octet : 1 = données compressées, 0 = stockées telles quelles (si la compression agrandirait)."""
    if len(compressed) < len(original):
        return b"\x01" + compressed
    return b"\x00" + original


def _unpack_pure(blob: bytes, decompressor) -> bytes:
    if not blob:
        return b""
    mode, body = blob[0], blob[1:]
    if mode == 0:
        return body
    if mode == 1:
        return decompressor(body)
    raise ValueError("Fichier .bin invalide ou créé par une ancienne version (marqueur inconnu)")


def compress_data(data: bytes, technique: str) -> Tuple[bytes, float]:
    """
    Compresse les données avec la technique demandée.
    Retourne (données_compressées, temps_en_secondes)
    """
    tech = TECHNIQUES.get(technique, "zlib")
    start = time.perf_counter()

    if tech == "zlib":
        compressed = zlib.compress(data, level=9)
    elif tech == "lzma":
        compressed = lzma.compress(data, preset=6)
    elif tech == "zstd":
        if HAS_ZSTD:
            cctx = zstd.ZstdCompressor(level=10)
            compressed = cctx.compress(data)
        else:
            # Fallback si zstandard n'est pas installé
            compressed = _pack_pure(data, lz77_compress(data))
    elif tech in _PURE:
        compressed = _pack_pure(data, _PURE[tech][0](data))
    else:
        compressed = zlib.compress(data)

    elapsed = time.perf_counter() - start
    return compressed, elapsed


def decompress_data(compressed: bytes, technique: str) -> Tuple[bytes, float]:
    """Décompresse et retourne (données, temps)."""
    tech = TECHNIQUES.get(technique, "zlib")
    start = time.perf_counter()

    if tech == "zlib":
        decompressed = zlib.decompress(compressed)
    elif tech == "lzma":
        decompressed = lzma.decompress(compressed)
    elif tech == "zstd":
        if HAS_ZSTD:
            dctx = zstd.ZstdDecompressor()
            decompressed = dctx.decompress(compressed)
        else:
            decompressed = _unpack_pure(compressed, lz77_decompress)
    elif tech in _PURE:
        decompressed = _unpack_pure(compressed, _PURE[tech][1])
    else:
        decompressed = zlib.decompress(compressed)

    elapsed = time.perf_counter() - start
    return decompressed, elapsed


def get_size_info(original: bytes, compressed: bytes) -> Dict[str, Any]:
    orig_size = len(original)
    comp_size = len(compressed)
    ratio = (1 - comp_size / orig_size) * 100 if orig_size > 0 else 0.0
    return {
        "original_size": orig_size,
        "compressed_size": comp_size,
        "ratio_percent": round(ratio, 2),
        "original_size_human": _human_size(orig_size),
        "compressed_size_human": _human_size(comp_size),
    }


def _human_size(num: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if num < 1024:
            return f"{num:.2f} {unit}"
        num /= 1024
    return f"{num:.2f} TB"


def save_bin(data: bytes, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def load_bin(path: Path) -> bytes:
    return path.read_bytes()
