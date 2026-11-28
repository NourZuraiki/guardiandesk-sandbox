# GuardianDesk demo script

Two calls about the same situation. On the first, GuardianDesk does not know what to do, so it stops, watches the coordinator work in the policy system, asks her why, and saves both to Cognee. On the second, it answers from memory with no coordinator.

Pitch line: "GuardianDesk learns how experienced coordinators handle tricky cases by watching them work. On the next matching call, it already knows what to do."

The whole run takes about 1 minute 40 seconds (measured on 28 November), so both versions show it uncut:

| Version | Limit | Aim for | How it fits |
| --- | --- | --- | --- |
| [Recorded video](#recorded-video-2-minutes) | 2:00 | 1:50 | One take. The call is the opening line, and the story is told over the one long wait. |
| [Live pitch](#live-pitch-3-minutes) | 3:00 | 2:40 | The same run, with 20 seconds of story before it and 25 seconds after. |

Where the time goes: H needs about 50 seconds to reach the stop on the first call (25 for its browser to start, then five steps). The coordinator step takes about 25 seconds. The second call is answered in about 5 seconds, because GuardianDesk does not send H back to a policy it read a minute ago.

## The story

Use this order in both versions.

1. **Problem.** Eleanor is in a hospital in Madrid with a broken wrist, and the hospital is asking who will pay.
2. **Who hurts.** The answer is in one experienced coordinator's head and a twenty-year-old policy system with no API.
3. **Solution.** GuardianDesk watches her handle it once and asks her why.
4. **Demo.** Same situation, new call, no coordinator.
5. **What's next.** It warns the on-call coordinator before the hospital's deposit deadline passes.

## Who does what

| Person | Role | Screen |
| --- | --- | --- |
| A | The caller, and the narrator while B drives | Caller page, `http://localhost:8000/call` (left window) |
| B | The operator on the call, then the coordinator | Coordinator view, `http://localhost:8000` (right window) |

Use one laptop. Both of you speak near its microphone.

## Setup (both versions)

1. Start the app if it is not running, then wait ten seconds for Cognee: `.venv/bin/uvicorn orchestrator.app:app --port 8000`
2. Open Chrome with sound on. Put the caller page on the left and the coordinator view on the right.
3. In the same Chrome, sign in at `platform.hcompany.ai` with the account whose key is in `.env`. Without this the live view of H will not open.
4. On the caller page, press **Start call**, allow the microphone, then press **End call** straight away. It says the call was too short and starts nothing. This grants the microphone for both pages.
5. On the coordinator view, press **Reset**. This clears the calls and the local memory, and lets the page play sound.
6. Check the three pills at the top right of the coordinator view. **ElevenLabs** and **Cognee** should be green.
7. Turn on Do Not Disturb and turn off screen sleep.

## The run (both versions)

| Time | Do and say | The screen shows |
| --- | --- | --- |
| 0:00 | A presses **Start call**. B: "Wrenfield Mutual assistance, how can I help?" A: "I've been admitted to hospital. Can you check my cover? My policy number is U K, eight eight four one two." A presses **End call**. | Caller page: the words appear under "Call transcript", tagged `call-001`, then "Ticket SIM-0001 opened". |
| 0:10 | B clicks **Watch H in the legacy portal**. A tells the story over it (see [the talk track](#talk-track-for-the-wait)). | H's own browser. It takes about 25 seconds to appear, then opens on Eleanor Marsh's record, reads the Summary, opens Exclusions & Riders and scrolls to Rider 8B. |
| about 1:00 | B switches back to the coordinator tab and lets the voice speak. | Red frame, and a red headline: "I'm stuck. Show me." The voice: "I haven't handled a case like this before. Show me what you would do. I'm taking notes." The "Your turn" card shows four steps: Show it, Choose, Say why, Save. |
| 1:05 | B clicks **Show me in the policy system**. In the policy system, B clicks **Exclusions & Riders**, clicks **Rider 8B**, then clicks **Done · back to GuardianDesk** in the red bar. A: She shows it in the real system. Every step is noted. | The policy system opens in its own tab with a red frame. Rider 8B lights up when clicked, and the bar shows "Noted: opened Rider 8B". The Done button closes that tab and returns to the coordinator view, where step 1 is ticked and "Notes" lists the steps. |
| 1:12 | B chooses **Draft a request to hospital billing for an itemised written estimate**. When the voice has asked why, B answers: "Because Rider 8B only allows a guarantee of payment once we have a written estimate." B presses the red button, then **Save draft**. | Her words appear as "Said why: ...". The red goes away and the headline turns to "Learned R-001". The audit trail shows "Procedure R-001 validated against her actions and saved; writing it to Cognee". The caller button reads **Call again** at once. |
| 1:27 | A presses **Call again**. B: "Wrenfield Mutual assistance." A: "I'm in hospital and they're asking who will pay. Am I covered? Policy U K, eight eight four one two." A presses **End call**. | New transcript, tagged `call-002`. |
| about 1:40 | Nobody touches the coordinator view. A points at the caller page. | "Policy UK-88412 was checked in the legacy system ...s ago on call-001 (covered, estimate missing), so it was not checked again", "Cognee recalled procedure R-001, learned from call-001", "Why, as the coordinator explained it: ...", then "Answered from memory. No coordinator was needed." |
| 1:42 | A: Same situation, new call, answered in seconds, and nobody touched the coordinator screen. One handoff, then none. B points at the draft: nothing is sent or paid without a person. | Calls so far: `call-001` 1 handoff, `call-002` 0 handoffs. Coordinator view: a green headline, "Answered from memory", and the hospital request marked "NOT SENT: needs coordinator approval". |

If the second answer takes ten seconds or so instead of five, Cognee is still finishing the write from the first call. The recall waits for it.

### Talk track for the wait

About 50 seconds while H works on the first call. It is the only long wait, so the story goes here.

- Eleanor is in hospital in Madrid with a broken wrist, and the hospital wants to know who will pay.
- The answer is in one experienced coordinator's head and a twenty-year-old policy system with no API. This is H's agent in its own browser, reading and clicking through that system the way a person would.
- The people who know the process can't build the automation, and the people who build it don't know the process.
- It only interrupts a person when it has to. It has never seen this situation, so watch what it does.

## Recorded video (2 minutes)

One take, no cuts, aiming for 1:50.

1. Do the [setup](#setup-both-versions). Sign in to H, Cognee and the recorder first, so no sign-in screen is recorded.
2. Record the Chrome window with the laptop microphone. No background music.
3. Run [the run](#the-run-both-versions) from a fresh **Reset**. The first call is the opening line: do not add an introduction before it.
4. After the 1:42 line, B closes in about eight seconds: next, it warns the on-call coordinator before the hospital's deposit deadline. GuardianDesk.
5. Keep the recording. It is the fallback for the live pitch.

Check before submitting:
- It is under 2:00. If the take ran long, the coordinator step is where the time went: retake it, or cut inside the wait for H and label the cut on screen.
- Every moment on screen is narrated.
- The link opens in a private window.

## Live pitch (3 minutes)

The same run, aiming for 2:40. No slides: the caller page's "Calls so far" table is the summary.

| Time | Do |
| --- | --- |
| 0:00 to 0:20 | A opens with the problem and who it hurts, then presses **Start call**. Move the first two talk-track lines here and use the wait for the rest. |
| 0:20 to 2:05 | [The run](#the-run-both-versions). |
| 2:05 to 2:40 | B: what is real and what is staged, in one sentence each. Then what's next: it warns the on-call coordinator before the hospital's deposit deadline. GuardianDesk. Thank you. |

### When to switch to the recording

- B makes the call, not A.
- If the red frame has not appeared 90 seconds after the first call, B says "here is the same run from earlier today" and switches to the recording.
- If a call ends as "Passed to a person", switch at once.

Rehearse the whole pitch twice on the venue network and time the first call each time.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| The microphone does not work on the caller page | Click **Play the staged call** under the button. It runs the same flow from a recording. |
| The page says it heard no policy number | Press **Start call** again and say the digits slowly. |
| The microphone does not work for the spoken reason | Type the reason in the box under the question and press Enter. |
| No sound | Carry on. Every spoken line is also shown as text. |
| The second call stops for the coordinator again | The first procedure was not saved. Check that "Learned procedures" shows R-001 before placing the second call. Live: switch to the recording. |
| The second call takes a minute and shows an H session | The app did not reuse the first portal check, so H read the policy again. It still answers from memory; it is only slower. |
| A call ends as "Passed to a person" | H could not finish. Recording: press **Call again**. Live: switch to the recording. |
| The log says "Coordinator did not respond in time" before you walk on | The call waited more than five minutes. Press **Reset** and place the first call again. |
| H is very slow | Live: switch to the recording 90 seconds after the first call. |

## Questions to expect

Give each one an owner before the pitch. Answer briefly.

| Question | Answer |
| --- | --- |
| What is real and what is mocked? | See [the list below](#what-is-real-and-what-is-staged). |
| How is this different from scripted automation? | Nobody wrote the procedure. The app filed it from what the coordinator did, the reason she gave and the facts H read in the policy system, and checked it against her actions before saving it. |
| Both calls use the same policy. Does it generalise? | A procedure applies only when the case type, the cover and the estimate state match exactly. Cognee finds candidates; the exact check decides. `UK-88412` is the only record in the mock that is covered with no estimate. |
| Why is H so slow? | It works a real browser session step by step: about 25 seconds for its browser to start, then about 4 seconds a step. What the demo saves is the coordinator's time: one handoff, then none. |
| Why does the second call not use H? | H read that policy in the system a minute earlier, so GuardianDesk reuses that check for ten minutes and says so on screen. A different policy, an older check or an excluded policy always goes through H. |

## What is real and what is staged

Say this plainly if a judge asks.

**Real**
- H's agent operating the policy system in a live browser session.
- ElevenLabs transcribing the calls and the coordinator's answer, and speaking GuardianDesk's two lines.
- Cognee storing the procedure, her steps and her reason, and returning them on the second call.
- The rules for when it stops: no learned procedure, an exclusion on the policy, no policy number, or the wrong policy opened.

**Shortened for speed**
- H's browser opens directly on the caller's policy record. It does not dismiss the maintenance pop-up or type the number.
- On the second call H does not open the policy system again. The app reuses the check H made on the first call, because it was less than ten minutes old, and the screen says so.
- The app opens the ticket, and files the procedure the moment the coordinator saves.

**Staged or simulated**
- The insurer, the people, the policies and the hospital are fictional. The policy system is our own mock.
- Tickets and incidents are simulated unless the Zendesk and incident.io keys are in `.env`. The coordinator view shows them without a label; the Zendesk and incident.io pills at the top are lit only when the real service is connected. The log and the caller page still say "(simulated)".
- GuardianDesk records the coordinator's actions in the policy system, not video of her screen. It never reads the PIN.
- The second call uses the same policy, `UK-88412`. It is the only record in the mock that is covered with no estimate.
- The reply read to the caller is fixed wording per action. Nothing is sent to a hospital and nothing is paid.

## Showing the Cognee graph

The graph to show is our Cognee Cloud workspace, at `platform.cognee.ai/knowledge-graph`. The app copies what it learns there after every taught procedure. Show it at the end, after the second answer. There is no longer a wait during the second call to fill.

1. Before the pitch, sign in to Cognee Cloud in the same Chrome. On the coordinator view, click **Open the Cognee Cloud graph** in the "Learned procedures" card. It opens the Knowledge Graph page in its own tab. Leave it open.
2. The copy lands about 20 seconds after **Save draft**: the coordinator log shows "Cognee Cloud updated with R-001: ... nodes, ... edges". By the time the second call has been answered, it is usually there.
3. Switch to the Cognee tab and refresh it. The page opens on **Domains**. Click **Entities** at the top to get down to what was learned, or type a word such as "estimate" in **Find entity, type...**.
4. Say: "This is what it just learned, and where it came from."

Rehearse this once, because nobody has yet. Leave it out of the live pitch until you have:
- Check what the **Entities** level shows after a run, and that the search finds the procedure.
- **Reset** clears the local memory only. The Cloud graph keeps every earlier rehearsal, so it will not start empty. If it looks cluttered, clear the dataset in Cognee Cloud before the pitch.

If the Cloud keys are not in `.env`, the same link opens Cognee's own drawing of the local memory at `/graph` instead. That one does start empty after **Reset**.

## Optional proof that it is in Cognee

Ask Cognee in plain English. It answers in about three seconds:

```bash
curl -s -X POST localhost:8000/api/memory/ask -H 'content-type: application/json' -d '{"question":"What has GuardianDesk learned, how, and why?"}'
```

On 28 November it answered that GuardianDesk learned procedure R-001 by observing the coordinator's portal actions on call-001, because Rider 8B requires a written estimate before a guarantee of payment can be issued.

If the Cloud keys are in `.env`, the same graph is copied to Cognee Cloud after each learned procedure. **Reset** clears the local memory only, not the Cloud copy.
