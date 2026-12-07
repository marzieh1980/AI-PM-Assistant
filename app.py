"""
app.py  —  AI PM Assistant  (refactored)
Architecture:
  • Login / Register via storage.py (SQLite)
  • Project Workspace: Meeting → Tasks → Effort & Risk → Export
  • ITSM Data Analyst remains a separate tool
  • Local inference through the existing Ollama background service
"""

import json
from pathlib import Path
from typing import Dict, List
import streamlit as st
import uuid

from datetime import datetime

import storage as db
from meeting_analysis import summarize_meeting, read_uploaded_file
from risk_analysis import analyze_risk, read_uploaded_file as risk_read_file
from task_extraction import extract_tasks
from effort_estimation import estimate_effort
from project_report import build_excel, build_pdf, build_report_draft, strip_bullet
from runtime_config import is_demo_mode

import pandas as pd
from io import BytesIO
import re
import itsm_agent

def _parse_fields(text, mapping):
    """Parse 'Label: value' task blocks. The first label starts a new record.

    List markers ("•", "-", "*") and markdown bold are ignored so the common
    variations of the model output are still read correctly.
    """
    rows, current = [], {}
    first_label = next(iter(mapping))
    for line in (text or "").split("\n"):
        plain = strip_bullet(line)
        for label, column in mapping.items():
            if plain.lower().startswith(label.lower() + ":"):
                if label == first_label and current:
                    rows.append(current)
                    current = {}
                current[column] = plain[len(label) + 1:].strip()
                break
    if current:
        rows.append(current)
    return pd.DataFrame(rows)


def parse_tasks_to_df(text):
    return _parse_fields(text, {
        "Name": "Name", "Description": "Description", "Priority": "Priority",
        "Type": "Type", "Dependencies": "Dependencies", "Assignee": "Assignee",
    })


def parse_effort_to_df(text):
    return _parse_fields(text, {
        "Name": "Name", "Estimated Hours": "Hours", "Rate": "Rate",
        "Total Cost": "Total Cost", "Complexity": "Complexity",
        "Contingency": "Contingency", "Final Cost": "Final Cost",
        "Assigned Role": "Assigned Role",
    })


def df_to_excel(df):
    output = BytesIO()
    df.to_excel(output, index=False)
    return output.getvalue()


# ──────────────────────────────────────────────────────────
# PAGE CONFIG
# ──────────────────────────────────────────────────────────
st.set_page_config(page_title="AI PM Assistant", layout="wide", initial_sidebar_state="expanded")

# ──────────────────────────────────────────────────────────
# BOOTSTRAP SESSION STATE
# ──────────────────────────────────────────────────────────
def _def(key, val):
    if key not in st.session_state:
        st.session_state[key] = val

_def("user",             None)   # logged-in user dict {id, username}
_def("chat_list",        [])     # list of chat dicts (loaded from DB on login)
_def("active_chat_id",   None)
_def("show_settings",    False)
_def("show_prompt_lib",  False)
_def("edit_prompt_id",   None)   # prompt being edited
_def("new_chat_tab",     None)   # tab for which "New Chat" was pressed
_def("assistant_temp_chat", {
    "id": "temp",
    "tab": "assistant",
    "name": "Assistant session",
    "system_prompt": "",
    "messages": [],
    "uploaded_files": [],
    "upload_db": None,
    "meeting_output": "",
    "risk_output": "",
    "created_at": datetime.now().isoformat(),
    "updated_at": datetime.now().isoformat(),
})

# Knowledge Hub local search state
_def("knowledge_uploaded_files", [])
_def("knowledge_db", None)
_def("knowledge_qa_history", [])  # List of {"query": ..., "answer": ...}
# Assistant chat state (simple stateless chat - no persistence)
_def("assistant_answer", "")
# Meeting assistant follow-up state
_def("meeting_output",   "")     # meeting analysis results
_def("meeting_raw_content", "")
_def("meeting_loaded_name", "")
_def("meeting_followup_query", "")
_def("meeting_followup_answer", "")
_def("risk_output",      "")     # risk analysis results
# Settings (overwritten on login from DB)
_def("model_name",    "mistral")
_def("font_size",     15)
_def("accent_color",  "#4F8EF7")
_def("sidebar_color", "#1C2333")
_def("show_data_agent", False)   # show Data Analyst Agent overlay
_def("itsm_report_ready", False)  # report has been generated



# ──────────────────────────────────────────────────────────
# DYNAMIC CSS  (re-evaluated every run)
# ──────────────────────────────────────────────────────────
def inject_css():
    ac = st.session_state.accent_color
    fs = st.session_state.font_size
    sb = st.session_state.sidebar_color
    st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:ital,wght@0,300;0,400;0,500;0,600;1,400&family=IBM+Plex+Mono:wght@400;500&display=swap');

html, body, [class*="css"] {{
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: {fs}px;
}}

/* ── Sidebar ─────────────────────────────── */
section[data-testid="stSidebar"] > div:first-child {{
    background: {sb};
    padding-top: 0.8rem;
    height: 100%;
    display: flex;
    flex-direction: column;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] {{
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
}}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] > div {{
    flex: 1 1 auto;
    display: flex;
    flex-direction: column;
}}
section[data-testid="stSidebar"] .st-key-simple_logout {{
    margin-top: auto;
}}
section[data-testid="stSidebar"] label,
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] div {{
    color: #e8eaf0 !important;
}}
section[data-testid="stSidebar"] .stButton > button {{
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.15);
    color: #e8eaf0 !important;
    border-radius: 7px;
    font-size: 13px;
    padding: 4px 8px;
    width: 100%;
    text-align: left;
    transition: background 0.15s;
    margin-bottom: 2px;
}}
section[data-testid="stSidebar"] .stButton > button:hover {{
    background: {ac}33;
    border-color: {ac};
}}

/* ── Main area buttons ────────────────────── */
.stButton > button {{
    border-radius: 8px;
    font-family: 'IBM Plex Sans', sans-serif;
    font-weight: 500;
}}

/* ── Tabs ─────────────────────────────────── */
.stTabs [data-baseweb="tab-list"] {{
    gap: 4px;
    border-bottom: 2px solid #e0e4ef44;
}}
.stTabs [data-baseweb="tab"] {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 13px;
    letter-spacing: 0.05em;
    padding: 8px 22px;
    border-radius: 8px 8px 0 0;
    background: transparent;
    color: #8892a4;
    border: none;
}}
.stTabs [aria-selected="true"] {{
    color: {ac} !important;
    background: {ac}18 !important;
    border-bottom: 2px solid {ac} !important;
}}

/* ── Chat bubbles ─────────────────────────── */
.msg-user {{
    background: {ac}18;
    border-left: 3px solid {ac};
    padding: 10px 14px;
    border-radius: 0 8px 8px 0;
    margin: 6px 0;
    font-size: {fs}px;
    line-height: 1.6;
    white-space: pre-wrap;
}}
.msg-bot {{
    background: #f4f6fb;
    border-left: 3px solid #c5cad6;
    padding: 10px 14px;
    border-radius: 0 8px 8px 0;
    margin: 6px 0;
    font-size: {fs}px;
    line-height: 1.6;
    color: #22273a;
    white-space: pre-wrap;
}}

/* ── Sidebar labels ───────────────────────── */
.sb-group {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    color: {ac} !important;
    margin: 14px 0 3px 2px;
    display: block;
}}
.sb-user {{
    font-size: 12px;
    color: #aab0c0 !important;
    margin-bottom: 6px;
    display: block;
}}

/* ── Section micro-labels ─────────────────── */
.sec-label {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    color: #8892a4;
    margin: 14px 0 4px 0;
}}

/* ── Upload hint box ──────────────────────── */
.upload-hint {{
    background: {ac}0d;
    border: 1px dashed {ac}55;
    border-radius: 10px;
    padding: 16px 20px;
    color: #6b7385;
    font-size: 13px;
    margin-bottom: 10px;
}}

/* ── Prompt card ──────────────────────────── */
.prompt-card {{
    background: #f8f9fc;
    border: 1px solid #e2e6f0;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 8px;
    font-size: {fs - 1}px;
}}
.prompt-name {{
    font-weight: 600;
    color: #2a2f3d;
    font-size: {fs}px;
}}
.prompt-text {{
    color: #6b7385;
    margin-top: 4px;
    white-space: pre-wrap;
}}
</style>
""", unsafe_allow_html=True)

inject_css()


# ──────────────────────────────────────────────────────────
# AUTH  (shown when no user logged in)
# ──────────────────────────────────────────────────────────
def auth_screen():
    st.markdown("## 🤖 AI PM Assistant")
    st.markdown("#### Please log in or create an account to continue.")
    col1, col2 = st.columns(2, gap="large")

    with col1:
        st.markdown("### 🔑 Login")
        lu = st.text_input("Username", key="login_u")
        lp = st.text_input("Password", type="password", key="login_p")
        if st.button("Log in", use_container_width=True):
            user = db.login_user(lu, lp)
            if user:
                _load_user_session(user)
                st.rerun()
            else:
                st.error("❌ Invalid username or password.")

    with col2:
        st.markdown("### 📝 Register")
        ru = st.text_input("Choose username", key="reg_u")
        rp = st.text_input("Choose password", type="password", key="reg_p")
        rp2 = st.text_input("Confirm password", type="password", key="reg_p2")
        if st.button("Create account", use_container_width=True):
            if rp != rp2:
                st.error("❌ Passwords do not match.")
            elif len(ru.strip()) < 2:
                st.error("❌ Username must be at least 2 characters.")
            elif len(rp) < 4:
                st.error("❌ Password must be at least 4 characters.")
            else:
                user = db.register_user(ru, rp)
                if user:
                    _load_user_session(user)
                    st.rerun()
                else:
                    st.error("❌ Username already taken.")


def _load_user_session(user: dict):
    st.session_state.user = user
    # Load settings
    s = db.load_settings(user["id"])
    st.session_state.model_name    = s["model_name"]
    st.session_state.font_size     = s["font_size"]
    st.session_state.accent_color  = s["accent_color"]
    st.session_state.sidebar_color = s["sidebar_color"]
    # Restore the saved Project Workspace workflow (drop stale text-area state)
    st.session_state["wf"] = db.load_workflow(user["id"])
    for _k in ["wf_meeting_source", "wf_meeting_report", "wf_tasks_review",
               "wf_effort_report", "wf_risk_report"]:
        st.session_state.pop(_k, None)
    # Load chats
    st.session_state.chat_list = db.load_chats(user["id"])
    if st.session_state.chat_list:
        st.session_state.active_chat_id = st.session_state.chat_list[0]["id"]


# ──────────────────────────────────────────────────────────
# CHAT HELPERS
# ──────────────────────────────────────────────────────────
TAB_LABELS = {
    "knowledge": "📄 Knowledge",
    "meeting":   "📝 Meeting",
    "risk":      "⚠️ Risk",
    "competitive": "📊 Competitive Analysis",
    "assistant": "🤖 Your Assistant",
}

def get_chat(cid):
    for c in st.session_state.chat_list:
        if c["id"] == cid:
            return c
    return None

def get_active_chat():
    return get_chat(st.session_state.active_chat_id)

def get_tab_active(tab_key):
    active = get_active_chat()
    if active and active["tab"] == tab_key:
        return active
    matches = [c for c in st.session_state.chat_list if c["tab"] == tab_key]
    return matches[0] if matches else None


def get_assistant_session():
    active = get_tab_active("assistant")
    if active:
        return active, True
    if "assistant_temp_chat" not in st.session_state:
        st.session_state.assistant_temp_chat = {
            "id": "temp",
            "tab": "assistant",
            "name": "Assistant session",
            "system_prompt": "",
            "messages": [],
            "uploaded_files": [],
            "upload_db": None,
            "meeting_output": "",
            "risk_output": "",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }
    return st.session_state.assistant_temp_chat, False


def persist_assistant_chat(temp_chat: dict, name: str):
    if not name.strip():
        n = sum(1 for c in st.session_state.chat_list if c["tab"] == "assistant") + 1
        name = f"meeting assistant - chat {n}"
    new_chat = create_new_chat("assistant", name=name.strip(), system_prompt=temp_chat.get("system_prompt", ""))
    new_chat["messages"] = [m.copy() for m in temp_chat.get("messages", [])]
    new_chat["uploaded_files"] = list(temp_chat.get("uploaded_files", []))
    new_chat["upload_db"] = temp_chat.get("upload_db")
    for msg in new_chat["messages"]:
        db.append_message(new_chat["id"], msg["role"], msg["text"])
    db.save_chat_files(new_chat["id"], new_chat["uploaded_files"])
    st.session_state.active_chat_id = new_chat["id"]
    st.session_state.assistant_temp_chat = {
        "id": "temp",
        "tab": "assistant",
        "name": "Assistant session",
        "system_prompt": "",
        "messages": [],
        "uploaded_files": [],
        "upload_db": None,
        "meeting_output": "",
        "risk_output": "",
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    st.session_state.assistant_save_open = False
    st.session_state.assistant_save_name = ""
    st.success("Chat saved to sidebar.")
    st.rerun()


def create_new_chat(tab: str, name: str = "", system_prompt: str = "") -> dict:
    user_id = st.session_state.user["id"]
    n = sum(1 for c in st.session_state.chat_list if c["tab"] == tab) + 1
    cid = str(uuid.uuid4())
    now = datetime.now().strftime("%d/%m %H:%M")
    chat = {
        "id":             cid,
        "user_id":        user_id,
        "tab":            tab,
        "name":           name or f"New {TAB_LABELS[tab].split()[-1]} {n}",
        "system_prompt":  system_prompt,
        "messages":       [],
        "uploaded_files": [],
        "upload_db":      None,
        "meeting_output": "",
        "risk_output":    "",
        "created_at":     now,
        "updated_at":     now,
    }
    db.save_chat(user_id, chat)
    st.session_state.chat_list.insert(0, chat)
    st.session_state.active_chat_id = cid
    return chat

def delete_chat(cid: str):
    db.delete_chat_db(cid)
    st.session_state.chat_list = [c for c in st.session_state.chat_list if c["id"] != cid]
    remaining = st.session_state.chat_list
    st.session_state.active_chat_id = remaining[0]["id"] if remaining else None

def push_message(chat: dict, role: str, text: str):
    chat["messages"].append({"role": role, "text": text})
    if chat.get("id") != "temp":
        db.append_message(chat["id"], role, text)
    # update in-memory updated_at
    chat["updated_at"] = datetime.now().isoformat()

def clear_chat_messages(chat: dict):
    chat["messages"] = []
    if chat.get("id") != "temp":
        db.clear_messages(chat["id"])

def save_chat_state(chat: dict):
    if chat.get("id") == "temp":
        return
    db.save_chat(st.session_state.user["id"], chat)

def auto_name(chat: dict, text: str):
    prefix = f"New {TAB_LABELS[chat['tab']].split()[-1]}"
    if chat["name"].startswith(prefix):
        chat["name"] = text[:38] + ("…" if len(text) > 38 else "")
        save_chat_state(chat)

def render_messages(chat: dict):
    for msg in chat["messages"]:
        cls = "msg-user" if msg["role"] == "user" else "msg-bot"
        icon = "🧑" if msg["role"] == "user" else "🤖"
        # escape HTML in message text
        safe = msg["text"].replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
        st.markdown(f'<div class="{cls}">{icon} {safe}</div>', unsafe_allow_html=True)


# ──────────────────────────────────────────────────────────
# PROMPT LIBRARY HELPERS
# ──────────────────────────────────────────────────────────
def render_prompt_library(tab_key: str):
    """Renders the prompt library panel for a given tab inside the main area."""
    uid = st.session_state.user["id"]
    prompts = db.load_prompts(uid, tab_key)

    st.markdown(f'<div class="sec-label">💾 Saved Prompts — {TAB_LABELS[tab_key]}</div>', unsafe_allow_html=True)

    # ── Save new prompt ──────────────────────────
    with st.expander("➕ Save current prompt as…", expanded=False):
        pname = st.text_input("Prompt name", key=f"plib_newname_{tab_key}", placeholder="e.g. Focus on SLA risks")
        ptxt  = st.text_area("Prompt text", key=f"plib_newtxt_{tab_key}", height=80,
                              placeholder="Write the copilot instruction here…")
        if st.button("💾 Save prompt", key=f"plib_save_{tab_key}"):
            if pname.strip() and ptxt.strip():
                db.save_prompt(uid, tab_key, pname.strip(), ptxt.strip())
                st.success("Prompt saved!")
                st.rerun()
            else:
                st.warning("Name and text are both required.")

    if not prompts:
        st.caption("No saved prompts yet for this tab.")
        return

    for p in prompts:
        with st.container():
            st.markdown(f'<div class="prompt-card"><span class="prompt-name">{p["name"]}</span>'
                        f'<div class="prompt-text">{p["prompt_text"][:160]}{"…" if len(p["prompt_text"])>160 else ""}</div></div>',
                        unsafe_allow_html=True)
            c1, c2, c3 = st.columns([3, 1, 1])
            with c1:
                # Apply to active chat
                cur = get_tab_active(tab_key)
                if cur and st.button("↩ Apply to current chat", key=f"plib_apply_{p['id']}"):
                    cur["system_prompt"] = p["prompt_text"]
                    save_chat_state(cur)
                    st.success(f"Prompt '{p['name']}' applied!")
                    st.rerun()
            with c2:
                if st.button("✏️ Edit", key=f"plib_edit_{p['id']}"):
                    st.session_state.edit_prompt_id = p["id"]
                    st.rerun()
            with c3:
                if st.button("🗑 Delete", key=f"plib_del_{p['id']}"):
                    db.delete_prompt(p["id"])
                    st.rerun()

            # Inline edit form
            if st.session_state.edit_prompt_id == p["id"]:
                new_name = st.text_input("Edit name", value=p["name"], key=f"pedit_name_{p['id']}")
                new_txt  = st.text_area("Edit prompt", value=p["prompt_text"],
                                        key=f"pedit_txt_{p['id']}", height=100)
                ec1, ec2 = st.columns(2)
                with ec1:
                    if st.button("💾 Save changes", key=f"pedit_save_{p['id']}"):
                        db.update_prompt(p["id"], new_name.strip(), new_txt.strip())
                        st.session_state.edit_prompt_id = None
                        st.rerun()
                with ec2:
                    if st.button("✕ Cancel", key=f"pedit_cancel_{p['id']}"):
                        st.session_state.edit_prompt_id = None
                        st.rerun()


# ──────────────────────────────────────────────────────────
# NEW CHAT DIALOG  (shown inline in sidebar)
# ──────────────────────────────────────────────────────────
def new_chat_form(tab_key: str):
    """Returns (chat, True) if created, else (None, False)."""
    st.markdown(f"#### ➕ New {TAB_LABELS[tab_key].split()[-1]} Chat")
    cname = st.text_input("Chat name (optional)", key=f"nc_name_{tab_key}",
                          placeholder=f"New {TAB_LABELS[tab_key].split()[-1]} chat…")
    cprompt = st.text_area("Copilot prompt (optional)", key=f"nc_prompt_{tab_key}",
                           height=90,
                           placeholder="e.g. 'You are a security-focused analyst. Always be concise and bullet-point your answers.'")
    c1, c2 = st.columns(2)
    with c1:
        if st.button("✅ Create", key=f"nc_create_{tab_key}", use_container_width=True):
            chat = create_new_chat(tab_key, name=cname.strip(), system_prompt=cprompt.strip())
            st.session_state.new_chat_tab = None
            return chat, True
    with c2:
        if st.button("✕ Cancel", key=f"nc_cancel_{tab_key}", use_container_width=True):
            st.session_state.new_chat_tab = None
            st.rerun()
    return None, False


# ──────────────────────────────────────────────────────────
# SIDEBAR
# ──────────────────────────────────────────────────────────
def render_sidebar():
    with st.sidebar:
        st.markdown("## AI PM Assistant")
        st.caption(f"Signed in as {st.session_state.user['username']}")
        st.divider()
        if st.button("🏠 Project Workspace", use_container_width=True, key="nav_workspace"):
            st.session_state.show_data_agent = False
            st.rerun()
        if st.button("📊 ITSM Data Analyst", use_container_width=True, key="nav_itsm"):
            st.session_state.show_data_agent = True
            st.rerun()
        st.divider()
        with st.expander("⚙️ Settings", expanded=st.session_state.show_settings):
            if is_demo_mode():
                st.caption("Cloud Demo provider: Groq · Model: openai/gpt-oss-20b")
                st.caption("No local Ollama connection or API key is configured in this interface.")
            else:
                model = st.text_input("Ollama model", value=st.session_state.model_name, key="simple_model")
                st.caption("Ollama runs in the background. No manual model command is needed.")
                if st.button("Save model setting", key="simple_save_settings", use_container_width=True):
                    st.session_state.model_name = model.strip() or "mistral"
                    db.save_settings(st.session_state.user["id"], st.session_state.model_name,
                                     st.session_state.font_size, st.session_state.accent_color,
                                     st.session_state.sidebar_color)
                    st.success("Settings saved.")
        if st.button("🚪 Logout", use_container_width=True, key="simple_logout"):
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()


# ──────────────────────────────────────────────────────────
# SHARED: CHAT HEADER (name + prompt editing inline)
# ──────────────────────────────────────────────────────────
def render_chat_header(chat: dict, tab_key: str):
    """Renders editable chat name and copilot prompt inline."""
    st.markdown('<div class="sec-label">Chat — name &amp; copilot prompt</div>', unsafe_allow_html=True)
    h1, h2 = st.columns([2, 5])
    with h1:
        new_name = st.text_input(
            "name", value=chat["name"],
            key=f"cname_{chat['id']}",
            label_visibility="collapsed",
            placeholder="Chat name…"
        )
        if new_name.strip() and new_name != chat["name"]:
            chat["name"] = new_name.strip()
            save_chat_state(chat)
    with h2:
        # Show saved-prompt picker if prompts exist
        saved = db.load_prompts(st.session_state.user["id"], tab_key)
        prompt_options = ["— type a custom prompt —"] + [p["name"] for p in saved]
        chosen = st.selectbox("Load saved prompt", prompt_options,
                              key=f"psel_{chat['id']}", label_visibility="collapsed")
        if chosen != "— type a custom prompt —":
            matched = next((p for p in saved if p["name"] == chosen), None)
            if matched and matched["prompt_text"] != chat.get("system_prompt", ""):
                chat["system_prompt"] = matched["prompt_text"]
                save_chat_state(chat)
                st.rerun()

    new_prompt = st.text_area(
        "Copilot prompt",
        value=chat.get("system_prompt", ""),
        key=f"cprompt_{chat['id']}",
        height=70,
        label_visibility="collapsed",
        placeholder="Copilot prompt — describe what the assistant should do in this chat… (leave blank for default behaviour)"
    )
    if new_prompt != chat.get("system_prompt", ""):
        chat["system_prompt"] = new_prompt
        save_chat_state(chat)

    # Quick-save button
    sq1, sq2 = st.columns([2, 5])
    with sq1:
        if chat.get("system_prompt", "").strip():
            if st.button("💾 Save prompt to library", key=f"qsave_{chat['id']}"):
                st.session_state[f"qsave_open_{chat['id']}"] = True
    if st.session_state.get(f"qsave_open_{chat['id']}", False):
        with sq2:
            qname = st.text_input("Name for this prompt", key=f"qsave_name_{chat['id']}",
                                  placeholder="e.g. SLA Focus")
        if qname.strip():
            if st.button("✅ Confirm save", key=f"qsave_confirm_{chat['id']}"):
                db.save_prompt(st.session_state.user["id"], tab_key,
                               qname.strip(), chat["system_prompt"])
                st.session_state[f"qsave_open_{chat['id']}"] = False
                st.success("Prompt saved to library!")
                st.rerun()

    st.markdown("---")


# ──────────────────────────────────────────────────────────
# COMPETITIVE ANALYSIS TAB
# ──────────────────────────────────────────────────────────
def render_data_agent():
    from datetime import date, timedelta

    st.markdown("## 📈 Report Agent")
    if st.button("← Back to main app", key="daa_back"):
        st.session_state.show_data_agent = False
        st.rerun()

    st.divider()

    st.markdown("#### 1. Upload your ITSM dataset")
    st.caption("Accepted formats: CSV, XLSX, XLS. Required columns: Ticket_Type, State, Created_At, Priority, Assignment_Group.")
    uploaded = st.file_uploader(
        "Upload file", type=["csv", "xlsx", "xls"],
        key="daa_upload", label_visibility="collapsed"
    )

    if uploaded is None:
        st.info("Upload a file to continue.")
        return

    file_key = uploaded.name + str(uploaded.size)
    if st.session_state.get("_daa_file_key") != file_key:
        try:
            df, warns = itsm_agent.load_and_validate(uploaded)
            st.session_state["_daa_df"] = df
            st.session_state["_daa_warns"] = warns
            st.session_state["_daa_file_key"] = file_key
            st.session_state["_daa_report"] = None
        except ValueError as exc:
            st.error(f"❌ {exc}")
            return

    df = st.session_state["_daa_df"]
    warns = st.session_state.get("_daa_warns", [])
    info = itsm_agent.dataset_info(df)

    for w in warns:
        st.warning(f"⚠️ {w}")

    st.success(
        f"✅ **{uploaded.name}** loaded — "
        f"{info['total']} records · {info['date_min']} → {info['date_max']} · "
        + "  ".join(f"{k}: {v}" for k, v in info["by_type"].items())
    )

    st.divider()

    st.markdown("#### 2. Select reporting period")
    if info["months"]:
        lm = info["months"][-1]
        yr, mo = int(lm[:4]), int(lm[5:])
        def_start = date(yr, mo, 1)
        def_end = date(yr, mo + 1, 1) - timedelta(days=1) if mo < 12 else date(yr + 1, 1, 1) - timedelta(days=1)
    else:
        def_start = def_end = date.today()

    period_cols = st.columns([2, 2, 2])
    with period_cols[0]:
        p_start = st.date_input("From", value=def_start, key="daa_start")
    with period_cols[1]:
        p_end = st.date_input("To", value=def_end, key="daa_end")
    with period_cols[2]:
        if st.button("Generate Report", type="primary", key="daa_run", use_container_width=True):
            period_label = f"{p_start} → {p_end}"
            with st.spinner("Calculating KPIs and building charts…"):
                report = itsm_agent.calculate_report_data(df, p_start, p_end)
                filtered = report["filtered"]
                kpis = report["kpis"]
                fig_monthly = itsm_agent.chart_monthly_open_by_type(report["chart_data"])
                fig_priority = itsm_agent.chart_ticket_priorities_by_type(report["chart_data"])
                fig_assignment = itsm_agent.chart_assignment_group_distribution(report["chart_data"])
                fig_status = itsm_agent.chart_status_by_type(report["chart_data"], ticket_type="INC")
                pptx_bytes = itsm_agent.build_pptx(
                    itsm_agent.calculate_kpis(df, p_start, p_end),
                    period_label,
                    info,
                    itsm_agent.chart_incidents_open_closed(filtered[filtered["Ticket_Type"] == "INC"].copy()),
                    itsm_agent.chart_incidents_by_priority(filtered[filtered["Ticket_Type"] == "INC"].copy()),
                    itsm_agent.chart_changes_open_closed(filtered[filtered["Ticket_Type"] == "CHG"].copy()),
                )
            st.session_state["_daa_report"] = {
                "kpis": kpis,
                "filtered": filtered,
                "period_label": period_label,
                "fig_monthly": itsm_agent.fig_to_png_bytes(fig_monthly),
                "fig_priority": itsm_agent.fig_to_png_bytes(fig_priority),
                "fig_assignment": itsm_agent.fig_to_png_bytes(fig_assignment),
                "fig_status": itsm_agent.fig_to_png_bytes(fig_status),
                "pptx": pptx_bytes,
                "dataset_coverage": f"Dataset spans: {info['date_min']} → {info['date_max']}. Months available: {', '.join(info['months']) if info['months'] else '—'}.",
            }
            import matplotlib.pyplot as plt
            plt.close("all")

    if p_start > p_end:
        st.error("'From' date must be before 'To' date.")
        return

    st.caption(
        f"Dataset spans: {info['date_min']} → {info['date_max']}. "
        f"Months available: {', '.join(info['months']) if info['months'] else '—'}."
    )

    rpt = st.session_state.get("_daa_report")
    if not rpt:
        return

    kpis = rpt["kpis"]
    period_label = rpt["period_label"]
    st.divider()
    st.markdown("## IT Support Ticket Report")
    st.caption(f"Reporting period: {period_label}")

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(
            "Total Tickets",
            int(kpis["total_tickets"]),
            help="Total number of tickets created in the selected reporting period.",
        )
    with col2:
        st.metric(
            "Open Tickets",
            int(kpis["open_tickets"]),
            help="Tickets in the selected period where the current state is open or in progress.",
        )
    with col3:
        st.metric(
            "Closed Tickets",
            int(kpis["closed_tickets"]),
            help="Tickets in the selected period whose current state is closed or resolved.",
        )
    with col4:
        st.metric(
            "Open Ticket Rate (%)",
            f"{kpis['open_ticket_rate']:.2f}%",
            help="Open Tickets ÷ Total Tickets × 100. Values are rounded to two decimals.",
        )

    st.markdown("### Chart Row 1")
    ch1, ch2 = st.columns(2)
    with ch1:
        st.markdown("#### A. Monthly Open Tickets by Type")
        st.image(rpt["fig_monthly"], use_container_width=True)
        st.caption("This chart shows tickets created in each month that are currently open; it does not imply a historical backlog snapshot unless the dataset includes historical status snapshots.")
    with ch2:
        st.markdown("#### B. Ticket Priorities by Type")
        st.image(rpt["fig_priority"], use_container_width=True)

    st.markdown("### Chart Row 2")
    ch3, ch4 = st.columns(2)
    with ch3:
        st.markdown("#### C. Tickets by Assignment Group")
        st.image(rpt["fig_assignment"], use_container_width=True)
    with ch4:
        st.markdown("#### D. Ticket Status by Type")
        selected_type = st.selectbox("Ticket type", ["INC", "CHG", "PRB", "REQ"], index=0, key="daa_status_type")
        status_fig = itsm_agent.chart_status_by_type({"filtered": rpt["filtered"]}, selected_type)
        st.image(itsm_agent.fig_to_png_bytes(status_fig), use_container_width=True)

    st.divider()
    st.markdown("#### 📥 Download Report")
    st.download_button(
        label="⬇️ Download PowerPoint Report (.pptx)",
        data=rpt["pptx"],
        file_name=f"ITSM_Report_{period_label.replace(' ', '').replace('→', '-')}.pptx",
        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )

    with st.expander("ℹ️ Data rules and limitations"):
        st.markdown(f"""
- **Dataset fields used:** `Ticket_Type`, `State`, `Created_At`, `Priority`, `Assignment_Group`, `Resolved_At`, `Due_At`, `SLA_Breached`, `CSAT_Score`, `Number`.
- **Reporting period:** tickets are included when `Created_At` falls between {period_label} inclusive.
- **KPI definitions:**
  - `Total Tickets` = number of rows created in the selected period.
  - `Open Tickets` = current state classified as `Open`.
  - `Closed Tickets` = current state classified as `Closed`.
  - `Open Ticket Rate (%)` = `Open Tickets / Total Tickets × 100`.
- **Chart rules:**
  - Chart A counts tickets created in each month with a current state of `Open`.
  - Chart B stacks counts by priority for `INC`, `CHG`, `PRB`, and `REQ` after normalising values such as `P1 - Critical` to `P1`.
  - Chart C groups by `Assignment_Group`; blank or missing values are shown as `Unassigned` and long legends are collapsed into `Other`.
  - Chart D updates instantly for the selected ticket type and shows `Open` vs `Closed` counts for that type.
- **Ticket mappings:** `Incident` → `INC`, `Change` → `CHG`, `Problem` → `PRB`, `Request` → `REQ`; priority labels are normalised to `P1`–`P4`.
- **Missing values / invalid rows:** blank or unparseable dates are excluded from date filtering; duplicate ticket numbers are kept once; unknown states are not silently reclassified and are excluded from the open/closed KPI totals.
- **Limitations:** this report reflects the status values currently present in the dataset; it is not a historical backlog reconstruction unless the source file includes historical state snapshots.
- **Illustrative example:** if 10 tickets were created in January and 3 are still `Open`, the open rate is `30.00%` for that period.
""")


# ──────────────────────────────────────────────────────────
# MAIN APP (post-login)
# ──────────────────────────────────────────────────────────
def _workflow_excel():
    wf = _wf()
    return build_excel(
        wf["meeting_report"],
        wf["tasks_review"], parse_tasks_to_df(wf["tasks_review"]),
        wf["effort_report"], parse_effort_to_df(wf["effort_report"]),
        wf["risk_report"],
    )


def _report_sources(wf):
    return "\n\x00".join(wf[k] for k in ("meeting_report", "tasks_review", "effort_report", "risk_report"))


def _build_report_draft():
    """Editable report text built from the current workflow results."""
    wf = _wf()
    return build_report_draft(
        wf["prepared_by"], wf["meeting_report"],
        parse_tasks_to_df(wf["tasks_review"]), wf["tasks_review"],
        parse_effort_to_df(wf["effort_report"]), wf["effort_report"],
        wf["risk_report"],
    )


# ──────────────────────────────────────────────────────────
# PROJECT WORKFLOW STATE
# The canonical workflow data lives in st.session_state["wf"] (a plain dict that
# Streamlit never garbage-collects and that is saved to the database). The text
# areas are only editable views of it, kept in sync through on_change.
# ──────────────────────────────────────────────────────────
_WF_DEFAULTS = {
    "meeting_source": "", "meeting_source_name": "",
    "meeting_report": "", "meeting_confirmed": "",
    "tasks_generated": "", "tasks_review": "", "tasks_confirmed": "",
    "effort_report": "", "risk_report": "", "reports_downloaded": False,
    "prepared_by": "", "report_draft": "", "report_confirmed": "", "report_sources": "",
}
_WF_WIDGETS = {
    "meeting_source": "wf_meeting_source", "meeting_report": "wf_meeting_report",
    "tasks_review": "wf_tasks_review", "effort_report": "wf_effort_report",
    "risk_report": "wf_risk_report",
    "prepared_by": "wf_prepared_by", "report_draft": "wf_report_draft",
}


def _wf() -> dict:
    wf = st.session_state.get("wf")
    if not isinstance(wf, dict):
        wf = {}
        st.session_state["wf"] = wf
    for k, v in _WF_DEFAULTS.items():
        wf.setdefault(k, v)
    return wf


def _wf_save():
    user = st.session_state.get("user")
    if user:
        db.save_workflow(user["id"], _wf())


def _wf_set(name: str, value, save: bool = True):
    """Programmatic update (canonical value + its text area)."""
    wf = _wf()
    wf[name] = value
    if name in _WF_WIDGETS:
        st.session_state[_WF_WIDGETS[name]] = value
    if name != "reports_downloaded":
        wf["reports_downloaded"] = False
    if save:
        _wf_save()


def _wf_edit(name: str):
    """on_change of a text area: the user edited the result."""
    wf = _wf()
    wf[name] = st.session_state.get(_WF_WIDGETS[name], "")
    wf["reports_downloaded"] = False
    _wf_save()


def _wf_confirm(source: str, target: str):
    """Confirm the reviewed (possibly edited) result so the next step can use it."""
    wf = _wf()
    wf[source] = st.session_state.get(_WF_WIDGETS[source], wf[source])
    wf[target] = wf[source]
    wf["reports_downloaded"] = False
    _wf_save()


def _wf_mark_downloaded():
    _wf()["reports_downloaded"] = True
    _wf_save()


def _wf_clear_downstream(names):
    for n in names:
        _wf_set(n, "", save=False)


def _file_id(f):
    return getattr(f, "file_id", None) or f"{getattr(f, 'name', '')}:{getattr(f, 'size', '')}"


def _load_sample_callback(text: str):
    wf = _wf()
    _wf_set("meeting_source", text, save=False)
    wf["meeting_source_name"] = "Sample meeting transcript"
    _wf_set("meeting_report", "", save=False)
    wf["meeting_confirmed"] = wf["tasks_confirmed"] = ""
    _wf_clear_downstream(["tasks_generated", "tasks_review", "effort_report", "risk_report"])
    # An uploaded file may still sit in the uploader; do not let it overwrite the sample.
    f = st.session_state.get("wf_meeting_file")
    st.session_state["wf_last_file_id"] = _file_id(f) if f else None
    _wf_save()


def _clear_project_workflow():
    """Reset workflow state in a Streamlit callback before widgets are rebuilt."""
    wf = _wf()
    for k, v in _WF_DEFAULTS.items():
        if k != "prepared_by":  # the name of the person using the app is not project data
            wf[k] = v
    for name, key in _WF_WIDGETS.items():
        if name != "prepared_by":
            st.session_state[key] = ""
    f = st.session_state.get("wf_meeting_file")
    st.session_state["wf_last_file_id"] = _file_id(f) if f else None
    _wf_save()


def _wf_progress(wf: dict):
    """(step1_done, step2_done, step3_done, step4_done) from the real workflow state."""
    s1 = bool(wf["meeting_confirmed"].strip()) and wf["meeting_confirmed"].strip() == wf["meeting_report"].strip()
    s2 = bool(wf["tasks_confirmed"].strip()) and wf["tasks_confirmed"].strip() == wf["tasks_review"].strip()
    s3 = bool(wf["effort_report"].strip())
    s4 = bool(wf["reports_downloaded"])
    return s1, s2, s3, s4


def _render_progress(wf: dict):
    ac = st.session_state.accent_color
    names = ["Meeting Analysis", "Task & Project Planner", "Effort Estimation", "Reports"]
    done = _wf_progress(wf)
    current = next((i for i, d in enumerate(done) if not d), -1)
    boxes = []
    for i, name in enumerate(names):
        if done[i]:
            state, text = "done", "Completed"
            badge, border, bg, col = "✓", "#2e9e5b", "#2e9e5b14", "#2e9e5b"
        elif i == current:
            state, text = "current", "In progress"
            badge, border, bg, col = str(i + 1), ac, f"{ac}1a", ac
        else:
            state, text = "pending", "Not started"
            badge, border, bg, col = str(i + 1), "#d9deea", "transparent", "#8892a4"
        weight = "2px" if state == "current" else "1px"
        boxes.append(
            f'<div class="wf-step wf-{state}" style="flex:1;min-width:150px;display:flex;gap:10px;align-items:center;'
            f'padding:10px 14px;border:{weight} solid {border};background:{bg};border-radius:10px">'
            f'<div style="width:28px;height:28px;border-radius:50%;background:{col};color:#fff;'
            f'display:flex;align-items:center;justify-content:center;font-weight:600;flex:none">{badge}</div>'
            f'<div style="line-height:1.25"><b>{name}</b><br><small style="color:{col}">{text}</small></div></div>'
        )
    st.markdown(
        '<div class="wf-progress" style="display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 18px 0">'
        + "".join(boxes) + "</div>", unsafe_allow_html=True)


def _step_header(title: str, button_label: str | None = None, button_key: str | None = None) -> bool:
    """Section title with an optional primary action button on the same row."""
    left, right = st.columns([3, 1], vertical_alignment="center")
    left.markdown(f"#### {title}")
    if button_label:
        return right.button(button_label, key=button_key, type="primary", use_container_width=True)
    return False


def render_project_workspace():
    st.title("Project Workspace")
    st.caption("A guided workflow to turn meeting notes into reviewed tasks, effort estimates and a risk assessment.")

    wf = _wf()
    # The saved workflow state is the single source of truth. The text areas are views of it
    # (edits are synced back by on_change before the script reruns), so refresh them here;
    # this also rebuilds boxes whose widget state was dropped after visiting another page
    # or logging back in.
    for name, key in _WF_WIDGETS.items():
        st.session_state[key] = wf[name]
    _render_progress(wf)

    sample_path = Path(__file__).parent / "sample_data" / "sample_meeting_15min.txt"
    sample_text = sample_path.read_text(encoding="utf-8-sig") if sample_path.exists() else "Sample transcript file not found."

    # ── 01 – Meeting Analysis ────────────────────────────
    with st.container(border=True):
        _step_header("01 – Meeting Analysis")
        st.write("Either try the application with the provided sample meeting, or upload your own "
                 "transcript/notes. The confirmed analysis becomes the source for the next step.")
        c_sample, c_or, c_upload, c_dl, _ = st.columns([1.45, 0.3, 1.45, 1.35, 1.2], vertical_alignment="center")
        with c_sample:
            st.button("✨ Try with sample data", key="wf_load_sample", use_container_width=True,
                      on_click=_load_sample_callback, args=(sample_text,))
        c_or.markdown("<div style='text-align:center;color:#8892a4'>or</div>", unsafe_allow_html=True)
        with c_upload:
            with st.popover("📎 Upload your file", use_container_width=True):
                meeting_file = st.file_uploader("Meeting notes (.txt or .docx)", type=["txt", "docx"],
                                                key="wf_meeting_file")
        with c_dl:
            st.download_button("⬇ Download sample", data=sample_text, file_name="sample_meeting_15min.txt",
                               mime="text/plain", key="wf_download_sample", use_container_width=True)

        if meeting_file is not None and st.session_state.get("wf_last_file_id") != _file_id(meeting_file):
            # Only react to a newly uploaded file, so later edits in the text box are never overwritten.
            st.session_state["wf_last_file_id"] = _file_id(meeting_file)
            try:
                if is_demo_mode() and getattr(meeting_file, "size", 0) > 5 * 1024 * 1024:
                    raise ValueError("The demo accepts meeting documents up to 5 MB.")
                meeting_text = read_uploaded_file(meeting_file)
                if is_demo_mode() and len(meeting_text) > 40000:
                    raise ValueError("The demo accepts up to 40,000 characters per meeting document.")
                _wf_set("meeting_source", meeting_text, save=False)
                wf["meeting_source_name"] = meeting_file.name
                _wf_save()
            except Exception as exc:
                st.error(f"Could not read the file: {exc}")
        if wf["meeting_source_name"]:
            st.caption(f"Loaded: {wf['meeting_source_name']}")

        st.text_area("Meeting input text — inspect or edit before analysis", key="wf_meeting_source",
                     height=240, on_change=_wf_edit, args=("meeting_source",))
        if st.button("Analyse meeting", key="wf_analyse_meeting", type="primary"):
            if not wf["meeting_source"].strip():
                st.warning("Load the sample data or upload meeting notes first.")
            elif is_demo_mode() and len(wf["meeting_source"]) > 40000:
                st.error("The demo accepts up to 40,000 characters per meeting document.")
            elif _demo_ai_guard():
                with st.spinner("Analysing meeting notes..."):
                    try:
                        report = summarize_meeting(wf["meeting_source"], model_name=st.session_state.model_name)
                        _demo_ai_record_call()
                        _wf_set("meeting_report", report, save=False)
                        wf["meeting_confirmed"] = wf["tasks_confirmed"] = ""
                        _wf_clear_downstream(["tasks_generated", "tasks_review", "effort_report", "risk_report"])
                        _wf_save()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Meeting analysis failed: {exc}")
        if wf["meeting_report"]:
            st.text_area("Meeting analysis — review and edit before confirming", key="wf_meeting_report",
                         height=320, on_change=_wf_edit, args=("meeting_report",))
            b_dl, b_ok, _ = st.columns([1, 1, 3])
            b_dl.download_button("⬇ Download", data=st.session_state.get("wf_meeting_report", wf["meeting_report"]),
                                 file_name="meeting_analysis.txt", mime="text/plain",
                                 key="wf_download_meeting_report", use_container_width=True)
            b_ok.button("✔ Confirm", key="wf_confirm_meeting", type="primary", use_container_width=True,
                        on_click=_wf_confirm, args=("meeting_report", "meeting_confirmed"))
            if wf["meeting_confirmed"].strip() and wf["meeting_confirmed"].strip() == wf["meeting_report"].strip():
                st.success("Meeting analysis confirmed. It will be used in Step 02.")
            elif wf["meeting_confirmed"].strip():
                st.warning("You changed the report after confirming it. Click Confirm again to pass the changes on.")
            else:
                st.info("Review and edit the analysis, then click Confirm to continue to Step 02.")

    # ── 02 – Task & Project Planner ──────────────────────
    with st.container(border=True):
        gen_tasks = _step_header("02 – Task & Project Planner", "Generate Tasks", "wf_generate_tasks")
        st.write("Tasks are generated from the confirmed meeting analysis. Review and edit them before estimating effort.")
        if gen_tasks:
            if not wf["meeting_confirmed"].strip():
                st.warning("Confirm the Meeting Analysis (Step 01) first.")
            elif _demo_ai_guard():
                with st.spinner("Extracting project tasks..."):
                    try:
                        tasks = extract_tasks(wf["meeting_confirmed"], st.session_state.model_name)
                        _demo_ai_record_call()
                        _wf_set("tasks_generated", tasks, save=False)
                        _wf_set("tasks_review", tasks, save=False)
                        wf["tasks_confirmed"] = ""
                        _wf_clear_downstream(["effort_report", "risk_report"])
                        _wf_save()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Task generation failed: {exc}")
        if wf["tasks_generated"]:
            st.text_area("Generated tasks — edit and approve", key="wf_tasks_review", height=340,
                         on_change=_wf_edit, args=("tasks_review",))
            b_dl, b_ok, _ = st.columns([1.3, 1.3, 2.4])
            b_dl.download_button("⬇ Download reviewed tasks", data=st.session_state.get("wf_tasks_review", wf["tasks_review"]),
                                 file_name="reviewed_tasks.txt", mime="text/plain", key="wf_download_tasks",
                                 use_container_width=True)
            b_ok.button("Approve reviewed tasks", key="wf_approve_tasks", use_container_width=True,
                        on_click=_wf_confirm, args=("tasks_review", "tasks_confirmed"))
            if wf["tasks_confirmed"].strip() and wf["tasks_confirmed"].strip() == wf["tasks_review"].strip():
                st.success("Tasks approved. You can continue to Effort Estimation.")
            elif wf["tasks_confirmed"].strip():
                st.warning("You changed the tasks after approving them. Approve again to pass the changes on.")

    # ── 03 – Effort Estimation ───────────────────────────
    with st.container(border=True):
        gen_effort = _step_header("03 – Effort Estimation", "Generate Estimation", "wf_estimate_effort")
        st.write("Effort estimation and risk analysis use your approved tasks.")
        if gen_effort:
            if not wf["tasks_confirmed"].strip():
                st.warning("Generate and approve the tasks (Step 02) first.")
            elif _demo_ai_guard():
                with st.spinner("Estimating effort..."):
                    try:
                        _wf_set("effort_report", estimate_effort(wf["tasks_confirmed"], st.session_state.model_name))
                        _demo_ai_record_call()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Effort estimation failed: {exc}")
        if wf["effort_report"]:
            st.text_area("Effort estimate — review and edit", key="wf_effort_report", height=300,
                         on_change=_wf_edit, args=("effort_report",))
            st.download_button("⬇ Download effort estimate", data=st.session_state.get("wf_effort_report", wf["effort_report"]),
                               file_name="effort_estimation.txt", mime="text/plain", key="wf_download_effort")

        if st.button("Analyse project risks", key="wf_analyse_risks"):
            if not wf["tasks_confirmed"].strip():
                st.warning("Generate and approve the tasks (Step 02) first.")
            elif _demo_ai_guard():
                risk_input = "\n\n".join(x for x in [wf["meeting_confirmed"], wf["tasks_confirmed"]] if x.strip())
                with st.spinner("Analysing project risks..."):
                    try:
                        _wf_set("risk_report", analyze_risk(risk_input, model_name=st.session_state.model_name))
                        _demo_ai_record_call()
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Risk analysis failed: {exc}")
        if wf["risk_report"]:
            st.text_area("Risk register — review and edit", key="wf_risk_report", height=300,
                         on_change=_wf_edit, args=("risk_report",))
            st.download_button("⬇ Download risk analysis", data=st.session_state.get("wf_risk_report", wf["risk_report"]),
                               file_name="risk_analysis.txt", mime="text/plain", key="wf_download_risks")

    # ── 04 – Reports ─────────────────────────────────────
    with st.container(border=True):
        prepare = _step_header("04 – Reports", "Prepare Report", "wf_prepare_report")
        ready = any(wf[k].strip() for k in ["meeting_report", "tasks_review", "effort_report", "risk_report"])
        st.write("Prepare the report, review and edit its full content, then confirm it to download the PDF. "
                 "The Excel workbook can be downloaded at any time.")
        st.text_input("Prepared by (optional — shown on the first page of the report)", key="wf_prepared_by",
                      placeholder="Your name", on_change=_wf_edit, args=("prepared_by",))
        if prepare:
            if not ready:
                st.warning("Complete at least one workflow step first.")
            else:
                _wf_set("report_draft", _build_report_draft(), save=False)
                wf["report_confirmed"] = ""
                wf["report_sources"] = _report_sources(wf)
                _wf_save()
                st.rerun()

        if ready:
            st.download_button("Download project report (Excel)", data=_workflow_excel(),
                               file_name="AI_PM_Project_Report.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                               on_click=_wf_mark_downloaded, key="wf_dl_xlsx")

        if wf["report_draft"]:
            if wf["report_sources"] != _report_sources(wf):
                st.warning("The workflow results changed after this report was prepared. Click Prepare Report to "
                           "rebuild it (manual edits made below will be replaced).")
            tab_edit, tab_preview = st.tabs(["Edit report", "Preview"])
            with tab_edit:
                st.text_area("Report content — this is exactly what the PDF will contain", key="wf_report_draft",
                             height=520, on_change=_wf_edit, args=("report_draft",))
                st.caption("Formatting: `## Section`, `### Subsection`, `- bullet`, `**bold**`, and tables written as "
                           "`| col | col |` rows.")
            with tab_preview:
                st.markdown(st.session_state.get("wf_report_draft", wf["report_draft"]))
            st.button("✔ Confirm report", key="wf_confirm_report", type="primary",
                      on_click=_wf_confirm, args=("report_draft", "report_confirmed"))
            if wf["report_confirmed"].strip() and wf["report_confirmed"].strip() == wf["report_draft"].strip():
                st.success("Report confirmed. You can now download the PDF.")
                st.download_button("⬇ Download report (PDF)", data=build_pdf(wf["report_confirmed"]),
                                   file_name="AI_PM_Project_Report.pdf", mime="application/pdf",
                                   on_click=_wf_mark_downloaded, key="wf_dl_pdf")
            elif wf["report_confirmed"].strip():
                st.warning("You changed the report after confirming it. Click Confirm report again to download the PDF.")
            else:
                st.info("Review and edit the report, then click Confirm report to enable the PDF download.")

    st.button(
        "Start a new project / clear workflow",
        key="wf_reset",
        on_click=_clear_project_workflow,
    )


def main_app():
    render_sidebar()
    inject_css()
    if st.session_state.get("show_data_agent", False):
        render_data_agent()
        return
    render_project_workspace()


if st.session_state.user is None:
    auth_screen()
else:
    main_app()

def _demo_ai_guard() -> bool:
    """Limit demo AI generations reasonably per user session."""
    if not is_demo_mode():
        return True

    now = datetime.now().timestamp()
    window = st.session_state.setdefault("demo_ai_calls", [])
    window = [timestamp for timestamp in window if now - timestamp < 15 * 60]
    st.session_state["demo_ai_calls"] = window
    if len(window) >= 12:
        st.warning("Demo limit reached: please wait 15 minutes before generating another AI result. The Groq Free plan is not being upgraded or charged.")
        return False
    return True


def _demo_ai_record_call():
    if is_demo_mode():
        window = st.session_state.setdefault("demo_ai_calls", [])
        window.append(datetime.now().timestamp())
        st.session_state["demo_ai_calls"] = window
