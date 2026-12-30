# AI News Agent

An AI news digest that checks its facts before you read them. Three times a day it collects AI news, compares each main story with other sources, and writes a short report in which **every story carries a label that says how far you can trust it**.

It runs on free tiers: the Gemini API for the language models and GitHub Actions for the schedule.

> **Status:** early version. The logic is covered by 81 automated tests that use simulated API responses. Treat the first live reports with care, and please open an issue if something looks wrong.

## Why another news bot?

Most news bots summarise headlines, so they repeat clickbait and mistakes. This one follows three rules:

1. **No quote, no claim.** Every claim needs a word-for-word quote that really appears in the article. Python code checks this, not a model.
2. **Models never decide what is true.** They read and compare. Fixed rules in code set the label.
3. **When unsure, say so.** A story with one source is never called confirmed.

## Trust labels

| Label | Meaning |
|---|---|
| `CONFIRMED` | At least 2 independent sources support the same claim, and one of them is a trusted publisher |
| `COMPANY CLAIM` | Only the company itself says so, for example its own benchmark results |
| `RESEARCH CLAIM` | Only the authors' own paper or code says so |
| `NOT CONFIRMED YET` | Only one source, or the sources found do not back the same claim |
| `DISPUTED` | Sources disagree. The report shows both versions |
| `UNCHECKED` | The cross-check could not run |

Copies of one press release count as one source, and so do two websites of the same company.

## How it works

```mermaid
flowchart TD
    A[Collect from RSS feeds, arXiv and Hacker News] --> B[Remove duplicates and group stories]
    B --> C{3 or more sources, or official?}
    C -- yes --> E[Rank and pick the top 15]
    C -- no --> D[Loose junk filter]
    D -- 90% sure it is junk --> D2[Second look by another model]
    D2 -- wrongly rejected --> E
    D -- keep --> E
    E --> F[Read full articles and search for other sources]
    F --> G[Summarise, with a verified quote for every claim]
    G --> H[Cross-check against the other sources]
    H --> I[Code sets the trust label]
    I --> J[Write the report, then a critic model reviews it]
    J --> K[Markdown and HTML report]
```

| Step | Default model |
|---|---|
| Junk filter and importance score | `gemini-decision-2` |
| Summaries and second look | `gemini-3.5-flash-lite` |
| Cross-check | `gemini-4-hydrogen` |
| Final report | `gemini-helium` |
| Critic | `gemini-3.8-flash` |

The agent tracks the per-minute and daily limits of each model, waits when needed, and switches to a fallback model when one is busy or used up.

## Setup on your computer

You need [Python 3.11 or newer](https://www.python.org/downloads/), [Git](https://git-scm.com/downloads) and a Google account.

### 1. Get the code

```bash
git clone https://github.com/surajprasad32/ai-news-agent.git
cd ai-news-agent
```

### 2. Install the packages

**Windows (PowerShell)**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.txt
```

If PowerShell refuses to run the activate script, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first.

**macOS and Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --require-hashes -r requirements.txt
```

`requirements.txt` looks long because it contains a fingerprint (hash) of every package. `pip` uses them to refuse a package that has been tampered with. They are public and not secret.

### 3. Add your free Gemini API key

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Copy the example file: `copy .env.example .env` on Windows, `cp .env.example .env` on macOS and Linux.
3. Open `.env` and replace `PASTE_YOUR_KEY_HERE` with your key, with no quotes and no spaces:

```env
GEMINI_API_KEY=PASTE_YOUR_KEY_HERE
```

`.env` is ignored by Git. Never put your key in any other file.

### 4. Check and run

```bash
python -m news_agent check             # is the key found, do the models exist, do the feeds work?
python -m news_agent run --dry-run     # collect and group only, uses no API calls
python -m news_agent run --limit 3     # small test with 3 stories
python -m news_agent run               # full run
python -m news_agent app               # read the reports in your browser
```

Reports are saved in `reports/` as Markdown, HTML and JSON. A `--limit` run saves a separate `-test` report and does not affect later runs. Stories rejected by the filter are listed in `logs/rejected_*.csv`, so you can check its decisions.

## Run it automatically with GitHub Actions

This works while your computer is off.

1. Fork this repository, or push your own copy to GitHub.
2. Open **Settings → Secrets and variables → Actions → New repository secret**.
3. Name it `GEMINI_API_KEY`, paste your key as the value, and save.
4. Open the **Actions** tab. In a fork, enable workflows there first.
5. Choose **AI News Agent → Run workflow** for a first test.

After that it makes a morning, an afternoon and an evening report by itself, at 07:55, 13:10 and 19:20 India time or soon after. GitHub often starts scheduled jobs late, so `.github/workflows/timer.yml` is asked to check every 15 minutes and starts each report once. To change the times, edit `SLOTS` and `TZ` in that file.

Reports and state are saved to a separate `data` branch. In a public repository, **everyone can read those reports**. Article text is removed from the database before it is saved.

### Start on time with a free Google timer (optional)

GitHub can start scheduled jobs hours late or skip them. A small Google Apps Script fixes that: it calls GitHub within about 5 minutes of each report time, also while your computer is off.

1. On GitHub, [create a fine-grained token](https://github.com/settings/personal-access-tokens/new?name=News+timer&expires_in=366&actions=write). Choose **Only select repositories** and pick only this one. The only permission it needs is **Actions: Read and write**.
2. Open [script.google.com](https://script.google.com), choose **New project**, and replace the code there with [`google-timer/Code.gs`](google-timer/Code.gs). In a fork, change `OWNER` to your GitHub name. If you changed the report times, change `SLOTS` and `ZONE` as well. Save.
3. Open **Project Settings → Script properties**. Add a property named `GITHUB_TOKEN` with the token as its value. Never put the token in the code.
4. Back in the editor, choose `setup` and press **Run**. Google asks for permission and may say the app is not verified, because it is your own script. The log ends with `Ready. The timer is on.`

Do not share the script project, because people who can edit it can read the token. The token stops working after a year at most, so make a new one then. If a start fails, Google emails you.

### Read the news on your phone

The `docs/` folder holds a small reader page that installs like an app. It shows the latest reports, all earlier ones, and stories you saved, and it keeps the last reports for offline reading.

1. In your repository open **Settings → Pages**.
2. Under **Build and deployment** choose **Deploy from a branch**, then branch `main` and folder `/docs`, and save.
3. After a minute open `https://YOUR-USERNAME.github.io/ai-news-agent/` in Chrome on your phone.
4. Choose **Install**, or **Add to Home screen** in the Chrome menu.

The page reads the public `data` branch, so it needs no login and no key. New reports can take up to 5 minutes to appear.

### Or use Windows Task Scheduler

```powershell
.\scripts\register_tasks.ps1      # 08:00, 14:00 and 20:00 local time, with a notification
.\scripts\unregister_tasks.ps1    # remove the tasks
```

Use either GitHub Actions or Task Scheduler, not both, because they share your daily API quota.

## Make it yours

| To change | Edit |
|---|---|
| News sources | `sources.yaml` |
| Models, API limits, number of stories, report language | `config.yaml` |
| Publishers that count as trusted | `trusted_domains` in `config.yaml` |
| Contact address sent to websites | `user_agent` in `config.yaml` (please use your own repository URL) |

Free-tier limits differ between accounts and change over time. Compare the numbers in `config.yaml` with the rate limits shown in your own AI Studio.

## Security

- The Gemini key lives only in `.env` or in GitHub Secrets. Logs, reports and the database are masked. [gitleaks](https://github.com/gitleaks/gitleaks) scans the repository before each run.
- Articles are treated as untrusted. Models get no tools and cannot run code, so hidden instructions in a web page cannot trigger actions.
- Only public `http` and `https` addresses are fetched, `robots.txt` is respected, and downloads have a size limit.
- HTML reports escape all text and load no scripts.
- Google may use content sent through the Gemini free tier to improve its products. This agent sends only public news text.

**If your key ever leaks:** delete it in [Google AI Studio](https://aistudio.google.com/apikey) at once, create a new one, and update `.env` and the GitHub secret. Removing the file from Git is not enough.

## Known limits

- Models can still misread an article. A label lowers the risk but is not a guarantee, so open the sources for anything important.
- Free Gemini models are sometimes overloaded. The agent then waits, tries another model, and in the worst case labels stories `UNCHECKED`.
- Second sources come from the feeds in `sources.yaml` first, then from the free [GDELT](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) search. If GDELT is unavailable, more stories stay `NOT CONFIRMED YET`.
- Anthropic, Mistral, DeepSeek and Reuters have no usable public RSS feed, so their news arrives through other sources.

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest
```

| File | Job |
|---|---|
| `collector.py` | Fetch feeds |
| `dedup.py`, `source_rules.py` | Group stories and count independent sources |
| `filter.py`, `ranker.py` | Remove junk and choose stories |
| `enricher.py` | Read full articles and find second sources |
| `summarizer.py` | Summaries and the quote check |
| `crosscheck.py` | Comparison and trust labels |
| `reporter.py` | Report, critic, HTML and data for the reader page |
| `docs/` | Reader page |
| `rate_limiter.py`, `gemini_client.py` | API limits, retries and fallbacks |
| `security.py` | Key masking and safe downloads |
| `pipeline.py`, `db.py` | Order of steps and saved state |

## License

[MIT](LICENSE). You may use, change and share this code. Please keep the copyright notice.
