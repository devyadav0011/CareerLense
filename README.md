# CareerLense

> **“See Your Career Clearly.”**  
> *Secondary Tagline: “Build. Analyze. Improve.”*

---

**CareerLense** — *“See Your Career Clearly. Build. Analyze. Improve.”*
## Deploying to Vercel

Set a strong private SECRET_KEY and a persistent PostgreSQL DATABASE_URL before deploying production. Vercel uses index.py; existing Render deployments may continue to run run:app. Vercel defaults to a 4 MB upload limit and shares temporary résumé state through the database.

For protected previews with synthetic data only, set ALLOW_EPHEMERAL_PREVIEW=1 in the Preview environment and configure a separate SECRET_KEY. Never enable that option as a production database substitute.
