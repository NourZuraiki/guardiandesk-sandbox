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

## Deploy GuardianDesk

The hosted dashboard is on [Vercel](https://guardiandesk-sandbox.vercel.app/). The FastAPI backend runs on [Render](https://guardiandesk-api.onrender.com/).

### FastAPI on Render

The `guardiandesk-api` web service uses the Python runtime, the `main` branch, and the repository root.

| Setting | Value |
| --- | --- |
| Build command | `python -m pip install -r orchestrator/requirements.txt` |
| Start command | `uvicorn orchestrator.app:app --host 0.0.0.0 --port "$PORT" --workers 1` |
| Health check | `/api/state` |

Set sponsor keys in the Render service’s **Environment** settings. The key names are listed in [Run the GuardianDesk app](#run-the-guardiandesk-app). **Save and deploy** applies environment changes to the running service. The hosted API is publicly reachable by default. Restrict access to the dashboard and the direct API before enabling live sponsor credentials. [Render environment variable docs](https://render.com/docs/configure-environment-variables)

Active calls and coordinator handoffs live in one FastAPI worker. The free Render service can sleep and loses file-backed learned procedures on restart. Use a persistent disk mounted at the backend’s `data/` directory to retain local procedures. For a container host, build from the repository root with `docker build -f orchestrator/Dockerfile -t guardiandesk-api .` and mount a writable volume at `/app/data` for UID and GID 10001. [Render free-tier limits](https://render.com/docs/free)

### Dashboard on Vercel

Keep the Vercel project root at the repository root. Set `GUARDIANDESK_API_ORIGIN` to `https://guardiandesk-api.onrender.com` in the Preview and Production environments. The [Vercel config](vercel.mjs) forwards `/api/*` to that origin.

Both hosts were set up for manual deploys. A Git push by itself does not update the live app. After deploying, check:

```bash
curl --fail --silent --show-error https://guardiandesk-api.onrender.com/api/state
curl --fail --silent --show-error https://guardiandesk-sandbox.vercel.app/api/state
```

Both commands should return JSON with `cases`, `rules`, and `integrations`. An HTTP 200 confirms routing and backend health. Run a Marsh call in an authorized demo to verify the H Company key and coordinator handoff.

## Run the GuardianDesk app

```bash
python -m pip install -r orchestrator/requirements.txt
uvicorn orchestrator.app:app --port 8000
```

Open `http://localhost:8000`. Keys go in `.env` at the repository root (gitignored):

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
| `POST /api/cases/{call_id}/actions` | `{"kind": "open_evidence"}`, `{"kind": "choice", "action": "<id>"}`, `{"kind": "save"}` | Records one coordinator action. `save` returns the trace to H. Only while the case is `awaiting_coordinator` |
| `POST /api/memory/ask` | `{"question": "..."}` | Plain-English answer from Cognee about what has been learned (about 3 seconds) |
| `POST /api/reset` | `{}` | Clears calls and both memories |

`GET /api/state` returns:

- `cases[]`, one per call:
  - `status`: `running`, `awaiting_coordinator`, `learning`, `done` or `human_review`
  - `handoffs`: 1 if H stopped for the coordinator, 0 if it did not. This is the number to juxtapose between the two calls
  - `stop`: why H stopped, `{"reason", "text"}`. Reasons: `no_learned_procedure`, `critical`, `lookup_failed`, `no_decision`, `no_answer`, `error`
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

A live spoken call from the browser:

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
