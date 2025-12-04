import streamlit as st
import google.generativeai as genai
from supabase import create_client
import os
from dotenv import load_dotenv
import pdfplumber
import json
from duckduckgo_search import DDGS

# 1. SETUP
load_dotenv()

# Configure Gemini
if "GEMINI_API_KEY" not in os.environ:
    st.error("⚠️ GEMINI_API_KEY missing in .env")
    st.stop()

genai.configure(api_key=os.environ["GEMINI_API_KEY"])

# Configure Supabase
if "SUPABASE_URL" in os.environ:
    supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

# 2. FUNCTIONS
def extract_text(file):
    text = ""
    if file.type == "application/pdf":
        with pdfplumber.open(file) as pdf:
            for page in pdf.pages:
                text += page.extract_text() or ""
    else:
        text = str(file.read(), "utf-8")
    return text

def find_recruiters(company):
    """Uses DuckDuckGo (Free) to find LinkedIn profiles"""
    query = f"site:linkedin.com/in {company} (recruiter OR 'talent acquisition' OR 'hiring manager')"
    results = DDGS().text(query, max_results=4)
    return results

def analyze_job(resume, job_desc):
    model = genai.GenerativeModel("gemini-1.5-flash", generation_config={"response_mime_type": "application/json"})
    
    prompt = f"""
    Act as an expert career coach. Compare the RESUME to the JOB_DESCRIPTION.
    
    RESUME: {resume[:20000]}
    JOB_DESCRIPTION: {job_desc[:10000]}
    
    Return JSON with:
    - match_score (0-100)
    - missing_keywords (list)
    - brutal_truth (1 sentence on why they might NOT get it)
    - advice (3 specific changes to make)
    - email_draft (a short cold email to the recruiter)
    """
    
    try:
        response = model.generate_content(prompt)
        return json.loads(response.text)
    except Exception as e:
        return {"error": str(e)}

# 3. UI LAYOUT
st.set_page_config(page_title="Job Agent v12", layout="wide", page_icon="🚀")

st.markdown("""
<style>
.stApp {background: linear-gradient(to right, #0f2027, #203a43, #2c5364); color: white;}
</style>
""", unsafe_allow_html=True)

st.title("🚀 v12 AI Job Hunter")

# Sidebar
with st.sidebar:
    st.header("1. Your Data")
    resume_file = st.file_uploader("Upload Resume (PDF)", type=["pdf", "txt"])
    if resume_file:
        st.session_state["resume_text"] = extract_text(resume_file)
        st.success("Resume Loaded!")

# Main
col1, col2 = st.columns(2)

with col1:
    st.header("2. Job Target")
    company = st.text_input("Company Name")
    role = st.text_input("Role Title")
    job_desc = st.text_area("Paste Job Description", height=300)
    
    if st.button("Analyze & Find Recruiters ⚡", type="primary"):
        if "resume_text" in st.session_state and job_desc:
            with st.spinner("Analyzing..."):
                # Run AI
                analysis = analyze_job(st.session_state["resume_text"], job_desc)
                st.session_state["analysis"] = analysis
                
                # Save to DB
                if "SUPABASE_URL" in os.environ:
                    data = {"role": role, "company": company, "fit_score": analysis.get("match_score", 0)}
                    supabase.table("applications").insert(data).execute()
                
                # Run Search
                st.session_state["recruiters"] = find_recruiters(company)
        else:
            st.warning("Upload resume and paste job description first!")

with col2:
    st.header("3. Intelligence Report")
    if "analysis" in st.session_state:
        data = st.session_state["analysis"]
        
        # Score
        score = data.get("match_score", 0)
        st.metric("Fit Score", f"{score}/100")
        st.progress(score/100)
        
        # Details
        st.subheader("🛑 The Brutal Truth")
        st.info(data.get("brutal_truth"))
        
        st.subheader("💡 Advice")
        st.write(data.get("advice"))
        
        # Recruiters
        st.subheader(f"🔍 Recruiters at {company}")
        if "recruiters" in st.session_state:
            for rec in st.session_state["recruiters"]:
                st.markdown(f"**[{rec['title']}]({rec['href']})**\n\n{rec['body'][:100]}...")

        st.subheader("✉️ Cold Email Draft")
        st.code(data.get("email_draft"), language="text")