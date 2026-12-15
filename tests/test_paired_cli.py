"""Installed format 1 contract, with an independent paired-record oracle."""
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
import yaml
from configmaker.project_format import read_samples
from openpyxl import load_workbook

FIXTURE = Path(__file__).parent / "fixtures/paired"
RUN = "990101_SYNTHETIC_0001_ASYNTHETIC"
PROJECT = "GCF-2099-001"
SAMPLES = ("001", "001A", "CTRL")
EXPECTED = {
    "001": {"External_ID": "007", "Sample_Group": "control", "Concentration": "11"},
    "001A": {"External_ID": "008", "Sample_Group": "treated", "Concentration": "22"},
    "CTRL": {"External_ID": "009", "Sample_Group": "control", "Concentration": "33"},
}


def contents(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def assert_pairs(first, second, sample):
    """No producer/configmaker imports; validate records, order and identity."""
    sequences = []
    for mate, path, length in [(1, first, 75), (2, second, 150)]:
        lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
        assert len(lines) == 24 * 4
        observed = []
        for index in range(24):
            header, sequence, plus, quality = lines[index * 4:index * 4 + 4]
            assert header == f"@synthetic:{sample}:{index + 1:04d}/{mate}"
            assert plus == "+"
            assert len(sequence) == len(quality) == length
            assert set(sequence) <= set("ACGT")
            assert all(33 <= ord(char) <= 126 for char in quality)
            observed.append(sequence)
        assert len(set(observed)) == 24
        sequences.append(observed)
    assert sequences[0] != [sequence[:75] for sequence in sequences[1]]


def assert_inputs(root):
    provenance = json.loads((root / "provenance.json").read_text())
    actual = {name: hashlib.sha256(data).hexdigest() for name, data in contents(root).items()
              if name != "provenance.json"}
    assert actual == provenance["sha256"]
    run = root / RUN
    manifest = dict(line.split() for line in (run / f"md5sum_{PROJECT}_fastq.txt").read_text().splitlines())
    assert len(manifest) == 6
    for sample in SAMPLES:
        first, second = [run / PROJECT / f"{sample}_R{mate}.fastq.gz" for mate in (1, 2)]
        assert_pairs(first, second, sample)
        for path in (first, second):
            assert manifest[hashlib.md5(path.read_bytes()).hexdigest()] == f"{PROJECT}/{path.name}"
    book = load_workbook(run / "Sample-Submission-Form.xlsx")
    customer = book["Sample-Submission-Form"]
    assert [customer.cell(row, 1).value for row in range(16, 19)] == list(SAMPLES)
    assert [customer.cell(row, 5).value for row in range(16, 19)] == [10, 20, 30]
    assert [row for row in book["INFO (GCF-lab only)"].values] == [
        ("Sample_ID", "Concentration"), ("001", 11), ("001A", 22), ("CTRL", 33)]


@pytest.fixture
def example(tmp_path):
    source = tmp_path / "input"
    shutil.copytree(FIXTURE, source)
    work = tmp_path / "analysis"
    shutil.copytree(source / "workflow", work / "src/gcf-workflows")
    return source, work


def cli(source, work, *extra):
    command = [str(Path(sys.executable).parent / "configmaker.py"), str(source / RUN),
               "--project-id", PROJECT, *extra]
    result = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=30)
    # Retain diagnostics outside the output tree, including failed examples.
    (work.parent / "cli-transcript.txt").write_text(result.stdout + result.stderr)
    return result


def assert_outputs(source, work, samples=SAMPLES, submission_form="Sample-Submission-Form.xlsx"):
    config = yaml.safe_load((work / "config.yaml").read_text())
    assert config["project_id"] == [PROJECT]
    assert config["experiment_title"] == PROJECT
    assert config["organism"] == "homo_sapiens"
    assert config["read_geometry"] == [75, 150]
    assert all(type(length) is int for length in config["read_geometry"])
    assert config["workflow"] == "rnaseq"
    assert config["library_layout"] == "paired"
    assert config["libprepkit"] == "Synthetic"
    assert config["filter"]["subsample_fastq"] == "skip"
    assert config["filter"]["trim"]["fastp"]["params"] == "-q 17"
    assert config["quant"]["batch"] == {"method": "skip"}
    assert config["multiple_flowcells"] is False
    assert config["fastq_dir"] == "data/raw/fastq"
    kit = (source / "workflow/libprep.config").read_bytes()
    assert (work / "src/gcf-workflows/libprep.config").read_bytes() == kit
    selection = config["libprep_selection"]
    assert selection["sha256"] == hashlib.sha256(kit).hexdigest()
    assert selection["entry"] == "Synthetic PE"
    assert selection["workflow"] == "rnaseq"
    assert selection["read_geometry"] == [75, 150]
    assert set(config["samples"]) == set(samples)
    assert type(config["project_format"]) is int and config["project_format"] == 1
    with (work / "samples.tsv").open(encoding="utf-8", newline="") as handle:
        rows = {row["Sample_ID"]: row for row in csv.DictReader(handle, delimiter="\t")}
    assert list(rows) == list(config["samples"]) == list(samples)
    for sample in samples:
        row = rows[sample]
        entry, = config["samples"][sample]["read_sets"]
        assert entry["project_id"] == PROJECT
        assert entry["run"] == RUN and entry["flowcell_id"] == "ASYNTHETIC"
        assert "lane" not in entry
        for key, value in EXPECTED[sample].items():
            assert row[key] == value
        for mate in (1, 2):
            key = f"R{mate}"
            relative = f"{RUN}/{PROJECT}/{sample}_{key}.fastq.gz"
            assert entry["reads"][key]["path"] == relative
            link = work / config["fastq_dir"] / relative
            original = source / relative
            assert link.is_symlink() and link.is_file()
            assert link.resolve() == original.resolve()
            digest = hashlib.md5(original.read_bytes()).hexdigest()
            assert entry["reads"][key]["md5"] == digest
        assert_pairs(work / config["fastq_dir"] / entry["reads"]["R1"]["path"],
                     work / config["fastq_dir"] / entry["reads"]["R2"]["path"], sample)
    assert len(list((work / "data/raw/fastq").rglob("*.fastq.gz"))) == len(samples) * 2
    snakefile = (work / "Snakefile").read_text()
    for expected in ('config.yaml', 'src/gcf-workflows/rnaseq/rnaseq.smk'):
        assert expected in snakefile
    assert (work / "src/gcf-workflows/rnaseq/rnaseq.smk").is_file()
    summary = json.loads((work / "configmaker.analysis-summary.json").read_text())
    assert summary == {
        "schema_version": 1, "kind": "fastq_discovery", "sample_count": len(samples),
        "planned_sample_count": 3, "missing_sample_ids": sorted(set(SAMPLES) - set(samples)),
        "samples": [{"sample_id": sample, "flowcells": [RUN]} for sample in samples],
        "project_ids": [PROJECT], "read_geometry": [75, 150], "run_read_geometry": [75, 150],
        "metadata_inputs": [
            {"kind": kind, "path": str(source / RUN / filename),
             "sha256": hashlib.sha256((source / RUN / filename).read_bytes()).hexdigest(),
             "size_bytes": (source / RUN / filename).stat().st_size}
            for kind, filename in (("samplesheet", "SampleSheet.csv"),
                                   ("submission_form", submission_form))
        ],
        "samplesheet_options": {"Libprep": "Synthetic", "Organism": "Homo sapiens"},
        "libprep_selection": {
            "source": str(work / "src/gcf-workflows/libprep.config"),
            "sha256": hashlib.sha256(kit).hexdigest(), "kit": "Synthetic", "entry": "Synthetic PE",
            "read_geometry": [75, 150], "workflow": "rnaseq",
        },
    }
    assert f"FASTQ discovery: {len(samples)} of 3 planned" in (work / ".configmaker.log").read_text()


def test_paired_example_installed_cli_format_one(example):
    source, work = example
    assert_inputs(source)
    before = contents(source)
    result = cli(source, work)
    assert result.returncode == 0, result.stdout + result.stderr
    assert_outputs(source, work)
    assert contents(source) == before


def test_config_preview_matches_real_project_initialization(example):
    from configmaker.preview import preview_project_config

    source, work = example
    run = source / RUN
    sheet = run / "SampleSheet.csv"
    from configmaker.project_config import custom_config_rows

    notes = 'First paragraph — café\n\n[upload:SYN0001] <literal>'
    form = run / "Sample-Submission-Form.xlsx"
    book = load_workbook(form)
    book.create_sheet("Project Notes")["A1"] = notes
    book.save(form)
    sheet.write_text("[Reads]\n75\n150\n" + sheet.read_text())
    with sheet.open("a", newline="") as stream:
        csv.writer(stream).writerows(custom_config_rows(
            'quant: {method: custom}\nfuture: {values: [1, true, "007", "a,b"]}'))

    fixture = preview_project_config(PROJECT, sheet, run / "Sample-Submission-Form.xlsx",
                                     libprep_config=work / "src/gcf-workflows/libprep.config")
    assert fixture["status"] == "generated", fixture
    before = yaml.safe_load(fixture["yaml"])
    result = cli(source, work)
    assert result.returncode == 0, result.stderr
    actual = yaml.safe_load((work / "config.yaml").read_text())
    for key in ("project_id", "read_geometry", "workflow", "organism", "filter", "libprep_selection", "quant", "future", "project_notes"):
        assert before[key] == actual[key]
    assert actual["quant"]["method"] == "custom" and "batch" in actual["quant"]
    assert actual["future"] == {"values": [1, True, "007", "a,b"]}
    assert actual["project_notes"] == notes
    assert before["samples"] == {sid: {} for sid in actual["samples"]}
    assert "project_format" not in before and "fastq_dir" not in before
    assert "organism_inventory" not in before
    assert "organism_inventory" not in actual
    assert fixture["annotations"] == read_samples(work / "samples.tsv")


@pytest.mark.parametrize("qualified", [False, True])
def test_canonical_legacy_pair_ignores_unselected_metadata_backups(example, qualified):
    source, work = example
    run = source / RUN
    sheet = run / ((PROJECT + "_" if qualified else "") + "SampleSheet_alternate.csv")
    sheet.write_text("An unrelated historical backup,not selected\n")
    (run / "Sample-Submission-Form_backup.xlsx").write_bytes(b"Unrelated backup, not selected")
    before = contents(source)
    result = cli(source, work)
    assert result.returncode == 0, result.stdout + result.stderr
    assert_outputs(source, work)
    assert contents(source) == before


def test_paired_fixture_regeneration(tmp_path):
    from paired_fixture import create_fixture
    regenerated = create_fixture(tmp_path / "regenerated")
    assert contents(regenerated) == contents(FIXTURE)
    assert_inputs(regenerated)


@pytest.mark.parametrize("existing", [False, True])
def test_paired_invalid_metadata_preserves_output(example, existing):
    source, work = example
    form = source / RUN / "Sample-Submission-Form.xlsx"
    book = load_workbook(form)
    book["Sample-Submission-Form"]["A16"] = "WRONG"
    book.save(form)
    if existing:
        (work / "config.yaml").write_text("existing: keep\n")
        (work / "data").mkdir()
        (work / "data/sentinel").write_text("keep\n")
    before, inputs = contents(work), contents(source)
    result = cli(source, work)
    assert result.returncode == 2
    assert "sample.merge_loss" in result.stderr
    assert contents(work) == before
    assert contents(source) == inputs


@pytest.mark.parametrize("remaining", [(), ("001A", "CTRL")])
def test_paired_empty_and_partial_discovery(example, remaining):
    source, work = example
    for sample in set(SAMPLES) - set(remaining):
        for mate in (1, 2):
            (source / RUN / PROJECT / f"{sample}_R{mate}.fastq.gz").unlink()
    before, inputs = contents(work), contents(source)
    result = cli(source, work)
    if remaining:
        assert result.returncode == 0, result.stdout + result.stderr
        assert_outputs(source, work, remaining)
    else:
        assert result.returncode == 2
        assert "FASTQ discovery failed" in result.stderr
        assert contents(work) == before
    assert contents(source) == inputs


@pytest.mark.parametrize("damage", ["mate_id", "count", "quality"])
def test_pair_oracle_rejects_corruption(example, damage):
    source, _ = example
    first = source / RUN / PROJECT / "001_R1.fastq.gz"
    second = source / RUN / PROJECT / "001_R2.fastq.gz"
    lines = gzip.decompress(second.read_bytes()).decode().splitlines()
    if damage == "mate_id":
        lines[0] = "@synthetic:001A:0001/2"
    elif damage == "count":
        lines = lines[:-4]
    else:
        lines[3] = lines[3][:-1]
    second.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode(), mtime=0))
    with pytest.raises(AssertionError):
        assert_pairs(first, second, "001")


def test_expanded_bcl_convert_files_remain_one_logical_sample_in_config_and_table(example):
    """Four converter oligos do not require four workbook rows or analyses."""
    from configmaker.indexes import normalize_indexes

    source, work = example
    run = source / RUN
    sheet = run / 'SampleSheet.csv'
    original = sheet.read_text().split('[Data]', 1)[0]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(['Sample_ID', 'Sample_Project', 'index'])
    for sample in SAMPLES:
        for assignment in normalize_indexes('SI-GA-A1') if sample == '001' else [{'index': 'CCCCCCCC'}]:
            writer.writerow([sample, PROJECT, assignment['index']])
    sheet.write_text(original + '[Data]\n' + buffer.getvalue())
    for mate in (1, 2):
        first = run / PROJECT / f'001_R{mate}.fastq.gz'
        content = first.read_bytes()
        first.rename(run / PROJECT / f'001_S1_R{mate}_001.fastq.gz')
        for ordinal in range(2, 5):
            (run / PROJECT / f'001_S{ordinal}_R{mate}_001.fastq.gz').write_bytes(content)
    result = cli(source, work)
    assert result.returncode == 0, result.stderr
    config = yaml.safe_load((work / 'config.yaml').read_text())
    assert set(config['samples']) == set(SAMPLES)
    sets = config["samples"]["001"]["read_sets"]
    assert len(sets) == 4
    for i, record in enumerate(sets, 1):
        for role in ("R1", "R2"):
            assert record["reads"][role]["path"].endswith(f"/001_S{i}_{role}_001.fastq.gz")
    assert list(read_samples(work / "samples.tsv")) == list(SAMPLES)


def test_project_workflow_and_command_line_overrides(example):
    from configmaker.project_config import custom_config_rows
    from configmaker.preview import preview_project_config

    source, work = example
    run = source / RUN
    sheet = run / "SampleSheet.csv"
    sheet.write_text("[Reads]\n75\n150\n" + sheet.read_text())
    with sheet.open("a", newline="") as out:
        csv.writer(out).writerows(custom_config_rows("workflow: metagenome\nnew: {a: sheet, labels: [sheet]}"))
    report = preview_project_config(PROJECT, sheet, libprep_config=work / "src/gcf-workflows/libprep.config")
    assert report["status"] == "generated", report
    preview = yaml.safe_load(report["yaml"])
    assert preview["workflow"] == "metagenome" and preview["libprep_selection"]["workflow"] == "rnaseq"
    assert set(preview["samples"]) == set(SAMPLES)
    assert "project_notes" not in preview
    assert all("External_ID" not in sample for sample in preview["samples"].values())
    overrides = work / "manual settings.yaml"
    overrides.write_text("workflow: default\nnew: {a: file, b: file, labels: [one, two]}\n")
    result = cli(source, work, "--config-override", str(overrides),
                 "--config-override", "{new: {b: inline, labels: [last]}}")
    assert result.returncode == 0, result.stderr
    actual = yaml.safe_load((work / "config.yaml").read_text())
    assert actual["workflow"] == "default"
    assert "src/gcf-workflows/default/default.smk" in (work / "Snakefile").read_text()
    assert actual["libprep_selection"]["workflow"] == "rnaseq"
    assert actual["new"] == {"a": "file", "b": "inline", "labels": ["last"]}
    assert actual.get("db") == preview.get("db")
    failed = cli(source, work, "--config-override", "project_id: NO")
    assert failed.returncode and "Protected configuration path" in failed.stderr


def test_shared_sheet_override_reaches_each_generated_project(example):
    from configmaker.preview import preview_project_config
    from configmaker.project_config import custom_config_rows
    source, first = example
    second = first.parent / "second"
    shutil.copytree(first, second)
    run = source / RUN
    other = "GCF-2099-002"
    sheet = run / "SampleSheet.csv"
    sheet.write_text("[Reads]\n75\n150\n" + sheet.read_text().replace("CTRL," + PROJECT, "CTRL," + other))
    with sheet.open("a", newline="") as out:
        csv.writer(out).writerows(custom_config_rows("quant: {method: shared}\nfuture: {level: 3}"))
    form = run / "Sample-Submission-Form.xlsx"
    book = load_workbook(form)
    book["Sample-Submission-Form"]["D18"] = other
    book.save(form)
    sheet = sheet.rename(run / f"SampleSheet_{PROJECT}_{other}.csv")
    form = form.rename(run / f"{PROJECT}_{other}_Sample-Submission-Form.xlsx")
    (run / other).mkdir()
    for fastq in (run / PROJECT).glob("CTRL_*.fastq.gz"):
        fastq.rename(run / other / fastq.name)
    for project, work, samples in ((PROJECT, first, {"001", "001A"}), (other, second, {"CTRL"})):
        if project == other:
            # BFQ can retain the original uploads alongside its canonical working copies.
            shutil.copyfile(sheet, run / "SampleSheet.csv")
            shutil.copyfile(form, run / "Sample-Submission-Form.xlsx")
        preview = preview_project_config(project, sheet, form, shared_sheet=True,
                                         libprep_config=work / "src/gcf-workflows/libprep.config")
        assert preview["status"] == "generated", preview
        result = subprocess.run([str(Path(sys.executable).parent / "configmaker.py"), str(run), "-p", project],
                                cwd=work, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stderr
        for conf in (yaml.safe_load(preview["yaml"]), yaml.safe_load((work / "config.yaml").read_text())):
            assert conf["project_id"] == [project] and set(conf["samples"]) == samples
            assert conf["quant"]["method"] == "shared" and conf["future"] == {"level": 3}


def test_literal_workbook_cells_and_descriptor_order(tmp_path):
    from format_one import make_runs, IDS, VALUES

    run, _ = make_runs(tmp_path, kit="Synthetic")
    work = tmp_path / "project"
    shutil.copytree(FIXTURE / "workflow", work / "src/gcf-workflows")
    result = subprocess.run([sys.executable, "-m", "configmaker.configmaker", str(run), "-p", PROJECT],
                            cwd=work, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    config = yaml.safe_load((work / "config.yaml").read_text())
    assert tuple(config["samples"]) == IDS
    assert config["descriptors"]["Submitted_Dose"]["dtype"] == "numerical"
    with (work / "samples.tsv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    fields = rows[0]
    assert fields[0:2] == ["Sample_ID", "Submitted_Dose"]
    assert "Submitted_Missing" not in fields
    for i, sid in enumerate(IDS):
        row = dict(zip(fields, rows[i + 1]))
        assert row["Sample_ID"] == sid
        assert row["Submitted_Literal"] == row["Submitted_Dose"] == VALUES[i]
        assert row["Concentration"] == "20.0" and row["Submitted_Typed"] == "true"
        assert row["Customer_Comments"] == ('α "quoted"\tfield' if not i else "")
        assert row["Fragment_SD"] == ("200", "", "20.0", "<5")[i]
