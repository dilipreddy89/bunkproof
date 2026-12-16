# 🎓 BunkProof

Free AI study buddy for students — **no ads, no payments, no premium. Ever.**

Built with Flask + Groq (free tier) + Supabase (free tier), deployed on Render (free tier).

## Features

| Feature | What it does |
|---|---|
| 💬 Doubts chat | Multi-turn AI chat, upload PDFs (text PDFs up to 10 MB) |
| 📒 Notes | Save notes in the cloud, one-tap AI summaries |
| 🧠 Quizzes | Instant MCQs on any topic, mistakes feed the Weak Topic Map |
| 🗂️ Flashcards | AI-made flashcards you can flip through |
| 🚑 Exam Rescue | Exam date + syllabus → realistic day-by-day study plan |
| ⚔️ Quiz Battle | Share a link, friends race on a live leaderboard |
| 🎤 Viva Simulator | Strict examiner, follow-up questions, honest score |
| 🗺️ Weak Topic Map | Red / yellow / green map built from your quiz mistakes |
| 🔀 Flowchart maker | Plain English → Mermaid diagram, downloadable SVG |
| 👨‍💻 Code Builder | Describe a project → full file tree + README, zip download |
| 🛌 Can I bunk? | Attendance calculator with bunk/attend verdicts |
| 🍅 Focus | Pomodoro timer + assignment deadline tracker |

## Safety & fairness rules baked in

- **API keys only in environment variables** — never in code, never committed
- **Passwords hashed** with werkzeug's `generate_password_hash` (PBKDF2)
- **Per-user daily AI limit** (default 40/day, configurable via `DAILY_AI_LIMIT`) so Groq's free quota isn't drained by one user — with a friendly "come back tomorrow" message
- **All data in Supabase** — survives Render's free-tier disk wipes; every table has RLS enabled so only the server key can read/write
- **Mobile-first UI**, clear friendly error messages everywhere
- **No login page** — one simple "create account" form; existing users enter the same form to get back in, and stay signed in via secure session cookie

## Local development

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export SESSION_SECRET=anything           # needed for sessions
export SUPABASE_URL=... SUPABASE_KEY=... # optional for local play
export GROQ_API_KEY=...                  # optional for local play
python app.py
```

## Deploying to Render

1. Push this folder to a GitHub repo (use the included `render.yaml`)
2. On Render: **New → Blueprint**, point at the repo
3. Add env vars: `GROQ_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY` (SESSION_SECRET is auto-generated)
4. In Supabase → SQL Editor → run `schema.sql`

See `SETUP_GUIDE.md` for the full walkthrough with screenshots-level detail.

## Free-tier notes

- Render free: web service sleeps after 15 min idle (first request after that takes ~30s to wake)
- Supabase free: 500 MB database, plenty for this app
- Groq free: generous token limits; the per-user daily cap keeps it sustainable
- No credit card required anywhere.

## License

MIT — do whatever you want, just keep it free for students 💜