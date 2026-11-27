# GuardianDesk (hackathon sandbox)

## Context

- Event: H Company x Encode Club Computer Use Agents Hackathon, London, Saturday 28 November 2026. Build window 10:00 to 16:00, live demo, finalist pitches at 17:15.
- Theme: AI agents that improve the customer experience, built on H Company's Agents API.
- Team: Nour and Rachel. Two people, so scope hard.
- This repo is a sandbox for prototyping before the event. The organisers have not confirmed whether pre-built code is allowed. Treat everything here as a prototype that may be rebuilt in a clean repo on the day.

## Concept

GuardianDesk is a travel insurer's assistance desk that moves first when a trip goes wrong, working through a 20-year-old policy system that has no API. Pitch line: "Pay right, not more."

The customer story is the headline (plan agreed 27 November). The differentiator is the Ask: when the agent meets something its playbook does not cover, it asks the coordinator once and keeps the answer as a rule. Punchline: "The people who know the process can't build the automation, and the people who build it don't know the process."

**Build order.**
1. Act 1 end to end: ticket, policy audit, block or pre-fill, stop at Validate.
2. The Ask beat on the Whitlock case. Budget 45 minutes.
3. Act 2 only if 1 and 2 are solid by about 13:30. If only one of 2 and 3 fits, build the Ask.

**Act 1, reactive (Rachel's brief).** A foreign hospital emails an admission at 2 AM and it lands as a Zendesk ticket.
1. Parse the ticket: policy ID, hospital, diagnosis, estimated cost (may be missing).
2. H agent opens the legacy policy system, dismisses the maintenance popup, searches the policy, reads Summary and Exclusions & Riders.
3. Exclusion hit, or cost of £5,000 or more: stop, and raise an incident.io P1 for the on-call medical officer with the rider text as proof.
4. Clean cover but no cost estimate: ElevenLabs phones the hospital billing desk (business to business, never the patient) to get the figure.
5. H agent pre-fills the GOP Issuance form, presses Validate, and STOPS. A human enters the PIN and transmits.

**The Ask (the differentiator).** The playbook is a plain text file in `prompts/` that the agent follows.
1. The playbook starts with the clean path only (the Marsh case). It has no rule for exclusions.
2. On the Whitlock case the agent reaches Rider 4B, finds nothing in the playbook, and pauses the live session.
3. It asks the coordinator what to do, quoting the rider text from the screen. Text in the dashboard first; an ElevenLabs call to the coordinator is a stretch.
4. The answer ("escalate to the medical officer") is appended to the playbook as a rule, and the session continues and raises the incident.
5. The next case with that exclusion runs with no question. It asks once per gap, not once per case.
6. Do not build a session recorder, and never claim the agent learned by watching. The human PIN step stays permanent by design.

**Act 2, proactive (Nour's flip).** Weather cancels a flight. Nobody has claimed yet.
1. Trigger: a "flight cancelled" event (mocked). Say "anticipate", never "predict". No forecasting model.
2. H agent searches the same policy system by flight number, opens each policyholder, reads Rider 6A.
3. For covered travellers it pre-fills the Disruption Claim within the rider limits, presses Validate, and STOPS for the human PIN.
4. ElevenLabs places an outbound call to the traveller: you are covered, tonight's hotel is approved, your claim is already open.
5. Budget one hour. Cut Act 2 first if behind. Act 1 stands alone.

## Sponsor roles

| Sponsor | Role |
| --- | --- |
| H Company | Agent that operates the legacy screen; Holo models |
| Zendesk | Ticket intake and audit trail |
| incident.io | Escalation in Act 1; one incident per disruption event in Act 2 |
| ElevenLabs | Hospital billing call in Act 1; proactive traveller call in Act 2 (outbound calls need a Twilio number) |
| Cognee | Optional: store the playbook rules and the coordinator's answers. A text file is enough for the demo |
| AWS | Optional: Bedrock model for translating and extracting the clinical note |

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

## Planned layout for build day

- `pas/` the mock policy system (static)
- `orchestrator/` FastAPI app: Zendesk webhook, extraction, H session for the policy audit, rule gate, incident.io or ElevenLabs, H session for the pre-fill
- `dashboard/` split-screen demo: agent view on the left, coordinator dashboard with the approve gate on the right
- `prompts/` the agent task prompts and `playbook.md`, the rules file the Ask appends to

## Next steps

1. Confirm GitHub Pages is serving `pas/`.
2. Scout Act 1: run `holo` against the hosted page for UK-99204 and ask whether a cardiac admission is covered, quoting the rider. Record steps and time.
3. Scout the pre-fill for UK-88412 and confirm the agent stops after Validate.
4. Scout the Ask: start a live session on UK-99204 with a playbook that has no exclusion rule, and confirm the agent pauses with a question, takes the answer through `send_message`, and continues.
5. ElevenLabs plus Twilio: get one outbound call working.
6. Ask the organisers whether pre-built code and mock sites are allowed.
