from __future__ import annotations

import base64
import os
import uuid
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from src import llm_client
from src.chatbot import generate_answer_stream

load_dotenv()


def _logo_data_url(filename: str) -> str:
    path = Path(__file__).parent / filename
    if path.exists():
        return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()
    return ""

LOGO_RED_B64 = _logo_data_url("odtu_emblem.png")
LOGO_WHITE_B64 = _logo_data_url("odtu_emblem_white.png")


# ──────────────────────────────────────────────
# CSS
# ──────────────────────────────────────────────

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

/* ─── Global ─── */
.stApp { font-family: 'Inter', sans-serif; background: #f8f9fa; }

/* ─── Streamlit chrome gizle ─── */
.stDeployButton { display: none !important; }
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }

/* ─── Sidebar toggle (kapalıyken) ─── */
[data-testid="stSidebarCollapsedControl"] {
    display: flex !important; visibility: visible !important;
    opacity: 1 !important; z-index: 999999 !important;
}
[data-testid="stSidebarCollapsedControl"] button {
    background: #cc0000 !important;
    border: 1px solid rgba(255,255,255,0.3) !important;
    border-radius: 0.5rem !important; color: #ffffff !important;
    cursor: pointer !important; box-shadow: 0 2px 8px rgba(204,0,0,0.4) !important;
    opacity: 1 !important;
}
[data-testid="stSidebarCollapsedControl"] button span { color: #ffffff !important; font-size: 1.1rem !important; }
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg * {
    fill: #ffffff !important; stroke: #ffffff !important; color: #ffffff !important;
}

/* ─── Sidebar collapse butonu (açıkken) ─── */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapseButton"] button,
section[data-testid="stSidebar"] > div:first-child > div > button {
    opacity: 1 !important; visibility: visible !important;
    pointer-events: auto !important; transition: none !important;
}
[data-testid="stSidebarCollapseButton"] button { color: #ffffff !important; }
[data-testid="stSidebarCollapseButton"] button span { color: #ffffff !important; }
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarCollapseButton"] button svg * {
    fill: #ffffff !important; stroke: #ffffff !important; opacity: 1 !important;
}

/* ─── Sohbet balonları: koyu modda bile okunur kalsın ─── */
[data-testid="stChatMessage"] { background: #ffffff; border: 1px solid #eef0f2; border-radius: 0.75rem; }
[data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li,
[data-testid="stChatMessage"] strong,
[data-testid="stChatMessage"] h1, [data-testid="stChatMessage"] h2,
[data-testid="stChatMessage"] h3, [data-testid="stChatMessage"] h4,
[data-testid="stChatMessage"] td, [data-testid="stChatMessage"] th { color: #1f2937; }
[data-testid="stChatInput"] textarea { color: #1f2937 !important; }

/* ─── Ana alan üst kırmızı şerit ─── */
.stMainBlockContainer { border-top: 3px solid #cc0000; }

/* ─── Hero ─── */
.hero-container { text-align: center; padding: 2.5rem 1rem 2rem 1rem; }
.hero-icon { margin-bottom: 0.75rem; line-height: 1; }
.hero-title {
    font-size: 1.75rem; font-weight: 700;
    color: #cc0000; margin: 0; line-height: 1.3;
}
.hero-subtitle { font-size: 0.9rem; color: #6b7280; margin-top: 0.5rem; line-height: 1.6; }

/* ─── Dil seçici ─── */
.lang-btn {
    background: transparent; border: 1px solid #cc0000;
    border-radius: 0.4rem; color: #cc0000;
    font-size: 0.75rem; font-weight: 600;
    padding: 0.2rem 0.5rem; cursor: pointer;
    font-family: 'Inter', sans-serif;
}
.lang-btn-active { background: #cc0000; border-color: #cc0000; color: #ffffff; }

/* ─── Sidebar: kırmızı ─── */
section[data-testid="stSidebar"] { background: #cc0000 !important; }
section[data-testid="stSidebar"] * { color: #ffffff !important; }

section[data-testid="stSidebar"] .stButton > button {
    background: rgba(255,255,255,0.15) !important;
    border: 1px solid rgba(255,255,255,0.35) !important;
    color: #ffffff !important; border-radius: 0.5rem !important;
    font-weight: 500 !important; transition: all 0.2s ease !important;
    font-size: 0.85rem !important;
}
section[data-testid="stSidebar"] .stButton > button:hover {
    background: rgba(255,255,255,0.28) !important;
    border-color: rgba(255,255,255,0.6) !important; color: #ffffff !important;
}

/* ─── Sidebar selectbox ─── */
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] > div:first-child {
    background: rgba(255,255,255,0.15) !important;
    border: 1px solid rgba(255,255,255,0.35) !important; border-radius: 0.5rem !important;
}
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] span {
    color: #ffffff !important; font-weight: 500 !important;
}
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] svg { fill: rgba(255,255,255,0.8) !important; }
/* Streamlit ≥1.5x: selectbox react-aria combobox olarak çiziliyor */
section[data-testid="stSidebar"] .stSelectbox [role="group"] {
    background: rgba(255,255,255,0.15) !important;
    border: 1px solid rgba(255,255,255,0.35) !important; border-radius: 0.5rem !important;
}
section[data-testid="stSidebar"] .stSelectbox [role="group"] input {
    color: #ffffff !important; -webkit-text-fill-color: #ffffff !important; font-weight: 500 !important;
}
section[data-testid="stSidebar"] .stSelectbox input {
    background: transparent !important; color: #ffffff !important;
    caret-color: transparent !important; pointer-events: none !important;
}

/* ─── Selectbox dropdown popup ─── */
[data-baseweb="popover"] [data-baseweb="menu"],
[data-baseweb="popover"] ul {
    background: #ffffff !important; border: 1px solid #e5e7eb !important; border-radius: 0.5rem !important;
}
[data-baseweb="popover"] li[role="option"] { background: #ffffff !important; color: #374151 !important; font-size: 0.85rem !important; }
[data-baseweb="popover"] li[role="option"]:hover { background: #fef2f2 !important; color: #cc0000 !important; }
[data-baseweb="popover"] li[aria-selected="true"] { background: rgba(204,0,0,0.1) !important; color: #cc0000 !important; }

/* ─── Sidebar alert ─── */
section[data-testid="stSidebar"] .stAlert {
    background: rgba(255,255,255,0.15) !important;
    border: 1px solid rgba(255,255,255,0.35) !important; border-radius: 0.5rem !important;
}
section[data-testid="stSidebar"] .stAlert * { color: #ffffff !important; }

/* ─── Sidebar brand ─── */
.sidebar-brand { text-align: center; padding: 1.2rem 0 0.4rem 0; }
.sidebar-brand-icon { line-height: 1; }
.sidebar-brand-name { font-size: 1.05rem; font-weight: 700; color: #ffffff; margin: 0.4rem 0 0 0; }
.sidebar-brand-tag { font-size: 0.68rem; color: rgba(255,255,255,0.7); }

/* ─── Status ─── */
.status-pill {
    display: flex; align-items: center; gap: 0.4rem;
    padding: 0.4rem 0.7rem; border-radius: 0.5rem;
    font-size: 0.75rem; margin: 0.5rem 0;
    background: rgba(255,255,255,0.15); border: 1px solid rgba(255,255,255,0.3);
    color: #ffffff !important;
}
.status-dot {
    width: 6px; height: 6px; border-radius: 50%;
    background: #4ade80; display: inline-block; animation: blink 2s infinite;
}
@keyframes blink { 0%,100%{opacity:1} 50%{opacity:0.3} }

/* ─── Divider ─── */
.divider { border: none; height: 1px; background: rgba(255,255,255,0.2); margin: 0.75rem 0; }

/* ─── Chat geçmişi ─── */
.chat-item {
    padding: 0.5rem 0.7rem; border-radius: 0.5rem; font-size: 0.82rem;
    cursor: pointer; transition: background 0.15s ease; margin-bottom: 0.2rem;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    color: rgba(255,255,255,0.8) !important;
}
.chat-item:hover { background: rgba(255,255,255,0.15); }
.chat-item-active {
    background: rgba(255,255,255,0.22);
    color: #ffffff !important; border-left: 3px solid rgba(255,255,255,0.85);
}

/* ─── Kaynak kartı ─── */
.source-card {
    background: #fff5f5; border-left: 3px solid #cc0000;
    padding: 0.4rem 0.7rem; margin: 0.2rem 0;
    border-radius: 0 0.4rem 0.4rem 0; font-size: 0.78rem; color: #374151;
}

/* ─── Faz etiketi ─── */
.phase-tag {
    display: inline-block; padding: 0.12rem 0.5rem;
    border-radius: 1rem; font-size: 0.7rem; font-weight: 600;
    background: rgba(204,0,0,0.1); color: #cc0000; margin-top: 0.2rem;
}

/* ─── Compact header ─── */
.compact-header {
    text-align: center; padding: 0.4rem 0 0.8rem 0;
    font-size: 1rem; font-weight: 600; color: #cc0000;
    border-bottom: 1px solid #f0f0f0; margin-bottom: 0.5rem;
}
</style>
"""


# ──────────────────────────────────────────────
# Çeviriler
# ──────────────────────────────────────────────

TRANSLATIONS: dict[str, dict] = {
    "TR": {
        "hero_title": "ODTÜ Maden Mühendisliği Bölümü Staj Asistanı",
        "hero_subtitle": "Bölüm belgelerinden bilgi çeken ve kaynak gösteren yapay zeka asistanı",
        "sidebar_brand_name": "Maden Müh. Staj Asistanı",
        "sidebar_brand_tag": "Yapay Zeka · Vektör DB",
        "status_ready": "Sistem hazır",
        "settings_header": "⚙️ Ayarlar",
        "performance_label": "Performans Profili",
        "new_chat_btn": "➕ Yeni Sohbet",
        "conversations_header": "💬 Sohbetler",
        "clear_history_btn": "🗑️ Sohbet Geçmişini Temizle",
        "new_chat_title": "Yeni Sohbet",
        "searching": "Belgeler aranıyor...",
        "sources_expander": "📚 Kaynaklar",
        "chat_placeholder": "Sorunu yaz...",
        "example_hint": "💡 Örnek sorularla başlayabilirsin",
        "examples": [
            "Staj başvurusu için hangi belgeler gerekli?",
            "Rapor formatı nasıl olmalı?",
            "Zorunlu stajda yer altı stajına gidebilmek için gereklilikler nelerdir?",
            "Bir yaz döneminde iki adet zorunlu staj yapmak mümkün müdür? Mümkünse hangi koşullar sağlanmalı?",
        ],
        "phase_labels": {
            "basvuru": ("📝", "Başvuru"),
            "staj_sureci": ("🏢", "Staj Süreci"),
            "rapor": ("📄", "Rapor"),
        },
        "err_no_db": "⚠️ Vektör veritabanı bulunamadı. Lütfen veri yükleme işlemini çalıştır.",
        "err_auth": "⚠️ API anahtarı eksik veya geçersiz. `.env` dosyasındaki anahtarı (ör. `GROQ_API_KEY`) kontrol et.",
        "err_conn": "⚠️ Yapay zeka servisine bağlanılamadı. İnternet bağlantısını (veya yerel Ollama'yı) kontrol et.",
        "err_rate": "⏱️ API limit aşıldı. Bir süre bekleyip tekrar dene.",
        "err_general": "❌ Beklenmeyen bir hata oluştu.",
        "err_detail": "Detay",
        "no_answer": "Bir yanıt üretilemedi.",
        "compact_header": "ODTÜ Maden Müh. · Staj Asistanı",
    },
    "EN": {
        "hero_title": "METU Mining Engineering Dept. Internship Assistant",
        "hero_subtitle": "AI assistant that retrieves information from department documents and shows sources",
        "sidebar_brand_name": "Mining Eng. Internship Asst.",
        "sidebar_brand_tag": "AI · Vector DB",
        "status_ready": "System ready",
        "settings_header": "⚙️ Settings",
        "performance_label": "Performance Profile",
        "new_chat_btn": "➕ New Chat",
        "conversations_header": "💬 Conversations",
        "clear_history_btn": "🗑️ Clear Chat History",
        "new_chat_title": "New Chat",
        "searching": "Searching documents...",
        "sources_expander": "📚 Sources",
        "chat_placeholder": "Type your question...",
        "example_hint": "💡 Start with example questions",
        "examples": [
            "What documents are required for internship application?",
            "What should the report format be?",
            "What are the requirements for underground internship?",
            "Is it possible to do two internships in one summer? If so, what conditions must be met?",
        ],
        "phase_labels": {
            "basvuru": ("📝", "Application"),
            "staj_sureci": ("🏢", "Internship"),
            "rapor": ("📄", "Report"),
        },
        "err_no_db": "⚠️ Vector database not found. Please run the data ingestion process.",
        "err_auth": "⚠️ API key missing or invalid. Check the key (e.g. `GROQ_API_KEY`) in `.env`.",
        "err_conn": "⚠️ Could not reach the AI service. Check your internet connection (or local Ollama).",
        "err_rate": "⏱️ API rate limit exceeded. Wait a moment and try again.",
        "err_general": "❌ An unexpected error occurred.",
        "err_detail": "Detail",
        "no_answer": "Could not generate a response.",
        "compact_header": "METU Mining Eng. · Internship Assistant",
    },
}


def t(key: str) -> object:
    lang = st.session_state.get("language", "TR")
    return TRANSLATIONS[lang][key]


# ──────────────────────────────────────────────
# Model profilleri (sağlayıcıya göre)
# ──────────────────────────────────────────────

# (TR etiket, EN etiket, model, top_k). Groq ücretsiz katmanında dakikalık token
# sınırı düşük olduğu için kaynak sayısı Claude profillerine göre az tutulur.
MODEL_PRESETS: dict[str, list[tuple[str, str, str, int]]] = {
    "groq": [
        ("Akıllı (GPT-OSS 120B - 8 Kaynak)", "Smart (GPT-OSS 120B - 8 Sources)", "openai/gpt-oss-120b", 8),
        ("Dengeli (Llama 3.3 70B - 8 Kaynak)", "Balanced (Llama 3.3 70B - 8 Sources)", "llama-3.3-70b-versatile", 8),
        ("Hızlı (Llama 3.1 8B - 5 Kaynak)", "Fast (Llama 3.1 8B - 5 Sources)", "llama-3.1-8b-instant", 5),
    ],
    "anthropic": [
        ("Akıllı (Opus 4.7 - 15 Kaynak)", "Smart (Opus 4.7 - 15 Sources)", "claude-opus-4-7", 15),
        ("Dengeli (Sonnet 4.6 - 10 Kaynak)", "Balanced (Sonnet 4.6 - 10 Sources)", "claude-sonnet-4-6", 10),
        ("Hızlı (Haiku 4.5 - 5 Kaynak)", "Fast (Haiku 4.5 - 5 Sources)", "claude-haiku-4-5-20251001", 5),
    ],
}


def get_model_presets() -> dict[str, dict]:
    provider = llm_client.get_provider()
    lang_index = 0 if st.session_state.get("language", "TR") == "TR" else 1
    presets = MODEL_PRESETS.get(provider)
    if presets is None:
        # Ollama: tek yerel model, .env'den okunur
        model = llm_client.default_model()
        presets = [(f"Yerel ({model} - 5 Kaynak)", f"Local ({model} - 5 Sources)", model, 5)]
    return {p[lang_index]: {"model": p[2], "top_k": p[3]} for p in presets}


# ──────────────────────────────────────────────
# Session / Sohbet Yönetimi
# ──────────────────────────────────────────────

def init_session_state() -> None:
    if "language" not in st.session_state:
        st.session_state.language = "TR"
    if "conversations" not in st.session_state:
        st.session_state.conversations = []
    if "active_conv_id" not in st.session_state:
        _create_conversation()
    if "current_model" not in st.session_state:
        st.session_state.current_model = llm_client.default_model()
    if "current_top_k" not in st.session_state:
        st.session_state.current_top_k = 8


def _create_conversation() -> str:
    conv_id = uuid.uuid4().hex[:8]
    st.session_state.conversations.insert(0, {
        "id": conv_id,
        "title": t("new_chat_title"),
        "messages": [],
    })
    st.session_state.active_conv_id = conv_id
    return conv_id


def get_active_conv() -> dict | None:
    cid = st.session_state.get("active_conv_id")
    for c in st.session_state.conversations:
        if c["id"] == cid:
            return c
    return None


def get_active_messages() -> list[dict]:
    conv = get_active_conv()
    return conv["messages"] if conv else []


def update_conv_title(conv: dict) -> None:
    new_chat_title = t("new_chat_title")
    if conv["title"] != new_chat_title:
        return
    for msg in conv["messages"]:
        if msg.get("role") == "user":
            text = msg["content"].strip()
            conv["title"] = text[:25] + ("…" if len(text) > 25 else "")
            return


# ──────────────────────────────────────────────
# Dil seçici
# ──────────────────────────────────────────────

def render_language_toggle() -> None:
    lang = st.session_state.get("language", "TR")
    _, col = st.columns([9, 1])
    with col:
        label = "EN" if lang == "TR" else "TR"
        if st.button(f"🌐 {label}", key="lang_toggle", help="Switch language / Dil değiştir"):
            st.session_state.language = label
            st.rerun()


# ──────────────────────────────────────────────
# Yardımcı render
# ──────────────────────────────────────────────

def build_chat_history_for_model() -> list[dict]:
    history: list[dict] = []
    for msg in get_active_messages():
        role = msg.get("role")
        content = msg.get("content")
        if role in {"user", "assistant"} and content:
            history.append({"role": role, "content": content})
    return history


def render_phase_tag(phase: str | None) -> None:
    if not phase:
        return
    phase_labels: dict = t("phase_labels")  # type: ignore[assignment]
    cfg = phase_labels.get(phase)
    if cfg:
        st.markdown(
            f'<span class="phase-tag">{cfg[0]} {cfg[1]}</span>',
            unsafe_allow_html=True,
        )


def render_sources(sources: list[dict]) -> None:
    if not sources:
        return
    phase_labels: dict = t("phase_labels")  # type: ignore[assignment]
    with st.expander(str(t("sources_expander")), expanded=False):
        for s in sources:
            name = s.get("source_file", "?")
            page = s.get("page_number", "?")
            phase_cfg = phase_labels.get(s.get("phase", ""), ("📎", ""))
            st.markdown(
                f'<div class="source-card">'
                f'<strong>{phase_cfg[0]} {name}</strong> · Sayfa {page}'
                f'</div>',
                unsafe_allow_html=True,
            )


# ──────────────────────────────────────────────
# Chat geçmişi render
# ──────────────────────────────────────────────

def render_chat_history() -> None:
    for msg in get_active_messages():
        role = msg.get("role", "assistant")
        with st.chat_message(role):
            st.markdown(msg.get("content", ""))
            if role == "assistant":
                render_phase_tag(msg.get("resolved_phase"))
                render_sources(msg.get("sources", []))


# ──────────────────────────────────────────────
# Sidebar
# ──────────────────────────────────────────────

def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            f'<div class="sidebar-brand">'
            f'<div class="sidebar-brand-icon"><img src="{LOGO_WHITE_B64}" style="height:52px;" alt="ODTÜ"></div>'
            f'<div class="sidebar-brand-name">{t("sidebar_brand_name")}</div>'
            f'<div class="sidebar-brand-tag">{t("sidebar_brand_tag")}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            f'<div class="status-pill">'
            f'<span class="status-dot"></span> {t("status_ready")}'
            f'</div>',
            unsafe_allow_html=True,
        )

        st.markdown('<hr class="divider">', unsafe_allow_html=True)

        st.markdown(f"#### {t('settings_header')}")
        models = get_model_presets()

        selected_preset = st.selectbox(
            str(t("performance_label")),
            options=list(models.keys()),
            index=min(1, len(models) - 1),
            label_visibility="collapsed",
        )

        st.session_state.current_model = models[selected_preset]["model"]
        st.session_state.current_top_k = models[selected_preset]["top_k"]

        st.markdown('<hr class="divider">', unsafe_allow_html=True)

        if st.button(str(t("new_chat_btn")), use_container_width=True, key="btn_new_chat"):
            _create_conversation()
            st.rerun()

        st.markdown('<hr class="divider">', unsafe_allow_html=True)

        st.markdown(f"#### {t('conversations_header')}")

        active_id = st.session_state.get("active_conv_id")

        for conv in st.session_state.conversations:
            is_active = conv["id"] == active_id
            msg_count = len(conv["messages"])

            if msg_count == 0 and not is_active:
                continue

            icon = "💬" if is_active else "🗨️"
            button_label = f"{icon} {conv['title']}"

            if st.button(
                button_label,
                key=f"switch_{conv['id']}",
                use_container_width=True,
                type="primary" if is_active else "secondary",
            ):
                if not is_active:
                    st.session_state.active_conv_id = conv["id"]
                    st.rerun()

        st.markdown('<hr class="divider">', unsafe_allow_html=True)

        if st.button(str(t("clear_history_btn")), use_container_width=True, key="btn_clear_all"):
            st.session_state.conversations = []
            _create_conversation()
            st.rerun()


# ──────────────────────────────────────────────
# Kullanıcı mesajı
# ──────────────────────────────────────────────

def handle_user_prompt(prompt: str) -> None:
    conv = get_active_conv()
    if not conv:
        return

    conv["messages"].append({"role": "user", "content": prompt})
    update_conv_title(conv)

    with st.chat_message("user"):
        st.markdown(prompt)

    chat_history = build_chat_history_for_model()

    with st.chat_message("assistant"):
        model_name = st.session_state.current_model

        try:
            with st.spinner(str(t("searching"))):
                response = generate_answer_stream(
                    user_query=prompt,
                    phase=None,
                    chat_history=chat_history,
                    top_k=st.session_state.current_top_k,
                    model=model_name,
                )

            sources = response.get("sources", [])
            resolved_phase = response.get("resolved_phase")

            if response.get("stream") is None:
                answer = response.get("fallback_answer", str(t("no_answer")))
                st.markdown(answer)
            else:
                answer = st.write_stream(response["stream"])
                if not answer or not answer.strip():
                    answer = str(t("no_answer"))

            render_phase_tag(resolved_phase)
            render_sources(sources)

            conv["messages"].append({
                "role": "assistant",
                "content": answer,
                "sources": sources,
                "resolved_phase": resolved_phase,
            })

        except FileNotFoundError:
            err = str(t("err_no_db"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except llm_client.LLMAuthError:
            err = str(t("err_auth"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except llm_client.LLMConnectionError:
            err = str(t("err_conn"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except llm_client.LLMRateLimitError:
            err = str(t("err_rate"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except Exception as exc:
            err = str(t("err_general"))
            st.error(err)
            st.caption(f"{t('err_detail')}: {exc}")
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )


# ──────────────────────────────────────────────
# Karşılama ekranı
# ──────────────────────────────────────────────

def render_welcome() -> None:
    st.markdown(
        f'<div class="hero-container">'
        f'<div class="hero-icon"><img src="{LOGO_RED_B64}" style="height:110px;" alt="ODTÜ"></div>'
        f'<h1 class="hero-title">{t("hero_title")}</h1>'
        f'<p class="hero-subtitle">{t("hero_subtitle")}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<p style="text-align:center; color:#94a3b8; font-size:0.85rem;">'
        f'{t("example_hint")}</p>',
        unsafe_allow_html=True,
    )

    examples: list = t("examples")  # type: ignore[assignment]
    cols = st.columns(2)
    for i, q in enumerate(examples):
        with cols[i % 2]:
            if st.button(f"💬 {q}", key=f"ex_{i}", use_container_width=True):
                st.session_state.pending_example = q
                st.rerun()


# ──────────────────────────────────────────────
# Ana uygulama
# ──────────────────────────────────────────────

def password_gate() -> bool:
    """Şifre kapısı. True dönerse devam, False dönerse render eder ve durur."""
    expected = os.getenv("APP_PASSWORD", "").strip()
    if not expected:
        return True

    if st.session_state.get("auth_ok"):
        return True

    gate_css = """
        <style>
        [data-testid="stSidebar"] { display: none !important; }
        [data-testid="stSidebarCollapsedControl"] { display: none !important; }
        body { background: #f4f4f4 !important; }
        .gate-page { display: flex; flex-direction: column; align-items: center; padding-top: 3rem; }
        .gate-header {
            width: 100%; background: #cc0000; padding: 0.8rem 2rem;
            display: flex; align-items: center; gap: 1rem;
            position: fixed; top: 0; left: 0; z-index: 1000;
            box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        }
        .gate-header-title {
            color: #ffffff; font-size: 1rem; font-weight: 600;
            font-family: 'Inter', sans-serif; line-height: 1.2;
        }
        .gate-header-sub { color: rgba(255,255,255,0.8); font-size: 0.75rem; }
        .gate-wrap {
            max-width: 400px; width: 100%;
            margin: 5rem auto 1.5rem auto;
            padding: 2.5rem 2rem 1.5rem 2rem;
            background: #ffffff; border-radius: 0.75rem;
            box-shadow: 0 4px 24px rgba(0,0,0,0.1);
            text-align: center; border-top: 4px solid #cc0000;
        }
        .gate-logo { margin-bottom: 1.25rem; }
        .gate-title {
            font-size: 1.3rem; font-weight: 700; color: #1a1a1a;
            margin-bottom: 0.2rem; font-family: 'Inter', sans-serif;
        }
        .gate-sub { color: #6b7280; font-size: 0.85rem; line-height: 1.5; font-family: 'Inter', sans-serif; }
        .gate-accent {
            display: inline-block; height: 3px; width: 48px;
            background: #cc0000; border-radius: 2px; margin: 0.75rem 0 1rem 0;
        }
        </style>"""
    gate_html = f"""
        <div class="gate-header">
            <img src="{LOGO_WHITE_B64}" style="height:36px;" alt="ODTÜ">
            <div>
                <div class="gate-header-title">ODTÜ Maden Mühendisliği Bölümü</div>
                <div class="gate-header-sub">Orta Doğu Teknik Üniversitesi</div>
            </div>
        </div>
        <div class="gate-wrap">
            <div class="gate-logo"><img src="{LOGO_RED_B64}" style="height:80px;" alt="ODTÜ"></div>
            <div class="gate-title">ODTÜ Maden Mühendisliği</div>
            <div class="gate-accent"></div>
            <div class="gate-sub">Staj Asistanı &nbsp;·&nbsp; Yapay Zeka Destekli</div>
        </div>"""
    st.markdown(gate_css + gate_html, unsafe_allow_html=True)

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("login_form", clear_on_submit=False):
            pw = st.text_input(
                "Şifre",
                type="password",
                label_visibility="collapsed",
                placeholder="Şifre",
            )
            submitted = st.form_submit_button(
                "Giriş yap",
                use_container_width=True,
                type="primary",
            )
            if submitted:
                if pw == expected:
                    st.session_state["auth_ok"] = True
                    st.rerun()
                else:
                    st.error("Yanlış şifre.")

    return False


def main() -> None:
    st.set_page_config(
        page_title="ODTÜ Maden Müh. Staj Asistanı",
        page_icon="⛏️",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={},
    )

    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    if not password_gate():
        return

    init_session_state()

    render_language_toggle()
    render_sidebar()

    messages = get_active_messages()

    if not messages:
        render_welcome()
    else:
        st.markdown(
            f'<div class="compact-header">{t("compact_header")}</div>',
            unsafe_allow_html=True,
        )
        render_chat_history()

    pending_example = st.session_state.pop("pending_example", None)
    prompt = st.chat_input(str(t("chat_placeholder")), max_chars=2000)

    if pending_example:
        handle_user_prompt(pending_example)
    elif prompt:
        handle_user_prompt(prompt)


if __name__ == "__main__":
    main()
