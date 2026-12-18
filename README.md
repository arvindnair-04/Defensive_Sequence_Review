# Defensive Sequence Review

**What opened? How did the defence respond? What followed?**  
Arvind Nair · SkillCorner × PySport Analytics Cup 2.0

This project helps an analyst investigate central progression and the defending team's response. It produces a local tracking viewer with three separate sequence cards, earlier pass context, fixed-duration measurements, evidence warnings and editable coaching notes. It supports discussion and case selection; it does not assign a universal defensive-quality score.

[Watch the three-minute presentation](https://youtu.be/N1XEhCwh3sc) · [Setup guide](docs/SETUP.md) · [Results](docs/RESULTS.md)

## Football question

A central pass followed by a shot and a central pass followed by possession loss can begin in similar spaces. Treating both as one “line broken” label hides the subsequent response. This tool retains the opening, response flags and next action separately, including uncertainty about whether the proposed reception is supported.

## Method

The default evaluation covers Auckland FC in four matches from the pinned SkillCorner open-data release: `1886347`, `1899585`, `2015213`, `2017461`.

The strict reception rule requires directly detected player/ball positions, horizontal distance at most 2.8 m, ball height 0–0.6 m and no conflicting carrier label inside a bounded ±0.5-second window. The search does not cross the receiver's next action or an observed boundary. Proximity supports a proposed reception; it does not prove a touch or control.

Thirty-six strict sensitivity settings and an expanded-height variant are reported separately. Pass exits, missing frames and phase gaps restrict sequence continuity. Nominal 4-4-2 groups are assumptions, not detected formations. Source conflicts remain visible.

Responses are described using nearest-defender distance, a symmetric distance decomposition with defender identity held fixed, and a static sampled-point clearance measure. Fixed 0.5-, 1- and 2-second horizons have explicit availability and valid counts. The clearance measure is not pitch control or turning ability. Movement trails are not body orientation.

An approach-at-reception cohort is selected using the initial distance/closing-motion flag, without using the later outcome. Its subsequent actions are reported descriptively, not as evidence that pressure caused a turnover. Within-match and release-third comparisons use other supported forward completions; small groups remain insufficient evidence.

## Evidence and use

The reproduced four-match evaluation contains **1,475 attempts, 1,204 strict proximity-supported links and 40 central progression candidates**. **29** central candidates remain supported throughout the strict sensitivity grid. These are evidence counts, not accuracy scores. Packaged results are in `docs/RESULTS.md`; reruns write updated results to `outputs/docs/RESULTS.md`.

![Evidence coverage and sensitivity](figures/fig1_evidence_coverage.png)

The local viewer separates a nonoverlapping review sample from familiar case studies. Each card provides a question for coaching discussion and asks the reviewer to consider an alternative explanation. An analyst can record usefulness and uncertainty, save notes locally and export them. No coach review or independent touch verification is fabricated.

![Contrasting sequence examples](figures/fig2_sequence_examples.png)

Four matches cannot establish universal defensive principles. Longer observation horizons select different receptions. Geometry-defined categories, tracking extrapolation and provider-dependent labels limit causal interpretation. The strongest deliverable is a reusable review workflow with visible uncertainty.

## Reproduce

Install **64-bit Python 3.11, 3.12 or 3.13**, extract the complete ZIP, then double-click `Start_Windows.bat` on Windows or run `bash Start_Mac_Linux.sh` on macOS/Linux. The launcher creates an isolated environment, installs pinned packages, runs checks, downloads the data, regenerates the analysis and opens the review index.

For setup only, run `python start.py --check-only`. For a single-match trial, run `python start.py --matches 1886347 --output-dir quick_outputs`. To reuse data, add `--data-dir "/path/to/skillcorner_data"`.

First setup requires internet and several GB of disk/RAM; no GPU or API key is required. Raw tracking data is not bundled. All regenerated figures and reports live inside the selected output directory, preserving the packaged submission evidence. See **[setup and troubleshooting](docs/SETUP.md)** and **[tested portability](docs/PORTABILITY_CHECKS.md)** for full instructions, offline use and known limits.

## Reuse and submission

The source code is MIT-licensed. SkillCorner data retains its own terms. The source revision is `4340d274572876239c154c90bc507a9b3250a656`; source hashes, configuration and package versions are recorded in `outputs/run_manifest.json`.

Raw data, per-sequence CSVs, reconstructed tracking pages and reviewer notes are not included in this source ZIP and are ignored by Git. Generate them locally. See `docs/METHODS.md` and `docs/VERIFICATION.md` for assumptions and checks.

The [public repository](https://github.com/arvindnair-04/Defensive_Sequence_Review) and [three-minute presentation](https://youtu.be/N1XEhCwh3sc) are published and linked in `submission_metadata.json`. See `docs/SUBMISSION_CHECKLIST.md` for the remaining submission checks. The narration script is retained as supporting documentation; the published video is the presentation deliverable.
