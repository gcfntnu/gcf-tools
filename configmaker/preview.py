"""Read-only project configuration preview before sequencing data arrives."""
from types import SimpleNamespace

import oyaml as yaml
import pandas as pd

from configmaker.validation import _read, validate_inputs

from configmaker.configmaker import (annotation_rows, apply_workflow_selection, create_default_config,
                                    merge_samples_with_submission_form, resolve_project_organism)
from configmaker.project_config import settings
from configmaker.libprep import LibprepConfig
from configmaker.project_pairs import (PhysicalGeometryRequired, derive_project_geometry,
                                      validate_project_workbook)


def preview_project_config(project_id, samplesheet, workbook=None, *, libprep_config, run_info=None, machine=None, shared_sheet=False):
    """Return a JSON-compatible result; only a generated result contains YAML."""
    if shared_sheet:
        forms = [] if workbook is None else [workbook]
        validated = validate_inputs([samplesheet], forms, project_ids=[project_id], require_workbook=workbook is not None)
    else:
        validated = validate_project_workbook(project_id, samplesheet, workbook)
    report = validated.to_dict()
    report.update(kind="config_preview", preview_api_version=1, status="invalid", yaml=None,
                  runtime_inputs=["read_sets with FASTQ paths and checksums", "observed run and instrument metadata"])
    overrides = validated.project_settings.get(project_id, {})
    report["overrides"] = [{"path": ".".join(path), "value": value}
                           for path, value in settings(overrides)]
    if not validated.ok:
        return report
    try:
        if libprep_config is None:
            raise PhysicalGeometryRequired("Supply the workflow-owned libprep configuration.")
        snapshot = libprep_config if isinstance(libprep_config, LibprepConfig) else LibprepConfig.load(libprep_config)
        report["inputs"].append(dict(kind="libprep_config", path=snapshot.source, sha256=snapshot.sha256))
        if run_info is not None:
            _, run_info = _read(run_info, "run_info", validated)
            report["inputs"].append(validated.inputs[-1])
            if run_info is None:
                report["errors"] = validated.to_dict()["errors"]
                return report
        sheet = validated.sheets[0]
        if shared_sheet:
            sheet = dict(sheet, records=[row for row in sheet["records"] if row["Sample_Project"] == project_id])
        reads = derive_project_geometry(sheet, run_info)
        options = validated.custom_options
        selection = snapshot.select(options.get("Libprep"), reads)
        args = SimpleNamespace(_validation=validated, project_id=[project_id], new_project_id=None,
                               libkit=None, libprep_config=snapshot.source, organism=options.get("Organism"),
                               machine=machine, keep_batch=False, subsample=None, PI="NA",
                               contributor=None, title=None, summary="NA")
        resolve_project_organism(args, options, lambda: reads, snapshot=snapshot, overrides=[overrides])
        samples = {item["sample_id"]: {"Sample_ID": item["sample_id"]}
                   for item in validated.summary["planned_samples"]}
        if workbook is None:
            merged = pd.DataFrame.from_dict(samples, orient="index")
            descriptors = {}
        else:
            merged, descriptors = merge_samples_with_submission_form(samples, args)
        config = create_default_config(merged, options, args, descriptors=descriptors, planned_reads=reads)
        apply_workflow_selection(config, selection, [overrides])
        report.update(yaml=yaml.safe_dump(config), annotations=annotation_rows(merged), status="generated")
    except PhysicalGeometryRequired as error:
        report.update(status="needs_input", missing=str(error))
    except (OSError, ValueError, TypeError, yaml.YAMLError) as error:
        report["errors"].append(dict(severity="error", code="preview.configuration", project_id=project_id,
                                     message=str(error)))
    return report
