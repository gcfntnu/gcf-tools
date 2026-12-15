# Compatibility boundary

This document inventories behavior at the [#60 source baseline](verification-60.md).
Preserve intended CLI/API, file and value interfaces in bounded changes. A change
to normalization, defaults, selection, accepted input or failure side effects is
a behavior change even if formats stay identical. [Known defects](known-limitations.md)
are candidates for explicit correction, not permanent requirements.

The authoritative detailed contracts remain [input-validation.md](input-validation.md)
and [libprep-config.md](libprep-config.md). This page connects them to entry points,
generated files and consumers rather than duplicating their schemas/rules.

## Commands and options

`setup.py` installs `configmaker.py` and `create_testdata.py`. Equivalent module
invocations are `python -m configmaker.configmaker` and
`python -m testdata.create_testdata`. `-h`/`--help` is available on both; neither
parser declares a `--version` option. See [verification](verification-60.md) for
executed help checks. An option inventory is not a claim that every branch of
each option is end-to-end covered.

### configmaker.py

Source: `configmaker/configmaker.py:parse_args`, `check_input`, `main`.

| Argument | Current default and meaning |
| --- | --- |
| `runfolders` | One or more existing flowcell directories; paths are made absolute |
| `-p`, `--project-id` | One or more project IDs; omitted means directory discovery. Explicit selection avoids the ambiguity defect below |
| `-P`, `--new-project-id` | No override; otherwise changes generated identity and retains source project identity |
| `-s`, `--sample-sheet` | Discover `SampleSheet.csv` in selected runs; explicit single file replaces that list |
| `-S`, `--sample-submission-form` | Discover `Sample-Submission-Form.xlsx`; explicit single file replaces that list |
| `-o`, `--output` | `config.yaml`; changes YAML destination, not the project working directory |
| `--subsample` | Unset → `filter.subsample_fastq: skip`; positive fraction below 1 stays float, exactly 1 means skip, above 1 is converted to integer. It configures later processing, not local FASTQ sampling |
| `--organism` | Unset; a truthy CLI value wins over SampleSheet `Organism`. See the offline resolution contract below |
| `--libkit` | Unset; overrides SampleSheet `Libprep` when supplied |
| `--libprep-config` | `src/gcf-workflows/libprep.config` relative to cwd; explicit file supplies effective bytes |
| `--libprep-sha256`, `--libprep-entry`, `--expected-read-geometry` | Unset; exact hash/entry/one-or-more integer length assertions, not selection overrides |
| `--machine` | Infer from the instrument field (second underscore-delimited flowcell-name component) and `SEQUENCERS`; unknown code yields an empty string, differing models fail |
| `--PI` | String `NA`; writes existing key `experiment_principal_inverstigator` (spelling retained) |
| `--contributor` | Unset; omitted from config unless supplied |
| `--title` | Unset; defaults to analysis IDs joined with `, ` (always text) |
| `--summary` | String `NA` |
| `--skip-create-fastq-dir` | False; if true skips link creation and omits `fastq_dir` from the default config |
| `--keep-batch` | False; otherwise samples gain `_<Flowcell_ID>` and separate per-batch metadata/projects |
| `--verbose` | False; enables debug console logging |
| `--test` | False; writes a non-runnable metadata test without discovery records. Still needs metadata/geometry/kit inputs and can create outputs/clone workflows; not a general safe dry run |
| `--expected-validation-version` | Unset; exact installed validator version check before input/output work |

Error messages mention obsolete `--samplesheet`/`--submission-form` spellings in
one path; actual supported flags are the spellings above. Do not copy those error
message suggestions into automation.

### create_testdata.py

The existing installed script, module and `BFQoutput` names remain. The bounded
[#64 producer](testdata.md#safe-flat-paired-producer-64) requires positional
`runfolder`, `--output`, explicit `--project-id`/`--samples`, local
`--libprep-config` and the existing `--no-fastq-rename` route. `--seed` is additive
(default 123456). `--n-reads` remains CLI 1000 / Python 10000, interpreted per mate
file in one flat pair. `--n-samples` remains recognizable but automatic selection
is refused. No source downloads or native sampling/compression commands remain.

`BFQoutput(dirname=None, libprep_config=None, project_id=None)` adds project
selection. Its `sample` argument order remains compatible, with additive trailing
`seed`; `overwrite` now defaults false and even explicit true refuses an occupied
destination. Flat names are preserved; historical rename/multi-file routes fail.
Project/sample selection comes from shared metadata validation, not ExperimentName
or generated TSV. Shared geometry-based libprep selection deliberately replaces
legacy SE-first lookup. Every supported pair is validated and sampled together,
then published without replacement; original workbook/Stats bytes retain their
stated provenance. See the guide for exact source, identifier and filesystem
restrictions and the auxiliary manifest; these do not change configmaker formats.

The additive [#83 Parse profile](testdata.md#parse-wt-v4-selected-cell-producer-83)
uses `--parse-cells` or `BFQoutput.sample_parse_cells(output_dir, selection, overwrite=False)`
to retain all explicit WT v4 cell-key matches. It conflicts with explicit read-count,
sample-selection and seed arguments; ordinary reservoir defaults remain unchanged.
Both profiles now preserve optional `RunInfo.xml` bytes/hash, while Stats remains
the geometry authority. The selection schema is auxiliary; configmaker formats
and shared validation rules are unchanged.

## Excel reader dependency

`gcf-tools 0.5.0` uses `xlrd==2.0.2`, matching SS Manager's existing dependency
pin. Legacy `.xls` workbooks retain the xlrd reader; `.xlsx` keeps openpyxl.
Workbook matching, exact IDs, lab precedence, CLI selection and output formats
remain unchanged. The [development guide](development.md#evidence-concurrency-and-compatibility)
describes synthetic real-format API/installed-command regressions and the
updated Python 3.8 comparator.

## Sheet-only intake API

`gcf-tools 0.5.0` adds `configmaker.samplesheet` API 1 for a path or uploaded
bytes without submission forms. Its [contract](sheet-validation.md) defines
preserved CSV cells, raw options and an explicit portable-converter profile.
This opt-in API does not change `validate_inputs`, configmaker commands, BFQ
imports, historical option types or existing metadata acceptance.

## Metadata, selection and configuration authority

- [Input validation](input-validation.md#accepted-input-and-matching-rules) defines
  accepted CSV sections/workbook sheets, exact string IDs (including leading
  zeroes and whitespace), customer/lab inner joins, later-form overrides,
  SampleSheet project authority, custom descriptors and batch scoping. Its
  [API/report](input-validation.md#public-api-version-1) owns schema 1 and finding
  codes. Consumers branch on codes rather than diagnostic wording.
- Explicit `-p` selection includes every matching source project in each supplied
  run, in run order then requested-project order. A project need not occur in
  every run. A requested project absent from all runs, or with no usable selected
  FASTQs, fails before analysis output mutation. Partial sample discovery within
  a contributing project still warns and initializes the observed samples.
  Omitted `-p` retains the existing automatic-discovery policy.
- SampleSheet custom options are merged in input order; later values win with
  `samplesheet.option_override` warnings. `--libkit` and truthy `--organism`
  then override their respective custom options. Metadata preflight requires
  the Parse `Cell Multiplexing` sheet when either SampleSheet `Libprep` or the
  explicit CLI kit override selects Parse. The original SampleSheet requirement
  remains even when overriding away from Parse. The additive validator `libkit`
  keyword carries this selection without mutating SampleSheet custom options.
  Parse selected only by CLI now also emits validated `wells`. See the
  [ASCII/override contract](input-validation.md#ascii-diagnostics-and-kit-overrides).
- The SampleSheet controls source project membership. Submitted annotations
  stay literal after joins, exclusions and precedence rules.
- Geometry comes from `Stats/Stats.json` in every selected run. Within
  `ReadInfosForLanes[*].ReadInfos`, `IsIndexedRead` must be a boolean and non-index
  `NumCycles` values must be one or two positive integers, consistent across lanes
  and runs. `Number` does not reorder that list. If legacy Stats is absent,
  physical `RunInfo.xml` supplies the ordered read definitions instead, including
  for native v2 output with `Reports/`. Present malformed/unreadable Stats is an
  error and never triggers fallback. XML flags must be Y/N and all cycle counts
  positive. This is geometry validation, not
  a FASTQ content/read-length check. [Libprep policy](libprep-config.md#kit-and-read-geometry-policy)
  defines matching, layout checks and explicit errors.
- Standalone callers choose the local or explicit libprep source; the library has
  no mandatory `/opt`. BFQ uses the fixed authoritative source described in the
  libprep guide and passes
  captured bytes/hash/entry/geometry across the subprocess boundary. Nested kit
  defaults fill missing project settings; explicit project values win. Effective
  bytes are materialized in the analysis workflow tree even for an external
  source. The [libprep contract](libprep-config.md) owns immutable snapshot semantics.

## Discovery and filesystem conventions

Under each selected `<run>/<project>`, `discover_read_sets` accepts these current forms
for exact sample ID `S` (substitute `R2` or `I1` for `R1`):

| Form | Example pattern |
| --- | --- |
| Renamed flat files | `S_R1.fastq.gz` |
| Flat sample-number files | `S_S<number>_R1_001.fastq.gz` |
| Flat sample/lane files | `S_S<number>_L<3 digits>_R1_001.fastq.gz` |
| Per-sample directory | `S/S*_R1_001.fastq.gz` (existing prefix glob inside the exact directory) |

## Project format 1

Run in a dedicated working directory. Stage the intended workflow revision under
`src/gcf-workflows` first. Without it standalone initialization clones the default
branch. Use the default `config.yaml` name for the generated Snakefile. A different
`--output` changes the YAML and summary location only.

- `samples.tsv` is UTF-8, tab delimited, with double-quoted fields and doubled embedded
  quotes. The first column is the unique, nonblank text key `Sample_ID`. The other
  columns follow numeric descriptor placement and then source order. Workbook exclusions,
  inner joins, lab precedence and later-form overrides apply before output. Empty and
  missing cells become empty fields. Non-ID `NA` counts as missing. The original text
  survives, including zeros, punctuation, tabs and quotes. Typed booleans use lowercase,
  numbers use a decimal point without display padding, and dates and times use ISO format.
  Excel display masks cannot restore zeros lost in numeric cells.
- `config.yaml` declares integer `project_format: 1`. Quote numeric-looking keys.
  Project settings, geometry, kit diagnostics and inferred descriptors
  remain in YAML. Only descriptor inference uses converted copies of the joined values.
  The global organism is resolved independently of the literal sample annotations.
  The [organism lookup table](organisms.md) and its source history stay in gcf-tools.
  Both the preview and the generated project omit `organism_inventory`.
  For Parse, the TSV keys identify pools and `wells` holds biological IDs and assignments.
- `Snakefile` loads the config and includes the selected workflow. The summary and
  log beside the YAML describe actual discovery. Links under `data/raw/fastq`
  preserve the original run, project, directory and filenames.

```yaml
project_format: 1
project_id: [Analysis]
src_project_id: [Source]
read_geometry: [75, 150]
fastq_dir: data/raw/fastq
samples:
  "001":
    read_sets:
      - run: Run_A
        flowcell_id: A
        project_id: Source
        lane: L001
        reads:
          R1: {path: Run_A/Source/001_S1_L001_R1_001.fastq.gz}
          R2: {path: Run_A/Source/001_S1_L001_R2_001.fastq.gz}
```

Each read set binds mates and optional I1 by source directory, filename stem and chunk.
Runs and selected projects retain input order, with sorted contributions within each source.
Unknown or combined lanes have no lane field. Each file can carry its own `md5`
from the source manifest. Configmaker does not calculate or verify content hashes.
A named analysis uses `--new-project-id` while each contribution keeps its source project.
By default the same sample across two flowcells has a single row. With `--keep-batch`,
`sample1_A` and `sample1_B` each retain `Src_Sample_ID=sample1`. All lanes from A stay
together. Statistical batch annotations are independent of this grouping.

Use `configmaker.project_format.read_project(config, path)` for shared validation.
Standalone data can omit unknown origins. BFQ requires all three source fields.
The read-only `preview_project_config` API returns planned keys with empty mappings in
its YAML and literal rows under `annotations` in the result. Only actual discovery
supplies the runnable marker, read sets, links and checksums. Regenerate older projects
from curated inputs with matching tools and workflows. Historical archives remain records.

## Deliberate input tightening (#71)

Sample IDs in sequencing, customer, lab and required multiplexing tables, plus
multiplexing Wells values, must be ASCII. Invalid original cells fail with stable
`sample.non_ascii_id` / `workbook.non_ascii_wells` errors before merge/conversion
or initialization. Descriptive Unicode metadata retains its existing treatment.
Valid ASCII identities (including leading zeros), well syntax, joins, precedence,
lanes and batch behavior remain unchanged. Report/API schema stays at version 1.

## Failure and mutation boundaries

- CLI argument errors, expected-validator mismatch and failed metadata validation
  exit nonzero (normally 2) before initialization. Invalid metadata preserves an
  existing config and leaves a new output directory absent. Imports of the
  validator/configmaker do not install log handlers or create diagnostic files.
- No discovered FASTQs fails before initialization. Partial discovery succeeds
  for available samples with missing IDs reported; planned metadata counts are
  not observed FASTQ counts. CLI success does not validate FASTQ structure.
- Geometry and read-set validation precede link creation. Kit assertions and
  output writes can still fail after the link root has been replaced.
- The writes are sequential. Avoid an occupied working directory.

Failures and overwrite behavior are observable compatibility concerns. The early
validation protections are intentional; incomplete rollback and inconsistent
launchers are defects to fix under separately scoped, tested changes.


## Multiplexed metadata tightening (#68)

[The pooled-library contract](input-validation.md#pooled-library-metadata-parse)
rejects populated biological-only fields before any Parse config/output work,
including lab cells and values otherwise hidden by merges. It also retains the
five historically dropped library metadata columns for Parse only. Header
mapping, descriptor conversion, exact IDs, customer/lab precedence, FASTQ grouping,
TSV identities and the `samples`/`wells` sections retain their established meaning.
The workflow writes separate biological and library tables.

## Independent project pairs (#91)

The additive [project-pair API](input-validation.md#independent-project-pairs-additive-api-1-91)
keeps project filename matching and flowcell assignment checks separate from
legacy cross-flowcell metadata merging. Existing API/report 1 remains unchanged.
The deliberate new restrictions apply to qualified project-pair mode: exact
filename/content project agreement, independent form matching, unambiguous
cross-project sample outputs, lane/index/mismatch compatibility, and compatible
global demultiplexer settings by default. Since gcf-tools 0.4.0, the validator
consumes the shared [offline GA/TT index normalization contract](tenx-indexes.md)
before collision checks, retaining one logical library for expanded oligos.
Explicit separate-pass planning may defer global-setting compatibility to BFQ;
cross-project index/output conflicts remain validation errors.

Configmaker automatically discovers CSV filenames containing `SampleSheet`
(case-insensitive, with optional hyphens/underscores) and `.xls`/`.xlsx` names
containing `submission` and `form`. It suppresses exact sheet copies and validates
every effective pair before creating analysis outputs. Use one selected project
and a separate analysis directory per invocation. Existing explicit `-s`/`-S`
options select the exact source pair and preserve the historical manual override
route. Legacy single-pair discovery/content and intentional manual combined
multi-flowcell behavior retain their existing metadata/selection rules.
When the canonical `SampleSheet.csv`/`Sample-Submission-Form.xlsx` pair exists
and discovered sheet filenames name at most one distinct project key, standalone
discovery retains that canonical legacy pair and ignores backup/alternate files.
Two or more explicitly qualified project keys activate full project-pair
discovery. Without an established canonical pair, ambiguous generic candidates
fail rather than receiving filesystem-order selection. The explicit shared
`resolve_project_pairs` input-list API always checks every supplied candidate.

`--effective-read-geometry` supplies one or two positive biological read lengths,
bounded by the physical Stats/RunInfo layout. `read_geometry` and libprep selection use
those effective lengths; `run_read_geometry` records the physical lengths.
Automatic project-pair discovery derives effective lengths from the selected
pair's OverrideCycles/RunInfo where available. Without an explicit/derived
override, the historical Stats authority remains. `--expected-read-geometry`
asserts the selected effective layout.

Config files now retain `samplesheet_options`, `metadata_inputs` file/hash identities and libprep selection
diagnostics; an effective-layout override also retains `run_read_geometry`. Analysis summaries add selected project IDs, both layouts, metadata input
identities and libprep selection. FASTQ discovery order, source-relative paths,
sample IDs and checksum associations remain unchanged. These additive fields do
not rewrite retained analyses or validate scientific outputs.
