# Retained R01 and R02 fixtures

The public-cache candidate workflow first installs the released wheel from
the hash lock. The selector and the final test command both run
`check_installed`. A declaration of a newer version cannot grant release
authority. The selector only emits one of two reviewed commit IDs.

- Stage A 0.2.34 uses MCP `0c990137e3b713f944cd7a053f04d0e8470af337`.
- A verified published reader from 0.2.35 onward uses MCP test source
  `2baea63d9a2440067b5462660d9b5f6cda0d5456`. The two optional lifetime
  files are absent in the retained revision 30 snapshot. The fixture now
  represents that absence with FileNotFoundError. All other unknown URLs
  are still rejected. Two unrelated test inputs outside the R02 cohort
  also differ between those commits.
- Both paths run the same 17 R01 cases from Core
  `8c65fc7311062169d1b1e058c5463a39efaed3d9`, six R02 single-reader cases
  and five R02 batch/plan cases. [The byte comparison](inputs.json) covers
  the entire policy file, the five methods and the precise publication helper
  change. Production modules must resolve from the installed wheel.

To repeat the comparison with an MCP clone containing both commits, run
`python qualification/p123/retained-fixture/review.py "$MCP"` from the npm
repository root. Compare the output to `inputs.json`. For release acceptance
use the published runtime lock and the ordinary Pages workflow. The original
PR 151 workflow retains its fixed 0.2.34 checkout.

## Observations

[Stage A readback](stage-a.json) used Python 3.13.18 and the existing
`bin/posix-requirements.txt` with the actual published 0.2.34 asset. Both
suites passed. The negative probes refused a different checkout and a local
candidate against the Stage A lock.

The [local candidate exercise](candidate.txt) used Python 3.13.5 and the
[0.2.36 local wheel receipt](https://github.com/levencode-labs/deploom-mcp/blob/4369b4b09c4bf62b356168846695654cfa73d0a5/docs/audits/2026-12-10/wave2/release-readback.json)
with SHA-256 `28f1459869a32c5d44c9683fda61db8bc66d9112b2f0bd75340f7f522a69be47`.
These are isolated fixture checks without any release authority. The original
fixture failed all 11 R02 cases before the policy checks. The lifetime-aware
fixture passed all 28 retained cases. No release lock or allowlist changed.
The logs replace local paths and repeated fixture dictionaries with markers.
The manifest covers the other files in this directory and is retained in Git.
