import streamlit as st
import os
import google.generativeai as genai 
from pypdf import PdfReader
import docx
from docx import Document 
from io import BytesIO 
from dotenv import load_dotenv
import json
import re 
import yt_dlp 
import uuid
import glob

if "GOOGLE_COOKIES" in st.secrets:
    with open("cookies.txt", "w") as f:
        f.write(st.secrets["GOOGLE_COOKIES"])

# 1. 환경 변수 로드
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    st.error("GEMINI_API_KEY가 설정되지 않았습니다. .env 파일을 확인해주세요.")
else:
    genai.configure(api_key=api_key)

# 2. 디자인 CSS
def local_css():
    st.markdown("""
        <style>
        .stApp { background-color: #f8f9fa !important; }
        [data-testid="stSidebar"] { background-color: #f1f3f5 !important; }
        h1, h2, h3, h4, h5, h6, p, div, span, label, li { color: #000000 !important; }
        header[data-testid="stHeader"] { background-color: #f8f9fa !important; color: #000000 !important; }
        div[data-testid="stVerticalBlock"] > div[style*="background-color"] { background-color: #ffffff !important; border-radius: 15px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); padding: 20px; }
        div.stButton > button:first-child { background-color: #4CAF50 !important; color: white !important; border-radius: 10px; border: none; padding: 10px 24px; font-weight: bold; width: 100%; }
        [data-testid="stDownloadButton"] > button { background-color: #2196F3 !important; color: white !important; border-radius: 8px; border: none; padding: 6px 15px; font-size: 14px; font-weight: bold; width: auto; margin-top: 5px; }
        [data-testid="stSidebarCollapsedControl"] { color: #000000 !important; background-color: #ffffff !important; border: 1px solid #d1d5db !important; border-radius: 5px !important; }
        .stTextInput input { background-color: #ffffff !important; color: #000000 !important; }
        </style>
    """, unsafe_allow_html=True)

# 3. 워드 파일 생성
def create_word_file(quiz_data, summary_text):
    doc = Document()
    doc.add_heading('📑 AI 족집게 문제집', 0)
    doc.add_heading('0. 핵심 요약 노트', level=1)
    doc.add_paragraph(summary_text)
    doc.add_page_break()
    doc.add_heading('1. 실전 모의고사', level=1)
    for i, q in enumerate(quiz_data):
        doc.add_paragraph(f"Q{i+1}. {q['question']}")
        for opt in q['options']:
            doc.add_paragraph(f"  ○ {opt}")
        doc.add_paragraph('') 
    doc.add_page_break()
    doc.add_heading('2. 정답 및 해설', level=1)
    for i, q in enumerate(quiz_data):
        p = doc.add_paragraph()
        run = p.add_run(f"Q{i+1} 정답: {q['answer']}")
        run.bold = True
        doc.add_paragraph(f"해설: {q['explanation']}")
        doc.add_paragraph('')
    bio = BytesIO()
    doc.save(bio)
    bio.seek(0)
    return bio

# 4. 파일 텍스트 추출
def get_text_from_files(files):
    text = ""
    for file in files:
        try:
            if file.name.endswith(".pdf"):
                pdf_reader = PdfReader(file)
                for page in pdf_reader.pages:
                    extracted = page.extract_text()
                    if extracted: text += extracted
            elif file.name.endswith(".docx"):
                doc = docx.Document(file)
                for para in doc.paragraphs:
                    text += para.text + "\n"
        except Exception as e:
            st.error(f"파일 읽기 오류: {file.name}")
    return text

# 5. yt-dlp 자막 추출
def get_youtube_transcript(url):
    temp_id = str(uuid.uuid4())
    temp_filename = f"temp_{temp_id}"
    
    cookie_path = 'cookies.txt'
    has_cookie = os.path.exists(cookie_path)
    
    ydl_opts = {
        'skip_download': True,
        'writeautomaticsub': True,
        'writesubtitles': True,
        'subtitleslangs': ['ko', 'en'],
        'outtmpl': temp_filename,
        'quiet': True,
        'no_warnings': True,
        'user_agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'referer': 'https://www.youtube.com/',
    }

    if has_cookie:
        ydl_opts['cookiefile'] = cookie_path

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
            
        found_files = glob.glob(f"{temp_filename}*.vtt")
        
        if not found_files:
            return None, "자막을 다운로드할 수 없습니다."
            
        vtt_file = found_files[0]
        vtt_text = ""

        with open(vtt_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if '-->' in line or line == 'WEBVTT' or not line:
                    continue
                if line not in vtt_text[-100:]:
                    vtt_text += line + " "
        
        for f in found_files:
            try: os.remove(f)
            except: pass
            
        return vtt_text, None

    except Exception as e:
        if "429" in str(e):
            return None, "🚨 유튜브 요청 차단됨 (IP 변경 필요)"
        return None, f"오류: {str(e)}"

# 6. [업그레이드] 지능형 요약 생성 (10~20줄 자동 판별)
def generate_summary(text, lang):
    truncated_text = text[:15000]
    
    lang_instruction = "Must output in Korean language." if lang == '한국어' else "Must output in English language."
    
    prompt = f"""
    Analyze the text below and summarize the key points into a bulleted list.
    
    [Summary Guidelines]
    1. Determine the appropriate number of bullet points based on the length and density of the content.
    2. The summary must be **between 10 (minimum) and 20 (maximum) bullet points**.
    3. If the content is short, keep it closer to 10. If it's long and complex, go up to 20.
    4. Make each bullet point detailed and comprehensive.
    5. IMPORTANT: {lang_instruction}
    ---
    Text: {truncated_text}
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        response = model.generate_content(prompt)
        return response.text
    except: return "요약 생성 실패"

# 7. 퀴즈 생성
def generate_quiz(text, num_questions, difficulty, lang):
    truncated_text = text[:15000]
    
    lang_instruction = "All questions, options, answers, and explanations MUST be in Korean." if lang == '한국어' else "All questions, options, answers, and explanations MUST be in English."
    
    prompt = f"""
    You are a professional exam creator. Create {num_questions} multiple-choice questions based on the text.
    Difficulty: {difficulty}
    IMPORTANT: {lang_instruction}
    
    [Format] JSON only (question, options, answer, explanation)
    ---
    Text: {truncated_text}
    """
    model = genai.GenerativeModel('gemini-2.5-flash')
    try:
        response = model.generate_content(prompt, generation_config={"response_mime_type": "application/json"})
        return json.loads(response.text)
    except: return []

# 8. 메인 UI
def main():
    st.set_page_config(page_title="QuizGenie Pro", page_icon="🧞‍♂️", layout="centered")
    local_css()

    if 'quiz_data' not in st.session_state: st.session_state['quiz_data'] = None
    if 'summary_text' not in st.session_state: st.session_state['summary_text'] = ""
    if 'user_answers' not in st.session_state: st.session_state['user_answers'] = {}
    if 'attempt_count' not in st.session_state: st.session_state['attempt_count'] = 0
    if 'submitted' not in st.session_state: st.session_state['submitted'] = False

    st.title("🧞‍♂️ QuizGenie Pro")
    st.markdown("### 📺 영상도 문서도, AI가 문제집으로 변신!")
    st.markdown("---")

    if os.path.exists('cookies.txt'):
        st.success("요약 및 문서를 생성중입니다!")

    with st.sidebar:
        st.header("⚙️ 자료 입력")
        input_type = st.radio("입력 방식", ["📂 파일 업로드", "📺 유튜브 링크"], horizontal=True)
        uploaded_files = None; youtube_url = None
        
        if input_type == "📂 파일 업로드":
            uploaded_files = st.file_uploader("PDF/Word 파일", type=["pdf", "docx"], accept_multiple_files=True)
        else:
            youtube_url = st.text_input("유튜브 영상 URL", placeholder="https://youtube.com/...")
            st.caption("⚠️ 자막(CC)이 있는 영상만 가능")

        st.markdown("---")
        st.header("⚙️ 옵션 설정")
        language = st.selectbox("🌐 언어 선택 (Output Language)", ['한국어', 'English'])
        difficulty = st.selectbox("📊 난이도", ['초급 (개념 위주)', '중급 (일반)', '고급 (심화/추론)'])
        num_questions = st.slider("🎯 문제 개수", 3, 20, 5)
        process_btn = st.button("✨ 퀴즈 생성 시작")

    if process_btn:
        final_text = ""
        with st.spinner("🧞‍♂️ 분석 중..."):
            if input_type == "📂 파일 업로드" and uploaded_files:
                final_text = get_text_from_files(uploaded_files)
            elif input_type == "📺 유튜브 링크" and youtube_url:
                text, error = get_youtube_transcript(youtube_url)
                if error:
                    st.error(error)
                else:
                    final_text = text
                    if "v=" in youtube_url:
                        try:
                            vid = youtube_url.split("v=")[1].split("&")[0]
                            st.image(f"https://img.youtube.com/vi/{vid}/0.jpg", width=300)
                        except: pass
            
            if final_text:
                st.session_state['summary_text'] = generate_summary(final_text, language)
                st.session_state['quiz_data'] = generate_quiz(final_text, num_questions, difficulty, language)
                st.session_state['user_answers'] = {} 
                st.session_state['attempt_count'] += 1
                st.session_state['submitted'] = False 
                st.rerun()
            elif not final_text and not error:
                st.warning("자료를 입력해주세요!")

    if st.session_state['quiz_data']:
        tab1, tab2 = st.tabs(["📝 핵심 요약", "✍️ 퀴즈 풀기"])
        with tab1: st.info(st.session_state['summary_text'])
        with tab2:
            quizzes = st.session_state['quiz_data']
            total_q = len(quizzes)
            col1, col2 = st.columns([3, 1])
            with col1: st.progress(len(st.session_state['user_answers']) / total_q)
            with col2:
                docx = create_word_file(quizzes, st.session_state['summary_text'])
                st.download_button("📄 다운로드", docx, "quiz.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

            st.markdown("<br>", unsafe_allow_html=True)
            for i, q in enumerate(quizzes):
                with st.container(border=True):
                    st.subheader(f"Q{i+1}. {q['question']}")
                    ans = st.radio("정답", q['options'], key=f"q_{i}_{st.session_state['attempt_count']}", index=None, label_visibility="collapsed")
                    if ans: st.session_state['user_answers'][i] = ans

            st.markdown("---")
            if len(st.session_state['user_answers']) == total_q and not st.session_state['submitted']:
                if st.button("🏆 결과 보기", type="primary"):
                    st.session_state['submitted'] = True; st.rerun()

            if st.session_state['submitted']:
                st.balloons()
                for i, q in enumerate(quizzes):
                    user_ans = st.session_state['user_answers'].get(i)
                    if user_ans != q['answer']:
                        st.warning(f"Q{i+1} 오답! (정답: {q['answer']})")
                    else:
                        st.success(f"Q{i+1} 정답!")
                    with st.expander(f"Q{i+1} 해설"): st.write(q['explanation'])

                if st.button("🔄 다시 하기"):
                    st.session_state['quiz_data'] = None; st.rerun()

if __name__ == '__main__':
    main()