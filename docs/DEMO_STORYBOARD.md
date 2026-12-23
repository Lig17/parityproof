# Demo script, 2 minutes 50 seconds

No narrated video exists yet. A silent walkthrough video and matching subtitles can be made with the commands below.

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:14 | Audit page with the first example | This chart has alt text, so a checker that only looks for alt text would pass it. But someone who relies on those words cannot tell which center received the most kits. |
| 0:14–0:23 | Alt text box | AI can describe a chart. ParityProof verifies whether that description gives everyone access to the same information. |
| 0:23–0:47 | **Check answers**, then both charts side by side | It looks for a different chart that fits the same words, and here it found one. Both total one hundred. In both, Center C is lowest. But in the second, A and B tie. Separate code then checks that chart again. |
| 0:47–0:59 | **Read this result as text**, opened | The whole argument is also there as plain text, so nobody needs to see the charts to follow it. |
| 0:59–1:18 | **Suggest a repair**, pause, **Apply and check again** | Now the repair. It suggests one short sentence that is true for the real data, checks again, and the question is settled. |
| 1:18–1:33 | Example "Vague wording", **Check answers** | What if the words are vague, like "about half", or "better than expected"? Then it says it cannot tell, and shows which words it did not understand. It does not guess. |
| 1:33–1:54 | **Challenge** page, CSV loaded, text typed, **Compare interpretations** | Next, a chart it has never seen, loaded from a file. "North and South had the most visits" has two meanings: a tie, or the top two. It checks both and does not pick one for you. |
| 1:54–2:06 | The "tie" reading removed | I say which one I meant. The lowest question is settled. The highest still is not. |
| 2:06–2:13 | **Download proof record** | The proof can be downloaded and rechecked without the solver. |
| 2:13–2:36 | **Benchmark** page | We tested it on 110 real captions. Given claims it can express, the solver matched a separate check on 268 of 268 questions. Reading everyday language is still the weak part, and we publish that too. The labels still need human review. |
| 2:36–2:50 | **Why it differs** page | A description can look complete and still leave someone out of a decision. ParityProof shows authors that gap before they publish. |

## Record it

1. Start the app: `docker compose up --build -d`
2. Check every step without pauses: `cd frontend && npm ci && node demo/walkthrough.mjs --fast`
3. Start your screen recorder and microphone, then run:

```bash
node demo/walkthrough.mjs
```

Chrome moves through the steps at the times above. The terminal prints each line to read, so keep it off the recorded area.

**Easier:** read the narration over the silent video, then join the two. For a silent video of your own, run `node demo/walkthrough.mjs --record ~/demo --srt ~/demo/subtitles.srt`. The first time only, run `npx playwright install ffmpeg`.

```bash
ffmpeg -i parityproof-walkthrough-silent.mp4 -i voice.wav -c:v copy -c:a aac -shortest parityproof-demo.mp4
```

## Before you record

- Read it aloud once with a timer. Change any line that does not sound like you. If you change the narration, change the subtitles too.
- Close other windows and silence notifications. Make sure no key, email address or private tab can be seen.
- GNOME's built-in recorder does not capture a microphone. Use OBS Studio, or record the voice separately.
- Record ten seconds and play it back before the full take.
- Watch the result once with the sound off and once without looking.
- Public listings of this event ask for a video of 2 to 4 minutes. Confirm this on the official page.

## If something breaks: 60-second backup

This needs no network, model or file.

1. **Examples**, open **The missing maximum**. "This chart has alt text. It still does not say who received the most."
2. **Check answers**. "Here is a second chart that fits the same words, with a different answer."
3. **Suggest a repair**, then **Apply and check again**. "One true sentence settles it."
4. **Benchmark**. "The proof step held up on real captions. Reading free text is still the weak part."

If the app will not start, show the images in `screenshots/` in number order and use the same lines.

## Optional live AI shot

Only include this if it works on camera. With the local model it takes one to three minutes, so cut the wait and say on screen "wait shortened". Say "the model proposes, the code checks, a person confirms". Do not say the AI is accurate.
