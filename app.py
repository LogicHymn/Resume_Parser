import io
import json
import os
import time

import pandas as pd
import streamlit as st
from docx import Document
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel
from pypdf import PdfReader

# ---------------------------------------------------------------- setup
load_dotenv()
st.set_page_config(page_title="Resume Screener", page_icon="📄", layout="wide")

MODEL = "openai/gpt-oss-120b"
API_KEY = os.getenv("GROQ_API_KEY")

if not API_KEY:
    st.error("GROQ_API_KEY not found. Add it to your .env file and restart the app.")
    st.stop()

client = Groq(api_key=API_KEY)


# ---------------------------------------------------------------- schemas
class JobD(BaseModel):
    role: str
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    minimum_experience: float | None = None
    education_requirements: list[str] = []
    responsibilities: list[str] = []


class MatchResult(BaseModel):
    score: float
    details: dict


class Experience(BaseModel):
    company: str | None = None
    role: str | None = None
    duration: str | None = None
    description: str | None = None
    skills_used: list[str] = []


class Resume(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    total_experience_years: float | None = None
    skills: list[str] = []
    experiences: list[Experience] = []
    education: list[str] = []
    projects: list[str] = []
    certifications: list[str] = []


# ---------------------------------------------------------------- LLM helpers
def call_llm(messages):
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def parse_jd(job_description: str) -> JobD:
    system_prompt = f"""
You are an expert HR assistant.
Analyze job descriptions and extract structured information.

Return ONLY valid JSON matching this schema:
{JobD.model_json_schema()}

IMPORTANT:
Do NOT return the schema itself.
Do NOT return fields like "properties", "title" or "type".
Fill the schema with actual information extracted from the job description.
If minimum experience is not mentioned, return null.
If information for a list is missing, return an empty list.
Do not invent information.
"""
    data = call_llm(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Analyze the following job description:\n\n{job_description}"},
        ]
    )
    return JobD(**data)


def parse_resume(resume_text: str) -> Resume:
    system_prompt = f"""
You are an expert resume parser.
Extract information from the resume based on its meaning, not only exact section headings.
Headings like Experience, Professional Experience, Work History, Employment and Internships
may all contain relevant experience. Skills may appear in the skills section,
work experience, internships or projects.

Return ONLY valid JSON matching this schema:
{Resume.model_json_schema()}

Rules:
1. Do not invent information.
2. If a value is not available, return null.
3. If a list has no information, return an empty list.
4. Include internships inside experiences.
5. Extract skills mentioned across the entire resume.
"""
    data = call_llm(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Parse the following resume:\n\n{resume_text}"},
        ]
    )
    return Resume(**data)


def final_score(job: JobD, resume: Resume) -> MatchResult:
    prompt = f"""
You are an HR recruiter.
Compare the candidate's resume with the job description.

JOB DESCRIPTION:
{job.model_dump_json(indent=2)}

CANDIDATE RESUME:
{resume.model_dump_json(indent=2)}

Return JSON matching this schema:
{MatchResult.model_json_schema()}

Inside "details" include these keys:
- candidate_name
- matching_skills (list)
- missing_skills (list)
- experience_requirement_met (true/false with a one-line reason)
- final_verdict (short sentence)

"score" must be the overall match percentage from 0 to 100.
Keep the response concise.
"""
    return MatchResult(**call_llm([{"role": "user", "content": prompt}]))


# ---------------------------------------------------------------- file readers
def read_pdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def read_docx(data: bytes) -> str:
    document = Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text)
    return "\n".join(parts)


def read_resume(uploaded) -> str | None:
    data = uploaded.getvalue()
    name = uploaded.name.lower()
    if name.endswith(".pdf"):
        return read_pdf(data)
    if name.endswith(".docx"):
        return read_docx(data)
    return None


# ---------------------------------------------------------------- UI helpers
def render_value(value):
    """Show whatever shape the LLM returned for `details` in a readable way."""
    if isinstance(value, list):
        if not value:
            st.caption("None")
        for item in value:
            st.markdown(f"- {item}")
    elif isinstance(value, dict):
        for k, v in value.items():
            st.markdown(f"**{k.replace('_', ' ').capitalize()}**")
            render_value(v)
    else:
        st.write(value)


def verdict_label(score: float) -> str:
    if score >= 75:
        return "Strong match"
    if score >= 50:
        return "Possible match"
    return "Weak match"


# ---------------------------------------------------------------- state
if "results" not in st.session_state:
    st.session_state.results = []
if "job" not in st.session_state:
    st.session_state.job = None

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Settings")
    delay = st.slider(
        "Pause between API calls (seconds)",
        0,
        10,
        5,
        help="Keeps you under Groq's rate limit. Lower it if you have a higher quota.",
    )
    top_n = st.number_input("Highlight top / bottom", min_value=1, max_value=10, value=2)
    st.divider()
    st.caption(f"Model: {MODEL}")
    if st.button("Clear results", width="stretch"):
        st.session_state.results = []
        st.session_state.job = None
        st.rerun()

# ---------------------------------------------------------------- header
st.title("Resume Screener")
st.write("Paste a job description, upload resumes, and get every candidate ranked by fit.")

# ---------------------------------------------------------------- inputs
left, right = st.columns(2, gap="large")

with left:
    st.subheader("1. Job description")
    job_description = st.text_area(
        "Job description",
        height=320,
        placeholder="Paste the full job description here...",
        label_visibility="collapsed",
    )

with right:
    st.subheader("2. Resumes")
    uploaded_files = st.file_uploader(
        "Resumes (PDF or DOCX)",
        type=["pdf", "docx"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if uploaded_files:
        st.caption(f"{len(uploaded_files)} file(s) ready")

ready = bool(job_description.strip() and uploaded_files)
run = st.button("Rank candidates", type="primary", disabled=not ready)
if not ready:
    st.caption("Add a job description and at least one resume to continue.")

# ---------------------------------------------------------------- processing
if run:
    results = []
    skipped = []

    with st.status("Reading the job description...", expanded=True) as status:
        try:
            job = parse_jd(job_description)
        except Exception as e:
            status.update(label="Could not read the job description", state="error")
            st.error(f"Job description parsing failed: {e}")
            st.stop()
        st.session_state.job = job
        st.write(f"Role detected: **{job.role}**")

        progress = st.progress(0.0)
        total = len(uploaded_files)

        for i, f in enumerate(uploaded_files, start=1):
            status.update(label=f"Scoring {f.name} ({i}/{total})")
            try:
                text = read_resume(f)
                if not text or not text.strip():
                    skipped.append((f.name, "No readable text (scanned or image-based file?)"))
                    progress.progress(i / total)
                    continue

                parsed = parse_resume(text)
                time.sleep(delay)
                result = final_score(job, parsed)
                time.sleep(delay)

                results.append(
                    {
                        "file": f.name,
                        "name": parsed.name or f.name,
                        "score": result.score,
                        "details": result.details,
                        "resume": parsed,
                    }
                )
            except Exception as e:
                skipped.append((f.name, str(e)))
            progress.progress(i / total)

        status.update(label="Done", state="complete", expanded=False)

    results.sort(key=lambda r: r["score"], reverse=True)
    st.session_state.results = results
    for name, reason in skipped:
        st.warning(f"Skipped **{name}**: {reason}")

# ---------------------------------------------------------------- results
results = st.session_state.results

if results:
    st.divider()
    st.header("Results")

    job = st.session_state.job
    if job:
        with st.expander(f"What the job asks for: {job.role}"):
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Required skills**")
                render_value(job.required_skills)
                st.markdown("**Education**")
                render_value(job.education_requirements)
            with c2:
                st.markdown("**Preferred skills**")
                render_value(job.preferred_skills)
                st.markdown("**Minimum experience**")
                st.write(
                    f"{job.minimum_experience} years"
                    if job.minimum_experience is not None
                    else "Not specified"
                )

    # Summary metrics
    scores = [r["score"] for r in results]
    m1, m2, m3 = st.columns(3)
    m1.metric("Candidates scored", len(results))
    m2.metric("Best score", f"{max(scores):.0f}%")
    m3.metric("Average score", f"{sum(scores) / len(scores):.0f}%")

    # Ranked table
    df = pd.DataFrame(
        {
            "Rank": range(1, len(results) + 1),
            "Candidate": [r["name"] for r in results],
            "Score": [r["score"] for r in results],
            "Verdict": [verdict_label(r["score"]) for r in results],
            "File": [r["file"] for r in results],
        }
    )
    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "Score": st.column_config.ProgressColumn(
                "Score", min_value=0, max_value=100, format="%.0f%%"
            )
        },
    )

    # Top / bottom picks
    n = int(top_n)
    tab_top, tab_low, tab_all = st.tabs([f"Top {n}", f"Lowest {n}", "All candidates"])

    def candidate_card(rank, r):
        with st.expander(f"#{rank}  {r['name']}  —  {r['score']:.0f}%", expanded=False):
            st.progress(min(max(r["score"] / 100, 0.0), 1.0))
            tab_a, tab_b = st.tabs(["Match details", "Parsed resume"])
            with tab_a:
                render_value(r["details"])
            with tab_b:
                resume: Resume = r["resume"]
                st.write(f"**Email:** {resume.email or '—'}  |  **Phone:** {resume.phone or '—'}")
                st.write(
                    f"**Experience:** {resume.total_experience_years if resume.total_experience_years is not None else '—'} years"
                )
                st.markdown("**Skills**")
                st.write(", ".join(resume.skills) if resume.skills else "None found")
                st.markdown("**Education**")
                render_value(resume.education)
                st.markdown("**Projects**")
                render_value(resume.projects)
                st.markdown("**Certifications**")
                render_value(resume.certifications)

    with tab_top:
        for i, r in enumerate(results[:n], start=1):
            candidate_card(i, r)
    with tab_low:
        start = max(len(results) - n, 0)
        for i, r in enumerate(results[start:], start=start + 1):
            candidate_card(i, r)
    with tab_all:
        for i, r in enumerate(results, start=1):
            candidate_card(i, r)

    # Export
    export_rows = [
        {"rank": i, "name": r["name"], "score": r["score"], "file": r["file"],
         "details": json.dumps(r["details"], ensure_ascii=False)}
        for i, r in enumerate(results, start=1)
    ]
    st.download_button(
        "Download results (CSV)",
        data=pd.DataFrame(export_rows).to_csv(index=False).encode("utf-8"),
        file_name="resume_ranking.csv",
        mime="text/csv",
    )