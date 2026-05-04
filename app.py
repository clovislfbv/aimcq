import os
import re
from flask import Flask, render_template, request, send_file
import pdfplumber
import docx
import csv
from werkzeug.utils import secure_filename
import google.genai as genai
from fpdf import FPDF  

_gemini_model = None
_gemini_client = None
_banned_model_names: set[str] = set()

def _get_gemini_client():
    global _gemini_client
    if _gemini_client is not None:
        return _gemini_client

    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing GOOGLE_API_KEY environment variable. "
            "Set it before running the app (do not hard-code it in source)."
        )

    _gemini_client = genai.Client(api_key=api_key)
    return _gemini_client


def _model_name_variants(name: str) -> list[str]:
    name = (name or "").strip()
    if not name:
        return []
    if name.startswith("models/"):
        return [name, name.removeprefix("models/")]
    return [name, f"models/{name}"]


def _select_gemini_model_name(preferred: str | None = None, banned: set[str] | None = None) -> str:
    preferred = (preferred or "").strip()
    banned = banned or set()
    client = _get_gemini_client()
    try:
        models = list(client.models.list())
    except Exception:
        models = []

    def supports_generate_content(m) -> bool:
        methods = getattr(m, "supported_generation_methods", None) or []
        return any(str(x).replace("_", "").lower() == "generatecontent" for x in methods)

    if preferred:
        preferred_variants = set(_model_name_variants(preferred))
        for m in models:
            if (
                getattr(m, "name", None) in preferred_variants
                and supports_generate_content(m)
                and getattr(m, "name", None) not in banned
            ):
                return m.name
        # Preferred not available (or not compatible) -> ignore and auto-select.

    candidates = [
        "gemini-2.5-flash",
        "gemini-2.5-flash-latest",
        "gemini-2.5-pro",
        "gemini-2.5-pro-latest",
        "gemini-2.0-flash-lite",
        "gemini-1.5-flash",
        "gemini-1.5-flash-latest",
        "gemini-1.5-pro",
        "gemini-1.5-pro-latest",
        "gemini-1.0-pro",
        "models/gemini-2.5-flash",
        "models/gemini-2.5-flash-latest",
        "models/gemini-2.5-pro",
        "models/gemini-2.5-pro-latest",
        "models/gemini-2.0-flash-lite",
        "models/gemini-1.5-flash",
        "models/gemini-1.5-flash-latest",
        "models/gemini-1.5-pro",
        "models/gemini-1.5-pro-latest",
        "models/gemini-1.0-pro",
    ]

    available_names = {getattr(m, "name", None) for m in models if supports_generate_content(m)}
    for name in candidates:
        if name in available_names and name not in banned:
            return name

    for m in models:
        if (
            supports_generate_content(m)
            and getattr(m, "name", None)
            and getattr(m, "name", None) not in banned
        ):
            return m.name

    # If list_models failed or returned nothing, fall back to a commonly-available model name.
    for fallback in ("gemini-2.5-flash", "gemini-1.5-flash", "gemini-1.0-pro"):
        if fallback not in banned:
            return fallback
    return "gemini-1.0-pro"


def get_gemini_model():
    global _gemini_model, _gemini_client
    client = _get_gemini_client()
    if _gemini_model is not None:
        return client, _gemini_model

    model_name = _select_gemini_model_name(os.environ.get("GEMINI_MODEL"), banned=_banned_model_names)
    _gemini_model = model_name
    return client, _gemini_model

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads/'
app.config['RESULTS_FOLDER'] = 'results/'
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'txt', 'docx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def extract_text_from_file(file_path):
    ext = file_path.rsplit('.', 1)[1].lower()
    if ext == 'pdf':
        with pdfplumber.open(file_path) as pdf:
            text = ''.join([page.extract_text() for page in pdf.pages])
        return text
    elif ext == 'docx':
        doc = docx.Document(file_path)
        text = ' '.join([para.text for para in doc.paragraphs])
        return text
    elif ext == 'txt':
        with open(file_path, 'r') as file:
            return file.read()
    return None

def Question_mcqs_generator(input_text, num_questions):
    client, model_name = get_gemini_model()
    prompt = f"""
    You are an AI assistant helping the user generate multiple-choice questions (MCQs) based on the following text:
    '{input_text}'

    IMPORTANT LANGUAGE REQUIREMENT:
    - Write ALL questions and answer option texts in French.
    - Keep the exact format markers in English so the app can parse them: '## MCQ', 'Question:', 'A)', 'B)', 'C)', 'D)', and 'Correct Answer:'.
    - 'Correct Answer:' MUST be a single letter: A, B, C, or D.

    Please generate {num_questions} MCQs from the text. Each question should have:
    - A clear question (in French)
    - Four answer options (in French)
    - The correct answer clearly indicated

    Format (do not add extra fields):
    ## MCQ
    Question: [question in French]
    A) [option A in French]
    B) [option B in French]
    C) [option C in French]
    D) [option D in French]
    Correct Answer: [A/B/C/D]
    """
    try:
        response = client.models.generate_content(model=model_name, contents=prompt).text.strip()
    except Exception as e:
        try:
            from google.api_core.exceptions import NotFound
        except Exception:
            NotFound = ()

        if NotFound and isinstance(e, NotFound):
            global _gemini_model
            try:
                failed_name = model_name
            except Exception:
                failed_name = None

            if failed_name:
                _banned_model_names.update(_model_name_variants(str(failed_name)))

            _gemini_model = None
            client, model_name = get_gemini_model()
            response = client.models.generate_content(model=model_name, contents=prompt).text.strip()
        else:
            raise
    return response


def parse_mcqs(mcqs_text: str) -> list[dict]:
    if not mcqs_text:
        return []

    blocks = [b.strip() for b in mcqs_text.split("## MCQ") if b.strip()]
    questions: list[dict] = []

    option_re = re.compile(
        r"(?P<key>[ABCD])\)\s*(?P<text>.*?)(?=(?:\n\s*[ABCD]\)|\n\s*Correct Answer:|$))",
        re.DOTALL,
    )

    for block in blocks:
        block = block.replace("\r\n", "\n").strip()

        q_text = block
        m_q = re.search(r"\bQuestion\s*:\s*(.*)", block, flags=re.IGNORECASE | re.DOTALL)
        if m_q:
            q_text = m_q.group(1).strip()

        # Cut question at first option marker if present.
        q_text = re.split(r"\n\s*A\)", q_text, maxsplit=1)[0].strip()
        q_text = q_text.replace("**", "").strip()

        options = []
        for m in option_re.finditer(block):
            opt_text = m.group("text").strip().replace("**", "")
            options.append({"key": m.group("key"), "text": opt_text})

        correct_key = None
        m_ans = re.search(r"Correct Answer\s*:\s*([ABCD])\b", block, flags=re.IGNORECASE)
        if m_ans:
            correct_key = m_ans.group(1).upper()

        # If model returned the full option text instead of a letter, try to map.
        if correct_key is None:
            m_ans_text = re.search(r"Correct Answer\s*:\s*(.+)$", block, flags=re.IGNORECASE)
            if m_ans_text:
                ans_text = m_ans_text.group(1).strip().replace("**", "")
                for opt in options:
                    if opt["text"].strip().lower() == ans_text.lower():
                        correct_key = opt["key"]
                        break

        if q_text and len(options) == 4:
            questions.append({"question": q_text, "options": options, "correct": correct_key})

    return questions

def save_mcqs_to_file(mcqs, filename):
    results_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    with open(results_path, 'w') as f:
        f.write(mcqs)
    return results_path

def create_pdf(mcqs, filename):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)

    for mcq in mcqs.split("## MCQ"):
        if mcq.strip():
            pdf.multi_cell(0, 10, mcq.strip())
            pdf.ln(5)  # Add a line break

    pdf_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    pdf.output(pdf_path)
    return pdf_path

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/generate', methods=['POST'])
def generate_mcqs():
    if 'file' not in request.files:
        return "No file part"

    file = request.files['file']

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)

        # Extract text from the uploaded file
        text = extract_text_from_file(file_path)

        if text:
            num_questions = int(request.form['num_questions'])
            mcqs = Question_mcqs_generator(text, num_questions)
            questions = parse_mcqs(mcqs)

            # Save the generated MCQs to a file
            txt_filename = f"generated_mcqs_{filename.rsplit('.', 1)[0]}.txt"
            pdf_filename = f"generated_mcqs_{filename.rsplit('.', 1)[0]}.pdf"
            save_mcqs_to_file(mcqs, txt_filename)
            create_pdf(mcqs, pdf_filename)

            # Display and allow downloading
            return render_template(
                'results.html',
                mcqs=mcqs,
                questions=questions,
                txt_filename=txt_filename,
                pdf_filename=pdf_filename,
            )
    return "Invalid file format"

@app.route('/download/<filename>')
def download_file(filename):
    file_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    return send_file(file_path, as_attachment=True)

if __name__ == "__main__":
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    if not os.path.exists(app.config['RESULTS_FOLDER']):
        os.makedirs(app.config['RESULTS_FOLDER'])
    app.run(debug=True)
