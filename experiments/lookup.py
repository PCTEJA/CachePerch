#!/usr/bin/env python3
"""Exact typed JSON record lookup. No model, fuzzy matching, or prompt parsing."""
import argparse
import json
from pathlib import Path

from context import MAX_ATTACHMENT_BYTES, _decode, _Number


class LookupError(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def read_utf8(path):
    with path.open("rb") as source:
        data = source.read(MAX_ATTACHMENT_BYTES + 1)
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise LookupError("input_too_large")
    return data.decode("utf-8")


def encode(value):
    """Serialize strict decoded JSON without rounding number tokens."""
    if isinstance(value, _Number):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(map(encode, value)) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(encode(k) + ":" + encode(v) for k, v in value.items()) + "}"
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def exact_lookup(text, key, literal, field, field_type="any"):
    try:
        rows, needle = _decode(text), _decode(literal)
    except (ValueError, RecursionError) as exc:
        raise LookupError("invalid_json") from exc
    if type(needle) not in (str, bool, _Number, type(None)):
        raise LookupError("unsupported_key_type")
    if isinstance(needle, _Number) and any(c in needle for c in ".eE"):
        raise LookupError("unsupported_key_type")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise LookupError("expected_array_of_records")
    match = None
    index = None
    for i, row in enumerate(rows):
        if key in row and type(row[key]) is type(needle) and row[key] == needle:
            if match is not None:
                raise LookupError("ambiguous_key")
            match, index = row, i
    if match is None:
        raise LookupError("record_not_found")
    if field not in match:
        raise LookupError("field_not_found")
    value = match[field]
    types = {"string": str, "boolean": bool, "integer": _Number, "null": type(None)}
    if field_type != "any" and (type(value) is not types.get(field_type)
            or (field_type == "integer" and any(c in value for c in ".eE"))):
        raise LookupError("field_type_mismatch")
    return {"mode": "exact_lookup", "status": "ok", "row": index, "value": value}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attachment", type=Path)
    parser.add_argument("--key", required=True)
    parser.add_argument("--id-json", required=True, help="A JSON string, integer, boolean, or null.")
    parser.add_argument("--field", required=True)
    parser.add_argument("--type", choices=("any", "string", "integer", "boolean", "null"),
                        default="any", dest="field_type")
    args = parser.parse_args()
    try:
        result = exact_lookup(read_utf8(args.attachment), args.key, args.id_json, args.field,
                              args.field_type)
    except LookupError as exc:
        print(json.dumps({"mode": "exact_lookup", "status": exc.reason}))
        return 2
    except (OSError, UnicodeError):
        print(json.dumps({"mode": "exact_lookup", "status": "unreadable_input"}))
        return 2
    print(encode(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
