# /// script
# requires-python = ">=3.9"
# dependencies = ["numpy>=1.24,<3"]
# ///
"""Check every recorded file. The recorder controls the inputs and invokes this automatically."""

from array import array
import ast
import csv
import gzip
import io
import json
import math
import os
from pathlib import Path
import re
import shlex
import sys
import xml.etree.ElementTree as ET
import zipfile
from itertools import chain

import numpy as np

from rng import match
from rng.index import COMMON, DRAWS, Index, NAMES, SEEDS, VERSION

NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
MAX_SERIES = 4096
MAX_ADVANCED_SERIES = 64
MAX_EXTRA_SEEDS = 64
MAX_JSON = 16 << 20
MAX_LINE = 4 << 20
MAX_MEMBER = 64 << 20
MAX_ARRAY_VALUES = 1 << 20
SHORT_GAP = "fewer than {} finite numbers".format(match.MINIMUM)


def command_seeds(command):
    for i, arg in enumerate(command):
        if arg == "--seed" and i + 1 < len(command):
            value = command[i + 1]
        elif arg.startswith("--seed="):
            value = arg.split("=", 1)[1]
        else:
            continue
        if re.fullmatch(r"[0-9]{1,10}", value) and int(value) < 2**32:
            yield int(value)


SEED_CALLS = frozenset({
    "seed", "Random", "RandomState", "default_rng", "SeedSequence",
    "MT19937", "PCG64", "Philox", "SFC64", "manual_seed", "manual_seed_all",
})
SEED_KEYWORDS = frozenset({"seed", "random_state"})
SKIP_DIRS = frozenset({"runs", "outputs", ".git", "__pycache__", ".venv", "venv", "build"})
MAX_SCRIPT_FILES = 64
MAX_SCRIPT_BYTES = 1 << 20


def _valid_seed(node):
    if isinstance(node, ast.Constant) and type(node.value) is int and 0 <= node.value < 2**32:
        return node.value
    return None


def _seeds_in_source(text):
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if name in SEED_CALLS:
                for arg in node.args:
                    value = _valid_seed(arg)
                    if value is not None:
                        yield value
            for kw in node.keywords:
                if kw.arg in SEED_KEYWORDS:
                    value = _valid_seed(kw.value)
                    if value is not None:
                        yield value
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pos_args = node.args.posonlyargs + node.args.args
            for arg, default in zip(pos_args[-len(node.args.defaults):], node.args.defaults):
                lower = arg.arg.lower()
                if lower in SEED_KEYWORDS or lower.endswith("_seed"):
                    value = _valid_seed(default)
                    if value is not None:
                        yield value
            for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults):
                if default is None:
                    continue
                lower = arg.arg.lower()
                if lower in SEED_KEYWORDS or lower.endswith("_seed"):
                    value = _valid_seed(default)
                    if value is not None:
                        yield value
        elif isinstance(node, ast.Assign):
            value = _valid_seed(node.value)
            if value is None:
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    lower = target.id.lower()
                    if lower == "seed" or lower.endswith("_seed"):
                        yield value


def _experiment_root(folder):
    resolved = Path(folder).resolve()
    if resolved.parent.name == "runs":
        return resolved.parent.parent
    if resolved.name == "figures":
        return resolved.parent
    return None


def script_seeds(folder):
    """Scrape literal integer seeds from Python files in the experiment folder."""
    root = _experiment_root(folder)
    if root is None or not root.is_dir():
        return
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(str(root)):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if not name.endswith(".py"):
                continue
            path = Path(dirpath) / name
            try:
                if path.stat().st_size > MAX_SCRIPT_BYTES:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            yield from _seeds_in_source(text)
            scanned += 1
            if scanned >= MAX_SCRIPT_FILES:
                return


def experiment_seeds(folder):
    """Past runs and experiment scripts can expand the search. They cannot narrow it."""
    seen = set(COMMON)
    added = 0
    for seed in script_seeds(folder):
        if seed not in seen:
            seen.add(seed)
            added += 1
            yield seed
            if added >= MAX_EXTRA_SEEDS:
                return
    resolved = Path(folder).resolve()
    runs_dir = resolved.parent / "runs" if resolved.name == "figures" else resolved.parent
    for path in sorted(runs_dir.glob('*/run.json'), reverse=True):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                continue
            seeds = []
            command = record.get('command') or ''
            if isinstance(command, str):
                seeds.extend(command_seeds(shlex.split(command)))
            rng = ((record.get('extra') or {}).get('checks') or {}).get('rng') or {}
            for report in (rng.get('files') or {}).values():
                for hit in (report or {}).get('matches') or ():
                    seed = (hit or {}).get("seed")
                    if type(seed) is int and 0 <= seed < 2**32:
                        seeds.append(seed)
            for seed in seeds:
                if seed not in seen:
                    seen.add(seed)
                    added += 1
                    yield seed
                    if added >= MAX_EXTRA_SEEDS:
                        return
        except (OSError, ValueError, TypeError, AttributeError):
            continue


class Search:
    """One lazy index per run. Count every searched sequence, including flat views."""

    def __init__(self, command, prior=()):
        self.index = None
        self.extra = set(command_seeds(command)).union(prior)
        self.extended = set(COMMON).union(self.extra)
        self.stream_count = len(NAMES) * len(set(SEEDS).union(self.extra))
        self.positions = 0
        self.sequences = 0

    def prepare(self):
        if self.index is None:
            self.index = Index(self.extra)
        return self.index

    @property
    def trials(self):
        # Upper bound over all offsets, observed starts, models, signs and pair layouts.
        return max(1, self.positions * 64 * DRAWS * self.stream_count)

    def parameters(self):
        if self.index is None:
            return {}
        return dict(version=VERSION, sha256=self.index.checksum, numpy=np.__version__,
                    generators=NAMES, predefined_seeds=len(SEEDS), draws=DRAWS, streams=self.stream_count,
                    seeds=sorted(self.extra), extended_seeds=sorted(self.extended),
                    minimum_values=match.MINIMUM, sequences=self.sequences, trials=self.trials,
                    margin_bits=match.MARGIN)


class FileScan:
    """Read fields and file order. Keep only one stream length per active series."""

    def __init__(self, search):
        self.search = search
        self.columns = {}
        self.series = {}
        self.flat = array('d')
        self.starts = {}
        self.matches = []
        self.total = 0
        self.gaps = set()

    def add(self, name, value):
        if isinstance(value, bool) or value is None:
            return
        try:
            value = float(value)
        except (ValueError, TypeError, OverflowError):
            return
        if not math.isfinite(value):
            return
        self.total += 1
        if name not in self.columns:
            if len(self.columns) < MAX_SERIES:
                self.columns[name] = array('d')
            else:
                self.gaps.add("too many fields, additional values checked in file order only")
        self.append("file order", self.flat, value)
        if name in self.columns:
            self.append(name, self.columns[name], value)

    def append(self, name, column, value):
        if len(column) == DRAWS:
            if name != "file order" or len(self.columns) > 1:
                self.standard(name, column)
            self.gaps.add("series longer than reference stream, ordered checks continue in overlapping blocks")
            advance = DRAWS - match.MINIMUM + 1
            self.starts[name] = self.starts.get(name, 0) + advance
            del column[:advance]
        column.append(value)

    def extend(self, name, column, values):
        """Vectorised equivalent of repeated append() for a 1-D finite float64 array."""
        pos = 0
        total = len(values)
        advance = DRAWS - match.MINIMUM + 1
        while pos < total:
            space = DRAWS - len(column)
            if space == 0:
                if name != "file order" or len(self.columns) > 1:
                    self.standard(name, column)
                self.gaps.add("series longer than reference stream, ordered checks continue in overlapping blocks")
                self.starts[name] = self.starts.get(name, 0) + advance
                del column[:advance]
                space = DRAWS - len(column)
            take = min(space, total - pos)
            column.frombytes(np.ascontiguousarray(values[pos:pos + take], dtype="=f8").tobytes())
            pos += take

    def _ordered_transforms(self, name, y, index):
        """Check diff (random walks / cumsum) and log (log-normal) via the fast index."""
        offset = self.starts.get(name, 0)
        if len(y) >= match.MINIMUM + 1:
            d = np.diff(y)
            if np.isfinite(d).all() and np.abs(d).max() <= 1e140 and np.ptp(d) > 1e-140:
                self.search.positions += len(d)
                for hit in match.ordered(d, index):
                    hit["kind"] = "diff"
                    hit["first_value"] += offset
                    self.matches.append(dict(hit, series=name))
                    self.search.extended.add(hit["seed"])
        if y.min() > 0:
            ly = np.log(y)
            if np.isfinite(ly).all() and np.ptp(ly) > 1e-140:
                self.search.positions += len(ly)
                for hit in match.ordered(ly, index):
                    hit["kind"] = "log"
                    hit["first_value"] += offset
                    self.matches.append(dict(hit, series=name))
                    self.search.extended.add(hit["seed"])

    def standard(self, name, values):
        y = np.asarray(values)
        self.search.sequences += 1
        self.search.positions += len(y)
        if np.abs(y).max() > 1e140 or 0 < np.ptp(y) < 1e-140:
            self.gaps.add("unsupported numeric range in " + name)
            return
        if np.ptp(y) == 0:
            return
        index = self.search.prepare()
        matched = False
        for hit in match.ordered(y, index):
            hit["first_value"] += self.starts.get(name, 0)
            self.matches.append(dict(hit, series=name))
            self.search.extended.add(hit["seed"])
            matched = True
        if not matched:
            self._ordered_transforms(name, y, index)
        return True

    def finish(self):
        if len(self.columns) > 1:
            self.columns["file order"] = self.flat
        series = {}
        for name, column in self.columns.items():
            if len(column) < match.MINIMUM:
                continue
            if self.standard(name, column) and name not in self.starts:
                series[name] = np.asarray(column)
        if self.total < match.MINIMUM and not self.gaps:
            self.gaps.add(SHORT_GAP)
        self.series = series
        self.columns.clear()
        self.flat = None

    def advanced(self, bank):
        """Escalate unexplained series and test adjacent fields as paired observations."""
        ordered = {
            h["series"] for h in self.matches
            if h["count"] >= len(self.series.get(h["series"], ())) - (1 if h["kind"] == "diff" else 0)
            and h["series"] in self.series
        }
        known = ordered.copy()
        fields = [name for name in self.series if name != "file order"]
        if len(fields) > MAX_ADVANCED_SERIES:
            fields = fields[:MAX_ADVANCED_SERIES]
            self.gaps.add("too many series for extended checks, remaining series checked for ordered matches only")
        if "file order" in self.series:
            fields.append("file order")
        previous = None
        for name in fields:
            y = self.series[name]
            if name not in known:
                hit = match.trend(y, bank)
                if not hit and len(y) <= 3000:
                    hit = match.shuffled(y, bank)
                if hit:
                    self.matches.append(dict(hit, series=name))
                    known.add(name)
            if previous is not None and name != "file order":
                x = self.series[previous]
                if len(x) == len(y):
                    if name not in known:
                        hit = match.trend(y, bank, x, previous)
                        if hit:
                            self.matches.append(dict(hit, series=name))
                    if len(x) <= 400 and not {name, previous} <= ordered:
                        hit = match.paired(x, y, bank)
                        if hit:
                            self.matches.append(dict(hit, series=previous, second_series=name))
            previous = name

    def result(self):
        hits = [h for h in self.matches if match.score(h, self.search.trials)]
        if hits:
            status = "match"
        elif self.total < match.MINIMUM:
            status = "unchecked"
        else:
            status = "partial" if self.gaps else "no_match"
        result = dict(status=status, values=self.total, matches=hits, match_count=len(hits))
        if self.gaps:
            result["gaps"] = sorted(self.gaps)
        return result


def json_values(scan, value, path="$"):
    if isinstance(value, dict):
        for key, child in value.items():
            json_values(scan, child, path + "." + key)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, list):
                for i, item in enumerate(child):
                    json_values(scan, item, "{}[][{}]".format(path, i))
            else:
                json_values(scan, child, path + "[]")
    else:
        scan.add(path, value)


def lines(handle):
    while True:
        line = handle.readline(MAX_LINE + 1)
        if not line:
            return
        if len(line) > MAX_LINE:
            raise ValueError("text line too long")
        yield line


def table(scan, source, delimiter):
    header = []
    for i, row in enumerate(csv.reader(source, delimiter=delimiter, strict=True)):
        if i == 0:
            for j, cell in enumerate(row[:MAX_SERIES]):
                name = "column {}".format(j + 1)
                if cell and not NUMBER.fullmatch(cell):
                    name += " ({})".format(cell[:80])
                header.append(name)
        for j, cell in enumerate(row):
            scan.add(header[j] if j < len(header) else "column {}".format(j + 1), cell)


def is_finite_number(text):
    try:
        return math.isfinite(float(text))
    except (ValueError, TypeError, OverflowError):
        return False


def looks_like_table(sample, delimiter):
    try:
        rows = list(csv.reader(sample, delimiter=delimiter, strict=True))
    except csv.Error:
        return False
    multi = [row for row in rows if len(row) >= 2]
    if len(multi) < (len(rows) + 1) // 2:
        return False
    data = multi[1:] if len(multi) > 1 else multi
    return any(is_finite_number(cell) for row in data for cell in row)


def text_values(scan, handle, size):
    source = lines(handle)
    first = next((line for line in source if line.strip()), "")
    if not first:
        return
    if first.lstrip().startswith(("{", "[")):
        if size <= MAX_JSON:
            raw_text = first + handle.read(MAX_JSON - len(first) + 1)
            if len(raw_text) <= MAX_JSON:
                try:
                    document = json.loads(raw_text)
                except ValueError:
                    source = iter(raw_text.splitlines(True))
                else:
                    json_values(scan, document)
                    return
            else:
                if not raw_text.endswith(("\n", "\r")):
                    raw_text += handle.readline(MAX_LINE + 1)
                source = chain(raw_text.splitlines(True), source)
        else:
            source = chain([first], source)
        for line in source:
            if len(line) > MAX_LINE:
                raise ValueError("text line too long")
            if not line.strip():
                continue
            try:
                document = json.loads(line)
            except ValueError:
                # Logs can begin with a bracketed timestamp or contain mixed records.
                scan.gaps.add("could not parse as JSON, scanned remaining text by number position")
                text_numbers(scan, chain([line], source))
                return
            json_values(scan, document)
        return
    head = [first]
    for line in source:
        head.append(line)
        if len(head) >= 20:
            break
    sample = [line for line in head if line.strip()]
    source = chain(head, source)
    for delimiter in ("\t", ",", ";"):
        if delimiter in first and looks_like_table(sample, delimiter):
            table(scan, source, delimiter)
            return
    text_numbers(scan, source)


def text_numbers(scan, source):
    for line in source:
        for j, match in enumerate(NUMBER.finditer(line)):
            scan.add("number {}".format(j + 1), match.group())


def array_slice(values):
    width = values.shape[-1] if values.ndim >= 2 else 1
    if values.size <= MAX_ARRAY_VALUES:
        return np.asarray(values, dtype="=f8").reshape(-1, width), False
    if values.ndim == 1:
        return np.asarray(values[:MAX_ARRAY_VALUES], dtype="=f8").reshape(-1, 1), True
    if values.flags.c_contiguous:
        rows = MAX_ARRAY_VALUES // width
        if rows >= 1:
            return np.asarray(values.reshape(-1, width)[:rows], dtype="=f8"), True
        return np.asarray(values.reshape(-1, width)[:1, :MAX_ARRAY_VALUES], dtype="=f8"), True
    per_item = values.size // values.shape[0]
    lead = max(1, MAX_ARRAY_VALUES // per_item) if per_item <= MAX_ARRAY_VALUES else 1
    chunk = np.asarray(values[:lead], dtype="=f8").reshape(-1, width)
    rows = MAX_ARRAY_VALUES // width
    if rows >= 1:
        return chunk[:rows], True
    return chunk[:1, :MAX_ARRAY_VALUES], True


def array_values(scan, values, name):
    if values.dtype.kind not in "iuf":
        scan.gaps.add("unsupported array type in " + name)
        return
    if values.size == 0:
        return
    data, truncated = array_slice(values)
    if truncated:
        scan.gaps.add("array truncated to first {} values in {}".format(MAX_ARRAY_VALUES, name))
    finite_mask = np.isfinite(data)
    flat = data[finite_mask]
    if flat.size == 0:
        return
    scan.total += int(flat.size)
    columns = []
    for j in range(data.shape[1]):
        if not finite_mask[:, j].any():
            continue
        col_name = "{} column {}".format(name, j + 1)
        if col_name not in scan.columns:
            if len(scan.columns) < MAX_SERIES:
                scan.columns[col_name] = array('d')
            else:
                scan.gaps.add("too many fields, additional values checked in file order only")
                continue
        columns.append((j, col_name))
    scan.extend("file order", scan.flat, flat)
    for j, col_name in columns:
        scan.extend(col_name, scan.columns[col_name], data[finite_mask[:, j], j])


class _LimitedReader(io.RawIOBase):
    def __init__(self, stream, limit):
        self.stream = stream
        self.remaining = limit
        self.truncated = False

    def readable(self):
        return True

    def readinto(self, buf):
        if self.remaining <= 0:
            if self.stream.read(1):
                self.truncated = True
            return 0
        chunk = self.stream.read(min(len(buf), self.remaining))
        count = len(chunk)
        buf[:count] = chunk
        self.remaining -= count
        return count


def xlsx_values(scan, bundle):
    sheets = [
        m for m in bundle.infolist()
        if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", m.filename, re.IGNORECASE)
    ]
    sheets.sort(key=lambda m: int(re.search(r"(\d+)", m.filename).group(1)))
    if not sheets:
        scan.gaps.add("workbook contains no readable worksheets")
        return
    for member in sheets:
        if member.file_size > MAX_MEMBER:
            scan.gaps.add("worksheet larger than 64 MiB skipped")
            continue
        sheet = os.path.basename(member.filename)
        with bundle.open(member) as source:
            for _, elem in ET.iterparse(source, events=("end",)):
                if elem.tag.endswith("}c") or elem.tag == "c":
                    if elem.attrib.get("t", "") in ("", "n"):
                        value = None
                        for child in elem:
                            if child.tag.endswith("}v") or child.tag == "v":
                                value = child.text
                                break
                        if value is not None:
                            ref = elem.attrib.get("r", "")
                            col = re.match(r"[A-Za-z]+", ref)
                            label = "{} column {}".format(sheet, col.group() if col else "?")
                            scan.add(label, value)
                    elem.clear()
                elif elem.tag.endswith("}row") or elem.tag == "row":
                    elem.clear()


def numpy_values(scan, path, archive):
    if not archive:
        array_values(scan, np.load(path, mmap_mode="r", allow_pickle=False), "array")
        return
    with zipfile.ZipFile(path) as bundle:
        names = {m.filename for m in bundle.infolist()}
        if "xl/workbook.xml" in names and not any(n.endswith(".npy") for n in names):
            xlsx_values(scan, bundle)
            return
        for member in bundle.infolist():
            if not member.filename.endswith(".npy") or member.file_size > MAX_MEMBER:
                scan.gaps.add("archive contains non-array data or a member larger than 64 MiB")
                continue
            with bundle.open(member) as source:
                try:
                    array = np.lib.format.read_array(source, allow_pickle=False)
                except ValueError:
                    scan.gaps.add("unreadable or object array in archive")
                    continue
                array_values(scan, array, member.filename)


def gzip_values(scan, path):
    with gzip.open(path, "rb") as raw:
        inner = raw.read(4096)
    if b"\0" in inner:
        scan.gaps.add("unsupported binary format")
        return
    with gzip.open(path, "rb") as raw:
        limited = _LimitedReader(raw, MAX_MEMBER)
        with io.TextIOWrapper(io.BufferedReader(limited), encoding="utf-8-sig", newline="") as handle:
            text_values(scan, handle, MAX_JSON)
        if limited.truncated:
            scan.gaps.add("compressed file truncated at 64 MiB")


def read_file(search, path, size):
    scan = FileScan(search)
    try:
        with open(path, "rb") as handle:
            prefix = handle.read(4096)
        if prefix.startswith(b"\x93NUMPY"):
            numpy_values(scan, path, False)
        elif prefix.startswith(b"PK\x03\x04"):
            numpy_values(scan, path, True)
        elif prefix.startswith(b"\x1f\x8b"):
            gzip_values(scan, path)
        elif b"\0" in prefix:
            scan.gaps.add("unsupported binary format")
        else:
            with open(path, encoding="utf-8-sig", newline="") as handle:
                text_values(scan, handle, size)
    except UnicodeError:
        scan.gaps.add("unsupported encoding or binary format")
    except (csv.Error, ValueError, RecursionError, zipfile.BadZipFile, gzip.BadGzipFile, ET.ParseError) as error:
        scan.gaps.add("could not parse file ({})".format(error))
    except (ArithmeticError, OSError, EOFError, RuntimeError) as error:
        scan.gaps.add(str(error))
    except Exception as error:
        # Keep findings from the other files if a particular reader fails.
        scan.gaps.add("reader failed ({})".format(type(error).__name__))
    scan.finish()
    return scan


def has_coverage_gap(report):
    return any(gap != SHORT_GAP for gap in report.get("gaps", ()))


def check_outputs(folder, outputs, command):
    search = Search(command, experiment_seeds(folder))
    reports = {}
    # Only hold one file in memory. A later ordered match can supply another
    # seed for an earlier file, regardless of the order of the output names.
    for name, desc in outputs.items():
        scan = read_file(search, os.path.join(folder, name), desc["bytes"])
        seeds = search.extended.copy()
        had_series = bool(scan.series)
        if had_series:
            scan.advanced(list(search.index.bank(seeds)))
        scan.series.clear()
        reports[name] = (scan, seeds, had_series)

    files = {}
    for name, (scan, seeds, had_series) in reports.items():
        missing = search.extended - seeds
        if missing and had_series:
            other = Search(command)
            other.index = search.index
            earlier = read_file(other, os.path.join(folder, name), outputs[name]["bytes"])
            earlier.advanced(list(search.index.bank(missing)))
            scan.gaps.update(earlier.gaps)
            scan.matches.extend(h for h in earlier.matches if h["kind"] not in ("ordered", "diff", "log"))
        result = files[name] = scan.result()
        if result["matches"]:
            hit = result["matches"][0]
            print("record_run: RNG match in {!r}, {!r}, {} values, {} seed {} (see run.json)".format(
                name, hit["series"], hit["count"], hit["generator"], hit["seed"]), file=sys.stderr)
    if any(f["matches"] for f in files.values()):
        status = "match"
    elif all(f["status"] == "unchecked" for f in files.values()):
        status = "unchecked"
    else:
        status = "partial" if any(has_coverage_gap(f) for f in files.values()) else "no_match"
    return {"rng": dict(status=status, search=search.parameters(), files=files)}


if __name__ == "__main__":
    if sys.argv[1:] == ["--prepare"]:
        print(Index().checksum)
    else:
        json.dump(check_outputs(**json.load(sys.stdin)), sys.stdout, allow_nan=False)
