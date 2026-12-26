# Deployment, ready to run when he says yes

Target: **Render free web service**. Chosen because it is the one credible free host that needs
**no credit card**: 750 instance hours a month, Docker or native Python, TLS on an onrender.com
subdomain, Postgres add-on available if we ever need one.

Checked against Render's own docs on 25 December 2026: free web services exist, no card is required,
and a free service **spins down after 15 minutes without traffic** with about a minute of cold start.
Koyeb is out (card required at signup). Hugging Face Spaces free accounts are now limited to static
and ZeroGPU spaces, so a Docker Space is not a safe bet.

## Steps, once approved

1. Create a **private** GitHub repo and push this project to it (nothing is public).
2. Render dashboard: New, Web Service, connect that repo. It reads `render.yaml`, so the plan is
   already free, the health check is `/health`, and auto-deploy is off.
3. Set the environment in the dashboard, not in the repo:
   `LLM_PROVIDER=groq`, `LLM_MODEL=<the model id>`, `LLM_API_KEY=<the vault key>`.
   Leave `DEFAULT_DB_URL` empty: the grader sends its own database per request.
4. Deploy, then check `GET https://<service>.onrender.com/health` returns
   `{"status":"ok","provider":"groq",...}`.
5. Start the keepalive for the submission window so the first grader call does not eat a cold start:
   `./scripts/keepalive.sh https://<service>.onrender.com`
6. Put the base URL in the submission form as the live API base URL.

## What the grader gets

`POST /ask` with `{"question": "...", "db_url": "postgresql://..."}` returns
`{"answer": "...", "sql": "...", "columns": [...], "rows": [...], "row_count": n}`.
Any of the aliased field names and paths in the README also work, so an unexpected contract still lands.

## Cost

Zero. Free plan, no card, no paid add-ons. If the free instance hours run out, the service stops
until the next month rather than billing.

## Risks

- **Cold start.** Mitigated by the keepalive. If Render ever ignores it, the first call is slow once.
- **512 MB RAM.** The service is I/O bound and holds no models in memory, so this is comfortable.
- **Their database reachability.** If the grader's Postgres is private to their network, no public host
  can reach it and the endpoint has to be deployed inside their perimeter instead. Worth asking them at
  kickoff.
