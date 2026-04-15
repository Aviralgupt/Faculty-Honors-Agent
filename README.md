# Faculty Honors Awards Agent

A chat agent that helps USF faculty and administrators find awards they can apply to, based on the [Faculty Honors website](https://awards.research.usf.edu/).

## Flow

1. **Ask for name** — The agent asks for the professor's name first.
2. **Search honorees** — If the professor is on the Faculty Honors honorees page, their profile (department, college, background, past awards) is scraped and used.
3. **Fallback** — If not on the site, the agent asks for department, career stage (early/mid/senior), and field.
4. **Recommendations** — Awards are recommended based on criteria: early career, department, discipline fit.

## Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

2. Set an API key (for LLM-based recommendations):
   - **OpenAI:** Set `OPENAI_API_KEY` in environment or in `.streamlit/secrets.toml`
   - **Gemini:** Set `GEMINI_API_KEY` in environment or in `.streamlit/secrets.toml`

3. Create `.streamlit/secrets.toml` (optional):
   ```toml
   OPENAI_API_KEY = "sk-..."
   # or
   GEMINI_API_KEY = "..."
   ```

## Run

```bash
streamlit run app.py
```

## Project Structure

- `app.py` — Streamlit chat UI
- `agent.py` — Agent logic, LLM integration, rule-based fallback
- `scraper.py` — Honorees search, profile fetch, opportunities scraping
