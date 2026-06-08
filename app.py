from __future__ import annotations

import uuid

import anthropic
import streamlit as st

from src.chatbot import generate_answer_stream


# ──────────────────────────────────────────────
# CSS
# ──────────────────────────────────────────────

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

/* ─── Global ─── */
.stApp { font-family: 'Inter', sans-serif; }

/* ─── Streamlit chrome gizle ─── */
.stDeployButton { display: none !important; }
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }

/* ─── Sidebar toggle: her zaman görünür ─── */
[data-testid="stSidebarCollapsedControl"] {
    display: flex !important;
    visibility: visible !important;
    opacity: 1 !important;
    z-index: 999999 !important;
}
[data-testid="stSidebarCollapsedControl"] button {
    background: #1e293b !important;
    border: 1px solid #334155 !important;
    border-radius: 0.5rem !important;
    color: #ffffff !important;
    cursor: pointer !important;
    box-shadow: 0 2px 8px rgba(0,0,0,0.3) !important;
    opacity: 1 !important;
}
[data-testid="stSidebarCollapsedControl"] button span {
    color: #ffffff !important;
    font-size: 1.1rem !important;
}
[data-testid="stSidebarCollapsedControl"] button svg,
[data-testid="stSidebarCollapsedControl"] button svg * {
    fill: #ffffff !important;
    stroke: #ffffff !important;
    color: #ffffff !important;
}

/* Open state: sidebar collapse button — her zaman görünür */
[data-testid="stSidebarCollapseButton"],
[data-testid="stSidebarCollapseButton"] button,
section[data-testid="stSidebar"] > div:first-child > div > button {
    opacity: 1 !important;
    visibility: visible !important;
    pointer-events: auto !important;
    transition: none !important;
}
[data-testid="stSidebarCollapseButton"] button {
    color: #ffffff !important;
}
[data-testid="stSidebarCollapseButton"] button span {
    color: #ffffff !important;
}
[data-testid="stSidebarCollapseButton"] button svg,
[data-testid="stSidebarCollapseButton"] button svg * {
    fill: #ffffff !important;
    stroke: #ffffff !important;
    opacity: 1 !important;
}

/* ─── Hero ─── */
.hero-container {
    text-align: center;
    padding: 3rem 1rem 2rem 1rem;
}
.hero-icon { font-size: 3.5rem; margin-bottom: 0.5rem; }
.hero-title {
    font-size: 2rem; font-weight: 700;
    color: #1e293b; margin: 0;
}
.hero-subtitle {
    font-size: 0.95rem; color: #64748b;
    margin-top: 0.5rem; line-height: 1.6;
}

/* ─── Dil seçici ─── */
.lang-toggle {
    display: flex;
    justify-content: flex-end;
    gap: 0.3rem;
    padding: 0.4rem 0.2rem 0 0.2rem;
}
.lang-btn {
    background: transparent;
    border: 1px solid #334155;
    border-radius: 0.4rem;
    color: #64748b;
    font-size: 0.75rem;
    font-weight: 600;
    padding: 0.2rem 0.5rem;
    cursor: pointer;
    font-family: 'Inter', sans-serif;
}
.lang-btn-active {
    background: #4f46e5;
    border-color: #4f46e5;
    color: #ffffff;
}

/* ─── Sidebar ─── */
section[data-testid="stSidebar"] { background: #111827 !important; }
section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }

section[data-testid="stSidebar"] .stButton > button {
    background: #1e293b !important; border: 1px solid #334155 !important;
    color: #e2e8f0 !important; border-radius: 0.5rem !important;
    font-weight: 500 !important; transition: all 0.2s ease !important;
    font-size: 0.85rem !important;
}
section[data-testid="stSidebar"] .stButton > button:hover {
    background: #4f46e5 !important; border-color: #4f46e5 !important;
    color: #ffffff !important;
}

/* ─── Sidebar selectbox ─── */
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] > div:first-child {
    background: #1e293b !important;
    border: 1px solid #334155 !important;
    border-radius: 0.5rem !important;
}
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] span {
    color: #e2e8f0 !important;
    font-weight: 500 !important;
}
section[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] svg {
    fill: #94a3b8 !important;
}
section[data-testid="stSidebar"] .stSelectbox input {
    background: transparent !important;
    color: #e2e8f0 !important;
    caret-color: transparent !important;
    pointer-events: none !important;
}

/* ─── Selectbox dropdown popup ─── */
[data-baseweb="popover"] [data-baseweb="menu"],
[data-baseweb="popover"] ul {
    background: #1e293b !important;
    border: 1px solid #334155 !important;
    border-radius: 0.5rem !important;
}
[data-baseweb="popover"] li[role="option"] {
    background: #1e293b !important;
    color: #e2e8f0 !important;
    font-size: 0.85rem !important;
}
[data-baseweb="popover"] li[role="option"]:hover {
    background: #334155 !important;
    color: #ffffff !important;
}
[data-baseweb="popover"] li[aria-selected="true"] {
    background: rgba(79,70,229,0.25) !important;
    color: #a5b4fc !important;
}

/* ─── Sidebar uyarı kutusu ─── */
section[data-testid="stSidebar"] .stAlert {
    background: rgba(245,158,11,0.1) !important;
    border: 1px solid rgba(245,158,11,0.3) !important;
    border-radius: 0.5rem !important;
}
section[data-testid="stSidebar"] .stAlert * {
    color: #fbbf24 !important;
}

/* ─── Sidebar brand ─── */
.sidebar-brand {
    text-align: center; padding: 1rem 0 0.3rem 0;
}
.sidebar-brand-icon { font-size: 2.2rem; }
.sidebar-brand-name {
    font-size: 1.2rem; font-weight: 700;
    color: #f1f5f9; margin: 0.2rem 0 0 0;
}
.sidebar-brand-tag {
    font-size: 0.7rem; color: #64748b;
}

/* ─── Status ─── */
.status-pill {
    display: flex; align-items: center; gap: 0.4rem;
    padding: 0.45rem 0.7rem; border-radius: 0.5rem;
    font-size: 0.75rem; margin: 0.6rem 0;
    background: rgba(16,185,129,0.1);
    border: 1px solid rgba(16,185,129,0.2);
    color: #34d399 !important;
}
.status-dot {
    width: 6px; height: 6px; border-radius: 50%;
    background: #34d399; display: inline-block;
    animation: blink 2s infinite;
}
@keyframes blink { 0%,100%{opacity:1} 50%{opacity:0.3} }

/* ─── Divider ─── */
.divider {
    border: none; height: 1px;
    background: #1e293b; margin: 0.8rem 0;
}

/* ─── Chat history item ─── */
.chat-item {
    padding: 0.5rem 0.7rem;
    border-radius: 0.5rem;
    font-size: 0.82rem;
    cursor: pointer;
    transition: background 0.15s ease;
    margin-bottom: 0.2rem;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    color: #94a3b8 !important;
}
.chat-item:hover { background: #1e293b; }
.chat-item-active {
    background: #1e293b;
    color: #e2e8f0 !important;
    border-left: 2px solid #6366f1;
}

/* ─── Source card ─── */
.source-card {
    background: #f8fafc; border-left: 3px solid #4f46e5;
    padding: 0.4rem 0.7rem; margin: 0.2rem 0;
    border-radius: 0 0.4rem 0.4rem 0;
    font-size: 0.78rem; color: #334155;
}

/* ─── Phase tag ─── */
.phase-tag {
    display: inline-block; padding: 0.12rem 0.5rem;
    border-radius: 1rem; font-size: 0.7rem; font-weight: 600;
    background: rgba(79,70,229,0.1); color: #6366f1;
    margin-top: 0.2rem;
}

/* ─── Compact header ─── */
.compact-header {
    text-align: center; padding: 0.3rem 0;
    font-size: 1.05rem; font-weight: 600; color: #4f46e5;
}
</style>
"""


# ──────────────────────────────────────────────
# Çeviriler
# ──────────────────────────────────────────────

TRANSLATIONS: dict[str, dict] = {
    "TR": {
        "hero_title": "Üniversite Staj Asistanı",
        "hero_subtitle": "Staj belgelerinden bilgi çeken ve kaynak gösteren yapay zeka asistanı",
        "sidebar_brand_name": "Staj Asistanı",
        "sidebar_brand_tag": "Claude API · Vektör DB",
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
        "models": {
            "Akıllı (Opus 4.7 - 15 Kaynak)": {"model": "claude-opus-4-7", "top_k": 15},
            "Dengeli (Sonnet 4.6 - 10 Kaynak)": {"model": "claude-sonnet-4-6", "top_k": 10},
            "Hızlı (Haiku 4.5 - 5 Kaynak)": {"model": "claude-haiku-4-5-20251001", "top_k": 5},
        },
        "phase_labels": {
            "basvuru": ("📝", "Başvuru"),
            "staj_sureci": ("🏢", "Staj Süreci"),
            "rapor": ("📄", "Rapor"),
        },
        "err_no_db": "⚠️ Vektör veritabanı bulunamadı. Lütfen veri yükleme işlemini çalıştır.",
        "err_auth": "⚠️ Anthropic API anahtarı geçersiz. `.env` dosyasındaki `ANTHROPIC_API_KEY` değerini kontrol et.",
        "err_conn": "⚠️ Anthropic API'ye bağlanılamadı. İnternet bağlantısını kontrol et.",
        "err_rate": "⏱️ API limit aşıldı. Bir süre bekleyip tekrar dene.",
        "err_general": "❌ Beklenmeyen bir hata oluştu.",
        "err_detail": "Detay",
        "no_answer": "Bir yanıt üretilemedi.",
        "compact_header": "🎓 Staj Asistanı",
    },
    "EN": {
        "hero_title": "University Internship Assistant",
        "hero_subtitle": "AI assistant that retrieves information from internship documents and shows sources",
        "sidebar_brand_name": "Internship Assistant",
        "sidebar_brand_tag": "Claude API · Vector DB",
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
        "models": {
            "Smart (Opus 4.7 - 15 Sources)": {"model": "claude-opus-4-7", "top_k": 15},
            "Balanced (Sonnet 4.6 - 10 Sources)": {"model": "claude-sonnet-4-6", "top_k": 10},
            "Fast (Haiku 4.5 - 5 Sources)": {"model": "claude-haiku-4-5-20251001", "top_k": 5},
        },
        "phase_labels": {
            "basvuru": ("📝", "Application"),
            "staj_sureci": ("🏢", "Internship"),
            "rapor": ("📄", "Report"),
        },
        "err_no_db": "⚠️ Vector database not found. Please run the data ingestion process.",
        "err_auth": "⚠️ Invalid Anthropic API key. Check the `ANTHROPIC_API_KEY` value in `.env`.",
        "err_conn": "⚠️ Could not connect to Anthropic API. Check your internet connection.",
        "err_rate": "⏱️ API rate limit exceeded. Wait a moment and try again.",
        "err_general": "❌ An unexpected error occurred.",
        "err_detail": "Detail",
        "no_answer": "Could not generate a response.",
        "compact_header": "🎓 Internship Assistant",
    },
}


def t(key: str) -> object:
    lang = st.session_state.get("language", "TR")
    return TRANSLATIONS[lang][key]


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
        st.session_state.current_model = "claude-haiku-4-5-20251001"
    if "current_top_k" not in st.session_state:
        st.session_state.current_top_k = 5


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
            f'<div class="sidebar-brand-icon">🎓</div>'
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
        models: dict = t("models")  # type: ignore[assignment]

        selected_preset = st.selectbox(
            str(t("performance_label")),
            options=list(models.keys()),
            index=2,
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

        except anthropic.AuthenticationError:
            err = str(t("err_auth"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except anthropic.APIConnectionError:
            err = str(t("err_conn"))
            st.error(err)
            conv["messages"].append(
                {"role": "assistant", "content": err, "sources": [], "resolved_phase": None}
            )

        except anthropic.RateLimitError:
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
        f'<div class="hero-icon">🎓</div>'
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

def main() -> None:
    st.set_page_config(
        page_title="Staj Asistanı",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={},
    )

    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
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
