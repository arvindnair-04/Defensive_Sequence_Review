# Final submission handoff

The source package is prepared for repository publication. No repository or video has been published on your behalf. This ZIP does not itself complete the competition submission.

1. Read the README, results and limitations. Adapt the submission text and narration to your own words and understanding.
2. From a clean extracted folder, install the requirements and run the unit tests and `python run_evaluation.py`. Confirm that figures, summaries and the local review index appear.
3. Review several contrasting sequences. The tool's annotations start unreviewed; do not present automated explanations as coach-verified feedback.
4. Publish the source package in your chosen **public GitHub repository**, retaining the MIT licence. Exclude `outputs/`, `skillcorner_data/`, per-sequence CSVs, reconstructed tracking HTML and personal review notes. Confirm the data comes from the competition-permitted release.
5. Record and upload a **maximum-three-minute YouTube video narrated and presented by you or your teammate**. The supplied script is a draft only. Use the figures and locally generated viewer for the demonstration; rehearse the timing.
6. Fill `region`, `repository_url` and `youtube_url` in `submission_metadata.json`. Add the actual presentation link near the top of the README. Do not leave unfilled links in the final entry.
7. Run `python check_submission.py --require-links`. It checks formats, not actual public accessibility or video duration. Verify those yourself in a signed-out browser.
8. Submit through the official competition portal for your registered region. Confirm the live deadline/cutoff and final-attendance requirements there.

Official sources:
- Rules: https://pysport.org/analytics-cup/editions/analytics-cup2
- Submission portal: https://submissions.analytics-cup.org

The rules require a public open-source repository, reproducibility without proprietary software, a README of at most 1,000 words with no more than two figures/tables, and the entrant's own narrated video. They restrict data to the current/prior Analytics Cup datasets. This package does not introduce external video data or claim independent touch ground truth.
