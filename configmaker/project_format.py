"""Project format 1. Shared by configmaker, raw workflow entry points and BFQ.

No dataframe parsing or implicit conversion at the file boundary.
"""
import csv
from pathlib import Path
import re


def read_samples(path):
    rows = {}
    with open(path, encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, delimiter="\t", strict=True)
        try:
            fields = next(reader, [])
            if not fields or fields[0] != "Sample_ID":
                raise ValueError(f"{path}: expected Sample_ID as the first column")
            if len(set(fields)) != len(fields) or not all(f.strip() for f in fields):
                raise ValueError(f"{path}: duplicate or blank column header")
            for cells in reader:
                if len(cells) != len(fields):
                    raise ValueError(f"{path}:{reader.line_num}: expected {len(fields)} columns, got {len(cells)}")
                sid = cells[0]
                if not sid.strip() or sid in rows:
                    raise ValueError(f"{path}:{reader.line_num}: blank or duplicate Sample_ID {sid!r}")
                rows[sid] = dict(zip(fields, cells))
        except csv.Error as error:
            raise ValueError(f"{path}:{reader.line_num}: malformed TSV: {error}") from error
    if not rows:
        raise ValueError(f"{path}: no samples")
    return rows


def write_samples(path, rows):
    fields = list(next(iter(rows.values())))
    with open(path, "w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows.values())


def discover_read_sets(project_dir, sample):
    """Group by the actual directory, stem (including sample number/lane) and chunk."""
    if not sample.strip() or Path(sample).name != sample or sample in (".", ".."):
        raise ValueError(f"Invalid sample name for discovery: {sample!r}")
    project = Path(project_dir)
    run = project.parent.name
    flat = re.compile(re.escape(sample) + r"(?:_(?:R[12]|I1)|_S\d+(?:_L\d{3})?_(?:R[12]|I1)_001)\.fastq\.gz")
    nested = re.compile(re.escape(sample) + r".*_(?:R[12]|I1)_001\.fastq\.gz")
    files = [p for p in project.iterdir() if flat.fullmatch(p.name)]
    folder = project / sample
    if folder.is_dir():
        files.extend(p for p in folder.iterdir() if nested.fullmatch(p.name))
    groups = {}
    for path in sorted(files):
        if not path.is_file():
            raise ValueError(f"Missing FASTQ file {path}")
        match = re.search(r"_(R[12]|I1)(_001)?\.fastq\.gz$", path.name)
        stem = path.name[:match.start()]
        key = (path.parent, stem, match[2])
        record = groups.setdefault(key, dict(run=run, flowcell_id=run.split("_")[-1],
                                             project_id=project.name, reads={}))
        lane = re.search(r"_(L\d{3})$", stem[len(sample):])
        if lane:
            record["lane"] = lane[1]
        role = match[1]
        if role in record["reads"]:
            raise ValueError(f"{sample}: ambiguous {role} for {path}")
        record["reads"][role] = {"path": str(path.relative_to(project.parent.parent))}
    if len(groups) > 1 and any(key[2] is None for key in groups):
        raise ValueError(f"{sample}: ambiguous renamed and numbered FASTQs in {project}")
    return list(groups.values())


def _validate_set(label, record, paired, assigned):
    if not isinstance(record, dict) or set(record) - {"reads", "lane", "run", "flowcell_id", "project_id"}:
        raise ValueError(f"{label}: expected a read set with reads and optional provenance")
    for name in ("run", "flowcell_id", "project_id", "lane"):
        if name in record and (not isinstance(record[name], str) or not record[name].strip()):
            raise ValueError(f"{label}: supply a nonblank {name} or omit it")
    reads = record.get("reads")
    required = {"R1", "R2"} if paired else {"R1"}
    if not isinstance(reads, dict) or set(reads) - {"I1"} != required:
        raise ValueError(f"{label}: read_geometry requires {sorted(required)} with optional I1")
    stems = set()
    for role, read in reads.items():
        if not isinstance(read, dict) or set(read) - {"path", "md5"}:
            raise ValueError(f"{label}: expected {role} path and optional md5")
        path = read.get("path")
        if (not isinstance(path, str) or not path.strip() or "\0" in path or
                Path(path).is_absolute() or ".." in Path(path).parts or not Path(path).name):
            raise ValueError(f"{label}: invalid {role} path {path!r}, expected a path relative to fastq_dir")
        if Path(path) in assigned:
            raise ValueError(f"{label}: conflicting FASTQ assignment {path}")
        assigned.add(Path(path))
        if "md5" in read and (not isinstance(read["md5"], str) or not re.fullmatch("[a-fA-F0-9]{32}", read["md5"])):
            raise ValueError(f"{label}: invalid {role} md5")
        # Standalone reads can have arbitrary filenames. Check explicit converter tokens when present.
        token = re.search(r"_(R[12]|I1)(_\d+)?\.f(?:ast)?q(?:\.gz)?$", path)
        if token:
            if role != token[1]:
                raise ValueError(f"{label}: {role} does not match {path}")
            stems.add((path[:token.start()], token[2]))
    if len(stems) > 1:
        raise ValueError(f"{label}: mismatched mate/index filenames")


def validate_reads(config):
    if type(config.get("project_format")) is not int or config["project_format"] != 1:
        raise ValueError("Expected integer project_format: 1. Regenerate the project with current configmaker.")
    if "fastq_dir" in config and (not isinstance(config["fastq_dir"], str) or not config["fastq_dir"].strip()):
        raise ValueError("fastq_dir must be a nonblank path")
    geometry = config.get("read_geometry")
    if (not isinstance(geometry, list) or len(geometry) not in (1, 2)
            or any(type(n) is not int or n < 1 for n in geometry)):
        raise ValueError("read_geometry must contain one or two positive integer lengths")
    samples = config.get("samples")
    if not isinstance(samples, dict) or not samples:
        raise ValueError("Expected a nonempty samples mapping")
    assigned = set()
    for sid, sample in samples.items():
        if not isinstance(sid, str) or not sid.strip():
            raise ValueError(f"Sample key {sid!r} must be nonblank text. Quote numeric YAML sample keys.")
        if (not isinstance(sample, dict) or set(sample) != {"read_sets"}
                or not isinstance(sample["read_sets"], list) or not sample["read_sets"]):
            raise ValueError(f"{sid}: expected only a nonempty read_sets list. Put annotations in samples.tsv.")
        for index, record in enumerate(sample["read_sets"]):
            _validate_set(f"{sid}.read_sets[{index}]", record, len(geometry) == 2, assigned)


def read_project(config, path="samples.tsv"):
    validate_reads(config)
    rows = read_samples(path)
    if rows.keys() != config["samples"].keys():
        raise ValueError(f"Sample_ID mismatch: only in {path}: {sorted(rows.keys() - config['samples'].keys())}, "
                         f"only in config: {sorted(config['samples'].keys() - rows.keys())}")
    return rows
