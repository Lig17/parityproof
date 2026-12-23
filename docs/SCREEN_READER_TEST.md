# Screen-reader smoke test

23 December 2026. Orca 46.1 with Chrome 138 on Ubuntu, ParityProof 1.0.0.

This was a smoke test driven by a script. **No blind or low-vision person took part**, and nobody listened to the output. It shows what Orca would say, not whether the app is comfortable to use.

## How it was run

`scripts/screen_reader/run.sh` starts a private session with its own message bus, home folder, settings and headless display. Orca runs there with its speech engine replaced by a text log, so there is no sound. The accessibility settings and accessibility bus of the owner's desktop were compared before and after, and were identical.

The script presses real keys: Tab, Enter, arrows, and Orca's own shortcuts H (heading), G (image) and T (table). Everything Orca said is kept word for word in [`audit.json`](evidence/screen_reader/audit.json) and [`challenge.json`](evidence/screen_reader/challenge.json).

## Results

| Plan | Steps | Heard as expected |
|---|---|---|
| Audit: open an example, check, read the result, repair | 16 | 15 |
| Challenge: compare interpretations and read the table | 8 | 7 |

The one miss is the same in both: nothing is spoken on the very first Tab after the page opens. See below.

| Step | Heard as expected | What Orca said (shortened) |
|---|---|---|
| Window title | Yes | "Examples - ParityProof frame." |
| First Tab, to the skip link | **No** | Nothing |
| Tab on, then Shift+Tab back to the skip link | Yes | "Skip to main content link." |
| Open the example | Yes | "Does the accessible version answer the same questions?" |
| Run the check | Yes | "Checking…", then "Check complete. 0 determined, 1 ambiguous, 0 contradicted, 0 unverified." |
| Next heading | Yes | "Which center has the highest value? Ambiguous heading level 3." |
| Read on | Yes | "Answer from the source data: Center A." |
| Next image | Yes | "Original chart. Bar chart, kits: Center A 45, Center B 35, Center C 20. image." |
| Next table, then a cell | Yes | "Center A. Original column header 45. Alternative column header 40 ◆ changed." |
| Suggest a repair | Yes | "Finding a repair…", then "Suggested repair. Every selected task is determined after repair." |
| Read the proposed sentence | Yes | "Center A exceeds Center B." |
| Compare interpretations | Yes | "One combination of readings checked. 0 of 2 questions are determined under every reading." |
| Next table, then a finding | Yes | "Which center has the highest value? Overall column header Ambiguous under every reading." |

## The two open points from 0.3.0

**Skip link silent on the first Tab: not caused by ParityProof.** A bare static page with a plain link first, and none of this project's code, was silent in the same way in 3 of 3 runs ([`control.json`](evidence/screen_reader/control.json)). On the same page the second Tab was spoken. So the cause lies in Orca, Chrome or the scripted start-up, not in the app. The link takes focus, works in the browser tests, and is spoken when reached again with Shift+Tab. A person starting Orca by hand may hear something different, and that was not tested.

**"Checking…" spoken twice: fixed.** Buttons now keep their name while working, so only the status message is spoken.

## Found and fixed earlier

1. The verdict was skipped when moving by headings. It is now part of the heading.
2. The repair result gave no context. It now starts with "Suggested repair."
3. "1 combinations of readings" now reads "One combination".

## Correction

An earlier version of this file said Orca split "Center C received the fewest" because one word was a separate element. That was wrong. The text is plain, and Orca was reading it one displayed line at a time.

## Not tested

NVDA, JAWS, VoiceOver, TalkBack, Firefox, braille output, image upload and the human review page.

## Run it again

```bash
scripts/serve.sh
PLAN=audit scripts/screen_reader/run.sh ~/orca-audit
PLAN=challenge scripts/screen_reader/run.sh ~/orca-challenge
```

Run one plan at a time. It needs `orca`, `gnome-shell` and Google Chrome.
