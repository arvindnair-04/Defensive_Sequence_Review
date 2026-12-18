# Portability verification — 18 December 2026

Tested in a fresh isolated environment on Linux with Python 3.12.16:

- Pinned dependency installation and `pip check` passed.
- 19 unit tests passed, including retry recovery, rejection of truncated downloads and offline cache reuse.
- The setup launcher created its own environment and completed its checks from a copied project folder whose path contains spaces, launched from outside that folder.
- Download of match metadata from the pinned GitHub revision succeeded. Full raw tracking downloads were not repeated; the analysis rerun uses existing original cached data.
- Full four-match rerun completed using cached original data: all summary fields exactly match the prior results (1,475 attempts, 1,204 supported links, 40 central candidates, 29 grid-stable candidates). All 56 per-match and 8 combined integrity checks passed. Four generated viewer payloads and JavaScript syntax checks passed.
- Package completeness, README constraints, shell syntax and notebook cell compilation passed.

A CI workflow is included for Windows, macOS and Linux on Python 3.11 and 3.12. It will run after publication on GitHub; those platform jobs have not been run here. Chromium installation was blocked in this environment, so rendered-browser interaction testing remains unverified. This does not establish event-label accuracy or coaching usefulness.

See VERIFICATION.md for analysis checks and SETUP.md for operating instructions.

## Python 3.13 update

Pinned dependencies installed successfully on Linux Python 3.13.5. All 19 unit tests, package completeness checks and runner imports/CLI help passed. The launcher now accepts Python 3.13 and the Windows batch file checks active Python before registered versions. The full four-match evaluation has not been rerun on 3.13; the prior end-to-end result is from 3.12. Windows 3.13.1 execution remains to be checked on the user's machine.

## Viewer identifier correction

The earlier checks missed a missing `pass_id` field in generated viewer data. The exporter now restores it after pandas indexing. A standalone repair_viewer.py repairs existing pages and the old exporter without reprocessing matches, preserving backups. All 21 unit tests pass. A JavaScript simulation tested every selectable clip across all five filters for all four local pages, including selection, drawing calls, frame jumps and note saving. This is not a rendered-browser test. Run `node tests/viewer_smoke.cjs` after generating the four default pages if Node.js is installed.
