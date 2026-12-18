# Draft narration — adapt and record in your own voice

Target: about 2½–3 minutes. Confirm timing by rehearsing. This is a writing draft, not a submitted recording.

## 0:00–0:25 — Question

I'm Arvind Nair. Working with a college football team helped me see that identifying a pattern is only the beginning. A coach also needs to discuss how it developed, how the team reacted, and what the players could consider next time.

My project asks: when an opponent progresses centrally, what opened, how did the defence respond, and what followed?

## 0:25–1:00 — Tool and evidence

[Show Figure 1.]

I built a sequence review tool using four Auckland FC matches from the SkillCorner data. It examines 1,475 opponent pass attempts. It separates the observed opening, defensive response and next action, rather than assigning the whole sequence one label.

Reception support is deliberately conservative. The tool checks detected player and ball positions, proximity, ball height and source conflicts. It also varies the thresholds: 40 central progression candidates appear under the baseline, and 29 remain supported throughout the strict sensitivity grid. That is robustness, not an accuracy claim.

## 1:00–2:10 — Demonstration

[Open the local review index and match 1886347. Choose Case studies.]

In 8_29, central progression is followed by a shot. The tool shows preceding linked passes and the defensive positions for discussion; it does not automatically blame a defender.

In 8_715, central progression and an approach before possession loss coexist. Both remain visible. Fixed-duration measurements help describe the response, but the loss could still have another explanation.

In 8_112, the proposed reception is not supported by the strict proximity check. The tool keeps that uncertainty visible instead of assigning a touch to whichever player happens to be nearest.

[Demonstrate one timeline slider and the coaching-note export.]

For each case, the analyst can record an alternative explanation, uncertainty and whether the sequence was useful for discussion.

## 2:10–2:50 — Limits and reuse

The project does not infer player awareness or body orientation, and four matches cannot establish a universal defensive rule. Later actions and tracking gaps shorten some observation windows, so the summaries report their valid counts.

Its contribution is a reproducible review workflow: one command regenerates the analysis, evidence checks, figures and local tracking viewer. The code is open source. A next step is evaluating its practical usefulness with coaches, while keeping tactical feedback separate from independent event verification.
