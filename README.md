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
