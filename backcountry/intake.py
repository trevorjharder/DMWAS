import csv
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import PurePosixPath
import re
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from extensions import db
from .catalogue import (
    MEASUREMENT_FIELDS, TEXT_FIELDS, allocate_slug, audit_change, boundary_error, destination_fields,
    find_conflicts, lock_region, normalize_name, optional_text,
)
from .geography import BOUNDARY_VERSION, MATCH_DISTANCE_M, REGION_SLUG, distance_metres
from .models import Destination, DestinationName, DestinationSource, ImportBatch, utc_now

MAX_UPLOAD_BYTES = 1024 * 1024
MAX_ROWS = 500
MAX_COLUMNS = 32
ISLAND_PEAKS_SOURCE = "island-peaks-snapshot"
SOURCE_KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
SOURCE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}")
HEADER_ALIASES = {"peak": "name", "meters": "elevation_m", "metres": "elevation_m"}
REQUIRED_HEADERS = {"name", "latitude", "longitude"}
SUPPORTED_HEADERS = set(TEXT_FIELDS) | set(MEASUREMENT_FIELDS) | REQUIRED_HEADERS | {"source_id", "aliases"}


def _header(values):
    fields = {}
    for position, value in enumerate(values):
        key = str(value or "").strip().casefold().replace(" ", "_").replace("-", "_")
        key = HEADER_ALIASES.get(key, key)
        if key in SUPPORTED_HEADERS:
            if key in fields:
                raise ValueError("The file has duplicate recognized column headers.")
            fields[key] = position
    return fields


def _tabular_rows(rows):
    header = None
    for number, values, formula_positions in rows:
        if number > MAX_ROWS + 3:
            raise ValueError(f"The file may contain at most {MAX_ROWS} data rows.")
        if len(values) > MAX_COLUMNS:
            raise ValueError(f"The file may contain at most {MAX_COLUMNS} columns.")
        if header is None:
            if number > 3:
                break
            columns = _header(values)
            if REQUIRED_HEADERS <= columns.keys():
                header = columns
            continue
        record = {key: values[index] if index < len(values) else None for key, index in header.items()}
        if not any(value is not None and str(value).strip() for value in record.values()):
            continue
        yield number, record, bool(formula_positions.intersection(header.values()))
    if header is None:
        raise ValueError("The first three rows must include name, latitude and longitude headers.")


def _csv_rows(raw):
    for number, row in enumerate(csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True), 1):
        yield number, row, set()


def _xlsx_rows(raw):
    with ZipFile(BytesIO(raw)) as archive:
        files = archive.infolist()
        if len(files) > 128 or sum(part.file_size for part in files) > 8 * MAX_UPLOAD_BYTES:
            raise ValueError("The workbook expands beyond the supported size.")
        for part in files:
            path = PurePosixPath(part.filename)
            if (path.is_absolute() or ".." in path.parts or "\\" in part.filename or part.flag_bits & 1
                    or path.name.casefold().endswith(".bin") or "externallinks" in part.filename.casefold()):
                raise ValueError("Use an unencrypted .xlsx without macros or external workbook links.")
    workbook = load_workbook(BytesIO(raw), read_only=True, keep_links=False, data_only=False)
    try:
        sheet = workbook["RDMW Peaks"] if "RDMW Peaks" in workbook.sheetnames else workbook.worksheets[0]
        if sheet.max_column and sheet.max_column > MAX_COLUMNS:
            raise ValueError(f"The workbook may contain at most {MAX_COLUMNS} columns.")
        sheet.reset_dimensions()
        for number, cells in enumerate(sheet.iter_rows(max_col=MAX_COLUMNS), 1):
            yield number, [cell.value for cell in cells], {
                index for index, cell in enumerate(cells) if cell.data_type == "f"
            }
    finally:
        workbook.close()


def _parse_row(number, data, formula, *, check_boundary):
    result = {"row": number, "name": str(data.get("name") or "")[:160], "errors": []}
    try:
        candidate = destination_fields(data)
        result["candidate"] = candidate
        if check_boundary and (error := boundary_error(candidate)):
            result["errors"].append(error)
        alias_field = optional_text(data, "aliases", 1000)
        values = [alias.strip() for alias in (alias_field or "").split("|") if alias.strip()]
        aliases = {normalize_name(alias): alias for alias in values}
        if len(values) > 10 or len(aliases) != len(values) or any(
            not key or len(key) > 320 or len(value) > 160 for key, value in aliases.items()
        ):
            raise ValueError("Use up to 10 different aliases of up to 160 characters each.")
        aliases.pop(normalize_name(candidate["name"]), None)
        candidate["aliases"] = list(aliases.values())
    except ValueError as error:
        result["errors"].append(str(error))
    source_id = str(data.get("source_id") if data.get("source_id") is not None else "").strip()
    if not SOURCE_ID.fullmatch(source_id):
        result["errors"].append("A reviewed stable source_id is required for import.")
    else:
        result["source_id"] = source_id
    if formula:
        result["errors"].append("Replace formulas in supported columns with reviewed values.")
    return result


def read_file(upload, *, check_boundary=True):
    if not upload or not upload.filename:
        raise ValueError("Select a CSV or Excel .xlsx file.")
    raw = upload.stream.read(MAX_UPLOAD_BYTES + 1)
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("The file is empty or larger than 1 MiB.")
    extension = PurePosixPath(upload.filename).suffix.casefold()
    if extension not in {".csv", ".xlsx"}:
        raise ValueError("Select a CSV or Excel .xlsx file.")
    try:
        source = _csv_rows(raw) if extension == ".csv" else _xlsx_rows(raw)
        rows = [_parse_row(*row, check_boundary=check_boundary) for row in _tabular_rows(source)]
    except (BadZipFile, DefusedXmlException, InvalidFileException, UnicodeError, csv.Error,
            KeyError, IndexError, OSError, RuntimeError, TypeError, SyntaxError):
        raise ValueError("The file could not be read as a valid UTF-8 CSV or Excel .xlsx.") from None
    if not rows:
        raise ValueError("No mountain rows were found.")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"The file may contain at most {MAX_ROWS} data rows.")
    return sha256(raw).hexdigest(), rows


def _name_keys(candidate):
    return {normalize_name(name) for name in [candidate["name"], *candidate["aliases"]]}


def plan_rows(source, stored):
    rows = [{**row, "errors": list(row["errors"])} for row in stored]
    eligible = [row for row in rows if not row["errors"]]
    for index, row in enumerate(eligible):
        ours = row["candidate"]
        for other in eligible[index + 1:]:
            theirs = other["candidate"]
            duplicate = (row["source_id"] == other["source_id"] or
                         bool(_name_keys(ours) & _name_keys(theirs)) or
                         distance_metres((ours["longitude"], ours["latitude"]),
                                         (theirs["longitude"], theirs["latitude"])) <= MATCH_DISTANCE_M)
            if duplicate and not row["errors"]:
                row["errors"].append(f"Possible duplicate of row {other['row']}.")
            if duplicate and not other["errors"]:
                other["errors"].append(f"Possible duplicate of row {row['row']}.")
    for row in rows:
        row["action"] = "held"
        if row["errors"]:
            continue
        candidate = row["candidate"]
        record = db.session.get(DestinationSource, (source, row["source_id"]))
        if record and record.payload == candidate:
            row["action"] = "unchanged"
            continue
        error = find_conflicts(_name_keys(candidate), candidate,
                               excluding_id=record.destination_id if record else None)
        if error:
            row["errors"].append(error)
            continue
        row["action"] = "refresh" if record else "create"
    return rows


def preview_upload(upload, form, actor_id):
    source = optional_text(form, "source", 80)
    provenance = optional_text(form, "provenance", 300)
    licence = optional_text(form, "licence", 300)
    if not SOURCE_KEY.fullmatch(source or "") or not provenance:
        raise ValueError("Provide a source key (lowercase letters, digits, dots, dashes or underscores) and provenance.")
    if source == ISLAND_PEAKS_SOURCE:
        raise ValueError("Use a different source key. This key identifies the approved island peak snapshot.")
    checksum, rows = read_file(upload)
    batch = ImportBatch(id=uuid4().hex, actor_id=actor_id, source=source, provenance=provenance,
                        licence=licence, checksum=checksum, boundary_version=BOUNDARY_VERSION,
                        rows=rows)
    db.session.add(batch)
    return batch


def commit_import(batch_id, actor_id, region_version, *, publish=False):
    region = lock_region()
    batch = db.session.get(ImportBatch, batch_id, populate_existing=True)
    if batch is None or batch.actor_id != actor_id or batch.boundary_version != BOUNDARY_VERSION:
        raise ValueError("This import preview is unavailable.")
    if batch.committed_at:
        return batch
    if region_version != str(region.edit_sequence - 1):
        raise ValueError("The catalogue changed. Reload and review the import before applying it.")
    if not batch.licence:
        raise ValueError("Record permission for reuse before applying this import.")
    planned = plan_rows(batch.source, batch.rows)
    if publish:
        for row in planned:
            if row["errors"]:
                raise ValueError(f"{row['name']} (row {row['row']}): {' '.join(row['errors'])}")
            if not row["candidate"]["attribution"]:
                raise ValueError("Every published mountain requires attribution.")
    for row in planned:
        if row["action"] not in {"create", "refresh"}:
            continue
        candidate = row["candidate"]
        key = (batch.source, row["source_id"])
        record = db.session.get(DestinationSource, key)
        if record is None:
            fields = {key: value for key, value in candidate.items() if key != "aliases"}
            mountain = Destination(slug=allocate_slug(fields["name"]), region_slug=REGION_SLUG,
                                   search_name=normalize_name(fields["name"]),
                                   status="published" if publish else "draft", **fields)
            db.session.add(mountain)
            db.session.flush()
            record = DestinationSource(source=batch.source, source_id=row["source_id"],
                                       destination_id=mountain.id, batch_id=batch.id, payload=candidate)
            db.session.add(record)
            for alias in candidate["aliases"]:
                db.session.add(DestinationName(destination_id=mountain.id, name=alias,
                                               search_name=normalize_name(alias), source=batch.provenance,
                                               public=publish))
        else:
            record.payload = candidate
            record.batch_id = batch.id
        audit_change(actor_id, record.destination_id, "import_" + row["action"],
                     {"batch_id": batch.id, "source_id": row["source_id"]})
        if publish and row["action"] == "create":
            audit_change(actor_id, record.destination_id, "publish", {"batch_id": batch.id})
    batch.rows = planned
    batch.committed_at = utc_now()
    return batch
