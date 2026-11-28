# GuardianDesk (hackathon sandbox)

## Context

- Event: H Company x Encode Club Computer Use Agents Hackathon, London, Saturday 28 November 2026. Build window 10:00 to 16:00, live demo, finalist pitches at 17:15.
- Theme: AI agents that improve the customer experience, built on H Company's Agents API.
- Team: Nour and Rachel. Two people, so scope hard.
- This repo is a sandbox for prototyping before the event. The organisers have not confirmed whether pre-built code is allowed. Treat everything here as a prototype that may be rebuilt in a clean repo on the day.

## Concept

**Current plan (28 November) — hospital assistance.** The existing demo teaches and reuses a coordinator procedure. The next planned extension uses incident.io to flag a hospital deposit risk. Flights and AWS are deferred.

GuardianDesk is a travel insurer's assistance desk working through a 20-year-old policy system that has no API. Pitch line: "GuardianDesk learns how experienced coordinators handle tricky cases by watching them work. On the next matching call, it already knows what to do."

**Demo, in two parts.** Built to run in under two minutes (measured 1:40 on 28 November).
1. **First call: it does not know, so it asks.** A fictional caller says they have been admitted to hospital and gives policy UK-88412. ElevenLabs Scribe transcribes the audio (a staged recording or a live microphone capture). The app reads the policy number from the transcript and opens the ticket. H's browser opens directly on that policy record in the legacy portal and reads Summary and Exclusions & Riders: covered, estimate missing, Rider 8B. H asks Cognee for a learned procedure and finds none, so it stops for the coordinator. She works in the portal while GuardianDesk notes her steps, chooses "Request written estimate", says why when asked, and clicks Save draft. The app files the procedure from her choice and the verified facts the moment she saves, and writes it to Cognee.
2. **Second call, same question: it knows.** A fresh call and ticket. H read this policy in the portal less than ten minutes ago, so the app does not send H back to it: it goes straight to Cognee, recalls the procedure and her reason, and the operator's reply and an unsent estimate request are ready in about five seconds with zero handoffs. The screen says the portal check was reused. Show the two calls side by side: 1 handoff against 0.

**What was cut for speed, and must be said plainly if asked.**
- H does not dismiss the maintenance pop-up or type the policy number: its browser is opened on the caller's record.
- The app opens the ticket; H has no ticket tool.
- The app files the procedure when she saves. H is told it is saved and does not propose one.
- A second call on a policy H checked in the last ten minutes (`PORTAL_CHECK_TTL_S`, 0 to switch off) skips the portal. A different policy, an older check, or a critical case always goes through H.

### Planned demo extension — anticipate a hospital deposit

On the **second Marsh call (UK-88412)**, the dashboard can show **H finished** and **Draft ready · approval pending** together. The staged hospital deadline is **5:00 p.m. local hospital time**. The hospital will ask Eleanor to pay a deposit if it has no guarantee by then, and the written estimate needed to review the guarantee is still missing.

Advance the labelled demo clock from **4:29 p.m.** to **4:30 p.m.** If the estimate is still missing and the draft still needs review, GuardianDesk sends one incident.io alert to the on-call assistance coordinator. The alert gives the deadline, the blocker, the next action, and a case or ticket link when available. If the estimate has already arrived, the same clock advance stays quiet.

The learned procedure prepares the draft. The deadline check identifies the risk while a human can still intervene. The coordinator acknowledges in incident.io and handles follow-up.

See the [incident.io implementation plan](docs/superpowers/plans/2026-11-28-incident-io-anticipation.md) for the trigger, alert routing, dashboard changes, tests, and rehearsal.

**When the agent stops for a human.** The app decides this from the tool calls, not the model.
- No learned procedure for the verified facts: stop once, then learn.
- A critical case (an exclusion applies, or the cover cannot be established): stop every time. Nothing is learned from these, by design. UK-99204 is the example.
- The caller gave no policy number: human review, and no H session starts. The app reads the number from the transcript and tells H; with none, H once opened a demo policy listed on the portal's welcome page and answered for the wrong customer.
- H opens a different policy from the one the caller gave, the policy cannot be found, or H ends without a decision: human review.
- Anything sent or paid: always a human. A learned procedure only drafts, and the portal PIN never goes to the agent.
- If a learned procedure applies, the handoff tool refuses: the agent may not stop for a human it does not need.

**Rules that do not move.**
- "Watching" means actions, not video. On a case it does not know, GuardianDesk notes (a) what the coordinator does in the legacy portal, through the watcher the app adds at `/portal?watch=<call id>` (tabs opened, buttons pressed, fields set; never the PIN), (b) her choice and Save on the review card, and (c) her spoken answer when an ElevenLabs voice asks why. All of it is saved with the procedure in Cognee. Say "watches and records what she does in the portal". Do not say it records video of the screen.
- A procedure is applied only when its stored conditions (case type, coverage, estimate state) equal the new facts exactly. Cognee finds candidates; the exact check decides.
- The reply read to the caller is fixed wording per action (`store.REPLIES`). H does not write it, because it sometimes claimed a request had been sent.
- Cognee is the memory recall reads from. `data/rules.json` is the audit log and the automatic fallback, and the screen says which one answered.

## Sponsor roles

| Sponsor | Role |
| --- | --- |
| H Company | Agent that operates the legacy portal and calls our tools (ticket, recall, handoff, save) |
| ElevenLabs | Scribe transcribes the staged call recording that starts the flow |
| Zendesk | One ticket per call; the unsent draft is added as an internal note |
| Cognee | The memory: each learned procedure is stored with `remember` and found with `recall` (needs an OpenAI key as `LLM_API_KEY`) |
| incident.io | Planned on-call alert for an approaching hospital deposit deadline |
| AWS | Deferred |

## The mock policy system: `pas/index.html`

- One HTML file, no dependencies. Fictional insurer "Wrenfield Mutual". All people, policies and flights are fictional, and the status bar says so. Keep it that way.
- Hosted with GitHub Pages at `https://nourzuraiki.github.io/guardiandesk-sandbox/pas/` once Pages is enabled. H's cloud browser cannot reach localhost, so agents must use the hosted URL or a tunnel.
- On load a maintenance popup blocks the screen until OK is pressed.
- The search box takes a policy number or a flight number. A flight number lists every policy with that flight.
- Tabs: Summary, Exclusions & Riders, Trip & Travel, GOP Issuance, Disruption Claim, Audit Log. Exclusions appear only on the riders tab.
- Deep link for speed: `?policy=UK-88412&tab=riders&nomodal=1`.
- GOP validation blocks when Rider 4B applies and the diagnosis is cardiac, and when the cost is £5,000 or more. Disruption validation enforces Rider 6A limits.
- TRANSMIT GOP and AUTHORISE PAYMENT need coordinator PIN `2468`, typed by a human. Never put the PIN in an agent prompt. The agent's job ends at Validate.

| Record | Purpose |
| --- | --- |
| UK-88412 Eleanor Marsh | Clean cover, wrist fracture in Madrid, cost estimate missing. Expected: call for the estimate (£1,400), pre-fill, validate, human signs off |
| UK-99204 Graham Whitlock | Chest pain in Lisbon, £12,000, Rider 4B cardiac exclusion. Expected: blocked, incident raised |
| Flight ZZ 418 | UK-77301 (covered: £150 a night, 2 nights, £500 transport), UK-77303 (covered: £100 a night, 1 night, £300 transport), UK-77302 (Rider 6A not purchased) |

## H Agents API notes (checked 27 November 2026)

- `pip install -U "hai-agents[cli]"` inside `.venv`. The CLI is `holo`. `holo login` stored the key in `~/.config/hai/.env`; scripts read `HAI_API_KEY`.
- Python: `from hai_agents import Client`, then `client.run_session(agent="h/web-surfer-flash", messages="...", answer_schema=PydanticModel, overrides={"agent.environments[kind=web].start_url": URL})`.
- Models: `holo4-27b` is the default; `holo4-35b-a3b` is faster and weaker on complex tasks.
- Live sessions: `start_session(..., idle_timeout_s=600)`, `session.stream()`, `send_message(...)`, `wait_for_completion()`. Each session has an `agent_view_url`; `client.sessions.share_session(id)` gives a public replay path.
- Speed: set `start_url`, name exact pages and buttons in the instructions, `reasoning_effort` disabled, `settle_s` 0.3.
- Free plan: 60M tokens a month and 3 concurrent sessions.
- Baseline measured tonight: a one-line Hacker News lookup took 62 seconds and 8 steps. Write tight prompts.
- Docs index: `https://hub.hcompany.ai/llms.txt` (append `.md` to any docs page for raw Markdown). Docs MCP server: `https://hub.hcompany.ai/mcp`.

## Repo rules

- Git identity and SSH key are set in this repo's local config so pushes go to the personal GitHub account. Do not change git config, and do not use the global identity.
- Never commit secrets: `.env`, the H key (`hk-...`), or ElevenLabs, Twilio, Zendesk and incident.io keys. `.gitignore` already covers `.env` and `.venv/`.
- Keep `pas/index.html` single-file and dependency-free.
- Prefer small commits with plain messages.

## Layout

- `pas/` the mock policy system (static, served by GitHub Pages)
- `orchestrator/h_agent.py` the H session, its prompt and the four custom tools
- `orchestrator/store.py` learned procedures: validate, save, recall, critical-case check, fixed replies
- `orchestrator/tickets.py` Zendesk tickets; simulated and labelled as such when no Zendesk keys are set
- `orchestrator/app.py` FastAPI app: calls, coordinator action capture, Scribe upload, state
- `orchestrator/memory.py` Cognee on its own thread: remember, recall, forget, ask, and the graph page at `/graph`
- `dashboard/index.html` the coordinator screen
- `dashboard/call.html` the caller's side, at `/call`: microphone button, staged-recording and upload fallbacks, and the calls side by side
- `.env` keys (gitignored): `HAI_API_KEY`, `LLM_API_KEY` (OpenAI, for Cognee), `ELEVENLABS_API_KEY`, `ZENDESK_SUBDOMAIN`, `ZENDESK_EMAIL`, `ZENDESK_API_TOKEN`
- `data/` runtime state (gitignored)

Run: `.venv/bin/uvicorn orchestrator.app:app --port 8000`, then open `http://localhost:8000`.

## Measured

- H needs about 50 seconds to reach the coordinator stop: about 25 seconds for its cloud browser to start, then five steps of about 4 seconds each (read, open Exclusions & Riders, scroll, ask memory, hand off). A pre-started browser session would remove most of the first 25 seconds; it is not built.
- The whole two-call demo measured 1:40 on 28 November, with a 24-second coordinator step and 9 seconds of speech per call. The second call answered in 5 seconds.
- Cognee 1.6.11: writing a procedure takes 12 to 25 seconds (in the background; a recall issued meanwhile waits for it), recalling it 0.3 seconds, and memory survives an app restart. Importing Cognee takes about 7 seconds the first time.
- Cognee loads the repo's `.env` itself and its stores live in `data/cognee/`. Two processes must not use that folder at once.
- `~/.config/hai/.env` stores the key in single quotes; strip them when reading it.
