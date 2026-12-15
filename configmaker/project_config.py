"""Sheet-wide YAML attachment and its SampleSheet representation."""
import copy
import json
import math
import re
from pathlib import Path

import yaml


# Ship the reviewed workflow policy with the validator for offline intake.
_policy = json.loads(Path(__file__).with_name("project-config-policy.json").read_bytes())
_GENERATED = {
    "project_format", "project_id", "src_project_id", "project_notes", "samples", "wells", "descriptors",
    "metadata_inputs", "samplesheet_options", "libprep_selection",
    "machine", "organism", "multiple_flowcells", "read_geometry", "run_read_geometry",
    "libprepkit", "libprep_name", "reads", "read_orientation", "delta_readlen",
    "library_layout", "library_selection", "library_source", "library_strategy", "library_strand",
    "experiment_title", "experiment_summary", "experiment_principal_inverstigator",
    "experiment_contributor", "quant.batch.name",
}
# Keep retired keys reserved so a sheet cannot reintroduce them.
_RETIRED = {"organism_inventory"}
_PROTECTED = tuple(sorted(tuple(name.split(".")) for name in
                          _GENERATED | _RETIRED | set(_policy["leaves"]) | set(_policy["branches"])))
_SCALAR_TAGS = {"tag:yaml.org,2002:" + name for name in ("str", "bool", "int", "float", "null")}


class ProjectConfigError(ValueError):
    def __init__(self, project, path, message):
        self.project = project
        self.path = ".".join(path)
        super().__init__("{} [{}]: {}".format(project, self.path or "CustomConfig", message))


class _Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are unsupported; specify the value explicitly.")
        return super().compose_node(parent, index)


def parse_project_yaml(project, content):
    """Decode a single data mapping with unique string keys at every level."""
    def decode(node, path):
        if isinstance(node, yaml.MappingNode) and node.tag == "tag:yaml.org,2002:map":
            mapping = {}
            for key_node, value_node in node.value:
                if (not isinstance(key_node, yaml.ScalarNode) or
                        key_node.tag != "tag:yaml.org,2002:str" or not key_node.value):
                    raise ProjectConfigError(project, path, "Mapping keys must be nonempty strings.")
                key = key_node.value
                if key in mapping:
                    raise ProjectConfigError(project, path + (key,), "Duplicate YAML key.")
                mapping[key] = decode(value_node, path + (key,))
            return mapping
        if isinstance(node, yaml.SequenceNode) and node.tag == "tag:yaml.org,2002:seq":
            return [decode(child, path + (str(i),)) for i, child in enumerate(node.value)]
        if isinstance(node, yaml.ScalarNode) and node.tag in _SCALAR_TAGS:
            try:
                value = loader.construct_object(node)
            except (ValueError, KeyError, OverflowError, IndexError) as error:
                raise ProjectConfigError(project, path, "Invalid YAML scalar value.") from error
            if value is None or type(value) in (str, bool, int) or (type(value) is float and math.isfinite(value)):
                return value
        raise ProjectConfigError(project, path, "Use text, numbers, booleans, null, lists or mappings.")

    try:
        loader = _Loader(content)
        try:
            node = loader.get_single_node()
            if not isinstance(node, yaml.MappingNode):
                raise ProjectConfigError(project, (), "Expected one YAML mapping.")
            mapping = decode(node, ())
        finally:
            loader.dispose()
    except ProjectConfigError:
        raise
    except (ValueError, UnicodeError, yaml.YAMLError, RecursionError, OverflowError) as error:
        raise ProjectConfigError(project, (), str(error)) from error

    for path, value in settings(mapping, include_mappings=True):
        # Check writes at their terminal path so docker.image reports the uploaded child.
        if not isinstance(value, dict) or not value:
            for protected in _PROTECTED:
                under_protection = path[:len(protected)] == protected
                erases_child = not isinstance(value, dict) and protected[:len(path)] == path
                if under_protection or erases_child:
                    raise ProjectConfigError(project, path, "Protected configuration path {}.".format(".".join(protected)))
        if path == ("workflow",) and not (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value)):
            raise ProjectConfigError(project, path, "Expected a workflow name, such as metagenome.")
        if path in (("quant", "method"), ("db", "reference_db")) and not isinstance(value, str):
            raise ProjectConfigError(project, path, "Expected a text selection.")
        if path == ("filter", "subsample_fastq") and value != "skip" and not (
            type(value) in (int, float) and value > 0
        ):
            raise ProjectConfigError(project, path, "Expected skip or a positive subsample size.")
    return mapping


def read_override_argument(project, argument):
    """Accept a YAML mapping or a file path from a repeatable CLI option."""
    # Recognize inline mappings before treating the argument as a filename.
    inline = "\n" in argument or argument.lstrip().startswith(("{", "---", "#")) or re.search(r":(?:\s|$)", argument)
    if inline:
        return parse_project_yaml(project, argument)
    try:
        return parse_project_yaml(project, Path(argument).read_bytes())
    except OSError as error:
        raise ProjectConfigError(project, (), "Cannot read override file {!r}: {}".format(argument, error.strerror)) from error


def settings(mapping, prefix=(), *, include_mappings=False):
    """Yield supplied paths and values; lists and empty mappings are whole values."""
    for key, value in mapping.items():
        path = prefix + (key,)
        if isinstance(value, dict) and value:
            if include_mappings:
                yield path, value
            yield from settings(value, path, include_mappings=include_mappings)
        else:
            yield path, value


def custom_config_rows(content):
    """Serialize one SampleSheet-wide YAML mapping as one CSV field."""
    mapping = parse_project_yaml("SampleSheet", content)
    return [["[CustomConfig]"], [yaml.safe_dump(mapping, allow_unicode=True, sort_keys=False)]]


def read_custom_config(rows):
    if len(rows) != 1 or len(rows[0]) != 1:
        raise ProjectConfigError("SampleSheet", (), "Expected one CSV record with one YAML field. "
                                 "Remove the project-ID column or re-export the SampleSheet.")
    return parse_project_yaml("SampleSheet", rows[0][0])


def merge_settings(target, supplied):
    for key, value in supplied.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge_settings(target[key], value)
        else:
            target[key] = copy.deepcopy(value)
