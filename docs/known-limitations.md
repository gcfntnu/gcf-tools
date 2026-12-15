# Known limitations and evidence gaps

The configmaker/descriptor observations below were source-verified at
`059d7d94b818be79dca53a48bdf9d4b905d02ea2`, not behavior to enshrine. Do not silently
fix them in packaging, documentation or fixture refactoring. Schedule a bounded
correction with input/output evidence and affected consumers; the
[foundation tracker](https://github.com/gcfntnu/gcf-tools/issues/66) records
sequencing and ownership. [Verification](verification-60.md) distinguishes
executed probes from source inspection.

## Configmaker and descriptors

| Finding | Concrete evidence and consequence | Follow-up |
| --- | --- | --- |
| Project prefix truncation | `configmaker.py:is_valid_gcf_id` matches `GCF-\d{4}-\d{3}` without an end anchor: `GCF-2026-1000` → `GCF-2026-100`. Descriptor `gcf_number` conversion has the same prefix regex. CLI selection/paths can change; protected merge identity fields do not repair the CLI parser | Dedicated correctness issue; bring forward if four-digit project IDs are imminent |
| Analysis/source identity (corrected in #41) | Newly generated top-level project IDs are lists, titles are text, and observed source identities remain attached to reads | See [compatibility](compatibility.md#project-format-1); retained analyses are unchanged |
| Directory-order project choice | `_match_project_dir` logs multiple automatic matches but returns the last; explicit selection now includes all requested matching directories (#41). `os.listdir` order remains unsuitable for automatic selection | Automatic discovery is separate work; select explicit projects |
| Late failures and overwrites | `main` calls `create_fastq_dir` before kit assertions; `create_fastq_dir` recursively replaces the existing link root. Later errors can leave links, snapshots, Snakefile, YAML or TSV partly updated | Separate transactional/output decision, using private output directories meanwhile |
| Input checksum coverage | #41 associates checksums by source path so repeated basenames cannot overwrite one another; only missing file checksums are omitted | Configmaker copies supplied hashes, without verifying source content; independent integrity verification remains necessary |
| Organism normalization (corrected in #51) | Global values and descriptor rows now share an offline exact/curated resolver; assignment preserves string sample indexes. Fuzzy matches suggest rather than select; unknown descriptive text remains verbatim | See [organism resolution](organisms.md); inventory recognition does not provide scientific references |
| Nested duplicate YAML keys | `LibprepConfig._parse` rejects duplicate top-level kit names, but nested duplicate parameter names are accepted by `safe_load` with last value winning | Do not describe selection validation as complete workflow-parameter validation; define stricter acceptance separately |

## Fixed workflow comparator gaps

At [gcf-workflows `42d37e3`](https://github.com/gcfntnu/gcf-workflows/tree/42d37e302a2ff6c868844e6d33147460e0ec7ba3):

- [`utils.py`](https://github.com/gcfntnu/gcf-workflows/blob/42d37e302a2ff6c868844e6d33147460e0ec7ba3/utils.py)
  reselects `libprepkit + ' SE/PE'` case-sensitively. gcf-tools accepts normalized
  case/outer whitespace and unsuffixed entries. Not every successfully selected
  tools kit is therefore demonstrated runnable downstream.
- [`schemas/config.yaml`](https://github.com/gcfntnu/gcf-workflows/blob/42d37e302a2ff6c868844e6d33147460e0ec7ba3/schemas/config.yaml)
  describes `samples` as a string, while `utils.py:get_raw_fastq` consumes a
  mapping. Do not treat that schema as the authoritative generated format.

These are source comparisons, not an executed workflow/DAG test. Coordinate
reconciliation when the colleague's workflow work settles, comparing the same
tools candidate and inputs against this fixed revision and their explicit SHA.
No workflow changes belong in this PR.

## Testdata producer

[#64](https://github.com/gcfntnu/gcf-tools/issues/64) restores the
[explicit flat-paired profile](testdata.md#safe-flat-paired-producer-64): exact
metadata selection, full paired validation, deterministic generation, source
identity checks and atomic no-replace publication. The #63 leading-zero/prefix,
collision, ignored-command-failure, destructive-output and reordered-pair defects
are covered by passing regressions. No legacy markers or generated TSV are needed.

This remains a bounded metadata-plus-FASTQ producer, not a general import or
operational simulator. It requires explicit selection and local configuration,
rejects nested/lane/chunk/index layouts, and never replaces an existing output.
Original workbook and Stats/InterOp content remain source provenance. It neither
creates BFQ state nor validates scientific adequacy. Flat reservoir mode requires
`--no-fastq-rename`; the merged [#83 Parse profile](testdata.md#parse-wt-v4-selected-cell-producer-83)
preserves names automatically and retains explicit cell keys. Its separate
[gene-expression integration evidence and exclusions](testdata.md#operational-evidence-and-exclusions)
do not establish other kits or layouts. Ordinary
format-valid subsampling cannot establish those biological guarantees.

## Missing evidence and later work

No unresolved facility decision blocks these documentation changes. Before
behavior/dependency changes or foundation completion, obtain:

- Installed Python/dependency versions, source/image IDs and local workflow/kit
  edits; the hosted verification environment is not the production environment.
- Active standalone/custom Python callers, descriptor usage, legacy `.xls` and
  Python requirements, and priority real FASTQ layouts. The parser supports
  workbook reading. gcf-tools 0.5.0 now tests synthetic `.xls`/`.xlsx` API and
  installed-command initialization; facility-origin workbook variants remain a
  separate manual gate. See [Excel reader verification](development.md#evidence-concurrency-and-compatibility).
- Broader layouts beyond the [supported profiles](testdata.md), and remaining
  scientific coverage listed there; #83's initial Parse integration is complete.
- Facility-developer onboarding acceptance. [#65 agent rehearsals](verification-65.md)
  document repeatable local checks, not sign-off by either facility developer.
- Deliberate facility suite/container integration with copied inputs and manual
  output/scientific review; no real services, mail, or deployment ran under #60.

BFQ baseline README's claim of import-time `.configmaker.debug` logging is stale;
current imports are passive and `.configmaker.log` is written on successful
discovery summary. Its historical libprep deployment notes also predate the
current validator requirement. Use the present source/contracts here; BFQ
[PR #141](https://github.com/gcfntnu/gcf-bfq/pull/141) was the related, then-unmerged
guidance update at the #60 assessment. It is now merged; #61 reuses its local
setup/check conventions without a BFQ dependency.
