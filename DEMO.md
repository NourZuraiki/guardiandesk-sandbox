# GuardianDesk demo script

Two calls about the same situation. On the first, GuardianDesk does not know what to do, so it stops, watches the coordinator work in the policy system, asks her why, and saves both to Cognee. On the second, it answers from memory with no coordinator.

Pitch line: "GuardianDesk learns how experienced coordinators handle tricky cases by watching them work. On the next matching call, it already knows what to do."

## Who does what

| Person | Role | Screen |
| --- | --- | --- |
| A | The caller | Caller page, `http://localhost:8000/call` (left window) |
| B | The operator on the call, then the coordinator | Coordinator view, `http://localhost:8000` (right window) |

Use one laptop. Both of you speak near its microphone.

## Before you go on

1. Start the app if it is not running, then wait ten seconds for Cognee: `.venv/bin/uvicorn orchestrator.app:app --port 8000`
2. Open Chrome with sound on. Put the caller page on the left and the coordinator view on the right.
3. In the same Chrome, sign in at `platform.hcompany.ai` with the account whose key is in `.env`. Without this the live view of H will not open.
4. On the caller page, press **Start call**, allow the microphone, then press **End call** straight away. It says the call was too short and starts nothing. This grants the microphone for both pages.
5. On the coordinator view, press **Reset**. This clears the calls and the local memory, and lets the page play sound.
6. Check the three pills at the top right of the coordinator view. **ElevenLabs** and **Cognee** should be green.

## The run

Times are from runs on 28 November. The two long waits are H working, and they vary by about ten seconds either way.

### Part 1: the first call (about 1:10)

| Time | Do and say | The screen shows |
| --- | --- | --- |
| 0:00 | A presses **Start call**. B: "Wrenfield Mutual assistance, how can I help?" A: "I've been admitted to hospital. Can you check my cover? My policy number is U K, eight eight four one two." A presses **End call**. | Caller page: the button counts up, then the words appear under "Call transcript", tagged `call-001`. |
| 0:12 | B clicks **Watch H in the legacy portal** on the coordinator view. Talk over it (see the talk track below). | H's own browser: it presses OK on the maintenance pop-up, searches `UK-88412`, reads Summary, opens Exclusions & Riders. |
| about 0:45 | Keep talking. | Caller page ticks off "Ticket SIM-0001 opened (simulated)" and "Policy UK-88412 checked in the legacy system: covered, estimate missing". |
| about 1:10 | B switches back to the coordinator tab. | Caller page: "Cognee has no learned procedure for this situation yet" and "GuardianDesk hasn't seen this before, so a coordinator is deciding." |

### Part 2: GuardianDesk watches and asks why (about 0:40)

| Step | Do and say | The screen shows |
| --- | --- | --- |
| 1 | Nothing. Let it speak. | The coordinator view gets a red frame and a red bar: "RECORDING · GuardianDesk has not seen this kind of case before (call-001). It is noting each step you take, and why." A voice says: "I haven't handled a case like this before. Show me what you would do. I'm taking notes." The card reads "I'm stuck: I have no procedure for this situation yet." |
| 2 | B clicks **Show me in the policy system**. | The blue policy system opens on Eleanor Marsh's policy, with a red frame and a bar: "RECORDING · GuardianDesk is watching this session and noting each step (call-001)". |
| 3 | In the policy system, B clicks **Exclusions & Riders**, then **GOP Issuance**, then **Validate**. | The bar shows each step as "Noted: ...". The form refuses: "Complete all mandatory fields (*) before validation." There is no cost estimate to enter. |
| 4 | B goes back to the coordinator tab. | "GuardianDesk's notes" lists the steps just taken in the portal. |
| 5 | B chooses **Draft a request to hospital billing for an itemised written estimate**. | The voice asks: "Why are you requesting a written estimate from the hospital?" Then a red button appears: "Listening… press when you have answered". |
| 6 | B says: "Because Rider 8B only allows a guarantee of payment once we have a written estimate." B presses the red button. | "Transcribing your answer (ElevenLabs)", then her words appear in the notes as "Said why: ...". |
| 7 | B clicks **Save draft**. | The red goes away. The log shows "Procedure R-001 validated against her actions and saved; writing it to Cognee", then "Cognee stored R-001 in ...s", then "Cognee Cloud updated with R-001" if the Cloud keys are set. Caller page: "A coordinator decided this one. Next time GuardianDesk will know." |

### Part 3: the second call (about 1:20)

| Time | Do and say | The screen shows |
| --- | --- | --- |
| +0:15 after Save | When the caller button reads **Call again**, A presses it. B: "Wrenfield Mutual assistance." A: "I'm in hospital and they're asking who will pay. Am I covered? Policy U K, eight eight four one two." A presses **End call**. | New transcript, tagged `call-002`. |
| +1:00 | Nobody touches the coordinator view. Talk. | Coordinator log: "Recalled R-001 from Cognee in 0.4s: Draft a request to hospital billing for an itemised written estimate (learned from call-001)" and "Why, in the coordinator's own words: ...". |
| +1:15 | A points at the table on the caller page. B points at the draft. | Caller page: "Answered from memory. No coordinator was needed." Calls so far: `call-001` "Stopped for a coordinator, learned R-001", 1 handoff. `call-002` "Answered from memory (R-001)", 0 handoffs. Coordinator view: "0 coordinator handoffs" and the hospital request marked "NOT SENT: needs coordinator approval". |

## Talk track for the two waits

**While H works on the first call**
- The call was transcribed by ElevenLabs, and GuardianDesk picked out the policy number.
- This is H's agent in its own browser, working the insurer's twenty-year-old policy system. There is no API, so it clicks through it the way a person would.
- The people who know the process can't build the automation, and the people who build it don't know the process.
- It only interrupts a person when it has to. It has never seen this situation, so watch what it does.

**While the coordinator teaches**
- It says it is stuck, and it starts taking notes.
- She shows it in the real system. Every step is noted.
- Then it asks what a new colleague would ask: why?

**While H works on the second call**
- Her steps and her reason are now in Cognee.
- Same situation, new call. Nobody is touching the coordinator screen.
- Nothing is sent or paid without a person. The draft is marked not sent.

## Timing

The full run is about 3 minutes 30 seconds. H needs 50 to 75 seconds to reach the stop on the first call and 65 to 80 seconds for the second, and we cannot shorten that from our side.

To save about 20 seconds:
- In the policy system, click only **Exclusions & Riders**.
- Keep each call to one sentence and the spoken reason to one sentence.
- Start the first call as your opening line and introduce the project while H works.

## If something goes wrong

| Problem | What to do |
| --- | --- |
| The microphone does not work on the caller page | Click **Play the staged call** under the button. It runs the same flow from a recording. |
| The page says it heard no policy number | Press **Start call** again and say the digits slowly. |
| The microphone does not work for the spoken reason | Type the reason in the box under the question and press Enter. |
| No sound | Carry on. Every spoken line is also shown as text. |
| The second call stops for the coordinator again | The first procedure was not saved. Check that "Learned procedures" shows R-001 before placing the second call. |
| A call ends as "Passed to a person" | H could not finish. Press **Call again**. |
| H is very slow | Play the recorded backup run. Record one before the pitch. |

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

## Showing the Cognee graph

The graph to show is our Cognee Cloud workspace, at `platform.cognee.ai/knowledge-graph`. The app copies what it learns there after every taught procedure. Show it during the second call's wait: that is a minute with nothing to do, and it is the moment the audience wants to know whether anything was really learned.

1. Before the pitch, sign in to Cognee Cloud in the same Chrome. On the coordinator view, click **Open the Cognee Cloud graph** in the "Learned procedures" card. It opens the Knowledge Graph page in its own tab. Leave it open.
2. After **Save draft**, watch the coordinator log for "Cognee Cloud updated with R-001: ... nodes, ... edges". It arrives about 30 seconds after Save, around when the second call has just been placed.
3. Switch to the Cognee tab and refresh it. The page opens on **Domains**. Click **Entities** at the top to get down to what was learned, or type a word such as "estimate" in **Find entity, type...**.
4. Say: "This is what it just learned, and where it came from." Switch back before the second call finishes, about a minute after it was placed.

Rehearse this once, because nobody has yet:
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
