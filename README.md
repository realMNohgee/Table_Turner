# Table_Turner 🔄
![CI](https://github.com/realMNohgee/Table_Turner/actions/workflows/ci.yml/badge.svg) ![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg) ![License](https://img.shields.io/badge/license-MIT-blue.svg)

**Convert tables between CSV, JSON, Markdown, ASCII box-drawing, and SQL INSERT — zero dependencies, pure Python stdlib.**

🧰 **[Tool on Hermtica Marketplace](https://hermtica.com/marketplace)**

## Formats

| Format | Description |
| ------ | ----------- |
| `csv`  | Comma-separated values with header |
| `json` | JSON array of objects |
| `md`   | Markdown pipe table (`\| col \|`) |
| `ascii` | ASCII box-drawing table (`┌─┐│└─┘`) |
| `sql`  | SQL `INSERT INTO` statements |

## Install

```bash
cp Table_Turner.py /usr/local/bin/table-turner
chmod +x /usr/local/bin/table-turner
```

Or run directly:

```bash
python3 Table_Turner.py convert --to json < data.csv
```

## Usage

```bash
# Convert between any two formats
table-turner convert --from csv --to json < data.csv
table-turner convert --from json --to md < data.json
table-turner convert --from md --to ascii < table.md
table-turner convert --from ascii --to sql < table.txt
table-turner convert --from sql --to csv < dump.sql

# Auto-detect input format (omit --from)
table-turner convert --to json < data.csv

# Read from file instead of stdin
table-turner convert --from csv --to json --input data.csv

# Write to file instead of stdout
table-turner convert --from csv --to json -i data.csv -o data.json

# SQL output with custom table name
table-turner convert --from csv --to sql --table users < data.csv
```

## Auto-detection

When `--from` is omitted, Table_Turner tries each parser in order (json → csv → md → ascii → sql) and uses the first one that produces valid rows.

## Edge Cases Handled

- **Empty input** — produces empty output (no crash)
- **Single-column tables** — all formats support them
- **Special characters** — pipes in markdown cells, commas in CSV, quotes in SQL, unicode in ASCII tables
- **Missing columns** — padded with empty strings
- **NULL values** — converted to empty strings on SQL import

## Examples

### CSV → Markdown

```
$ echo "name,age,city
Alice,30,New York
Bob,25,Los Angeles" | table-turner convert --from csv --to md

| name | age | city |
| --- | --- | --- |
| Alice | 30 | New York |
| Bob | 25 | Los Angeles |
```

### JSON → ASCII

```
$ echo '[{"name":"Alice","age":"30"},{"name":"Bob","age":"25"}]' | \
  table-turner convert --from json --to ascii

┌───────┬─────┐
│ name  │ age │
├───────┼─────┤
│ Alice │ 30  │
│ Bob   │ 25  │
└───────┴─────┘
```

### SQL → CSV

```
$ echo "INSERT INTO users (name, age) VALUES ('Alice', 30), ('Bob', 25);" | \
  table-turner convert --from sql --to csv

name,age
Alice,30
Bob,25
```

## License

MIT — see [LICENSE](LICENSE)
