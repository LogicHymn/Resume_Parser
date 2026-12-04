# Resume Screener

An AI-powered tool that ranks resumes against a job description. Paste a JD, upload PDF or DOCX resumes, and get every candidate scored and ranked, with a breakdown of matching and missing skills.

**Live demo:** _add your Streamlit link here_

<!-- Add a screenshot: save it as screenshot.png in the repo and uncomment the line below -->
<!-- ![App screenshot](screenshot.png) -->

## Features

- Extracts structured requirements from a raw job description (role, required and preferred skills, experience, education)
- Reads resumes from PDF and DOCX files, including text inside DOCX tables
- Parses each resume into a structured profile (skills, experience, education, projects, certifications)
- Scores every candidate from 0 to 100 with matching skills, missing skills and a short verdict
- Ranked results table with score bars, top/lowest candidate tabs and a CSV export
- Skips unreadable files (for example scanned PDFs) instead of crashing the run

## How it works

```
Job description ──► parse_jd ──► JobD (Pydantic)  ─┐
                                                   ├──► final_score ──► MatchResult ──► ranked results
Resume files ──► read_pdf / read_docx ──► parse_resume ──► Resume (Pydantic) ─┘
```

1. The JD is sent to an LLM, which returns JSON validated against the `JobD` schema.
2. Each resume's text is extracted, then parsed into a `Resume` object.
3. The parsed JD and resume are compared by the LLM, which returns a score and details validated against `MatchResult`.
4. Candidates are sorted by score and displayed in the UI.

## Tech stack

- **Python 3.11+**
- **Streamlit** for the UI
- **Groq API** (`openai/gpt-oss-120b`) for parsing and scoring
- **Pydantic** for schema validation of LLM output
- **pypdf** and **python-docx** for reading resumes
- **pandas** for the results table and CSV export
- **uv** for dependency management

## Project structure

```
.
├── app.py              # Streamlit UI (main app)
├── resume_parser.py    # Original command-line version
├── main.py
├── pyproject.toml
├── requirements.txt    # Used by Streamlit Community Cloud
└── uv.lock
```

## Run locally

1. Clone the repo:
   ```
   git clone https://github.com/LogicHymn/Resume_Parser.git
   cd Resume_Parser
   ```
2. Install dependencies:
   ```
   uv sync
   ```
   or with pip:
   ```
   pip install -r requirements.txt
   ```
3. Create a `.env` file with your Groq API key (get one at console.groq.com):
   ```
   GROQ_API_KEY=your_key_here
   ```
4. Start the app:
   ```
   uv run streamlit run app.py
   ```
   or `streamlit run app.py` if you installed with pip.

The command-line version still works: put resumes in a `resumes/` folder and run `python resume_parser.py`.

## Deploy on Streamlit Community Cloud

1. Push this repo to GitHub.
2. Go to share.streamlit.io and create a new app from the repo.
3. Set **Main file path** to `app.py`.
4. In **Advanced settings**, choose Python 3.12 or 3.13 and add your key under **Secrets**:
   ```
   GROQ_API_KEY = "your_key_here"
   ```

## Limitations

- Scanned or image-only PDFs have no extractable text and are skipped.
- Scores come from an LLM, so the same resume can score slightly differently between runs. Treat the ranking as a first-pass filter, not a hiring decision.
- Each resume needs two API calls, with a configurable pause between calls to stay under Groq's rate limits, so large batches are slow.
- Resume text is sent to Groq's API. Use real candidate data only if that is acceptable for your situation.

## Ideas for next steps

- Cache parsed resumes so re-ranking against a new JD skips the parsing step
- Side-by-side candidate comparison
- Support for OCR on scanned PDFs
- Adjustable scoring weights (required vs preferred skills)
