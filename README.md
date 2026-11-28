# GuardianDesk

GuardianDesk is a hackathon prototype for reading policy evidence from a fictional travel insurer's legacy interface. The H Company starter searches for a demo policy, opens **Exclusions & Riders**, and prints the policy ID and verbatim Rider 4B wording as JSON. It follows the typed extraction pattern from [H Company's `extract_anything` example](https://github.com/hcompai/agents-api-demos/tree/main/examples/extract_anything).

## Run the policy audit

Use Python 3.10 or newer. From the repository root, create a virtual environment and install the starter dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r orchestrator/requirements.txt
```

Create an API key in the H Platform organization with your hackathon credits and set it as `HAI_API_KEY` in your shell. If you already signed in to that organization with `holo login`, the SDK can reuse the locally stored credentials. Each audit starts one H agent session. [H Platform API keys](https://platform.hcompany.ai/settings/api-keys) · [H Company plans and limits](https://hub.hcompany.ai/agents-api/plans-and-limits#token-usage)

```bash
python -m orchestrator.policy_audit
python -m orchestrator.policy_audit UK-88412
```

The default case is Whitlock (`UK-99204`), whose Rider 4B contains the cardiac exclusion wording. The second command reads Marsh (`UK-88412`), whose Rider 4B says no cardiovascular conditions were declared. The audit stops on the riders tab and leaves form entry and submission to the rest of the workflow.

Call `audit_policy(client, policy_id)` from Python to reuse the typed `PolicyAudit` result in the orchestrator.

## Run the local tests

```bash
python -m unittest discover -s tests -v
```

The tests use a mocked H client and need no API credits.

## Deploy the dashboard to Vercel

Run the FastAPI service on a persistent host with a single worker. The current app keeps active calls and coordinator handoffs in memory and writes learned procedures to `data/rules.json`. Give the service a writable, persistent `data/` directory to retain procedures across restarts.

Use the repository root for the backend, install `orchestrator/requirements.txt`, and start it with:

```bash
uvicorn orchestrator.app:app --host 0.0.0.0 --port "${PORT:-8000}" --workers 1
```

For a container host, build from the repository root with `docker build -f orchestrator/Dockerfile -t guardiandesk-api .`. Mount a persistent volume at `/app/data` writable by UID and GID 10001. The container uses `PORT` when the host supplies it and defaults to 8000.

Set `HAI_API_KEY` on the backend for live calls. Set the optional ElevenLabs and Zendesk credentials there as needed.

Import the GitHub repository into Vercel and keep the project root at the repository root. Set `GUARDIANDESK_API_ORIGIN` to the backend's HTTPS origin, for example `https://guardiandesk-api.example.com`. [Vercel project import and deployment](https://vercel.com/docs/projects/deploy-from-cli)

The [Vercel config](vercel.mjs) serves the dashboard and forwards its `/api/*` requests to FastAPI. Keep the demo restricted to your team before enabling live sponsor credentials. Verify the deployed dashboard and `/api/state`, then run a Marsh call and check that coordinator actions can resume the same H session.

## Run the GuardianDesk app

```bash
python -m pip install -r orchestrator/requirements.txt
uvicorn orchestrator.app:app --port 8000
```

Open `http://localhost:8000` for the coordinator view and `http://localhost:8000/call` for the caller's side: a microphone button that records the call in the browser, with a staged recording and a file upload as fallbacks. The microphone needs `localhost` or https. Keys go in `.env` at the repository root (gitignored):

| Key | Used for | Without it |
| --- | --- | --- |
| `HAI_API_KEY` | H sessions in the legacy portal | Falls back to the key saved by `holo login` |
| `LLM_API_KEY` (an OpenAI key; `OPENAI_API_KEY` also works) | Cognee memory | Memory is the JSON file only |
| `ELEVENLABS_API_KEY` | Scribe transcription of call audio | Only the prepared transcript buttons work |
| `ZENDESK_SUBDOMAIN`, `ZENDESK_EMAIL`, `ZENDESK_API_TOKEN` | Real tickets | Tickets are simulated and labelled so |

## API for the UI

The UI polls `GET /api/state` and posts to four endpoints. Fields are only ever added, never renamed.

| Endpoint | Body | What it does |
| --- | --- | --- |
| `POST /api/transcribe` | multipart `file` (mp3, m4a, or a browser `MediaRecorder` blob: webm and mp4 both work) | Returns `{"transcript"}` from ElevenLabs Scribe |
| `POST /api/calls` | `{"transcript": "..."}` or `{"policy": "UK-88412"}` for a prepared transcript | Starts one H session. Returns `{"call_id"}` |
| `POST /api/cases/{call_id}/actions` | `{"kind": "open_evidence"}`, `{"kind": "choice", "action": "<id>"}`, `{"kind": "reason", "text": "..."}`, `{"kind": "portal", "text": "..."}`, `{"kind": "save"}` | Records one coordinator action. `reason` is her answer to "why?"; `portal` is a step the portal watcher saw. `save` returns the trace to H. Only while the case is `awaiting_coordinator` |
| `GET /portal?policy=UK-88412&nomodal=1&watch=<call id>` | none | The legacy portal with a recording bar. Each tab, button and field the coordinator uses is sent to that case as a `portal` action. The PIN is never read |
| `GET /graph` | none | Cognee's own graph of the local memory, as a page. Says "Nothing learned yet" after a reset and redraws itself once a procedure is stored |
| `GET /api/voice/{name}` | none | GuardianDesk's spoken lines as ElevenLabs audio: `stuck`, and `why_<action id>`. The text is in `prompts` in the state |
| `GET /api/staged-call` | none | The staged recording (mp3), for the caller page's no-microphone fallback. 404 where the build has none |
| `POST /api/memory/ask` | `{"question": "..."}` | Plain-English answer from Cognee about what has been learned (about 3 seconds) |
| `POST /api/reset` | `{}` | Clears calls and both memories |

`GET /api/state` returns:

- `cases[]`, one per call:
  - `status`: `running`, `awaiting_coordinator`, `learning`, `done` or `human_review`
  - `handoffs`: 1 if H stopped for the coordinator, 0 if it did not. This is the number to juxtapose between the two calls
  - `stop`: why H stopped, `{"reason", "text"}`. Reasons: `no_learned_procedure`, `critical`, `no_policy_number`, `policy_mismatch`, `lookup_failed`, `no_decision`, `no_answer`, `error`
  - `memory`: how memory answered, `{"source", "seconds", "distance", "text"}`. `source` is `cognee`, `json_fallback` or `json`; `text` is the stored procedure Cognee returned
  - `rule_saved` (learned on this call) and `rule_used` (recalled on this call)
  - `facts`: `policy_id`, `policyholder`, `coverage`, `estimate_state`, `rider_code`, `rider_excerpt`, `reason`
  - `actions[]`: the coordinator's captured actions, `{"kind", "label", "t"}`
  - `outcome`: `handled_by`, `action`, `customer_response` (fixed wording per action), `draft_request` (unsent)
  - `events[]`: the timeline, `{"t", "kind", "text"}`
  - `ticket`, `agent_view_url` (H's live browser view; needs an H Platform login), `transcript`, `transcript_source`, `meta.seconds`
- `rules[]`: learned procedures, with `when`, `action`, `source_case`, `source_actions` and `memory.status` (`pending`, `stored`, `failed`)
- `actions`: the choices to show on the review card, id to label
- `memory`: Cognee's state, `{"enabled", "ready", "error", "version"}`
- `integrations`: which of `zendesk`, `elevenlabs`, `cognee` are live

`dashboard/call.html` already does the following. To place a live spoken call from another page:

```js
const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
const recorder = new MediaRecorder(stream), chunks = [];
recorder.ondataavailable = e => chunks.push(e.data);
recorder.onstop = async () => {
  const form = new FormData();
  form.append('file', new Blob(chunks, { type: recorder.mimeType }), 'call.webm');
  const { transcript } = await (await fetch('/api/transcribe', { method: 'POST', body: form })).json();
  await fetch('/api/calls', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ transcript }) });
};
recorder.start();          // caller speaks
// recorder.stop();        // when the caller finishes
```
