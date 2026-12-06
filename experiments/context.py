"""Bounded, opt-in Headroom SmartCrusher for explicitly attached JSON records."""
import csv
from importlib.metadata import version
import io
import json
import re

MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024
HEADROOM_VERSION = "0.45.0"


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError(f"not strict JSON: {value}")


def _decode(text):
    # Keep numeric lexemes intact, including decimal precision and large IDs.
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant,
                      parse_int=_Number, parse_float=_Number)


class _Number(str):
    pass


def _rows(text):
    """Find complete top-level array element spans, preserving their raw bytes."""
    decoder = json.JSONDecoder(object_pairs_hook=_pairs, parse_constant=_constant,
                               parse_int=_Number, parse_float=_Number)
    def ws(pos):
        while pos < len(text) and text[pos] in " \r\n\t":
            pos += 1
        return pos
    pos = ws(0)
    if not text.startswith("[", pos):
        raise ValueError("expected a JSON array")
    pos = ws(pos + 1)
    if text.startswith("]", pos) and ws(pos + 1) == len(text):
        return
    while True:
        start = pos
        item, pos = decoder.raw_decode(text, pos)
        if not isinstance(item, dict):
            raise ValueError("expected a JSON object per row")
        yield text[start:pos]
        pos = ws(pos)
        if text.startswith("]", pos) and ws(pos + 1) == len(text):
            return
        if not text.startswith(",", pos):
            raise ValueError("invalid JSON array")
        pos = ws(pos + 1)


def _raw_chunks(rows, limit):
    batch, size = [], 2
    for row in rows:
        width = len(row.encode("utf-8"))
        if width + 2 > limit:
            if batch:
                yield batch, True
            yield [row], False
            batch, size = [], 2
        else:
            if size + width + bool(batch) > limit:
                yield batch, True
                batch, size = [], 2
            size += width + bool(batch)
            batch.append(row)
    if batch:
        yield batch, True


def _verified_table(raw, wrapped):
    # Accept only the pinned upstream renderer's typed flat-table subset.
    # Unsupported/nested data remains JSON. Independently check all rows.
    table = json.loads(wrapped)
    if not isinstance(table, str) or "<<ccr:" in table.lower():
        return None
    header, sep, body = table.partition("\n")
    match = re.fullmatch(r"\[(\d+)\]\{([A-Za-z0-9_,:]+)\}", header)
    if not sep or not match:
        return None
    fields = [field.split(":") for field in match[2].split(",")]
    if any(len(field) != 2 or field[1] not in ("string", "int", "bool")
           for field in fields):
        return None
    keys = {name for name, _ in fields}
    rows = _decode(raw)
    if int(match[1]) != len(rows) or len(keys) != len(fields):
        return None
    records = list(csv.reader(io.StringIO(body, newline=""), strict=True))
    if len(records) != len(rows):
        return None
    for row, values in zip(rows, records):
        if len(values) != len(fields) or row.keys() != keys:
            return None
        for (name, kind), cell in zip(fields, values):
            value = row[name]
            if kind == "string" and not (type(value) is str and cell == value):
                return None
            if kind == "int" and not (type(value) is _Number and
                                      re.fullmatch(r"-?(0|[1-9]\d*)", value) and cell == value):
                return None
            if kind == "bool" and not (type(value) is bool and cell == str(value).lower()):
                return None
    return table


def prepare(text, transform, limit=16384):
    """Keep every ordered row. Use upstream's strict-lossless transform only."""
    if len(text.encode("utf-8")) > MAX_ATTACHMENT_BYTES or not 1024 <= limit <= 131072:
        raise ValueError("Attachment or chunk budget exceeds the supported range.")
    if transform is None:
        return text, 0
    try:
        rows = list(_rows(text))
        if not rows:
            return text, 0
    except (ValueError, RecursionError, UnicodeError):
        return text, 0
    result, changed = [], 0
    for batch, eligible in _raw_chunks(rows, limit):
        raw = "[" + ",".join(batch) + "]"
        candidate = raw
        if eligible:
            try:
                content = _verified_table(raw, transform(raw))
                if content and len(content.encode("utf-8")) < len(raw.encode("utf-8")):
                    candidate = content
                    changed += 1
            except Exception:
                pass  # A failed optional transform cannot lose a chunk.
        result.append({"format": "typed-csv" if candidate != raw else "json",
                       "data": candidate})
    if not changed:
        return text, 0
    blocks = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(blocks.encode("utf-8")) >= len(text.encode("utf-8")):
        return text, 0
    return blocks, changed


def headroom_transform():
    if version("headroom-ai") != HEADROOM_VERSION:
        raise ValueError(f"Install headroom-ai=={HEADROOM_VERSION} for this experiment.")
    from headroom.transforms.smart_crusher import SmartCrusher, SmartCrusherConfig
    crusher = SmartCrusher(SmartCrusherConfig(use_feedback_hints=False, lossless_only=True),
                           compaction_format="csv-schema")
    return lambda text: crusher.crush(text, record_toin=False).compressed
