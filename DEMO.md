# GuardianDesk demo script

Two calls about the same situation. On the first, GuardianDesk does not know what to do, so it stops, watches the coordinator work in the policy system, asks her why, and saves both to Cognee. On the second, it answers from memory with no coordinator.

Pitch line: "GuardianDesk learns how experienced coordinators handle tricky cases by watching them work. On the next matching call, it already knows what to do."

There are two versions of this demo:

| Version | Limit | Aim for | How it fits |
| --- | --- | --- | --- |
| [Live pitch](#live-pitch-3-minutes) | 3:00 | 2:45 | The first call is placed before you walk on, so the pitch opens with GuardianDesk already stuck. |
| [Recorded video](#recorded-video-2-minutes) | 2:00 | 1:45 to 1:55 | One full run is recorded, then the two waits for H are cut. |

A full run with nothing cut takes about 3 minutes 30 seconds, which is why neither version shows it whole. H needs 50 to 75 seconds to reach the stop on the first call and 65 to 80 seconds for the second, and we cannot shorten that from our side.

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

## Live pitch (3 minutes)

### Two minutes before you walk on

Place the first call so that the pitch opens with GuardianDesk already stuck.

1. A presses **Start call**. B: "Wrenfield Mutual assistance, how can I help?" A: "I've been admitted to hospital. Can you check my cover? My policy number is U K, eight eight four one two." A presses **End call**.
2. Wait 50 to 75 seconds, until the coordinator view has a red frame and the card reads "I'm stuck: I have no procedure for this situation yet." The voice line "I haven't handled a case like this before..." plays now, before the audience hears it. That is fine: the red bar says the same thing.
3. Do not touch anything else. The call waits five minutes for the coordinator. If you are kept waiting longer than that, press **Reset** and place the call again.

### On stage

No slides. The caller page's "Calls so far" table is the summary.

| Time | Do | Say (bullet points, not a script) | The screen shows |
| --- | --- | --- | --- |
| 0:00 | Nothing. Point at the red frame. | A: Eleanor is in hospital in Madrid; the hospital wants to know who pays. Her call came in two minutes ago. H's agent checked her policy in a twenty-year-old system with no API. It has never seen this case, so it stopped. | Red frame and bar: "RECORDING · GuardianDesk has not seen this kind of case before (call-001)". |
| 0:20 | B clicks **Show me in the policy system**, then **Exclusions & Riders**, then goes back to the coordinator tab. | A: She shows it in the real system. Every step is noted. | The policy system with a red frame; the bar shows "Noted: ...". Back on the coordinator view, "GuardianDesk's notes" lists the step. |
| 0:35 | B chooses **Draft a request to hospital billing for an itemised written estimate**. When the voice has asked why, B answers: "Because Rider 8B only allows a guarantee of payment once we have a written estimate." B presses the red button, then **Save draft**. | A: Then it asks what a new colleague would ask: why? | Her words appear as "Said why: ...". The red goes away. The log shows "Procedure R-001 validated against her actions and saved; writing it to Cognee". |
| 0:55 | When the caller button reads **Call again** (about 15 seconds after Save), A presses it. B: "Wrenfield Mutual assistance." A: "I'm in hospital and they're asking who will pay. Am I covered? Policy U K, eight eight four one two." A presses **End call**. | While waiting for the button, A: Her steps and her reason are now in Cognee. | New transcript, tagged `call-002`. |
| 1:10 | Nobody touches the coordinator view. B may click **Watch H in the legacy portal**. | See [the talk track](#talk-track-for-the-wait). | H's own browser working the policy system. |
| about 2:20 | A points at the table on the caller page. B points at the draft. | A: Same situation, new call, nobody touched the coordinator screen. One handoff, then none. Nothing is sent or paid without a person. | Caller page: "Answered from memory. No coordinator was needed." `call-001` 1 handoff, `call-002` 0 handoffs. Coordinator view: the hospital request marked "NOT SENT: needs coordinator approval". |
| 2:35 | | B: Next, it warns the on-call coordinator before the hospital's deposit deadline. GuardianDesk. Thank you. | |

### Talk track for the wait

About 70 seconds while H works on the second call. Share it between you, and announce the handoff.

- This is H's agent in its own browser, working the insurer's policy system. There is no API, so it clicks through it the way a person would.
- The call was transcribed by ElevenLabs, and GuardianDesk picked out the policy number.
- The people who know the process can't build the automation, and the people who build it don't know the process. Here the coordinator taught it by doing her job.
- It only interrupts a person when it has to: no learned procedure, an exclusion on the policy, no policy number, or the wrong policy opened.
- Optional, once rehearsed: [show the Cognee graph](#showing-the-cognee-graph).

### When to switch to the recording

- B makes the call, not A.
- If "Answered from memory" has not appeared by 2:30, B says "here is the same run from earlier today" and switches to the fallback recording, moved to its last 20 seconds.
- If the second call stops for the coordinator again or ends as "Passed to a person", switch at once. There is no time to place a third call.

An 80-second H run leaves no slack in three minutes. Rehearse the whole pitch twice on the venue network and time the second call each time.

## Recorded video (2 minutes)

Record one full run without stopping, then cut the two waits. Keep the uncut recording: it is the fallback for the live pitch.

### Recording

1. Do the [setup](#setup-both-versions). Sign in to H, Cognee and the recorder first, so no sign-in screen is recorded.
2. Record the Chrome window with the laptop microphone. No background music.
3. Run all three parts below from a fresh **Reset**.
4. Stop talking two seconds before each wait for H and start again two seconds after it ends, so the cuts fall in silence.
5. Duplicate the recording. Cut the copy; keep the original.

| Part | Do and say | The screen shows |
| --- | --- | --- |
| 1. First call | A, as the opening line: Eleanor is in hospital in Madrid and the hospital wants to know who pays. A presses **Start call** and makes the call as in [the live pitch](#two-minutes-before-you-walk-on). B clicks **Watch H in the legacy portal**. A: This is H's agent working a twenty-year-old policy system with no API. Then silence until the stop. | Transcript tagged `call-001`. H presses OK on the maintenance pop-up, searches `UK-88412`, reads Summary, opens Exclusions & Riders. Then "Cognee has no learned procedure for this situation yet". |
| 2. Teaching | Let the voice speak: "I haven't handled a case like this before. Show me what you would do. I'm taking notes." Then B teaches it as in the live pitch at 0:20 and 0:35. | Red frame, the notes, the spoken "why", then "Procedure R-001 validated against her actions and saved; writing it to Cognee". |
| 3. Second call | A places the second call. Silence while H works. Then A: same situation, new call, nobody touched the coordinator screen. One handoff, then none. Nothing is sent without a person. B: what's next, and the project name. | "Recalled R-001 from Cognee in ...s". Caller page: `call-001` 1 handoff, `call-002` 0 handoffs. The request marked "NOT SENT: needs coordinator approval". |

### The cut

| Time | Keep |
| --- | --- |
| 0:00 to 0:12 | The opening line over the caller page |
| 0:12 to 0:25 | The first call |
| 0:25 to 0:35 | Ten seconds of H in the policy system. Cut the rest of the wait and say on screen that it was cut. |
| 0:35 to 1:10 | Stuck, taught, asked why, saved |
| 1:10 to 1:20 | The second call |
| 1:20 to 1:45 | Recalled from Cognee, 1 handoff against 0, the draft not sent. Cut the wait before it and say so on screen. |
| 1:45 to 1:55 | What is real, what's next, the project name |

Check before submitting:
- It is under 2:00 and not more than 30 seconds under.
- Every moment on screen is narrated, apart from the cuts.
- Each cut is labelled, so nobody thinks H answered in ten seconds.
- The link opens in a private window.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| The microphone does not work on the caller page | Click **Play the staged call** under the button. It runs the same flow from a recording. |
| The page says it heard no policy number | Press **Start call** again and say the digits slowly. |
| The microphone does not work for the spoken reason | Type the reason in the box under the question and press Enter. |
| No sound | Carry on. Every spoken line is also shown as text. |
| The second call stops for the coordinator again | The first procedure was not saved. Check that "Learned procedures" shows R-001 before placing the second call. Live: switch to the recording. |
| A call ends as "Passed to a person" | H could not finish. Recording: press **Call again**. Live: switch to the recording. |
| The log says "Coordinator did not respond in time" before you walk on | The call waited more than five minutes. Press **Reset** and place the first call again. |
| H is very slow | Live: switch to the recording at 2:30. |

## Questions to expect

Give each one an owner before the pitch. Answer briefly.

| Question | Answer |
| --- | --- |
| What is real and what is mocked? | See [the list below](#what-is-real-and-what-is-staged). |
| How is this different from scripted automation? | Nobody wrote the procedure. It was derived from what the coordinator did and the reason she gave, and the app checked it against her actions before saving it. |
| Both calls use the same policy. Does it generalise? | A procedure applies only when the case type, the cover and the estimate state match exactly. Cognee finds candidates; the exact check decides. `UK-88412` is the only record in the mock that is covered with no estimate. |
| Why is H so slow? | It works a real browser session step by step, and a call takes 65 to 80 seconds. We cannot shorten that from our side. What the demo saves is the coordinator's time: one handoff, then none. |

## What is real and what is staged

Say this plainly if a judge asks.

**Real**
- H's agent operating the policy system in a live browser session.
- ElevenLabs transcribing the calls and the coordinator's answer, and speaking GuardianDesk's two lines.
- Cognee storing the procedure, her steps and her reason, and returning them on the second call.
- The rules for when it stops: no learned procedure, an exclusion on the policy, no policy number, or the wrong policy opened.

**Staged or simulated**
- The insurer, the people, the policies and the hospital are fictional. The policy system is our own mock.
- Tickets say "(simulated)" unless Zendesk keys are in `.env`.
- GuardianDesk records the coordinator's actions in the policy system, not video of her screen. It never reads the PIN.
- The second call uses the same policy, `UK-88412`. It is the only record in the mock that is covered with no estimate.
- The reply read to the caller is fixed wording per action. Nothing is sent to a hospital and nothing is paid.
- In the live pitch, the first call is placed before the pitch starts. In the video, the waits for H are cut.

## Showing the Cognee graph

The graph to show is our Cognee Cloud workspace, at `platform.cognee.ai/knowledge-graph`. The app copies what it learns there after every taught procedure. Show it during the wait for the second call: that is a minute with nothing to do, and it is the moment the audience wants to know whether anything was really learned.

1. Before the pitch, sign in to Cognee Cloud in the same Chrome. On the coordinator view, click **Open the Cognee Cloud graph** in the "Learned procedures" card. It opens the Knowledge Graph page in its own tab. Leave it open.
2. After **Save draft**, watch the coordinator log for "Cognee Cloud updated with R-001: ... nodes, ... edges". It arrives about 30 seconds after Save, around when the second call has just been placed.
3. Switch to the Cognee tab and refresh it. The page opens on **Domains**. Click **Entities** at the top to get down to what was learned, or type a word such as "estimate" in **Find entity, type...**.
4. Say: "This is what it just learned, and where it came from." Switch back before the second call finishes, about a minute after it was placed.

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
