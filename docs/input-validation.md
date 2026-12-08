# Shared SampleSheet and submission-form validation

This page owns metadata matching and validator/discovery report contracts.
See [CONTRIBUTING.md](../CONTRIBUTING.md) for setup/checks and
[compatibility.md](compatibility.md) for generated paths, values and later failure
side effects.

`gcf-tools 0.3.0` provides the metadata-only validator used by configmaker and
BFQ/flowcell-manager. It requires no FASTQs, analysis directory, generated
configuration, BFQ installation or network access. Importing it does not create
files or configure logging. Input files are never modified.

## Public API (version 1)

API illustration (substitute private local files; no run output or BFQ is needed):

```python
import json
from configmaker.validation import (
    VALIDATION_API_VERSION, VALIDATOR_VERSION, validate_inputs,
)

result = validate_inputs(
    samplesheets=["/runs/flowcell/SampleSheet.csv"],
    submission_forms=["/runs/flowcell/Sample-Submission-Form.xlsx"],
    project_ids=None,  # None: all projects; otherwise an iterable of project IDs
    keep_batch=False,
    libkit=None,  # Optional standalone kit override; Parse requires multiplexing validation
)
print(result.render_text())
report = result.to_dict()       # ordinary JSON-serializable dictionary
print(json.dumps(report, indent=2))
if not result.ok:
    raise SystemExit(2)
```

The samplesheets/submission_forms arguments accept a path or iterable of paths. Input/read/parse errors
are collected in the result; unexpected programming errors propagate. A result
with `ok == False` must not be used to initialize an analysis. No success cache is
maintained: each call reads and hashes the exact bytes it parses.

The structured report has:

| Field | Meaning |
| --- | --- |
| `schema_version` | `1`; report/API compatibility boundary |
| `validator` | `name`, package `version`, and `api_version` |
| `status` | `passed` or `failed` |
| `inputs` | Ordered `kind`, absolute `path`, `sha256`, `size_bytes`; unreadable inputs have null hash/size |
| `errors`, `warnings`, `info` | Findings with stable `code`, `severity`, `message` and available context |
| `summary` | Planned samples/projects, effective submission sample counts, extra samples and groups |

Finding context uses optional top-level `file`, `worksheet`, `row` (1-based),
`column`, `sample_id` and `details` fields. Consumers should branch on `code`, not
message wording, and ignore unknown fields. The initial code families are
`input.*`, `samplesheet.*`, `workbook.*`, `sample.*` and `metadata.*`.
Important failures include `sample.missing_id`, `sample.missing_metadata`,
`sample.merge_loss`, `sample.whitespace_mismatch`, `sample.conflicting_projects`,
`sample.duplicate_definition`, `workbook.duplicate_id`,
`workbook.duplicate_columns`, `workbook.missing_columns`, and
`workbook.missing_worksheet`, `sample.non_ascii_id`, and
`workbook.non_ascii_wells`. Successful informational results include
`metadata.extra_samples`, `workbook.empty_lab`, and `workbook.merge_excluded`.
Warnings include `sample.project_precedence`, `sample.id_whitespace`,
`samplesheet.option_override`, and `metadata.cross_form_override`.

`summary.planned_samples` holds `sample_id`, `project_ids` and `sample_group` for
each planned analysis sample. `summary.projects` holds each project's sample
count, IDs and groups. `summary.sample_groups` summarizes all effective
submission metadata (`values`, `missing_count`, `sample_count`), including valid
extra submission samples. `matching_complete == False` means a prerequisite
failed; any partial counts must not be interpreted as a successful comparison.

The in-process result also contains `samples` (a dataframe with raw `Sample_ID`
and a list of `Project_ID` values), `metadata` (merged effective dataframe),
`descriptors`, `custom_options`, `header`, and parsed `sheets`/`forms`. Configmaker
uses these objects directly. These dataframe/parser internals are not the JSON
compatibility contract; external consumers should use `to_dict()`.

## Sheet-only intake boundary (additive API 1)

`gcf-tools 0.5.0` adds the [sheet-only API](sheet-validation.md), with a preserved
CSV document and an explicit portable-converter intake profile (#104). It is
separate from the existing metadata API and requires no submission workbook.

## Optional custom metadata

The shared reader and standalone `get_data_from_samplesheet` compatibility API
accept retired cleaner options both present and absent. `RemoveHumanReads`,
`SingleCell`, `TrimAdapter`, `Rerun`, `ReverseComplementIndexP5` and
`ReverseComplementIndexP7` are optional `[CustomOptions]` keys, as are `Priority`
and `InitialHold`. Unknown keys remain supported. Readers preserve present values
and do not insert absent keys or defaults. Existing parsing types are unchanged:
case-insensitive `true` becomes Python `True`; `false` remains its parsed text.
Do not change that historical coercion as part of retiring a producer's controls.

Priority/hold validation, defaults, freezing and manual release belong to BFQ.
Shared metadata validation preserves these values without applying scheduling
policy; an invalid explicit BFQ scheduling value can therefore pass metadata
parsing and subsequently fail BFQ preflight. Cleaner provenance keys do not imply
an index-orientation correction. Ordinary conflicting-option diagnostics and
ordered merge rules remain unchanged.

## Accepted input and matching rules

- UTF-8/BOM CSV SampleSheets support `[Data]` and `[BCLConvert_Data]`, with
  `Sample_ID` and `Sample_Project` columns and at least one sample row. Empty CSV
  export columns and missing trailing optional empty fields are harmless.
- Submission workbooks accept legacy `.xls` through xlrd 2.0.2 and `.xlsx`
  through openpyxl, selected by pandas from workbook content. gcf-tools 0.5.0
  updates the xlrd pin without changing metadata rules. Workbooks use
  `Sample-Submission-Form` (header row 15) and
  `INFO (GCF-lab only)` (header row 1). Existing descriptive headers and bracketed
  column descriptors are supported. The customer sample-ID header is
  `Unique Sample ID`; lab sample IDs use `Sample_ID`. Both worksheets must exist.
  A genuinely empty lab worksheet remains valid and uses customer metadata.
- Nonempty lab data keeps the established **inner join**, with nonempty lab
  columns taking precedence. Customer/lab IDs excluded by this join are listed.
  A SampleSheet sample excluded by it is an error naming the missing worksheet.
- The rule is asymmetric: every selected SampleSheet ID must occur in effective
  metadata. Extra submission samples are informational, never a reason to fail.
- Missing IDs in populated rows and duplicate IDs within a worksheet are errors.
  Fully empty template rows are ignored. Duplicate headers are detected before
  pandas can rename them, including collisions after column mapping.
- Sample IDs must contain only ASCII characters in SampleSheet `Sample_ID`,
  customer `Unique Sample ID`, lab `Sample_ID`, and required Cell Multiplexing
  `Unique Sample ID` cells. Populated multiplexing `Wells` specifications must
  also be ASCII. Reject original values before blank handling, merges,
  descriptor conversion or ordinary-space removal can hide invalid content.
  This is a deliberate tightening of accepted inputs (#71), not a renaming rule.
  It does not restrict comments/descriptive metadata or introduce new ASCII
  punctuation, whitespace or plate-layout rules.
- Identifiers use exact string comparison: text `001` is different from `1`.
  Whitespace is reported and never silently stripped. Store zero-prefixed Excel
  IDs as text; numeric cell display formatting is not an identifier value.
- Distinct explicit lanes may repeat an ID with consistent sample identity and
  project. Lane-specific index/index2/index-name fields may differ; this API
  does not validate sequencing indexes. Same-lane or unscoped duplicates fail.
- Repeated IDs across separate flowcells/forms intentionally merge. Later forms
  override differing ordinary metadata with warnings; project/flowcell values
  accumulate. Different project assignments across separate flowcells remain
  supported. Within a SampleSheet, conflicting projects fail. Submission-versus-
  SampleSheet project differences warn; SampleSheet assignments take precedence.
- `keep_batch=True` gives each planned sample its flowcell suffix. A form beside
  its flowcell is scoped to that batch; an explicitly supplied form located
  elsewhere applies to all requested batches. Discovery uses the same planned
  IDs and per-batch project assignments.
- Parse Biosciences forms additionally require a parseable `Cell Multiplexing`
  worksheet when that library kit is declared in SampleSheet custom options.

Input-format failures suppress dependent sample-matching errors. Independently
readable files/worksheets still get checked in the same call.

### Pooled-library metadata (Parse)

The existing Parse selection condition (SampleSheet or explicit kit override,
including an override away from a Parse SampleSheet) now also rejects populated
biological-only fields on customer and lab library rows: `Sample_Group`,
`Sample_Biosource`, and `External_ID`. Put these annotations on biological rows
in Cell Multiplexing. Other single-cell kits, including ordinary 10x, and unused
multiplexing worksheets do not activate this rule.

Recognition uses the established customer header aliases (`Sample Group`,
`Sample biosource`, `External ID` and their existing prefix mappings), or exact
canonical field names, after bracket descriptors are removed. These same known
biological headers are checked on the lab worksheet even where its ordinary
output mapper would prefix the name with `Lab_`. This validation lookup does not
rename emitted columns or classify arbitrary custom names. For example,
`Library External ID` is permitted and retains the existing custom-column mapping.

Empty/whitespace-only cells, spreadsheet missing values and the exact string
`NA` are missing under the existing non-ID convention. Numeric zero, false and
other populated values are not empty. Checks examine original cells before
identifier conversion, customer/lab joins, descriptor conversion and later-form
overrides. `workbook.pooled_biological_metadata` identifies file, worksheet, row,
canonical column, library `sample_id`, and `details.value`; `details.mapped_column`
records the ordinary worksheet mapping. Inputs are never cleared or repaired.
This deliberately tightens accepted Parse inputs: older workbooks with biological
annotations on library rows need operator correction before processing.

For this multiplexed path only, populated customer `Sample_Type`, `Sample_Buffer`,
`Volume`, `Quantification`, and lab `KIT` columns are retained instead of dropped.
All allowed custom columns continue through the normal mappings, precedence,
descriptors and sample string serialization into `config.samples`. Distinct
library concentrations and zero-valued custom metrics are valid. Existing descriptor
constraints still apply (for example the default `Sample_Type` enum is DNA/RNA);
this retention change does not make arbitrary values valid for constrained fields. Non-multiplexed
column dropping is unchanged. Cell Multiplexing columns remain in `config.wells`
with existing mappings and types (for example `Sample biosource` maps to
`Demux_Sample_Biosource`); well-space normalization is unchanged. No schema rename,
biological relationship inference or general normalization rewrite is introduced.

Tools owns this validation/config propagation. Companion workflows #200 owns
sample/library TSVs, barcode-based AnnData joins and `bfq/metadata/` delivery.
The input section determines metadata ownership, not equality across libraries.

### ASCII diagnostics and kit overrides

`sample.non_ascii_id` and `workbook.non_ascii_wells` are error-level findings.
Each includes file, worksheet when applicable, 1-based row and canonical column.
`details.value` preserves the original string; `details.characters` lists distinct
non-ASCII characters in encounter order as `{character, code_point}` entries
(e.g. `Å`, `U+00C5`, or an invisible nonbreaking space, `U+00A0`). Text diagnostics
also show code points and request input correction. JSON report schema/API remains
1; the optional keyword-only `libkit` argument is additive. No transliteration,
stripping or automatic replacement is offered: `ÅTEST`, `ATEST` and `TEST` are
distinct identities. All independent invalid cells in parsed worksheets are
reported, including rows that would otherwise be discarded by a join or superseded
by a later form. Whitespace-only non-ASCII machine cells are rejected too.

Without `libkit`, the existing SampleSheet selection applies. When `libkit`
selects Parse Biosciences, preflight also requires and validates Cell Multiplexing
before discovery or output creation. The original SampleSheet Parse requirement
is retained even if an override selects a different kit, preserving earlier
validation behavior. `custom_options` remains the original merged SampleSheet
options; the override is not written into it. Non-Parse inputs do not start
validating an unused multiplexing worksheet.

Standalone configmaker passes `--libkit` into this shared preflight and emits
validated `wells` for Parse selected through either route. Previously a Parse
CLI override alone could bypass multiplexing preflight and omit `wells`.
Existing ASCII well-list/range strings and removal of ordinary ASCII spaces
are unchanged. BFQ callers without an override use the same validation entry
point and gain the new rejection rules without a call-signature change.

## Standalone configmaker

Run configmaker as before. It prints metadata diagnostics **before** FASTQ
search, directory/symlink creation, workflow cloning or opening the output config.
Metadata failure exits `2`, preserving an existing config and leaving a new
output path absent. Log messages go to the console; importing configmaker no
longer creates `.configmaker.debug`.

After metadata passes, FASTQ discovery is separate. No matched samples produces
an explicit nonzero error. A partly discovered project retains the existing
behavior of initializing the available samples, with warnings for absent FASTQs.
With explicit `-p` selection, every requested source project must have a usable
contribution across the supplied runs. Several projects in one run are all
searched, without requiring each project in every run. A wholly absent/unusable
requested project fails before links/config/PEP are changed. Partial discovery
within a contributing source still warns; metadata counts remain planned counts.

`--new-project-id` assigns samples to the analysis while retaining observed
source assignments in `Src_Project_ID`. Top-level project IDs are lists; default
experiment titles are text joined with `, `. PEP read tokens resolve to the same
source paths and ordered checksums as config, including repeated cross-run
samples and `--keep-batch`; input files and manifests are never renamed.

Effective CLI/SampleSheet organisms and organism descriptors use the shared
[offline resolver](organisms.md). Canonical names/curated aliases normalize;
unresolved or ambiguous nonmissing project values fail before output mutation.
Descriptive per-sample unknowns remain verbatim with contextual warnings; mixed
species do not become a global organism. SampleSheet `N/A` remains `None` in the
validator API, preserving its existing missing-global route. Validator schema,
findings, input fingerprints, joins, precedence and libprep authority do not change.

A successful initialization writes, beside the output config:

- `configmaker.analysis-summary.json`: `schema_version: 1`,
  `kind: fastq_discovery`, `samples` (`sample_id`, `flowcells`), `sample_count`,
  `planned_sample_count`, and `missing_sample_ids`.
- `.configmaker.log`: a readable discovery summary for local inspection.

BFQ copies the JSON summary into flowcell output and uses it separately from
preflight metadata in email reporting. Metadata summaries must not be described
as observed FASTQ counts.

Compatibility parser functions in `configmaker.configmaker` delegate to the
shared parsers. Normal execution reuses its validation result instead of reading
and matching the same metadata again. Identity columns bypass descriptor string
sanitization, preserving IDs and intentional multi-project lists.

## Coordinated deployment and integration tests

The shared validation work in BFQ #121 / gcf-tools #56 is implemented. At the
[inspected BFQ baseline](architecture.md), BFQ requires API 1 / package >= 0.3.0.
Its configmaker call passes its imported `VALIDATOR_VERSION` through
`--expected-validation-version` (0.3.0 at this baseline); a different subprocess
validator version fails before output initialization. Install compatible tools
in both interpreters and rebuild the BFQ image as part of a deliberate deployment.
Do not infer installed versions from this source inspection.

For changes affecting these interfaces, the facility integration gate uses a
copied representative run with isolated state/output paths:

1. Install both branches and run the BFQ manual validation command on a valid
   sheet/form subset with extra submission samples. Confirm passed metadata,
   informational extra IDs, correct Sample_Group summary and input hashes.
2. Use a fresh flowcell. Remove a required sample from customer metadata, then
   from a nonempty lab sheet. Confirm failed preflight names the ID/worksheet and
   BCL conversion never starts. Restore the input and retry normally.
3. Exercise a blank ID on a populated row, duplicate header, same-lane duplicate,
   whitespace mismatch, and truly empty lab worksheet. Invalid cases should fail
   promptly; the empty lab worksheet should pass when customer coverage is valid.
4. Run standalone configmaker on copied historical multi-flowcell fixtures, both
   merged and `--keep-batch`. Check sample IDs, per-batch projects, FASTQ links,
   workflow/kit selection, generated PEP sample metadata and discovery summaries.
5. Use real representative RNA, single-cell and Parse Biosciences workbooks where
   applicable, including custom column descriptors. Confirm existing downstream
   gcf-workflows consume the generated configuration/PEP normally.
6. Test a failed validation with an existing config and a nonexistent output
   parent; both should show input diagnostics without truncating/creating output.

Automated checks and their limits are listed in
[CONTRIBUTING.md](../CONTRIBUTING.md#available-checks). The older CI fixture matrix
also initializes legacy and multi-flowcell/keep-batch projects, but can clone a
moving workflow tree; it is not the offline local acceptance recipe. Real
sequencer conversion, scientific workflow execution and deliberate email delivery
checks remain facility integration. Routine development must mock/block email.

## Issues found during implementation

- A historical RNA test workbook has a free-text note in customer cell J48 with
  no sample ID. This was previously silently lost in the inner join and now
  correctly fails. Put free-text notes above the header or on a separate sheet.
  Tests sanitize only private copies of this known note; source fixtures stay
  intact and the validation rule remains strict.
- Existing keep-batch discovery derived suffixes from the whole parent path and
  inherited all flowcell projects on each batch. It now uses the flowcell name
  and the validator's per-batch plan.
- Descriptor inference stripped identity whitespace and truncated multi-project
  assignments after validation. Identity fields now bypass that conversion.
- FASTQ name regexes treated sample IDs as regex patterns. Exact escaping now
  prevents punctuation in an accepted ID from matching another sample.
- The descriptor helper configured logger state and could fetch/write an
  organism cache at import if package data was missing. Import is now passive;
  an actual organism lookup reports a missing packaged database explicitly.

## Independent project pairs (additive API 1, #91)

`configmaker.project_pairs` supplies a separate, non-mutating contract for one
flowcell containing independently curated metadata pairs. It does not change
`validate_inputs` API/report 1 or its intentional cross-flowcell/manual merges.

```python
from configmaker.project_pairs import resolve_project_pairs, validate_project_pairs

pairing = resolve_project_pairs(sheet_paths, form_paths)
result = validate_project_pairs(
    sheet_paths, form_paths,
    run_info="/copied-run/RunInfo.xml",  # optional physical cycle/lane validation
    libprep_config=snapshot,           # optional LibprepConfig or local path
    mismatch_policy={"index": 1, "index2": 1},
)
if not result.ok:
    raise ValueError(result.render_text())
for pair in result.pairs:
    metadata = result.project_results[pair.project_id or "legacy"]
    # pair.project_id, pair.sample_sheet, pair.submission_form are exact sources.
```

Both functions accept a path or iterable of paths. They return
`ProjectPairResult`, with `ok`, `findings`, `inputs`, `summary`, `to_dict()` and
`render_text()`, plus `pairs` and `duplicates`. `ProjectPair` is immutable;
`samplesheet` aliases `sample_sheet`. JSON reports retain the common report
fields and add `kind: project_pairs`, `project_pair_api_version: 1`, `mode`,
`pairs`, `duplicates`, `project_reports`, `assignments`, `project_geometry`,
`project_settings` and `libprep_selections`. Consumers must check the explicit
kind/API and success before processing. Future unknown fields are additive;
finding codes remain the diagnostic branching contract.

The additive conversion-planning keywords are documented in the shared
[offline index contract](tenx-indexes.md): `effective_settings` supplies resolved
settings per project, `allow_separate_passes` defers global-setting compatibility
to the caller's explicit pass planner, `validate_legacy` enables conversion checks
for a sole legacy pair, and `skip_conversion_projects` retains metadata-only
checks for explicitly selected legacy backend profiles. These options retain
the existing defaults and do not schedule conversion or select a backend.

Filename association uses exactly one case-sensitive `GCF-YYYY-NNN` token,
bounded by non-alphanumeric characters, anywhere in the basename. For example,
`GCF-2099-001_SampleSheet.csv` pairs with
`Sample-Submission-Form_GCF-2099-001.xlsx`. Prefix/suffix spelling does not
participate in association. Absolute lexical path order makes reports stable;
filesystem enumeration order, timestamps and sample overlap never select a
partner. Ambiguous/missing keys, unequal effective counts or key sets, missing
partners, differing sheets for one key and duplicate forms fail with `pair.*`
codes. Workbooks are never deduplicated.

Byte-identical sheets are suppressed before count/key comparison, preferring a
qualified filename over a generic name, then lexical absolute path order.
`duplicates` records each ignored `path`, `retained` path and `sha256`.
Identical sheets explicitly naming different projects both remain and produce
`pair.identical_cross_project_sheets`. A sole effective sheet/form retains
`mode: legacy` when explicit keys are not contradictory, including multi-project content;
historical inputs need no rename. Two explicitly qualified but contradictory
keys are errors. Legacy mode uses the established validator without adding
whole-flowcell index restrictions.

In project-pair mode each pair is passed independently to `validate_inputs`.
Its findings gain `project_id` context and retain file/worksheet/row details.
No other project's metadata can satisfy a missing sample. Extra form samples,
exact/ASCII IDs, customer/lab inner joins, descriptors and pooled metadata retain
their existing meanings. The new contract deliberately rejects filename versus
`Sample_Project` contradictions (`pair.sheet_project_conflict`) and conflicting
selected submission projects (`pair.form_project_conflict`), where the legacy
validator continues to warn and use SampleSheet authority. Independent project
custom options and descriptors never merge. A detected file change between
pairing and validation is `input.changed_during_validation`; reports bind exact
parsed bytes to SHA-256 identities, including optional RunInfo/libprep inputs.

`assignments` contains `source_sheet`, original 1-based `row`, `project_id`,
exact `sample_id`, normalized positive integer `lane` (or `*` for every lane),
uppercase `index`/`index2`, selected `mismatches`, per-sample `settings` and
`effective_read_geometry`. The shared [offline index normalizer](tenx-indexes.md)
accepts literal A/C/G/T/N sequences and expands supported GA/TT names before
lane/index collision checks. Each assignment retains its original source `row`;
`index_provenance` records original index values, orientation and catalogue identity.
Unknown names fail with `index.unknown_name`; incomplete or conflicting index
pairs retain the normalizer's actionable `index.*` finding codes. The shared
contract defines catalogue coverage and orientation without a second catalogue
or expansion implementation in the project-pair validator.

All assignments, including an operator's unselected projects, participate in
collision checking. Overlapping lanes and index Hamming balls under the summed
selected allowances fail `demux.index_collision`; N is conservatively a wildcard
and unequal lengths are compared over their common prefix. Distinct index
assignments for one consistent logical library may share a mismatch neighborhood;
exact duplicate assignments and collisions between libraries remain errors.
A repeated Sample_ID across independent projects fails
`demux.cross_project_sample_id` before tools can silently merge unsupported
output identities. Distinct-lane assignments
remain valid. RunInfo checks lane bounds; provided indexes must match effective
index cycles from OverrideCycles, or physical index cycles when no mask applies.

Mismatch allowances are integer 0, 1 or 2 per index; the default is one each.
Sheet settings and then row `BarcodeMismatchesIndex1`/`2` override caller defaults.
`PER_SAMPLE_SETTINGS` exports the [BCL Convert 4.2 per-sample settings](https://support-docs.illumina.com/SW/dragen_v42/Content/SW/DRAGEN/SampleSheet.htm):
`OverrideCycles`, `BarcodeMismatchesIndex1`, `BarcodeMismatchesIndex2`,
`AdapterRead1`, `AdapterRead2`, `AdapterBehavior` and `AdapterStringency`.
By default all other global settings must match across pairs, including explicit
versus absent values, or `demux.incompatible_settings` fails before execution/cleanup.
`allow_separate_passes=True` defers this compatibility decision to the caller's
explicit pass planner while retaining flowcell-wide index collision checks for
projects participating in conversion validation.
Backend capability checks and derived sheets belong to BFQ; accepting per-sample
settings here does not make a legacy demultiplexer support them.
Nonempty `IndependentIndexCollisionCheck` is explicitly unsupported in the new
mode (`demux.unsupported_collision_policy`); the optional independent-index
policy requires separate normalization/validation support before processing.
Legacy validation acceptance is unchanged.

`derive_project_geometry(parsed_sheet_or_path, run_info=None)` resolves biological
read lengths from row-level or sheet-level `OverrideCycles`; `Y`, `I`, `U`, `N`
and a single physically resolvable `*` are supported per physical read.
Physical RunInfo cycles constrain masks and remain separate from effective Y
cycles. Without a mask, RunInfo or `[Reads]` supplies the layout. Different
effective layouts within one project fail explicitly. No FASTQ contents are
examined. Every project's libprep entry is selected from the same supplied
immutable snapshot, using that project's kit and effective geometry.

The parsed SampleSheet dictionary additively includes `sections` (lowercase
section names to original CSV cell rows) and `data_section` (original spelling).
Existing parser keys and legacy normalized dataframes remain available. Tools
does not stage/copy inputs, write state, generate demultiplexer sheets or clean
outputs; BFQ owns those operations.

### Multiple oligos for one logical library

Repeated Sample_ID rows may now represent distinct index assignments for the same
library in one lane or across unspecified lanes, provided project and metadata/read
settings agree. A submission form still contains one row for that library. Exact
duplicates and conflicting definitions remain errors. The shared
[offline 10x index contract](tenx-indexes.md) defines supported catalogue expansion,
orientation and conversion-specific validation; metadata-only parsing remains non-mutating.

### Planning before workbooks arrive

Call `validate_sheet_set({project_id: csv_path, ...})` from
`configmaker.project_pairs` for the same normalized assignments and cross-project
checks without opening a submission form. The returned ProjectPairResult binds
each CSV by digest. A planner can supply run_info, libprep_config and effective
pass settings as it does for complete pairs. Inspect planning.geometry_required
and planning.physical_checks for decisions waiting on physical run information.
Legacy operational pair discovery still requires its workbooks.
Use `validate_project_workbook(project_id, csv_path, workbook_path)` for strict
single-project intake independent of client filenames.

Use `configmaker.preview.preview_project_config(project_id, csv, workbook,
libprep_config=path, machine=name)` to preview project configuration offline.
An optional run_info path resolves physical geometry. API version 1 returns
generated with serialized yaml, invalid with contextual errors, or needs_input
with the missing prerequisite. Input hashes identify metadata and configuration.
FASTQ discovery, observed run attributes, checksums and real processing remain
runtime work. Preview writes no files or workflow checkout.

User-facing findings refer to each sample submission form as an SSF. A missing match identifies the sample from the sheet. Machine-readable finding codes and worksheet locations are retained.

## Project configuration and notes

In `[CustomConfig]` one CSV record has exactly one field containing a YAML mapping.
Every project listed on that sheet receives those settings. For different settings,
use separate sheets, each with its own CustomOptions and CustomConfig. A single shared CSV and SSF may list the same projects in both filenames. Use
`csv.writer(stream).writerows(custom_config_rows(yaml_bytes))` from
`configmaker.project_config` with a stream opened with `newline=''`.
The CSV writer quotes embedded commas, quotes and newlines. Repeated sections,
records, YAML keys or documents, extra columns (including a project ID) and protected writes fail
intake. String keys and ordinary YAML data values are supported. Quote text
that resembles a number, date or boolean. Use explicit values in place of YAML
aliases. CustomOptions retains its existing scheduling and metadata semantics.

Mappings merge recursively, lists replace, and supplied scientific settings
win over kit defaults at their normal project config paths. New scientific
keys are accepted. The validator protects identities, sample/workbook metadata,
read geometry, kit selection, diagnostics and the generated batch column.
The packaged workflow policy is a byte copy of
[`project-config-policy.json` at the reviewed revision](https://github.com/gcfntnu/gcf-workflows/blob/1365415/project-config-policy.json).
Update that resource when adopting a changed workflow policy.
Both pre-run preview and installed ConfigMaker use this reader and merge.

A submission workbook can carry a single text cell in `Project Notes!A1`.
A missing worksheet or empty cell omits `project_notes` from the config.
Text, blank lines, Unicode and tags are preserved. Nonempty workbook notes require the
matched workbook samples to identify a single project before any selection.
Use separate workbooks if notes would have ambiguous ownership. Conflicting
attachments or notes for the same project across runs require reconciliation.

The saved-project preview also accepts a missing workbook. It uses SampleSheet
sample identities and includes the kit defaults and project overrides. Workbook
metadata and notes become available once a matching workbook is supplied.
Ordinary project initialization still requires the submission form.

For manual initialization, repeat `--config-override FILE_OR_YAML` for each
YAML file or inline mapping, for example
`--config-override project.yaml --config-override '{db: {reference_db: langmead}}'`.
Each argument applies to the config being generated. Kit defaults are lowest
priority, followed by the embedded project mapping, then CLI arguments in order.
All layers use the same path protections and recursive merge.

A project may override the analysis workflow with e.g. `workflow: metagenome`.
The effective workflow names the generated Snakefile include and PEP workflow.
The original kit entry and its default workflow remain in `libprep_selection`.
Choose reference settings explicitly when the kit defaults do not suit the new
workflow. The workflow handles database compatibility during execution.
