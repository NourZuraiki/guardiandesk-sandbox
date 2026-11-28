# GuardianDesk (hackathon sandbox)

## Context

- Event: H Company x Encode Club Computer Use Agents Hackathon, London, Saturday 28 November 2026. Build window 10:00 to 16:00, live demo, finalist pitches at 17:15.
- Theme: AI agents that improve the customer experience, built on H Company's Agents API.
- Team: Nour and Rachel. Two people, so scope hard.
- This repo is a sandbox for prototyping before the event. The organisers have not confirmed whether pre-built code is allowed. Treat everything here as a prototype that may be rebuilt in a clean repo on the day.

## Concept

**Current plan (28 November) — hospital assistance.** The existing demo teaches and reuses a coordinator procedure. The next planned extension uses incident.io to flag a hospital deposit risk. Flights and AWS are deferred.

GuardianDesk is a travel insurer's assistance desk working through a 20-year-old policy system that has no API. Pitch line: "GuardianDesk learns how experienced coordinators handle tricky cases by watching them work. On the next matching call, it already knows what to do."

**Demo.**
1. **Call.** A fictional caller says they have been admitted to hospital and gives policy UK-88412. ElevenLabs Scribe transcribes a short staged recording; a labelled transcript fixture is the fallback. The transcript starts an H session.
2. **Lookup.** H creates a Zendesk ticket through a tool, then searches the legacy portal in the browser and reads Summary and Exclusions & Riders: covered, estimate missing, Rider 8B. With no saved procedure it hands off to the coordinator with the portal evidence.
3. **Watch and learn.** The coordinator works the case on the review card: opens the rider evidence, chooses "Request written estimate", clicks Save draft. Those named actions are captured and returned to H through the handoff tool. H proposes a procedure; the app validates it against what she did and the verified facts, and saves it.
4. **Next call.** A fresh call, ticket and H session. H verifies the policy again, recalls the procedure, and prepares the operator's reply and an unsent estimate request with zero handoffs.

### Planned demo extension — anticipate a hospital deposit

On the **second Marsh call (UK-88412)**, the dashboard can show **H finished** and **Draft ready · approval pending** together. The staged hospital deadline is **5:00 p.m. local hospital time**. The hospital will ask Eleanor to pay a deposit if it has no guarantee by then, and the written estimate needed to review the guarantee is still missing.

Advance the labelled demo clock from **4:29 p.m.** to **4:30 p.m.** If the estimate is still missing and the draft still needs review, GuardianDesk sends one incident.io alert to the on-call assistance coordinator. The alert gives the deadline, the blocker, the next action, and a case or ticket link when available. If the estimate has already arrived, the same clock advance stays quiet.

The learned procedure prepares the draft. The deadline check identifies the risk while a human can still intervene. The coordinator acknowledges in incident.io and handles follow-up.

See the [incident.io implementation plan](docs/superpowers/plans/2026-11-28-incident-io-anticipation.md) for the trigger, alert routing, dashboard changes, tests, and rehearsal.

**Rules that do not move.**
- "Watching" means the named actions captured on our own review card. Do not claim screen recording or anything broader.
- A learned procedure only drafts. Outreach and payment need a human, and the portal PIN never goes to the agent.
- A rule is recalled only on an exact match of case type, coverage and estimate state. A mismatch (for example UK-99204) hands off; a failed or ambiguous lookup goes to human review.
- Memory is a JSON file (`data/rules.json`). Cognee is optional and must keep the same save and recall interface.

## Sponsor roles

| Sponsor | Role |
| --- | --- |
| H Company | Agent that operates the legacy portal and calls our tools (ticket, recall, handoff, save) |
| ElevenLabs | Scribe transcribes the staged call recording that starts the flow |
| Zendesk | One ticket per call; the unsent draft is added as an internal note |
| Cognee | Optional replacement for the JSON rule store |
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
- `orchestrator/store.py` the rule store: validate, save, recall
- `orchestrator/tickets.py` Zendesk tickets; simulated and labelled as such when no Zendesk keys are set
- `orchestrator/app.py` FastAPI app: calls, coordinator action capture, Scribe upload, state
- `orchestrator/scout.py` runs one call from the terminal with a scripted coordinator
- `dashboard/index.html` the coordinator screen
- `.env` keys (gitignored): `HAI_API_KEY`, `ELEVENLABS_API_KEY`, `ZENDESK_SUBDOMAIN`, `ZENDESK_EMAIL`, `ZENDESK_API_TOKEN`
- `data/` runtime state (gitignored)

Run: `.venv/bin/uvicorn orchestrator.app:app --port 8000`, then open `http://localhost:8000`.

## Measured

- One call through H takes about 95 to 115 seconds: roughly 55 seconds before the first tool call, then the portal lookup. Start the live call before you start talking.
- `~/.config/hai/.env` stores the key in single quotes; strip them when reading it.
