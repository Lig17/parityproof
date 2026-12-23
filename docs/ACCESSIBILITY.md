# Accessibility of ParityProof itself

No disabled person has tested ParityProof. Everything below was checked by tools and scripts, so it cannot show that the app is comfortable to use. This is not a WCAG conformance claim.

| Area | What the app does | How it was checked |
|---|---|---|
| Keyboard | Every action works without a mouse. A skip link comes first. | Playwright runs a full check, a comparison and an edit by keyboard only |
| Focus | Focus moves to the new results heading after each action, with a visible outline | Playwright |
| Announcements | Progress and results are spoken once, with the outcome first | Playwright and Orca |
| Charts | Every chart has a text name with all its values, and a table beside it | Accessibility tree and Orca |
| Proofs | "Read this result as text" gives the whole argument as a list, without the charts | [Accessibility tree](accessibility-tree.txt) |
| Colour | Changed bars use a pattern, a symbol and the word "changed" as well as colour | axe contrast rules, visual review |
| Forms | Every field has a label. Errors say what to fix. | axe and component tests |
| Small screens | No sideways scrolling at 360 px | Playwright on six pages |
| Motion | Only a small progress ring moves. It stops when the system asks for reduced motion. | Code review |

Results for this release: axe found no violations of its WCAG 2.0 to 2.2 A and AA rules on six pages, or in the result, repair, editing and interpretation states. Orca said what was expected in 22 of 24 scripted steps. The two misses are the same step, and a plain page without this project's code behaves the same way. See [SCREEN_READER_TEST.md](SCREEN_READER_TEST.md).

Known gaps:

- Only Chrome on Linux was tested. NVDA, JAWS, VoiceOver, TalkBack, Firefox, Safari and braille displays were not.
- Large tables on the benchmark page are long to read by ear.
- Text size, spacing and forced-colours modes were not tested separately.
