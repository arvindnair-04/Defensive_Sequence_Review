# Definitions and interpretation

The pipeline is retrospective: it uses a proposed next possession to examine a pass. It is not a live prediction system. “Opening” describes the observed pass destination and release-time shape; it does not establish that the passing route was actually accessible at every preceding frame.

## Stage separation

Opening, response and next action remain separate. Response flags may overlap. An approach and later loss do not establish that the former caused the latter. “Backward continuation” is a direction description, not proof of containment. The next action is a provider-linked action and can remain unverified.

## Response measurements

Nearest-defender distance can change because the nearest player's identity changes. The symmetric decomposition instead keeps the defender selected at arrival fixed. Its receiver and defender contributions sum to the change in their Euclidean separation; they are geometric components, not causal effects or assessments of awareness. Units are metres.

A fixed horizon ends at arrival plus 0.5, 1 or 2 seconds, and is unavailable if that time exceeds the next action/boundary. Different horizons select different subsets; comparing their medians does not trace the same population over time. Fully detected status requires all 11 defending players and the receiver throughout the interval, a stringent criterion that often fails for broadcast tracking.

The forward-clearance proxy samples 3 m and 5 m destinations in an attack-facing sector and checks static defender clearance. It does not model pass travel, acceleration, offside, turning ability or body orientation. A sampled-space increase is not automatically a defensive failure.

## Evidence and sampling

Baseline reception: detected ball and receiver, distance ≤2.8 m, height 0–0.6 m, no carrier conflict, bounded ±0.5 s window. The closest supporting sample can differ from the provider's proposed arrival; evidence timing offsets are exported. No radius alone proves a touch. Trajectory-change diagnostics remain review hypotheses.

The strict grid varies radius (2/2.8/3.5 m), window (0.2/0.3/0.5 s), height cap (0.3/0.6 m), and one/two consecutive frames. Two-frame persistence can reject legitimate first-time actions. Expanded-height support is a separate variant. Stability fractions are not confidence probabilities.

The review sample uses nonoverlapping full context intervals within each match. It is purposely stratified and is not a prevalence or accuracy sample. Four familiar case studies in match 1886347 are accessible separately; they do not override sampling. Annotations start unreviewed. Coach usefulness feedback is distinct from ground-truth touch validation.

## Comparisons

Shape comparisons group by BOTH match and release pitch third. Central candidates are compared with other supported, consistent forward completions. Differences with fewer than five valid observations in either group are withheld. This minimum is a presentation rule, not a significance threshold; release location does not resolve every confounder.

The approach-at-reception cohort is selected from baseline-supported, source-consistent situations with an initial distance/closing-motion flag. Selection does not use subsequent possession loss. Subsequent actions are reported with match and pitch-third counts. This is not a calibrated prediction model or a causal test of pressing.

## Files and provenance

The data downloader uses the pinned SkillCorner revision but reuses existing nonempty files; record hashes in the run manifest to identify reused bytes. To obtain a fresh download, use an empty data directory. Metadata supplies pitch dimensions and team membership; phase direction is normalized so the defending goal is left. Null/pre-play period frames are not treated as oriented football sequences.

Only the four configured matches were tested end to end. Other matches require team, role, coverage and source-schema checks. The module accepts team/role parameters but does not guarantee applicability to every dataset.
