import os
import re
from flask import Flask, Response, render_template, request, send_file, jsonify, stream_with_context
import pdfplumber
import docx
import csv
from werkzeug.utils import secure_filename
import requests
from fpdf import FPDF
import json
import time
import unicodedata
import logging
import threading


def ensure_app_directories():
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['RESULTS_FOLDER'], exist_ok=True)


def get_france_student_api_url():
    """Get the France Student AI API URL from environment"""
    return os.environ.get("FRANCE_STUDENT_API_URL", "http://localhost:3000")


def get_france_student_credentials():
    """Get France Student credentials from environment"""
    username = os.environ.get("FRANCE_STUDENT_USER")
    password = os.environ.get("FRANCE_STUDENT_PASS")
    return username, password


def _extract_agent_name(agent):
    """Extract a displayable agent/model name from a France Student agent payload."""
    if not isinstance(agent, dict):
        return None

    return (
        agent.get("name")
        or agent.get("nom")
        or agent.get("label")
        or agent.get("title")
        or agent.get("displayName")
        or agent.get("modelName")
    )


def _extract_agent_id(agent):
    """Extract an agent/model identifier from a France Student agent payload."""
    if not isinstance(agent, dict):
        return None

    return (
        agent.get("id")
        or agent.get("llmId")
        or agent.get("agentId")
        or agent.get("modelId")
        or agent.get("uuid")
    )


def _extract_agent_provider(agent):
    """Extract the model provider from a France Student agent payload."""
    if not isinstance(agent, dict):
        return "Autre"

    provider = (
        agent.get("modelProvider")
        or agent.get("provider")
        or agent.get("providerName")
        or agent.get("model_provider")
        or agent.get("vendor")
    )

    return str(provider).strip() if provider else "Autre"


CLAUDE_LOGO_URL = "https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/claude.svg"
DEEPSEEK_LOGO_URL = "/static/logos/deepseek.svg"

PROVIDER_LOGOS = [
    ("anthropic", "https://unpkg.com/simple-icons@v11/icons/anthropic.svg"),
    ("claude", CLAUDE_LOGO_URL),
    ("google", "https://unpkg.com/simple-icons@v11/icons/google.svg"),
    ("gemini", "https://unpkg.com/simple-icons@v11/icons/googlegemini.svg"),
    ("mistral", "https://unpkg.com/simple-icons@v11/icons/mistralai.svg"),
    ("mistralai", "https://unpkg.com/simple-icons@v11/icons/mistralai.svg"),
    ("openai", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("meta", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("llama", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("xai", "https://unpkg.com/simple-icons@v11/icons/x.svg"),
    ("grok", "https://unpkg.com/simple-icons@v11/icons/x.svg"),
    ("deepseek", DEEPSEEK_LOGO_URL),
    ("qwen", "https://unpkg.com/simple-icons@v11/icons/alibabacloud.svg"),
    (
        "france student",
        "https://lh3.googleusercontent.com/DgNks_W8pWExZdTIdEoCPAPCy6-6m04pT9fwXsUmZASDhgr7-weCggvIDdm49BA11lM7K5s7WtZ2l-4O8Iqo_Gww4FM1WwwaGEvejXl9Bq8ER5xqDJao=h60",
    ),
]

MODEL_LOGOS = [
    ("claude", CLAUDE_LOGO_URL),
    ("deepseek", DEEPSEEK_LOGO_URL),
    ("chatgpt", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("gpt-5", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("gpt-4", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("gpt-3", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("gpt", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("openai", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("o1", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("o3", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("o4", "https://unpkg.com/simple-icons@v11/icons/openai.svg"),
    ("gemini", "https://unpkg.com/simple-icons@v11/icons/googlegemini.svg"),
    ("gemma", "https://unpkg.com/simple-icons@v11/icons/google.svg"),
    ("mistralai", "https://unpkg.com/simple-icons@v11/icons/mistralai.svg"),
    ("mixtral", "https://unpkg.com/simple-icons@v11/icons/mistralai.svg"),
    ("mistral", "https://unpkg.com/simple-icons@v11/icons/mistralai.svg"),
    ("llama-4", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("llama-3", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("llama", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("meta", "https://unpkg.com/simple-icons@v11/icons/meta.svg"),
    ("grok", "https://unpkg.com/simple-icons@v11/icons/x.svg"),
    ("xai", "https://unpkg.com/simple-icons@v11/icons/x.svg"),
    ("qwen", "https://unpkg.com/simple-icons@v11/icons/alibabacloud.svg"),
]


def _match_logo(text, logo_map):
    normalized_text = (text or "").lower()
    for key, logo_url in logo_map:
        if key in normalized_text:
            return logo_url
    return ""


def _extract_agent_logos(agent, provider):
    """Extract or infer separate provider and model logo URLs."""
    agent_name = str(_extract_agent_name(agent) or "") if isinstance(agent, dict) else ""
    provider_key = (provider or "").lower()

    provider_logo = ""
    model_logo = ""

    if isinstance(agent, dict):
        provider_logo = (
            agent.get("providerLogo")
            or agent.get("modelProviderLogo")
            or agent.get("provider_logo")
            or agent.get("providerIcon")
        )
        model_logo = (
            agent.get("modelLogo")
            or agent.get("logo")
            or agent.get("logoUrl")
            or agent.get("logoURL")
            or agent.get("icon")
            or agent.get("iconUrl")
            or agent.get("model_logo")
        )

    provider_logo = (
        str(provider_logo).strip() if provider_logo else _match_logo(provider_key, PROVIDER_LOGOS)
    )
    model_logo = str(model_logo).strip() if model_logo else _match_logo(agent_name, MODEL_LOGOS)

    return {
        "providerLogo": provider_logo,
        "modelLogo": model_logo,
    }


def _normalize_agents_payload(payload):
    """Normalize France Student agents response into sorted [{id, name, modelProvider, logo}, ...]."""
    agents = payload

    if isinstance(payload, dict):
        for key in ("agents", "data", "results", "items", "models", "llms"):
            if isinstance(payload.get(key), list):
                agents = payload[key]
                break

    if not isinstance(agents, list):
        return []

    normalized_agents = []
    for agent in agents:
        name = _extract_agent_name(agent)
        agent_id = _extract_agent_id(agent)

        if name and agent_id is not None:
            provider = _extract_agent_provider(agent)
            logos = _extract_agent_logos(agent, provider)
            normalized_agents.append(
                {
                    "id": str(agent_id),
                    "name": str(name),
                    "modelProvider": provider,
                    "isDefault": str(agent_id) == DEFAULT_LLM_ID,
                    "providerLogo": logos["providerLogo"],
                    "modelLogo": logos["modelLogo"],
                    "logo": logos["modelLogo"],
                }
            )

    return sorted(
        normalized_agents,
        key=lambda agent: (
            agent.get("modelProvider", "").casefold(),
            agent.get("name", "").casefold(),
        ),
    )


DEFAULT_LLM_ID = "-2005"
DEFAULT_MODEL_NAME = "Claude Sonnet 5.6"
DEFAULT_AGENTS = [
    {
        "id": DEFAULT_LLM_ID,
        "name": DEFAULT_MODEL_NAME,
        "modelProvider": "France Student",
        "isDefault": True,
        "providerLogo": "https://lh3.googleusercontent.com/DgNks_W8pWExZdTIdEoCPAPCy6-6m04pT9fwXsUmZASDhgr7-weCggvIDdm49BA11lM7K5s7WtZ2l-4O8Iqo_Gww4FM1WwwaGEvejXl9Bq8ER5xqDJao=h60",
        "modelLogo": "https://unpkg.com/simple-icons@v11/icons/anthropic.svg",
        "logo": "https://unpkg.com/simple-icons@v11/icons/anthropic.svg",
    }
]


agents_cache_lock = threading.Lock()
agents_cache = {
    "agents": DEFAULT_AGENTS.copy(),
    "last_updated": None,
    "is_refreshing": False,
    "error": None,
}


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s in %(name)s: %(message)s",
)


def _unicode_snapshot(value: str, limit: int = 240) -> str:
    text = value or ""
    sample = text[:limit]
    escaped = sample.encode("unicode_escape", errors="backslashreplace").decode(
        "ascii", errors="ignore"
    )
    non_ascii = sorted({ch for ch in sample if ord(ch) > 127})
    if non_ascii:
        codepoints = ", ".join(f"{ch}=U+{ord(ch):04X}" for ch in non_ascii[:20])
    else:
        codepoints = "none"
    return f"len={len(text)} sample={escaped} non_ascii={codepoints}"


def _log_text(stage: str, value: str):
    logging.info("%s | %s", stage, _unicode_snapshot(value))


def _agents_signature(agents):
    """Stable signature used to detect model list changes client/server side."""
    return json.dumps(agents or [], sort_keys=True, ensure_ascii=False)


def fetch_agents_from_api():
    """Fetch and normalize agents from the France Student API wrapper."""
    api_url = get_france_student_api_url()
    response = requests.get(f"{api_url}/api/agents", timeout=60)
    response.raise_for_status()
    return _normalize_agents_payload(response.json())


def refresh_agents_cache():
    """Refresh the server-side model cache. Safe to call in a background thread."""
    with agents_cache_lock:
        if agents_cache["is_refreshing"]:
            return agents_cache["agents"]
        agents_cache["is_refreshing"] = True

    try:
        agents = fetch_agents_from_api()
        if not agents:
            raise RuntimeError("Aucun modèle retourné par France Student")

        with agents_cache_lock:
            changed = _agents_signature(agents_cache["agents"]) != _agents_signature(agents)
            agents_cache.update(
                {
                    "agents": agents,
                    "last_updated": time.time(),
                    "is_refreshing": False,
                    "error": None,
                }
            )
        logging.info(
            "Cache des modèles %s (%d modèles)",
            "mis à jour" if changed else "inchangé",
            len(agents),
        )
        return agents
    except Exception as e:
        logging.error("Erreur lors du rafraîchissement du cache des modèles: %s", str(e))
        with agents_cache_lock:
            agents_cache.update(
                {
                    "is_refreshing": False,
                    "error": str(e),
                }
            )
            return agents_cache["agents"]


def refresh_agents_cache_async():
    """Start a non-blocking cache refresh if one is not already running."""
    with agents_cache_lock:
        if agents_cache["is_refreshing"]:
            return
        agents_cache["is_refreshing"] = True

    def _refresh():
        try:
            agents = fetch_agents_from_api()
            if not agents:
                raise RuntimeError("Aucun modèle retourné par France Student")

            with agents_cache_lock:
                changed = _agents_signature(agents_cache["agents"]) != _agents_signature(agents)
                agents_cache.update(
                    {
                        "agents": agents,
                        "last_updated": time.time(),
                        "is_refreshing": False,
                        "error": None,
                    }
                )
            logging.info(
                "Cache des modèles %s en arrière-plan (%d modèles)",
                "mis à jour" if changed else "inchangé",
                len(agents),
            )
        except Exception as e:
            logging.error("Erreur lors du préchargement des modèles: %s", str(e))
            with agents_cache_lock:
                agents_cache.update(
                    {
                        "is_refreshing": False,
                        "error": str(e),
                    }
                )

    threading.Thread(target=_refresh, daemon=True).start()


def get_cached_agents_state():
    with agents_cache_lock:
        agents = agents_cache["agents"] or DEFAULT_AGENTS.copy()
        return {
            "agents": [agent.copy() for agent in agents],
            "last_updated": agents_cache["last_updated"],
            "is_refreshing": agents_cache["is_refreshing"],
            "error": agents_cache["error"],
            "signature": _agents_signature(agents),
        }


def _repair_mojibake(value: str) -> str:
    text = value or ""
    if not text:
        return text

    # Common symptom of UTF-8 text decoded as latin-1/cp1252.
    if any(marker in text for marker in ("Ã", "Â", "â")):
        try:
            repaired = text.encode("latin1").decode("utf-8")
            # Keep the repaired version only when it looks materially better.
            if repaired.count("Ã") < text.count("Ã") or repaired.count("â") < text.count("â"):
                return repaired
        except Exception:
            pass

    return text


def call_france_student_api(
    prompt, chat_id=None, username=None, password=None, llm_id=None, images=None
):
    """Call the France Student AI API wrapper to generate content or chat, returns (response_text, chat_id)"""
    api_url = get_france_student_api_url()
    chat_endpoint = f"{api_url}/api/chat"

    _log_text("API prompt", prompt)

    # Use provided credentials or fall back to environment variables
    if not username or not password:
        env_username, env_password = get_france_student_credentials()
        username = username or env_username
        password = password or env_password

    payload = {
        "message": prompt,
        "newChat": chat_id is None,
        "llmId": llm_id or DEFAULT_LLM_ID,
        "images": images or [],
    }
    if chat_id:
        payload["chatId"] = chat_id
        payload["newChat"] = False

    # Only include credentials if provided
    if username:
        payload["username"] = username
    if password:
        payload["password"] = password

    try:
        api_start = time.time()
        logging.info(
            "API request starting (endpoint=%s, chat_id=%s, llmId=%s)",
            chat_endpoint,
            chat_id,
            payload.get("llmId"),
        )
        response = requests.post(chat_endpoint, json=payload, stream=True, timeout=300)
        api_elapsed = time.time() - api_start
        logging.info("API request completed in %.2f seconds", api_elapsed)
    except Exception as e:
        api_elapsed = time.time() - api_start if 'api_start' in locals() else 0
        logging.error("API request failed after %.2f seconds: %s", api_elapsed, str(e))
        raise RuntimeError(f"HTTP request to France Student API failed: {e}")

    if response.status_code != 200:
        try:
            body = response.text
        except Exception:
            body = '<unreadable body>'
        raise RuntimeError(f"France Student API returned HTTP {response.status_code}: {body}")

    full_response = None
    ret_chat_id = chat_id
    response.encoding = "utf-8"

    try:
        for raw_line in response.iter_lines(decode_unicode=False):
            if not raw_line:
                continue

            line = raw_line.decode("utf-8", errors="replace").strip()

            if line.startswith("event:"):
                continue

            if line.startswith("data:"):
                data_part = line[len("data:") :].strip()
            else:
                data_part = line

            if not data_part or data_part == "[DONE]":
                continue

            parsed = None
            try:
                parsed = json.loads(data_part)
            except Exception:
                pass

            candidate = None

            if isinstance(parsed, dict):
                # Extract chat_id if present
                if "chat_id" in parsed:
                    ret_chat_id = parsed["chat_id"]
                elif "chatId" in parsed:
                    ret_chat_id = parsed["chatId"]

                if "message" in parsed and isinstance(parsed["message"], dict):
                    candidate = parsed["message"].get("content")
                    if "chat_id" in parsed["message"]:
                        ret_chat_id = parsed["message"]["chat_id"]
                    elif "chatId" in parsed["message"]:
                        ret_chat_id = parsed["message"]["chatId"]

                if not candidate and "response" in parsed and isinstance(parsed["response"], dict):
                    candidate = parsed["response"].get("content") or parsed["response"].get("text")
                    if "chat_id" in parsed["response"]:
                        ret_chat_id = parsed["response"]["chat_id"]
                    elif "chatId" in parsed["response"]:
                        ret_chat_id = parsed["response"]["chatId"]

                if not candidate:
                    candidate = parsed.get("content") or parsed.get("result") or parsed.get("text")

                if not candidate and "choices" in parsed and isinstance(parsed["choices"], list):
                    parts = []
                    for c in parsed["choices"]:
                        if not isinstance(c, dict):
                            continue
                        if "delta" in c and isinstance(c["delta"], dict):
                            parts.append(
                                c["delta"].get("content", "") or c["delta"].get("text", "")
                            )
                        else:
                            parts.append(c.get("text", "") or c.get("content", ""))
                    candidate = "".join(p for p in parts if p)

            elif isinstance(parsed, str):
                candidate = parsed

            if not candidate and parsed is None:
                candidate = data_part

            if candidate:
                full_response = _repair_mojibake(candidate)
                _log_text("API stream candidate", candidate)
                _log_text("API stream repaired", full_response)

    except Exception as e:
        raise RuntimeError(f"Failed while reading streaming response: {e}")

    # Final fallback
    if not full_response:
        try:
            text_body = response.text
            _log_text("API fallback body", text_body)

            try:
                j = json.loads(text_body)
                if isinstance(j, dict):
                    if "chat_id" in j:
                        ret_chat_id = j["chat_id"]
                    elif "chatId" in j:
                        ret_chat_id = j["chatId"]

                    if "message" in j and isinstance(j["message"], dict):
                        full_response = j["message"].get("content")
                        if "chat_id" in j["message"]:
                            ret_chat_id = j["message"]["chat_id"]
                        elif "chatId" in j["message"]:
                            ret_chat_id = j["message"]["chatId"]

                    if not full_response and "response" in j and isinstance(j["response"], dict):
                        full_response = j["response"].get("content") or j["response"].get("text")
                        if "chat_id" in j["response"]:
                            ret_chat_id = j["response"]["chat_id"]

                    full_response = (
                        full_response or j.get("content") or j.get("result") or j.get("text")
                    )
            except Exception:
                if text_body and text_body.strip():
                    full_response = text_body.strip()
        except Exception:
            pass

    if not full_response:
        raise RuntimeError("Empty response from France Student API")

    full_response = _repair_mojibake(full_response)
    _log_text("API final response", full_response)

    return full_response, ret_chat_id


def stream_france_student_api(
    prompt, chat_id=None, username=None, password=None, llm_id=None, images=None
):
    """Return the wrapper's Server-Sent Events without buffering the response."""
    model_id = llm_id or DEFAULT_LLM_ID
    payload = {
        "message": prompt,
        "newChat": chat_id is None,
        "llmId": model_id,
        "agentId": model_id,
        "enableCanvas": False,
        "enableWebSearch": True,
        "images": images or [],
    }
    if chat_id:
        payload.update({"chatId": chat_id, "newChat": False})

    if not username or not password:
        env_username, env_password = get_france_student_credentials()
        username = username or env_username
        password = password or env_password
    if username:
        payload["username"] = username
    if password:
        payload["password"] = password

    try:
        upstream = requests.post(
            f"{get_france_student_api_url()}/api/chat",
            json=payload,
            stream=True,
            timeout=(15, 300),
            headers={"Accept": "text/event-stream"},
        )
    except requests.RequestException as error:
        raise RuntimeError(f"HTTP request to France Student API failed: {error}") from error

    if not upstream.ok:
        try:
            error_body = upstream.text
        finally:
            upstream.close()
        raise RuntimeError(f"France Student API returned HTTP {upstream.status_code}: {error_body}")

    def generate():
        try:
            for chunk in upstream.iter_content(chunk_size=None, decode_unicode=False):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    return Response(
        stream_with_context(generate()),
        content_type="text/event-stream; charset=utf-8",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads/'
app.config['RESULTS_FOLDER'] = 'results/'
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'txt', 'docx', 'ipynb'}
IMAGE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'}
MAX_CHAT_MESSAGE_CHARACTERS = 1_000_000
MAX_CHAT_DOCUMENT_CHARACTERS = 800_000

# Warm the model cache as soon as each Flask/Gunicorn worker starts. The page can
# then render immediately with the latest known list instead of waiting on IA auth.
refresh_agents_cache_async()


def allowed_file(filename):
    return (
        '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']
    )


def is_image_upload(uploaded_file):
    """Return whether an upload must be forwarded to the remote image API."""
    filename = uploaded_file.filename or ""
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ""
    mimetype = (uploaded_file.mimetype or "").lower()
    return mimetype.startswith("image/") or extension in IMAGE_EXTENSIONS


def unique_upload_path(filename):
    """Return a non-colliding upload path while keeping a readable filename."""
    base, ext = os.path.splitext(filename)
    candidate = filename
    counter = 1

    while os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], candidate)):
        candidate = f"{base}_{counter}{ext}"
        counter += 1

    return candidate, os.path.join(app.config['UPLOAD_FOLDER'], candidate)


def combine_uploaded_file_texts(uploaded_files):
    """Save uploaded files and return combined extracted text plus saved filenames."""
    combined_sections = []
    saved_filenames = []

    for uploaded_file in uploaded_files:
        if not uploaded_file or not uploaded_file.filename:
            continue

        if not allowed_file(uploaded_file.filename):
            raise ValueError(f"Format de fichier non autorisé : {uploaded_file.filename}")

        safe_name = secure_filename(uploaded_file.filename)
        filename, file_path = unique_upload_path(safe_name)
        uploaded_file.save(file_path)
        saved_filenames.append(filename)

        text = extract_text_from_file(file_path)
        if text:
            combined_sections.append(
                f"=== DÉBUT DU DOCUMENT : {filename} ===\n{text}\n=== FIN DU DOCUMENT : {filename} ==="
            )
        else:
            logging.warning("No text extracted from uploaded file: %s", filename)

    return "\n\n".join(combined_sections), saved_filenames


def extract_chat_document_text(uploaded_file):
    """Save a chat attachment and extract its text, regardless of text extension."""
    safe_name = secure_filename(uploaded_file.filename)
    if not safe_name:
        raise ValueError("Le nom du fichier est invalide")

    filename, file_path = unique_upload_path(safe_name)
    uploaded_file.save(file_path)
    extension = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''

    if extension in {'pdf', 'docx'}:
        text = extract_text_from_file(file_path)
    else:
        with open(file_path, 'rb') as file:
            content = file.read()

        if b'\x00' in content:
            raise ValueError(
                f"Le fichier n'est pas un fichier texte lisible : {uploaded_file.filename}"
            )

        try:
            # utf-8-sig also removes a possible UTF-8 BOM, common in exported files.
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError as error:
            raise ValueError(
                f"Le fichier doit être un fichier texte encodé en UTF-8 : {uploaded_file.filename}"
            ) from error

        if extension == 'ipynb':
            text = extract_jupyter_notebook_text(text, filename)

    return text, filename


def _notebook_cell_source(cell):
    """Return notebook source or output text regardless of its JSON representation."""
    value = cell.get('source', '') if isinstance(cell, dict) else cell
    return ''.join(value) if isinstance(value, list) else str(value or '')


def _notebook_output_text(output):
    """Return textual Jupyter output while deliberately excluding binary media."""
    if not isinstance(output, dict):
        return ''

    output_type = output.get('output_type')
    if output_type == 'stream':
        return _notebook_cell_source(output.get('text', '')).strip()

    if output_type == 'error':
        traceback = output.get('traceback', [])
        traceback_text = _notebook_cell_source(traceback).strip()
        error_name = str(output.get('ename') or '').strip()
        error_value = str(output.get('evalue') or '').strip()
        summary = ': '.join(part for part in (error_name, error_value) if part)
        return '\n'.join(part for part in (summary, traceback_text) if part).strip()

    data = output.get('data')
    if not isinstance(data, dict):
        return ''

    for mime_type in ('text/plain', 'text/markdown'):
        value = data.get(mime_type)
        if value is not None:
            return _notebook_cell_source(value).strip()

    return ''


def _notebook_cell_outputs(cell):
    """Extract readable outputs from a Jupyter code cell, excluding binary payloads."""
    outputs = cell.get('outputs', [])
    if not isinstance(outputs, list):
        return []

    return [text for output in outputs if (text := _notebook_output_text(output))]


def extract_jupyter_notebook_text(content, filename):
    """Extract notebook cells and readable outputs without serializing binary media."""
    try:
        notebook = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError(f"Le notebook Jupyter est invalide : {filename}") from error

    cells = notebook.get('cells')
    if not isinstance(cells, list):
        raise ValueError(f"Le notebook Jupyter ne contient pas de cellules : {filename}")

    sections = []
    for number, cell in enumerate(cells, start=1):
        if not isinstance(cell, dict):
            continue

        source = _notebook_cell_source(cell).strip()
        if not source:
            continue

        cell_type = cell.get('cell_type')
        if cell_type == 'markdown':
            sections.append(f"## Cellule Markdown {number}\n\n{source}")
        elif cell_type == 'code':
            section = f"## Cellule Code {number}\n\n```python\n{source}\n```"
            outputs = _notebook_cell_outputs(cell)
            if outputs:
                output_text = "\n\n".join(outputs)
                section += f"\n\n### Sortie de la cellule {number}\n\n```text\n{output_text}\n```"
            sections.append(section)

    if not sections:
        return "[Le notebook ne contient aucune cellule Markdown ou Code non vide.]"

    return "\n\n".join(sections)


def truncate_chat_document_text(text, limit=MAX_CHAT_DOCUMENT_CHARACTERS):
    """Keep document context safely below the upstream message character limit."""
    if len(text) <= limit:
        return text

    marker = "\n\n[Contexte du document tronqué pour respecter la limite de l'API.]"
    return text[: limit - len(marker)] + marker


def extract_text_from_saved_files(filenames):
    """Extract and combine text from files already stored in the upload folder."""
    combined_sections = []

    for filename in filenames:
        safe_name = secure_filename(filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_name)
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Uploaded document context not found: {safe_name}")

        text = extract_text_from_file(file_path)
        if text:
            combined_sections.append(
                f"=== DÉBUT DU DOCUMENT : {safe_name} ===\n{text}\n=== FIN DU DOCUMENT : {safe_name} ==="
            )

    return "\n\n".join(combined_sections)


def extract_text_from_file(file_path):
    ext = file_path.rsplit('.', 1)[1].lower()
    if ext == 'pdf':
        with pdfplumber.open(file_path) as pdf:
            text = '\n'.join([page.extract_text() or "" for page in pdf.pages])
        _log_text("Extracted PDF text", text or "")
        return text
    elif ext == 'docx':
        doc = docx.Document(file_path)
        text = ' '.join([para.text for para in doc.paragraphs])
        _log_text("Extracted DOCX text", text or "")
        return text
    elif ext == 'txt':
        with open(file_path, 'r', encoding='utf-8') as file:
            text = file.read()
        _log_text("Extracted TXT text", text or "")
        return text
    elif ext == 'ipynb':
        with open(file_path, 'r', encoding='utf-8-sig') as file:
            text = extract_jupyter_notebook_text(file.read(), os.path.basename(file_path))
        _log_text("Extracted IPYNB text", text or "")
        return text
    return None


def Question_mcqs_generator(
    input_text,
    num_questions,
    llm_id=None,
    difficulty="mixte",
    custom_instructions="",
):
    _log_text("Generator input text", input_text)
    difficulty_instructions = {
        "facile": "Privilégie les connaissances essentielles et des distracteurs clairement distincts.",
        "intermédiaire": "Évalue la compréhension et l'application des notions avec des distracteurs plausibles.",
        "difficile": "Propose des questions exigeantes, qui demandent de relier plusieurs notions, avec des distracteurs très plausibles.",
        "mixte": "Varie les questions entre les niveaux facile, intermédiaire et difficile.",
    }
    selected_difficulty = difficulty if difficulty in difficulty_instructions else "mixte"
    additional_instructions = custom_instructions.strip()
    custom_instruction_block = (
        f"\n    Consignes supplémentaires de l'utilisateur :\n    {additional_instructions}\n"
        if additional_instructions
        else ""
    )
    prompt = f"""
    You are an AI assistant helping the user generate multiple-choice questions (MCQs) based on the following text:
    '{input_text}'

    IMPORTANT LANGUAGE REQUIREMENT:
    - Write ALL questions and answer option texts in French.
    - Keep the exact format markers in English so the app can parse them: '## MCQ', 'Question:', 'A)', 'B)', 'C)', 'D)', 'Correct Answer:', and 'Justification:'.
    - 'Correct Answer:' MUST be a single letter: A, B, C, or D.

    Please generate {num_questions} MCQs from the text. Each question should have:
    - A clear question (in French)
    - Four answer options (in French)
    - The correct answer clearly indicated
    - A short justification in French explaining why the correct answer is right and why each of the three other options is wrong
    - Niveau de difficulté demandé : {selected_difficulty}. {difficulty_instructions[selected_difficulty]}
    {custom_instruction_block}

    Format (do not add extra fields):
    ## MCQ
    Question: [question in French]
    A) [option A in French]
    B) [option B in French]
    C) [option C in French]
    D) [option D in French]
    Correct Answer: [A/B/C/D]
    Justification: [short explanation in French: explain why the correct option is right and why the other options are wrong]
    """
    try:
        response, chat_id = call_france_student_api(prompt, llm_id=llm_id)
        if response:
            response = _repair_mojibake(response)
            _log_text("Generator raw response", response)
            return response.strip(), chat_id
        else:
            raise RuntimeError("Empty response from France Student API")
    except Exception as e:
        raise RuntimeError(f"Failed to generate MCQs: {str(e)}")


def parse_mcqs(mcqs_text: str) -> list[dict]:
    if not mcqs_text:
        return []

    mcqs_text = _repair_mojibake(mcqs_text)
    _log_text("Parse MCQs input", mcqs_text)

    blocks = [
        block.strip()
        for block in re.split(r"##\s*MCQ\b", mcqs_text, flags=re.IGNORECASE)
        if block.strip()
    ]
    questions: list[dict] = []

    option_re = re.compile(
        r"(?<!\S)(?P<key>[ABCD])\)\s*(?P<text>.*?)(?=(?:\s+(?:[ABCD]\)|Correct Answer:|Justification:)|$))",
        re.DOTALL,
    )

    for block in blocks:
        block = block.replace("\r\n", "\n").strip()

        q_text = block
        m_q = re.search(r"\bQuestion\s*:\s*(.*)", block, flags=re.IGNORECASE | re.DOTALL)
        if m_q:
            q_text = m_q.group(1).strip()

        # Cut question at first option marker if present.
        q_text = re.split(r"\s+A\)", q_text, maxsplit=1)[0].strip()
        q_text = q_text.replace("**", "").strip()
        q_text = _repair_mojibake(q_text)

        options = []
        for m in option_re.finditer(block):
            opt_text = m.group("text").strip().replace("**", "")
            opt_text = _repair_mojibake(opt_text)
            options.append({"key": m.group("key"), "text": opt_text})

        correct_key = None
        m_ans = re.search(r"Correct Answer\s*:\s*([ABCD])\b", block, flags=re.IGNORECASE)
        if m_ans:
            correct_key = m_ans.group(1).upper()

        # If model returned the full option text instead of a letter, try to map.
        if correct_key is None:
            m_ans_text = re.search(
                r"Correct Answer\s*:\s*(.+?)(?=\n\s*Justification\s*:|$)",
                block,
                flags=re.IGNORECASE | re.DOTALL,
            )
            if m_ans_text:
                ans_text = m_ans_text.group(1).strip().replace("**", "")
                for opt in options:
                    if opt["text"].strip().lower() == ans_text.lower():
                        correct_key = opt["key"]
                        break

        justification = ""
        m_justification = re.search(
            r"Justification\s*:\s*(.+)$", block, flags=re.IGNORECASE | re.DOTALL
        )
        if m_justification:
            justification = _repair_mojibake(m_justification.group(1).strip().replace("**", ""))

        if q_text and len(options) == 4:
            _log_text("Parsed question", q_text)
            for option in options:
                _log_text(f"Parsed option {option['key']}", option["text"])
            questions.append(
                {
                    "question": q_text,
                    "options": options,
                    "correct": correct_key,
                    "justification": justification,
                }
            )

    return questions


def save_mcqs_to_file(mcqs, filename):
    results_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    with open(results_path, 'w', encoding='utf-8') as f:
        f.write(mcqs)
    return results_path


def create_pdf(mcqs, filename):
    def _normalize_pdf_text(value: str) -> str:
        # Normalize common Unicode variants to reduce rendering issues in PDFs.
        text = unicodedata.normalize("NFC", value or "")
        text = text.replace("\u00a0", " ")
        return text

    def _pdf_safe_fallback(value: str) -> str:
        return (
            _normalize_pdf_text(value)
            .replace("’", "'")
            .replace("“", '"')
            .replace("”", '"')
            .replace("–", "-")
            .replace("—", "-")
        )

    pdf = FPDF()
    pdf.add_page()
    font_path = os.path.join(os.path.dirname(__file__), "DejaVuSerif.ttf")

    font_loaded = False
    if os.path.exists(font_path):
        try:
            pdf.add_font("DejaVuSerif", "", font_path, uni=True)
        except TypeError:
            pdf.add_font("DejaVuSerif", "", font_path)
        pdf.set_font("DejaVuSerif", size=12)
        font_loaded = True
        logging.info("PDF font loaded: DejaVuSerif from %s", font_path)
    else:
        logging.warning("PDF font missing at %s, falling back to core font", font_path)
        pdf.set_font("Arial", size=12)

    for mcq in mcqs.split("## MCQ"):
        if mcq.strip():
            normalized_mcq = _normalize_pdf_text(mcq.strip())
            normalized_mcq = _repair_mojibake(normalized_mcq)
            if not font_loaded:
                normalized_mcq = _pdf_safe_fallback(normalized_mcq)
            _log_text("PDF block", normalized_mcq)
            pdf.multi_cell(0, 10, normalized_mcq)
            pdf.ln(5)  # Add a line break

    pdf_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    pdf.output(pdf_path)
    return pdf_path


@app.route('/')
def index():
    agents_state = get_cached_agents_state()
    return render_template('index.html', agents_state=agents_state)


@app.route('/chat', methods=['GET'])
def chat_page():
    """Render a fresh, standalone AI conversation."""
    agents_state = get_cached_agents_state()
    return render_template('chat.html', agents_state=agents_state)


@app.route('/chat/files', methods=['POST'])
def upload_chat_file():
    """Upload images remotely or extract text from supported documents locally."""
    uploaded_file = request.files.get('file')
    if not uploaded_file or not uploaded_file.filename:
        return jsonify({"error": "Un fichier est requis"}), 400

    if not is_image_upload(uploaded_file):
        try:
            document_text, document_name = extract_chat_document_text(uploaded_file)
        except (ValueError, OSError, UnicodeError) as error:
            return jsonify({"error": str(error)}), 400
        except Exception as error:
            logging.error("Error extracting chat document: %s", error)
            return jsonify({"error": "Le document n'a pas pu être lu"}), 400

        if not document_text:
            return jsonify({"error": "Aucun texte n'a pu être extrait du document"}), 400

        document_markdown = truncate_chat_document_text(
            f"## Document joint : {document_name}\n\n{document_text}"
        )
        return jsonify(
            {
                "kind": "document",
                "name": uploaded_file.filename,
                "document_markdown": document_markdown,
            }
        )

    try:
        api_response = requests.post(
            f"{get_france_student_api_url()}/api/files/upload",
            files={
                "file": (
                    secure_filename(uploaded_file.filename),
                    uploaded_file.stream,
                    uploaded_file.mimetype or "application/octet-stream",
                )
            },
            timeout=300,
        )
        if not api_response.ok:
            return jsonify({"error": f"Échec de l'envoi du fichier : {api_response.text}"}), 502

        try:
            payload = api_response.json()
        except ValueError:
            return (
                jsonify({"error": "Le service distant a renvoyé une réponse d'upload invalide"}),
                502,
            )

        image_uuid = payload.get("uuid") if isinstance(payload, dict) else None
        if not image_uuid:
            logging.error("Image upload response has no uuid: %s", payload)
            return (
                jsonify({"error": "Le service distant n'a pas renvoyé l'identifiant de l'image"}),
                502,
            )

        return jsonify({"kind": "image", "image": str(image_uuid), "name": uploaded_file.filename})
    except requests.RequestException as error:
        logging.error("Error uploading chat file: %s", error)
        return jsonify({"error": "Le service de fichiers est indisponible"}), 502


CHAT_ID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


@app.route('/chat/conversations/<chat_id>', methods=['GET'])
def chat_conversation_details(chat_id):
    """Proxy one France Student conversation for IDs saved in this browser."""
    if not CHAT_ID_PATTERN.fullmatch(chat_id):
        return jsonify({"error": "L'identifiant de conversation est invalide"}), 400

    try:
        upstream = requests.get(
            f"{get_france_student_api_url()}/api/chats/{chat_id}",
            timeout=60,
            headers={"Accept": "application/json"},
        )
    except requests.RequestException as error:
        logging.error("Unable to retrieve chat %s: %s", chat_id, error)
        return jsonify({"error": "Le service des conversations est indisponible"}), 502

    try:
        payload = upstream.json()
    except ValueError:
        payload = {"error": upstream.text or "Réponse de conversation invalide"}

    return jsonify(payload), upstream.status_code


@app.route('/chat/message', methods=['POST'])
def chat_message():
    """Send one message and create or continue the active remote conversation."""
    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Le message est requis"}), 400

    try:
        document_markdown = str(data.get("document_markdown") or "").strip()
        if document_markdown:
            document_markdown = truncate_chat_document_text(document_markdown)
            message = (
                f"{message}\n\n"
                "Les documents suivants ont été convertis en Markdown. Utilisez-les comme contexte "
                "pour répondre à la demande, en signalant toute information absente.\n\n"
                f"{document_markdown}"
            )

        if len(message) > MAX_CHAT_MESSAGE_CHARACTERS:
            raise ValueError(
                "Le message et ses documents dépassent la limite de "
                f"{MAX_CHAT_MESSAGE_CHARACTERS:,} caractères de l'API. "
                "Réduisez le message ou joignez moins de contenu."
            )

        if "text/event-stream" in request.headers.get("Accept", ""):
            return stream_france_student_api(
                message,
                chat_id=data.get("chat_id") or None,
                llm_id=data.get("llmId") or DEFAULT_LLM_ID,
                images=data.get("images") or [],
            )

        response_text, chat_id = call_france_student_api(
            message,
            chat_id=data.get("chat_id") or None,
            llm_id=data.get("llmId") or DEFAULT_LLM_ID,
            images=data.get("images") or [],
        )
        return jsonify({"response": response_text, "chat_id": chat_id})
    except Exception as error:
        logging.error("Error in chat message route: %s", error)
        return jsonify({"error": f"La réponse de l'IA n'a pas pu être obtenue : {error}"}), 500


@app.route('/getagents', methods=['GET'])
def getagents():
    """Retourne le cache des modèles et peut le rafraîchir à la demande."""
    should_refresh = request.args.get("refresh") in {"1", "true", "yes"}

    if should_refresh:
        refresh_agents_cache()
    else:
        state = get_cached_agents_state()
        if state["last_updated"] is None and not state["is_refreshing"]:
            refresh_agents_cache_async()

    state = get_cached_agents_state()
    status_code = 200 if state["agents"] else 500
    return jsonify(state), status_code


@app.route('/generate', methods=['POST'])
def generate_mcqs():
    if 'file' not in request.files:
        return "No file part"

    files = request.files.getlist('file')
    if not files or all(not file.filename for file in files):
        return "No selected file"

    try:
        text, filenames = combine_uploaded_file_texts(files)
    except ValueError as e:
        return str(e), 400

    if not filenames:
        return "No selected file"

    if not text:
        return "Could not extract text from the selected file(s)", 400

    try:
        num_questions = int(request.form['num_questions'])
    except (KeyError, TypeError, ValueError):
        return "Le nombre de questions doit être un entier valide.", 400
    if not 1 <= num_questions <= 100:
        return "Le nombre de questions doit être compris entre 1 et 100.", 400

    difficulty = request.form.get("difficulty", "mixte").strip().lower()
    if difficulty not in {"facile", "intermédiaire", "difficile", "mixte"}:
        return "Le niveau de difficulté sélectionné est invalide.", 400
    custom_instructions = request.form.get("custom_instructions", "").strip()
    if len(custom_instructions) > 1000:
        return "Les consignes personnalisées ne peuvent pas dépasser 1000 caractères.", 400

    llm_id = request.form.get('llmId') or request.form.get('llm_id') or DEFAULT_LLM_ID
    llm_name = request.form.get('llm_name') or DEFAULT_MODEL_NAME
    mcqs, chat_id = Question_mcqs_generator(
        text,
        num_questions,
        llm_id=llm_id,
        difficulty=difficulty,
        custom_instructions=custom_instructions,
    )
    questions = parse_mcqs(mcqs)

    # Save the generated MCQs to a file. Use a combined name when several files are provided.
    if len(filenames) == 1:
        result_base = filenames[0].rsplit('.', 1)[0]
    else:
        first_base = filenames[0].rsplit('.', 1)[0]
        result_base = f"{first_base}_and_{len(filenames) - 1}_more"

    txt_filename = f"generated_mcqs_{result_base}.txt"
    pdf_filename = f"generated_mcqs_{result_base}.pdf"
    save_mcqs_to_file(mcqs, txt_filename)
    create_pdf(mcqs, pdf_filename)

    # Display and allow downloading
    return render_template(
        'results.html',
        mcqs=mcqs,
        questions=questions,
        txt_filename=txt_filename,
        pdf_filename=pdf_filename,
        filename=", ".join(filenames),
        filenames=filenames,
        chat_id=chat_id,
        llm_id=llm_id,
        llm_name=llm_name,
    )


@app.route('/chat', methods=['POST'])
def chat():
    data = request.get_json()
    if not data:
        return {"error": "Invalid request payload"}, 400

    user_message = data.get("message")
    filename = data.get("filename")
    filenames = data.get("filenames") or ([filename] if filename else [])
    chat_id = data.get("chat_id")
    llm_id = data.get("llmId") or data.get("llm_id") or DEFAULT_LLM_ID

    if not user_message:
        return {"error": "Message is required"}, 400

    if not filenames:
        return {"error": "At least one filename is required to reference the document context"}, 400

    try:
        # If it's a new chat, extract text and prefix the prompt
        if not chat_id:
            text = extract_text_from_saved_files(filenames)
            if not text:
                return {"error": "Could not extract text from the document(s)"}, 400

            # Formulate initial prompt with document context
            prompt = (
                "Vous êtes un assistant IA pédagogique et d'apprentissage expert. "
                "Votre objectif est d'aider l'utilisateur à comprendre, résumer ou approfondir les documents fournis. "
                "Répondez avec précision et clarté en vous basant sur les documents ci-dessous. "
                "Pour les formules mathématiques, utilisez la notation LaTeX : "
                "formules en ligne entre signes dollar simples (ex. $E = mc^2$), "
                "formules en bloc entre doubles dollars sur des lignes séparées (ex. $$\\int_0^1 x^2\\,dx$$). "
                "Utilisez du Markdown pour structurer vos réponses (listes, titres, gras, etc.).\n\n"
                f"{text}\n"
                f"Question de l'utilisateur : {user_message}"
            )
        else:
            # For continuing chats, just pass the user's message directly as the API manages history
            prompt = user_message

        response_text, new_chat_id = call_france_student_api(prompt, chat_id=chat_id, llm_id=llm_id)

        return {"response": response_text, "chat_id": new_chat_id}
    except Exception as e:
        logging.error("Error in chat route: %s", str(e))
        return {"error": f"Failed to get AI response: {str(e)}"}, 500


@app.route('/download/<filename>')
def download_file(filename):
    file_path = os.path.join(app.config['RESULTS_FOLDER'], filename)
    return send_file(file_path, as_attachment=True)


if __name__ == "__main__":
    ensure_app_directories()
    app.run(host="0.0.0.0", port=8000, debug=True)
