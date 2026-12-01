"""
Codec BER (Basic Encoding Rules, ASN.1) — sous-ensemble nécessaire à Z39.50.

Z39.50 véhicule des APDU encodés en BER sur socket TCP. On n'implémente que ce
dont le serveur a besoin : longueurs définies, classes universal/application/
context, formes de tag courtes ET longues (les tags Z39.50 dépassent 30, ex.
implementationName = 111), et les types INTEGER / OCTET STRING / BOOLEAN /
BIT STRING / OBJECT IDENTIFIER / SEQUENCE.

Référence : ITU-T X.690.
"""
from __future__ import annotations

# Classes de tag (bits de poids fort du premier octet)
UNIVERSAL = 0x00
APPLICATION = 0x40
CONTEXT = 0x80
PRIVATE = 0xC0

# Tags universels utiles
U_INTEGER = 2
U_BITSTRING = 3
U_OCTETSTRING = 4
U_OID = 6
U_SEQUENCE = 16  # constructed
U_BOOLEAN = 1
U_EXTERNAL = 8   # constructed


# ── Encodage ────────────────────────────────────────────────────────────────

def enc_tag(cls: int, constructed: bool, num: int) -> bytes:
    first = cls | (0x20 if constructed else 0x00)
    if num < 31:
        return bytes([first | num])
    # forme longue : premier octet bits 5-1 = 1, puis base 128 big-endian, bit 8=continuation
    out = bytearray([first | 0x1F])
    chunks = []
    n = num
    while True:
        chunks.insert(0, n & 0x7F)
        n >>= 7
        if n == 0:
            break
    for i, c in enumerate(chunks):
        out.append(c | (0x80 if i < len(chunks) - 1 else 0x00))
    return bytes(out)


def enc_len(length: int) -> bytes:
    if length < 0x80:
        return bytes([length])
    body = bytearray()
    n = length
    while n:
        body.insert(0, n & 0xFF)
        n >>= 8
    return bytes([0x80 | len(body)]) + bytes(body)


def tlv(cls: int, constructed: bool, num: int, content: bytes) -> bytes:
    return enc_tag(cls, constructed, num) + enc_len(len(content)) + content


def enc_int_content(value: int) -> bytes:
    if value == 0:
        return b"\x00"
    n = value
    body = bytearray()
    if n > 0:
        while n:
            body.insert(0, n & 0xFF)
            n >>= 8
        if body[0] & 0x80:
            body.insert(0, 0x00)
    else:  # deux's complement minimal
        n = -value
        nbytes = (n.bit_length() + 8) // 8
        val = (1 << (8 * nbytes)) + value
        body = bytearray(val.to_bytes(nbytes, "big"))
        if not (body[0] & 0x80):
            body.insert(0, 0xFF)
    return bytes(body)


def enc_oid_content(arcs: list[int]) -> bytes:
    if len(arcs) < 2:
        raise ValueError("OID nécessite au moins 2 arcs")
    out = bytearray([40 * arcs[0] + arcs[1]])
    for arc in arcs[2:]:
        if arc < 0x80:
            out.append(arc)
        else:
            chunks = []
            n = arc
            while True:
                chunks.insert(0, n & 0x7F)
                n >>= 7
                if n == 0:
                    break
            for i, c in enumerate(chunks):
                out.append(c | (0x80 if i < len(chunks) - 1 else 0x00))
    return bytes(out)


def enc_bitstring_from_bits(bits: list[int]) -> bytes:
    """Encode un BIT STRING à partir des positions de bits à 1 (bit 0 = MSB)."""
    if not bits:
        return b"\x00"
    maxbit = max(bits)
    nbytes = maxbit // 8 + 1
    ba = bytearray(nbytes)
    for b in bits:
        ba[b // 8] |= 0x80 >> (b % 8)
    unused = (nbytes * 8) - (maxbit + 1)
    return bytes([unused]) + bytes(ba)


# Raccourcis context-tag
def ctx_int(num: int, value: int) -> bytes:
    return tlv(CONTEXT, False, num, enc_int_content(value))


def ctx_bool(num: int, value: bool) -> bytes:
    return tlv(CONTEXT, False, num, b"\xFF" if value else b"\x00")


def ctx_octets(num: int, value: bytes) -> bytes:
    return tlv(CONTEXT, False, num, value)


def ctx_str(num: int, value: str) -> bytes:
    return tlv(CONTEXT, False, num, value.encode("utf-8"))


def app_seq(num: int, content: bytes) -> bytes:
    return tlv(APPLICATION, True, num, content)


# ── Décodage ──────────────────────────────────────────────────────────────────

def read_tag(buf: bytes, pos: int) -> tuple[int, bool, int, int]:
    """Renvoie (classe, constructed, numéro, nouvelle_pos)."""
    first = buf[pos]
    cls = first & 0xC0
    constructed = bool(first & 0x20)
    num = first & 0x1F
    pos += 1
    if num == 0x1F:
        num = 0
        while True:
            b = buf[pos]; pos += 1
            num = (num << 7) | (b & 0x7F)
            if not (b & 0x80):
                break
    return cls, constructed, num, pos


def read_len(buf: bytes, pos: int) -> tuple[int, int]:
    b = buf[pos]; pos += 1
    if b < 0x80:
        return b, pos
    n = b & 0x7F
    length = 0
    for _ in range(n):
        length = (length << 8) | buf[pos]; pos += 1
    return length, pos


def read_tlv(buf: bytes, pos: int) -> tuple[int, bool, int, bytes, int]:
    """Renvoie (classe, constructed, numéro, contenu, nouvelle_pos)."""
    cls, constructed, num, pos = read_tag(buf, pos)
    length, pos = read_len(buf, pos)
    content = buf[pos:pos + length]
    return cls, constructed, num, content, pos + length


def dec_int(content: bytes) -> int:
    if not content:
        return 0
    val = int.from_bytes(content, "big")
    if content[0] & 0x80:  # négatif
        val -= 1 << (8 * len(content))
    return val


def dec_oid(content: bytes) -> list[int]:
    if not content:
        return []
    first = content[0]
    arcs = [first // 40, first % 40]
    n = 0
    for b in content[1:]:
        n = (n << 7) | (b & 0x7F)
        if not (b & 0x80):
            arcs.append(n)
            n = 0
    return arcs


def iter_children(content: bytes):
    """Itère les TLV enfants d'un contenu constructed."""
    pos = 0
    while pos < len(content):
        cls, constructed, num, child, pos = read_tlv(content, pos)
        yield cls, constructed, num, child
