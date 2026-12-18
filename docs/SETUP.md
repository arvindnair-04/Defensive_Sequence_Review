# Running the downloaded project

## Requirements

- Extract the complete ZIP to a writable folder. Do not run inside the ZIP viewer.
- Install **64-bit Python 3.11, 3.12 or 3.13**. Other versions are not supported by this release.
- First setup needs internet access to PyPI; automatic data download needs GitHub raw and media access. No API key is needed.
- Allow several GB of RAM and disk space. Processing the four matches can take several minutes or longer on a laptop. No GPU is required.

## Recommended start

Windows: double-click `Start_Windows.bat`. If Python is missing, install Python 3.12 with the Python launcher, then try again.

macOS/Linux: open a terminal in the extracted folder and run:

```bash
bash Start_Mac_Linux.sh
```

The launcher creates `.venv`, installs the pinned packages, runs tests, processes the four matches and opens `outputs/Review_Index.html`. No environment activation or web server is needed. Keep the index and its match folders together. The initial installation needs internet. Previously downloaded complete data files are reused.

To check setup before downloading the matches:

```bash
python start.py --check-only
```

For a smaller first run with separate outputs:

```bash
python start.py --matches 1886347 --output-dir quick_outputs
```

On Windows you can use `py -3.12` instead of `python`; on macOS/Linux use `python3.12`. For terminal-only use, add `--no-browser`. Custom relative paths are interpreted from the project folder by the launcher. Quote paths containing spaces.

## Existing data and offline analysis

```bash
python start.py --data-dir "/path/to/skillcorner_data"
```

Each match has its own folder, for example `skillcorner_data/1886347/`, containing:

- `1886347_match.json`
- `1886347_tracking_extrapolated.jsonl`
- `1886347_phases_of_play.csv`
- `1886347_dynamic_events.csv`

Use the original files from the pinned SkillCorner commit documented in README. Raw data is not bundled. If dependencies are already installed and all four match folders are present, bypass the installation step to run offline:

```bash
# macOS/Linux
.venv/bin/python run_evaluation.py --data-dir /path/to/skillcorner_data
# Windows
.venv\Scripts\python.exe run_evaluation.py --data-dir C:\path\to\skillcorner_data
```

## Generated files

Every run writes summaries, review pages, `figures/`, and `docs/RESULTS.md` under its output directory. The packaged submission figures and results remain unchanged. Reusing an output directory overwrites analysis files for those matches; export your review notes before regenerating pages. Use a different `--output-dir` when comparing runs. Do not run two processes against the same data/output folders simultaneously.

## Troubleshooting

- **Missing Python / wrong version:** install Python 3.11, 3.12 or 3.13. The launcher reports unsupported versions before installation.
- **venv unavailable on Linux:** install your distribution's Python venv package.
- **pip/network/certificate error:** check your internet, proxy and certificate configuration. Do not disable TLS verification. Rerun after access is restored.
- **Interrupted download:** partial downloads are removed and each request is retried up to three times. Rerun to reuse completed files.
- **Invalid cached data / JSON or CSV parse error:** check that the named cached file is the original full data, not a Git LFS pointer or HTML download page. Move the damaged file elsewhere and rerun to download it again.
- **Out of memory:** close other applications and run one match at a time in separate output directories. Individual runs do not produce the combined four-match statistics.
- **Page does not open automatically:** open the printed `Review_Index.html` path manually in a current desktop browser.
- **Notes do not persist:** browser storage can be restricted for local files/private browsing. Export notes before closing the page.
- **Notebook:** install `requirements-notebook.txt` in the same environment, run `python -m jupyterlab`, and open `submission.ipynb`. If JavaScript is restricted in the notebook, open generated HTML separately.

No software can guarantee identical behaviour on every computer. See `PORTABILITY_CHECKS.md` for the actual tested environment and remaining limits.
