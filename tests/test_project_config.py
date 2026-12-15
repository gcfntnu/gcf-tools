import csv
import io

import pytest
from openpyxl import load_workbook

from configmaker.project_config import (ProjectConfigError, custom_config_rows, merge_settings,
                                        parse_project_yaml, read_custom_config)
from configmaker.validation import validate_inputs
from test_project_pairs import A, B, pair
from test_validation import customer_row, submission_form


@pytest.mark.parametrize("content,path", [
    ("project_id: bogus", "project_id"), ("workflow: ../other", "workflow"),
    ("organism_inventory: {version: bogus}", "organism_inventory.version"),
    ("workflow: {nested: value}", "workflow"), ("workflow: false", "workflow"), ("project_notes: bogus", "project_notes"),
    ("quant: []", "quant"), ("quant: {batch: false}", "quant.batch"),
    ("docker: {unknown: image}", "docker.unknown"), ("ext_dir: here", "ext_dir"),
    ("quant: {method: [a]}", "quant.method"), ("db: {reference_db: {new: 5}}", "db.reference_db"),
    ("new: {x: 1, x: 2}", "new.x"), ("[1]", ""), ("one: 1\n---\ntwo: 2", ""),
    ("x: !!bool bogus", "x"), ("? !!str [a, b]\n: value", ""),
    ("x: &a [*a]", ""), ("x: !!timestamp 2024-10-01", "x"),
])
def test_invalid_mapping_identifies_project_and_path(content, path):
    with pytest.raises(ProjectConfigError) as error:
        parse_project_yaml(A, content)
    assert error.value.project == A and error.value.path == path


def test_csv_roundtrip_recursive_merge_and_list_replacement():
    source = 'quant: {batch: {method: adjust}, method: new}\nnew: {values: [true, "007", 2, "a,b", null]}'
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows(custom_config_rows(source))
    marker, record = list(csv.reader(io.StringIO(stream.getvalue(), newline="")))
    assert marker == ["[CustomConfig]"]
    assert len(record) == 1
    override = read_custom_config([record])
    target = {"quant": {"batch": {"name": "Flowcell_ID"}}, "new": {"values": [4, 5], "sibling": True}}
    merge_settings(target, override)
    assert target == {"quant": {"batch": {"name": "Flowcell_ID", "method": "adjust"}, "method": "new"},
                      "new": {"values": [True, "007", 2, "a,b", None], "sibling": True}}


def test_legacy_shared_sheet_requires_unambiguous_notes_owner(tmp_path):
    sheet, form = pair(tmp_path, A, "alpha", "AAAAAAAA")
    with sheet.open("a", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["beta", B, "1", "CCCCCCCC", "ACGTACGT"])
        writer.writerows(custom_config_rows("quant: {method: custom}"))
    submission_form(form, [customer_row("alpha", project=A), customer_row("beta", project=B)])
    for project in (A, B):
        report = validate_inputs(sheet, form, [project])
        assert report.ok, report.render_text()
        assert report.project_settings[project] == {"quant": {"method": "custom"}}
        assert [sample["project_ids"] for sample in report.summary["planned_samples"]] == [[project]]
    assert validate_inputs(sheet, form, [A, B]).ok
    book = load_workbook(form)
    book.create_sheet("Project Notes")["A1"] = "one cell for two projects"
    book.save(form)
    report = validate_inputs(sheet, form, [A])
    assert not report.ok and "notes.ambiguous" in report.render_text()


def test_duplicate_section_is_invalid(tmp_path):
    sheet, form = pair(tmp_path, A, "alpha", "AAAAAAAA")
    with sheet.open("a", newline="") as out:
        writer = csv.writer(out)
        writer.writerows(custom_config_rows("x: true"))
        writer.writerows(custom_config_rows("x: true"))
    result = validate_inputs(sheet, form)
    assert not result.ok and "config.duplicate_section" in result.render_text()


@pytest.mark.parametrize("record", [[A, "x: true"], ["quant: a", "x: b"]])
def test_rejects_extra_columns_in_both_intake_paths(tmp_path, record):
    from configmaker.samplesheet import validate_samplesheet
    sheet, form = pair(tmp_path, A, "alpha", "AAAAAAAA")
    with sheet.open("a", newline="") as out:
        csv.writer(out).writerows([["[CustomConfig]"], record])
    for report in (validate_samplesheet(sheet), validate_inputs(sheet, form)):
        assert not report.ok and "one YAML field" in str(report.to_dict()["errors"])
