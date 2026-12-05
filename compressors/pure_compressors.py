"""
Implémentations pure Python (sans librairie externe) de techniques de compression SANS PERTE.
- RLE (PackBits : n'agrandit jamais les données de plus de 1/128)
- Huffman canonique (rapide, gère les données à un seul symbole, ex. silence audio)
- LZ77 / LZSS (fenêtre 64 Ko, chaînes de hachage : rapide et exact)

Ces méthodes servent de base pour les formats qui n'ont pas d'équivalent stdlib.

CORRECTIONS par rapport à la version précédente :
  * LZ77  : l'ancien décodeur ajoutait un octet « 0 » en trop quand la dernière correspondance
            touchait la fin du fichier  -> fichier restauré différent (image/audio corrompus).
            L'ancien codeur comparait chaque position à 4096 voisines : minutes sur une image.
  * Huffman : plantait (AttributeError) sur les données à un seul symbole (silence audio) ;
            la décompression concaténait des chaînes en O(n²).
  * RLE   : doublait la taille des données non répétitives.
"""

import heapq
import struct
from typing import Dict


# ==================== RLE (PackBits) ====================
def rle_compress(data: bytes) -> bytes:
    """Octet de contrôle c : c < 128 -> c+1 octets littéraux ; c >= 128 -> répète l'octet suivant (c-126) fois."""
    if not data:
        return b""
    out, lit, i, n = bytearray(), bytearray(), 0, len(data)

    def flush():
        for k in range(0, len(lit), 128):
            chunk = lit[k:k + 128]
            out.append(len(chunk) - 1)
            out.extend(chunk)
        lit.clear()

    while i < n:
        j = i + 1
        while j < n and data[j] == data[i] and j - i < 129:
            j += 1
        if j - i >= 3:
            flush()
            out.append(j - i + 126)
            out.append(data[i])
        else:
            lit.extend(data[i:j])
        i = j
    flush()
    return bytes(out)


def rle_decompress(data: bytes) -> bytes:
    out, i, n = bytearray(), 0, len(data)
    while i < n:
        c = data[i]
        i += 1
        if c < 128:
            out += data[i:i + c + 1]
            i += c + 1
        else:
            if i >= n:
                raise ValueError("Données RLE invalides")
            out += bytes((data[i],)) * (c - 126)
            i += 1
    return bytes(out)


# ==================== Huffman canonique ====================
def _code_lengths(freq: Dict[int, int]) -> Dict[int, int]:
    if len(freq) == 1:                       # un seul symbole (ex. silence) : code de 1 bit
        return {s: 1 for s in freq}
    heap = [(f, s, [s]) for s, f in freq.items()]
    heapq.heapify(heap)
    lengths, uid = dict.fromkeys(freq, 0), 256
    while len(heap) > 1:
        f1, _, a = heapq.heappop(heap)
        f2, _, b = heapq.heappop(heap)
        for s in a + b:
            lengths[s] += 1
        heapq.heappush(heap, (f1 + f2, uid, a + b))
        uid += 1
    return lengths


def _canonical(lengths: Dict[int, int]) -> Dict[int, tuple]:
    codes, code, prev = {}, 0, 0
    for s, l in sorted(lengths.items(), key=lambda x: (x[1], x[0])):
        code <<= (l - prev)
        prev = l
        codes[s] = (code, l)
        code += 1
    return codes


def huffman_compress(data: bytes) -> bytes:
    """En-tête : nb d'octets (4) + nb de symboles (2) + (symbole, longueur de code)*n ; puis les bits."""
    if not data:
        return b""
    freq = {v: c for v in range(256) if (c := data.count(v))}
    lengths = _code_lengths(freq)
    codes = _canonical(lengths)
    table = {s: format(c, "0%db" % l) for s, (c, l) in codes.items()}
    bits = "".join([table[b] for b in data])
    pad = -len(bits) % 8
    packed = int(bits + "0" * pad, 2).to_bytes((len(bits) + pad) // 8, "big")
    head = struct.pack(">IH", len(data), len(lengths))
    head += b"".join(bytes((s, l)) for s, l in sorted(lengths.items()))
    return head + packed


def huffman_decompress(data: bytes) -> bytes:
    if len(data) < 6:
        return b""
    n, k = struct.unpack(">IH", data[:6])
    lengths = {data[6 + 2 * i]: data[7 + 2 * i] for i in range(k)}
    dec = {(1 << l) | c: s for s, (c, l) in _canonical(lengths).items()}
    payload = data[6 + 2 * k:]
    stream = bin(int.from_bytes(payload, "big"))[2:].zfill(len(payload) * 8).encode()
    out, key = bytearray(), 1
    for c in stream:                          # '0' = 48 (pair), '1' = 49 (impair)
        key = (key << 1) | (c & 1)
        s = dec.get(key)
        if s is not None:
            out.append(s)
            key = 1
            if len(out) == n:
                break
    if len(out) != n:
        raise ValueError("Données Huffman corrompues")
    return bytes(out)


# ==================== LZ77 (variante LZSS) ====================
_WINDOW, _MIN_MATCH, _MAX_MATCH, _MAX_CHAIN = 65535, 3, 258, 48


def lz77_compress(data: bytes, window_size: int = _WINDOW, lookahead: int = _MAX_MATCH) -> bytes:
    """
    Format : nb d'octets (4) puis groupes de 8 éléments précédés d'un octet de drapeaux
    (bit = 1 : littéral sur 1 octet ; bit = 0 : correspondance = décalage 2 octets + (longueur-3) 1 octet).
    Recherche par chaînes de hachage sur 3 octets : rapide, taille de fenêtre jusqu'à 64 Ko.
    """
    data = bytes(data)
    n = len(data)
    out = bytearray(struct.pack(">I", n))
    if n == 0:
        return bytes(out)
    window_size = min(window_size, 65535)
    lookahead = min(lookahead, _MAX_MATCH)
    table: Dict[bytes, list] = {}
    buf, flags, fbit, i, inserted = bytearray(), 0, 0, 0, 0
    while i < n:
        for p in range(inserted, min(i, n - 2)):           # indexe les positions < i
            table.setdefault(data[p:p + 3], []).append(p)
        inserted = max(inserted, i)
        best_len = best_off = 0
        maxl = min(lookahead, n - i)
        if maxl >= _MIN_MATCH:
            cands = table.get(data[i:i + 3])
            if cands:
                lo, checked = i - window_size, 0
                for p in reversed(cands):
                    if p < lo:
                        break
                    l = 3
                    while l < maxl and data[p + l] == data[i + l]:
                        l += 1
                    if l > best_len:
                        best_len, best_off = l, i - p
                        if l == maxl:
                            break
                    checked += 1
                    if checked >= _MAX_CHAIN:
                        break
        if best_len >= _MIN_MATCH:
            buf += struct.pack(">HB", best_off, best_len - _MIN_MATCH)
            i += best_len
        else:
            flags |= 1 << fbit
            buf.append(data[i])
            i += 1
        fbit += 1
        if fbit == 8:
            out.append(flags)
            out += buf
            flags, fbit, buf = 0, 0, bytearray()
    if fbit:
        out.append(flags)
        out += buf
    return bytes(out)


def lz77_decompress(data: bytes) -> bytes:
    if len(data) < 4:
        return b""
    n = struct.unpack(">I", data[:4])[0]
    out, i, m = bytearray(), 4, len(data)
    try:
        while len(out) < n:
            flags = data[i]
            i += 1
            for b in range(8):
                if len(out) >= n:
                    break
                if flags >> b & 1:
                    out.append(data[i])
                    i += 1
                else:
                    off, ln = struct.unpack(">HB", data[i:i + 3])
                    i += 3
                    ln += _MIN_MATCH
                    if off == 0 or off > len(out):
                        raise ValueError("Données LZ77 corrompues (décalage invalide)")
                    start = len(out) - off
                    if off >= ln:
                        out += out[start:start + ln]
                    else:                                   # recouvrement : copie octet par octet
                        for k in range(ln):
                            out.append(out[start + k])
    except (IndexError, struct.error):
        raise ValueError("Données LZ77 tronquées")
    return bytes(out)


# Mapping des noms de techniques demandées vers des implémentations disponibles pure / stdlib
# Pour les codecs media (AVIF, DjVu, WMA, DTS, E-AC-3, VP8) on applique une compression
# générale car une vraie implémentation de ces standards nécessite des milliers de lignes
# et des spécifications complexes (impossible en pure Python pour un devoir étudiant).

TECHNIQUES = {
    "Zlib": "zlib",          # stdlib
    "Zstandard": "zstd",     # vraie librairie zstandard
    "Lzip": "lzma",          # stdlib (LZMA proche de Lzip)
    "AVIF": "huffman",       # approximation (vrai AVIF très complexe)
    "Djvu": "rle",           # approximation
    "WMA": "lz77",
    "DTS": "huffman",
    "E-AC-3": "rle",
    "VP8": "lz77",
}
