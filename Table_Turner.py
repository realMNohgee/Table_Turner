#!/usr/bin/env python3
"""
Table_Turner — Convert tables between CSV, JSON, Markdown, ASCII, and SQL.

Zero dependencies. Pure Python stdlib.
"""

import argparse
import csv
import io
import json
import re
import sys
from typing import Optional


VERSION = "1.0.0"

# ──────────────────────────────────────────────
#  Data Model
# ──────────────────────────────────────────────

def _normalize(data):
    """Ensure data is list-of-dicts. If list-of-lists, use first row as headers."""
    if not data:
        return []
    if isinstance(data[0], dict):
        return data
    # list of lists — first row is headers
    headers = data[0]
    rows = data[1:]
    return [dict(zip(headers, row)) for row in rows]


def _split_fields(text: str) -> list[str]:
    """Split a SQL VALUES tuple into individual field strings."""
    fields = []
    current = []
    in_quote = False
    quote_char = None
    i = 0
    while i < len(text):
        c = text[i]
        if in_quote:
            if c == quote_char:
                # check for escaped quote
                if i + 1 < len(text) and text[i + 1] == quote_char:
                    current.append(c)
                    i += 2
                    continue
                else:
                    in_quote = False
            else:
                current.append(c)
        else:
            if c in ("'", '"'):
                in_quote = True
                quote_char = c
            elif c == ",":
                fields.append("".join(current).strip())
                current = []
                i += 1
                continue
            else:
                current.append(c)
        i += 1
    if current or fields:
        fields.append("".join(current).strip())
    return fields


def _unquote_sql(value: str) -> str:
    """Remove surrounding SQL quotes and unescape internal doubles."""
    v = value.strip()
    if len(v) >= 2:
        if (v[0] == "'" and v[-1] == "'") or (v[0] == '"' and v[-1] == '"'):
            inner = v[1:-1]
            return inner.replace(v[0] * 2, v[0])
    # NULL handling
    if v.upper() == "NULL":
        return ""
    return v


# ──────────────────────────────────────────────
#  Parsers
# ──────────────────────────────────────────────

def parse_csv(text: str):
    """Parse CSV text into list of dicts."""
    if not text.strip():
        return []
    # Sanity check: reject inputs that are clearly not CSV
    # (pipe-delimited tables, box-drawing characters)
    first_line = text.strip().split("\n")[0]
    if "│" in first_line or "║" in first_line:
        return []  # ASCII table
    if "┌" in first_line or "└" in first_line or "├" in first_line:
        return []  # ASCII table border
    # Allow single-column CSVs (no commas) but require at least some structure
    reader = csv.DictReader(io.StringIO(text))
    try:
        rows = [dict(row) for row in reader]
    except Exception:
        return []
    # If the first row has pipe chars in the keys, likely MD table, not CSV
    if rows and any("|" in k for k in rows[0].keys()):
        return []
    return rows


def parse_json(text: str):
    """Parse JSON array-of-objects into list of dicts."""
    data = json.loads(text)
    if isinstance(data, dict):
        # Wrapped object like {"data": [...]}
        for v in data.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
        return [data]
    if isinstance(data, list):
        if not data:
            return []
        if isinstance(data[0], dict):
            return data
        if isinstance(data[0], list):
            return _normalize(data)
    return []


def parse_md(text: str):
    """Parse Markdown pipe table into list of dicts."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return []

    # Filter to lines that contain pipe characters
    pipe_lines = [l for l in lines if "|" in l]

    if len(pipe_lines) < 2:
        return []

    # Find the header row
    header_idx = -1
    for i, l in enumerate(pipe_lines):
        fields = [f.strip() for f in l.strip("|").split("|")]
        if fields and not all(re.match(r"^[-: ]+$", f) for f in fields):
            header_idx = i
            break
    if header_idx == -1:
        return []

    # Find separator row (the one after header with dashes)
    sep_idx = header_idx + 1
    if sep_idx >= len(pipe_lines):
        return []

    headers = [h.strip() for h in pipe_lines[header_idx].strip("|").split("|")]

    rows = []
    for line in pipe_lines[sep_idx + 1 :]:
        fields = [f.strip() for f in line.strip("|").split("|")]
        if len(fields) == len(headers):
            rows.append(dict(zip(headers, fields)))
        elif len(fields) < len(headers):
            # Pad with empty strings
            fields += [""] * (len(headers) - len(fields))
            rows.append(dict(zip(headers, fields)))

    return rows


def parse_ascii(text: str):
    """Parse ASCII box-drawing table into list of dicts.

    Supports:
        ┌───┬───┐
        │ A │ B │
        ├───┼───┤
        │ 1 │ 2 │
        └───┴───┘
    """
    lines = text.strip().splitlines()
    if not lines:
        return []

    # Identify border characters
    BORDER = set("┌┐└┘├┤┬┴┼─│═║╔╗╚╝╠╣╦╩╬")

    data_lines = []
    col_positions = None

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        # Check if it's a border line (mostly border characters)
        border_chars = sum(1 for c in stripped if c in BORDER)
        total_chars = len(stripped.replace(" ", ""))
        if total_chars > 0 and border_chars / total_chars > 0.5:
            # Extract column positions from border junctions
            positions = []
            for i, c in enumerate(stripped):
                if c in "┌┐└┘├┤┬┴┼┌┐└┘├┤┬┴┼╔╗╚╝╠╣╦╩╬":
                    positions.append(i)
            if positions and (col_positions is None or len(positions) >= len(col_positions)):
                col_positions = positions
        elif "│" in stripped or "║" in stripped:
            data_lines.append(stripped)

    if not col_positions or not data_lines:
        return []

    # The first data line should be the header
    header_line = data_lines[0]
    headers = _extract_ascii_fields(header_line, col_positions)

    rows = []
    for line in data_lines[1:]:
        fields = _extract_ascii_fields(line, col_positions)
        if len(fields) == len(headers):
            rows.append(dict(zip(headers, fields)))
        elif len(fields) < len(headers):
            fields += [""] * (len(headers) - len(fields))
            rows.append(dict(zip(headers, fields)))

    return rows


def _extract_ascii_fields(line: str, positions: list[int]) -> list[str]:
    """Extract cell values from an ASCII box-drawing line using column positions."""
    fields = []
    for i in range(len(positions) - 1):
        start = positions[i]
        end = positions[i + 1]
        # The cell content is between the vertical bars
        cell = line[start + 1 : end].strip()
        fields.append(cell)
    return fields


def parse_sql(text: str):
    """Parse SQL INSERT statements into list of dicts.

    Handles:
        INSERT INTO t (a,b) VALUES (1,2);
        INSERT INTO t (a,b) VALUES (1,2), (3,4);
    """
    text = text.strip()
    if not text:
        return []

    # Normalize whitespace
    text = re.sub(r"\s+", " ", text, flags=re.DOTALL)

    # Match INSERT INTO ... (cols) VALUES (vals)...
    # Support multiple value tuples
    pattern = re.compile(
        r"INSERT\s+INTO\s+\S+\s*\(([^)]+)\)\s*VALUES\s*(.+?);",
        re.IGNORECASE | re.DOTALL,
    )

    all_rows = []
    for m in pattern.finditer(text):
        cols_str = m.group(1)
        headers = [c.strip().strip("`\"'[]") for c in cols_str.split(",")]
        values_str = m.group(2)

        # Find all value tuples
        # Match parenthesized groups
        tuples = _find_value_tuples(values_str)

        for tup in tuples:
            fields = _split_fields(tup)
            fields = [_unquote_sql(f) for f in fields]
            if len(fields) == len(headers):
                all_rows.append(dict(zip(headers, fields)))
            elif len(fields) < len(headers):
                fields += [""] * (len(headers) - len(fields))
                all_rows.append(dict(zip(headers, fields)))

    return all_rows


def _find_value_tuples(text: str) -> list[str]:
    """Extract parenthesized value tuples from SQL VALUES clause."""
    results = []
    depth = 0
    start = -1
    in_quote = False
    quote_char = None
    for i, c in enumerate(text):
        if in_quote:
            if c == quote_char:
                if i + 1 < len(text) and text[i + 1] == quote_char:
                    continue  # escaped quote
                in_quote = False
            continue
        if c in ("'", '"'):
            in_quote = True
            quote_char = c
        elif c == "(":
            if depth == 0:
                start = i + 1
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0 and start >= 0:
                results.append(text[start:i])
                start = -1
    return results


# ──────────────────────────────────────────────
#  Formatters
# ──────────────────────────────────────────────

def format_csv(data, headers=None):
    """Format list of dicts as CSV string."""
    if not data:
        return ""
    keys = headers or list(data[0].keys())
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=keys, lineterminator="\n")
    writer.writeheader()
    writer.writerows(data)
    return out.getvalue().rstrip("\n")


def format_json(data, headers=None):
    """Format list of dicts as JSON array-of-objects."""
    return json.dumps(data, indent=2, ensure_ascii=False)


def format_md(data, headers=None):
    """Format list of dicts as Markdown pipe table."""
    if not data:
        return ""
    keys = headers or list(data[0].keys())
    # Header row
    header = "| " + " | ".join(keys) + " |"
    # Separator
    sep = "|" + "|".join(" --- " for _ in keys) + "|"
    # Data rows
    rows = []
    for row in data:
        cells = [str(row.get(k, "")) for k in keys]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([header, sep] + rows)


def format_ascii(data, headers=None):
    """Format list of dicts as ASCII box-drawing table."""
    if not data:
        return ""
    keys = headers or list(data[0].keys())

    # Calculate column widths
    widths = [len(str(k)) for k in keys]
    for row in data:
        for i, k in enumerate(keys):
            widths[i] = max(widths[i], len(str(row.get(k, ""))))

    def _row(cells, left, mid, right):
        inner = mid.join(
            " " + cell.ljust(w) + " " for cell, w in zip(cells, widths)
        )
        return left + inner + right

    lines = []
    # Border cells are empty strings padded to column widths
    empty = [""] * len(keys)
    # Top border
    lines.append(_row(empty, "┌", "┬", "┐"))
    # Header
    lines.append(_row(keys, "│", "│", "│"))
    # Header separator
    lines.append(_row(empty, "├", "┼", "┤"))
    # Data rows
    for row in data:
        cells = [str(row.get(k, "")) for k in keys]
        lines.append(_row(cells, "│", "│", "│"))
    # Bottom border
    lines.append(_row(empty, "└", "┴", "┘"))

    return "\n".join(lines)


def format_sql(data, headers=None, table="table_name"):
    """Format list of dicts as SQL INSERT statements."""
    if not data:
        return ""
    keys = headers or list(data[0].keys())
    cols = ", ".join(keys)

    value_tuples = []
    for row in data:
        vals = []
        for k in keys:
            v = row.get(k, "")
            # Quote strings, leave numbers bare
            vals.append(_sql_quote(v))
        value_tuples.append("(" + ", ".join(vals) + ")")

    values_clause = ",\n       ".join(value_tuples)
    return f"INSERT INTO {table} ({cols}) VALUES\n       {values_clause};"


def _sql_quote(value) -> str:
    """Quote a value for SQL. Numbers left bare, strings single-quoted."""
    s = str(value)
    if s == "":
        return "''"
    # Try to treat as number
    try:
        float(s)
        return s
    except (ValueError, TypeError):
        pass
    # Escape single quotes
    escaped = s.replace("'", "''")
    return f"'{escaped}'"


# ──────────────────────────────────────────────
#  Auto-detection
# ──────────────────────────────────────────────

PARSERS = [
    ("json", parse_json),
    ("md", parse_md),
    ("ascii", parse_ascii),
    ("sql", parse_sql),
    ("csv", parse_csv),
]

PARSER_MAP = {name: fn for name, fn in PARSERS}

FORMATTERS: dict[str, callable] = {
    "csv": format_csv,
    "json": format_json,
    "md": format_md,
    "ascii": format_ascii,
    "sql": format_sql,
}


def auto_detect(text: str) -> Optional[str]:
    """Try each parser; return the first format that produces rows."""
    for name, parser in PARSERS:
        try:
            result = parser(text)
            if result and len(result) > 0:
                return name
        except Exception:
            continue
    return None


# ──────────────────────────────────────────────
#  CLI
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="Table_Turner",
        description="Convert tables between CSV, JSON, Markdown, ASCII box-drawing, and SQL INSERT formats.",
    )
    parser.add_argument(
        "--version", action="version", version=f"Table_Turner {VERSION}"
    )

    sub = parser.add_subparsers(dest="command", help="Subcommands")

    # --- convert ---
    conv = sub.add_parser("convert", help="Convert table from one format to another")
    conv.add_argument(
        "--from",
        dest="from_fmt",
        choices=["csv", "json", "md", "ascii", "sql"],
        default=None,
        help="Input format (auto-detected if omitted)",
    )
    conv.add_argument(
        "--to",
        dest="to_fmt",
        choices=["csv", "json", "md", "ascii", "sql"],
        required=True,
        help="Output format",
    )
    conv.add_argument(
        "--input", "-i",
        default=None,
        help="Input file path (reads stdin if omitted)",
    )
    conv.add_argument(
        "--output", "-o",
        default=None,
        help="Output file path (writes stdout if omitted)",
    )
    conv.add_argument(
        "--table",
        default="table_name",
        help="Table name for SQL output (default: table_name)",
    )

    args = parser.parse_args()

    if args.command != "convert":
        parser.print_help()
        sys.exit(1)

    # Read input
    if args.input:
        try:
            with open(args.input, "r", encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            print(f"Error: file not found: {args.input}", file=sys.stderr)
            sys.exit(1)
        except IOError as e:
            print(f"Error reading {args.input}: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        if sys.stdin.isatty():
            # No pipe, no input file
            print("Error: no input provided. Pipe data or use --input.", file=sys.stderr)
            sys.exit(1)
        text = sys.stdin.read()

    if not text.strip():
        print("", end="")
        sys.exit(0)

    # Determine input format
    fmt = args.from_fmt
    if fmt is None:
        fmt = auto_detect(text)
        if fmt is None:
            print("Error: could not auto-detect input format. Use --from to specify.", file=sys.stderr)
            sys.exit(1)

    # Parse
    try:
        data = PARSER_MAP[fmt](text)
    except Exception as e:
        print(f"Error parsing {fmt}: {e}", file=sys.stderr)
        sys.exit(1)

    if not data:
        print("", end="")
        sys.exit(0)

    # Format
    try:
        if args.to_fmt == "sql":
            output = FORMATTERS[args.to_fmt](data, table=args.table)
        else:
            output = FORMATTERS[args.to_fmt](data)
    except Exception as e:
        print(f"Error formatting to {args.to_fmt}: {e}", file=sys.stderr)
        sys.exit(1)

    # Write output
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(output)
                f.write("\n")
        except IOError as e:
            print(f"Error writing {args.output}: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        print(output)


if __name__ == "__main__":
    main()
