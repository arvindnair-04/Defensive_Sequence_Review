# Verification and its limits

The default pipeline completed on all four provided matches using Python 3.12. It regenerated 1,475 sequence cards, four local tracking review pages, 144 sampled sequences, the review index, combined summaries and both submission figures.

- 19 targeted unit tests passed (including three download/cache portability tests): strict reception gates, bounded timing, missing/extrapolated observations, persistence, overlapping response flags, unavailable responses and metric-specific counts.
- All 56 per-match evidence integrity checks passed (14 per match).
- All 8 combined submission integrity checks passed, including card coverage, foreign keys, fixed-horizon uniqueness, distance decomposition, missingness and preservation of conflicting/overlapping flags.
- Generated HTML payloads parsed for all four pages. JavaScript ran through initialization, all five filters, frame jumps and note saving in a mocked DOM/canvas runtime without errors. This is an interaction smoke test, not a rendered browser test.
- Notebook code cells compiled successfully. Both generated figures were visually inspected.
- Browser rendering could not be tested here: Chromium was absent and the browser download was blocked with HTTP 403. Open the generated local viewer and check playback, notes export and layout in your browser before recording the submission video.

Reproduced counts: 1,204 strict proximity-supported links; 40 baseline central progression candidates; 29 grid-stable central candidates; 862 observable 0.5-second response intervals. Baseline central counts by match are 15, 12, 10 and 3. Strict-grid ranges are 8–15, 10–12, 9–10 and 2–3 respectively.

These checks establish software consistency and threshold sensitivity, not event-label accuracy. There is no independent video ground truth, no measured touch-detection precision/recall, no independent coach agreement and no causal validation. Provider labels and tracking observations may share errors. Review notes begin unreviewed.

## Re-run

```bash
python -m unittest discover -s tests -v
python run_evaluation.py
python check_submission.py
```

Detailed audit CSVs, source hashes, package versions and configuration are regenerated under `outputs/`. They are local evaluation artifacts and are excluded from the public source ZIP. Final repository/video links and region must be completed by the entrant; `python check_submission.py --require-links` checks their formats.
