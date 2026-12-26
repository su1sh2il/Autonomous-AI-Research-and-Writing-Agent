from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, List, Iterator, Tuple

import pandas as pd
import streamlit as st
from docx import Document
from docx.shared import Inches

# ============================================================
# 1. IMPORT LANGGRAPH APP
# ============================================================

from backend import app


# ============================================================
# 2. PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "images"


# ============================================================
# 3. WORD (.DOCX) EXPORTER
# ============================================================

def build_docx_bytes(md_text: str, base_dir: Path) -> bytes:
    """
    Convert Markdown blog text + local images into an in-memory Word (.docx) file.
    """
    doc = Document()

    lines = md_text.splitlines()
    in_code_block = False
    code_lines = []

    img_pattern = re.compile(r"!\[(.*?)\]\((.*?)\)")

    for raw_line in lines:
        line = raw_line.rstrip()

        # Handle fenced code blocks ```
        if line.strip().startswith("```"):
            if in_code_block:
                p = doc.add_paragraph()
                run = p.add_run("\n".join(code_lines))
                run.font.name = "Consolas"
                code_lines = []
                in_code_block = False
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_lines.append(raw_line)
            continue

        stripped = line.strip()
        if not stripped:
            continue

        # Handle headings (#, ##, ###)
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            level = min(level, 4)
            heading_text = stripped.lstrip("#").strip()
            doc.add_heading(heading_text, level=level)
            continue

        # Handle Markdown images ![alt](images/file.png)
        img_match = img_pattern.search(stripped)
        if img_match:
            alt_text, rel_path = img_match.groups()
            img_path = base_dir / rel_path.strip()
            if img_path.exists():
                try:
                    doc.add_picture(str(img_path), width=Inches(5.8))
                except Exception as e:
                    doc.add_paragraph(
                        f"[Image could not be embedded: {rel_path} ({e})]"
                    )
            else:
                doc.add_paragraph(f"[Missing image: {rel_path}]")
            continue

        # Handle bullet points
        if stripped.startswith(("- ", "* ")):
            bullet_text = stripped[2:].strip()
            p = doc.add_paragraph(style="List Bullet")
            _add_formatted_runs(p, bullet_text)
            continue

        # Normal paragraph (handles **bold** and *italic*)
        p = doc.add_paragraph()
        _add_formatted_runs(p, stripped)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def _add_formatted_runs(paragraph, text: str):
    """Simple helper to render **bold** and *italic* inline Markdown."""
    tokens = re.split(r"(\*\*.*?\*\*|\*.*?\*)", text)
    for token in tokens:
        if not token:
            continue
        if token.startswith("**") and token.endswith("**") and len(token) > 4:
            run = paragraph.add_run(token[2:-2])
            run.bold = True
        elif token.startswith("*") and token.endswith("*") and len(token) > 2:
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        else:
            paragraph.add_run(token)


# ============================================================
# 4. HELPERS
# ============================================================

def safe_slug(title: str) -> str:
    s = title.strip().lower()
    s = re.sub(r"[^a-z0-9 _-]+", "", s)
    s = re.sub(r"\s+", "_", s).strip("_")
    return s or "blog"


def bundle_zip(
    md_text: str,
    md_filename: str,
    images_dir: Path
) -> bytes:

    buf = BytesIO()

    with zipfile.ZipFile(
        buf,
        "w",
        compression=zipfile.ZIP_DEFLATED
    ) as z:

        z.writestr(md_filename, md_text.encode("utf-8"))

        if images_dir.exists() and images_dir.is_dir():

            for p in images_dir.rglob("*"):

                if p.is_file():
                    z.write(
                        p,
                        arcname=str(Path("images") / p.relative_to(images_dir))
                    )

    return buf.getvalue()


def images_zip(images_dir: Path) -> Optional[bytes]:

    if not images_dir.exists() or not images_dir.is_dir():
        return None

    buf = BytesIO()

    with zipfile.ZipFile(
        buf,
        "w",
        compression=zipfile.ZIP_DEFLATED
    ) as z:

        for p in images_dir.rglob("*"):

            if p.is_file():
                z.write(
                    p,
                    arcname=str(p.relative_to(images_dir))
                )

    return buf.getvalue()


# ============================================================
# 5. LANGGRAPH STREAMING
# ============================================================

def try_stream(
    graph_app,
    inputs: Dict[str, Any]
) -> Iterator[Tuple[str, Any]]:
    """
    Run the LangGraph application exactly once.

    Uses values mode so every event contains the latest graph state.
    Does NOT call invoke() after streaming.
    """

    latest_state = {}

    for state in graph_app.stream(
        inputs,
        stream_mode="values"
    ):

        if isinstance(state, dict):
            latest_state = state

        yield ("values", state)

    if latest_state:
        yield ("final", latest_state)


# ============================================================
# 6. STATE HELPERS
# ============================================================

def extract_latest_state(
    current_state: Dict[str, Any],
    step_payload: Any
) -> Dict[str, Any]:

    if isinstance(step_payload, dict):
        current_state.update(step_payload)

    return current_state


def convert_to_dict(obj: Any) -> Any:

    if hasattr(obj, "model_dump"):
        return obj.model_dump()

    if isinstance(obj, dict):
        return obj

    return obj


# ============================================================
# 7. MARKDOWN IMAGE RENDERER
# ============================================================

_MD_IMG_RE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)]+)\)"
)

_CAPTION_LINE_RE = re.compile(
    r"^\*(?P<cap>.+)\*$"
)


def resolve_image_path(src: str) -> Path:

    src = src.strip()

    if src.startswith("images/"):
        return BASE_DIR / src

    return (BASE_DIR / src).resolve()


def render_markdown_with_local_images(md: str):

    matches = list(_MD_IMG_RE.finditer(md))

    if not matches:
        st.markdown(md, unsafe_allow_html=False)
        return

    parts = []
    last = 0

    for m in matches:

        before = md[last:m.start()]

        if before:
            parts.append(("md", before))

        alt = (m.group("alt") or "").strip()
        src = (m.group("src") or "").strip()

        parts.append(("img", f"{alt}|||{src}"))

        last = m.end()

    tail = md[last:]

    if tail:
        parts.append(("md", tail))

    i = 0

    while i < len(parts):

        kind, payload = parts[i]

        if kind == "md":

            if payload.strip():
                st.markdown(payload, unsafe_allow_html=False)

            i += 1
            continue

        alt, src = payload.split("|||", 1)

        caption = None

        if i + 1 < len(parts) and parts[i + 1][0] == "md":

            nxt = parts[i + 1][1].lstrip()

            if nxt.strip():

                first_line = nxt.splitlines()[0].strip()
                mcap = _CAPTION_LINE_RE.match(first_line)

                if mcap:

                    caption = mcap.group("cap").strip()

                    rest = "\n".join(
                        nxt.splitlines()[1:]
                    )

                    parts[i + 1] = ("md", rest)

        if src.startswith(("http://", "https://")):

            st.image(
                src,
                caption=caption or (alt or None),
                width="stretch"
            )

        else:

            img_path = resolve_image_path(src)

            if img_path.exists():

                st.image(
                    str(img_path),
                    caption=caption or (alt or None),
                    width="stretch"
                )

            else:

                st.warning(
                    f"Image not found: `{src}`"
                )

        i += 1


# ============================================================
# 8. PAST BLOG HELPERS
# ============================================================

def list_past_blogs() -> List[Path]:

    files = [
        p for p in BASE_DIR.glob("*.md")
        if p.is_file()
    ]

    files.sort(
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )

    return files


def read_md_file(p: Path) -> str:

    return p.read_text(
        encoding="utf-8",
        errors="replace"
    )


def extract_title_from_md(
    md: str,
    fallback: str
) -> str:

    for line in md.splitlines():

        if line.startswith("# "):

            title = line[2:].strip()

            return title or fallback

    return fallback


# ============================================================
# 9. STREAMLIT PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="LangGraph Blog Writer",
    page_icon="✍️",
    layout="wide"
)

st.title("✍️ Autonomous AI Blog Writing Agent")

st.caption(
    "Research, plan, write, and generate visual content using LangGraph."
)


# ============================================================
# 10. SESSION STATE
# ============================================================

if "last_out" not in st.session_state:
    st.session_state["last_out"] = None

if "loaded_file" not in st.session_state:
    st.session_state["loaded_file"] = None

if "logs" not in st.session_state:
    st.session_state["logs"] = []


# ============================================================
# 11. SIDEBAR
# ============================================================

with st.sidebar:

    st.header("Generate New Blog")

    topic = st.text_area(
        "Enter your blog topic",
        height=120,
        placeholder="e.g. LangGraph, RAG, Multi-Agent Systems..."
    )

    as_of = st.date_input(
        "As-of date",
        value=date.today()
    )

    run_btn = st.button(
        "🚀 Generate Blog",
        type="primary",
        width="stretch"
    )

    st.divider()

    st.subheader("📚 Past Blogs")

    past_files = list_past_blogs()

    if not past_files:

        st.caption("No saved blogs found.")

        selected_md_file = None

    else:

        options = []
        file_by_label = {}

        for p in past_files[:50]:

            try:

                md_text = read_md_file(p)

                title = extract_title_from_md(
                    md_text,
                    p.stem
                )

            except Exception:

                title = p.stem

            label = f"{title} · {p.name}"

            options.append(label)
            file_by_label[label] = p

        selected_label = st.radio(
            "Select a blog to load or delete",
            options=options,
            index=0,
            label_visibility="collapsed"
        )

        selected_md_file = file_by_label.get(
            selected_label
        )

        btn_col1, btn_col2 = st.columns(2)

        with btn_col1:
            if st.button(
                "📂 Load",
                width="stretch"
            ):

                if selected_md_file:

                    md_text = read_md_file(
                        selected_md_file
                    )

                    st.session_state["last_out"] = {
                        "plan": None,
                        "evidence": [],
                        "image_specs": [],
                        "final": md_text
                    }
                    st.session_state["loaded_file"] = selected_md_file.name

                    st.rerun()

        with btn_col2:
            if st.button(
                "🗑️ Delete",
                width="stretch"
            ):

                if selected_md_file and selected_md_file.exists():

                    try:
                        md_content = read_md_file(selected_md_file)

                        # Remove images referenced by this blog
                        for m in _MD_IMG_RE.finditer(md_content):
                            src = (m.group("src") or "").strip()
                            if not src.startswith(("http://", "https://")):
                                img_file = resolve_image_path(src)
                                if img_file.exists() and img_file.is_file():
                                    img_file.unlink()

                        selected_md_file.unlink()

                        if st.session_state.get("loaded_file") == selected_md_file.name:
                            st.session_state["last_out"] = None
                            st.session_state["loaded_file"] = None

                        st.success(f"Deleted {selected_md_file.name}")
                        st.rerun()

                    except Exception as e:
                        st.error(f"Could not delete blog: {e}")


# ============================================================
# 12. MAIN TABS
# ============================================================

tab_plan, tab_evidence, tab_preview, tab_images, tab_logs = st.tabs(
    [
        "🧩 Plan",
        "🔎 Evidence",
        "📝 Markdown Preview",
        "🖼️ Images",
        "🧾 Logs"
    ]
)


# ============================================================
# 13. GENERATE BLOG
# ============================================================

if run_btn:

    if not topic.strip():

        st.warning("Please enter a blog topic.")
        st.stop()

    # Clear previous run logs
    st.session_state["logs"] = []
    st.session_state["loaded_file"] = None

    inputs: Dict[str, Any] = {

        "topic": topic.strip(),

        "mode": "",
        "needs_research": False,
        "queries": [],

        "evidence": [],
        "plan": None,

        "as_of": as_of.isoformat(),
        "recency_days": 7,

        "sections": [],

        "merged_md": "",
        "md_with_placeholders": "",
        "image_specs": [],

        "final": ""
    }

    status = st.status(
        "Starting blog generation...",
        expanded=True
    )

    progress_area = st.empty()

    current_state: Dict[str, Any] = {}

    last_node = None

    try:

        for kind, payload in try_stream(app, inputs):

            if kind == "values":

                current_state = extract_latest_state(
                    current_state,
                    payload
                )

                status.write("⚙️ LangGraph is processing...")

                plan_obj = current_state.get("plan")
                plan_dict = convert_to_dict(plan_obj)

                if not isinstance(plan_dict, dict):
                    plan_dict = {}

                summary = {

                    "mode": current_state.get("mode"),

                    "needs_research": current_state.get(
                        "needs_research"
                    ),

                    "queries": (
                        current_state.get("queries", [])[:5]
                        if isinstance(
                            current_state.get("queries"),
                            list
                        )
                        else []
                    ),

                    "evidence_count": len(
                        current_state.get("evidence", []) or []
                    ),

                    "tasks": len(
                        plan_dict.get("tasks", []) or []
                    ),

                    "images": len(
                        current_state.get("image_specs", []) or []
                    ),

                    "sections_done": len(
                        current_state.get("sections", []) or []
                    )
                }

                progress_area.json(summary)

            elif kind == "final":

                out = payload

                st.session_state["last_out"] = out

                status.update(
                    label="✅ Blog generated successfully!",
                    state="complete",
                    expanded=False
                )

                st.session_state["logs"].append(
                    "Blog generation completed successfully."
                )

    except Exception as e:

        status.update(
            label="❌ Blog generation failed",
            state="error",
            expanded=True
        )

        st.error(
            f"An error occurred while generating the blog: {e}"
        )

        st.exception(e)

        st.stop()


# ============================================================
# 14. DISPLAY GENERATED BLOG
# ============================================================

out = st.session_state.get("last_out")

if out:

    # --------------------------------------------------------
    # PLAN TAB
    # --------------------------------------------------------

    with tab_plan:

        st.subheader("🧩 Blog Plan")

        plan_obj = out.get("plan")

        if not plan_obj:

            st.info("No plan information available.")

        else:

            plan_dict = convert_to_dict(plan_obj)

            if not isinstance(plan_dict, dict):

                st.info("Unable to display plan information.")

            else:

                st.write(
                    "**Title:**",
                    plan_dict.get("blog_title", "")
                )

                cols = st.columns(3)

                cols[0].write(
                    "**Audience:** "
                    + str(plan_dict.get("audience", ""))
                )

                cols[1].write(
                    "**Tone:** "
                    + str(plan_dict.get("tone", ""))
                )

                cols[2].write(
                    "**Blog kind:** "
                    + str(plan_dict.get("blog_kind", ""))
                )

                tasks = plan_dict.get("tasks", [])

                if tasks:

                    df = pd.DataFrame(
                        [
                            {
                                "id": t.get("id"),
                                "title": t.get("title"),
                                "target_words": t.get("target_words"),
                                "requires_research": t.get(
                                    "requires_research"
                                ),
                                "requires_citations": t.get(
                                    "requires_citations"
                                ),
                                "requires_code": t.get(
                                    "requires_code"
                                ),
                                "tags": ", ".join(
                                    t.get("tags") or []
                                )
                            }
                            for t in tasks
                        ]
                    )

                    if "id" in df.columns:
                        df = df.sort_values("id")

                    st.dataframe(
                        df,
                        width="stretch",
                        hide_index=True
                    )

                    with st.expander("View Task Details"):

                        st.json(tasks)


    # --------------------------------------------------------
    # EVIDENCE TAB
    # --------------------------------------------------------

    with tab_evidence:

        st.subheader("🔎 Research Evidence")

        evidence = out.get("evidence") or []

        if not evidence:

            st.info(
                "No research evidence returned. "
                "This may be a closed-book topic or Tavily may "
                "not have returned results."
            )

        else:

            rows = []

            for e in evidence:

                e = convert_to_dict(e)

                if not isinstance(e, dict):
                    continue

                rows.append(
                    {
                        "title": e.get("title"),
                        "published_at": e.get("published_at"),
                        "source": e.get("source"),
                        "url": e.get("url")
                    }
                )

            if rows:

                st.dataframe(
                    pd.DataFrame(rows),
                    width="stretch",
                    hide_index=True
                )


    # --------------------------------------------------------
    # MARKDOWN PREVIEW TAB
    # --------------------------------------------------------

    with tab_preview:

        st.subheader("📝 Generated Blog")

        final_md = out.get("final") or ""

        if not final_md:

            st.warning("No final Markdown content found.")

        else:

            render_markdown_with_local_images(final_md)

            plan_obj = out.get("plan")
            plan_dict = convert_to_dict(plan_obj)

            if isinstance(plan_dict, dict):

                blog_title = plan_dict.get(
                    "blog_title",
                    "blog"
                )

            else:

                blog_title = extract_title_from_md(
                    final_md,
                    "blog"
                )

            md_filename = (
                f"{safe_slug(blog_title)}.md"
            )
            docx_filename = (
                f"{safe_slug(blog_title)}.docx"
            )

            st.divider()

            col1, col2 = st.columns(2)

            with col1:

                st.download_button(
                    "⬇️ Download Markdown",
                    data=final_md.encode("utf-8"),
                    file_name=md_filename,
                    mime="text/markdown",
                    width="stretch"
                )

            with col2:

                docx_bytes = build_docx_bytes(
                    final_md,
                    BASE_DIR
                )

                st.download_button(
                    "📄 Download Blog + Images (.docx)",
                    data=docx_bytes,
                    file_name=docx_filename,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    width="stretch"
                )


    # --------------------------------------------------------
    # IMAGES TAB
    # --------------------------------------------------------

    with tab_images:

        st.subheader("🖼️ Generated Images")

        specs = out.get("image_specs") or []

        if specs:

            st.write("**Image Generation Plan:**")

            st.json(specs)

        if not IMAGES_DIR.exists():

            st.info("No images directory found.")

        else:

            files = [
                p for p in IMAGES_DIR.rglob("*")
                if p.is_file()
            ]

            if not files:

                st.info("No generated images found.")

            else:

                for p in sorted(files):

                    st.image(
                        str(p),
                        caption=p.name,
                        width="stretch"
                    )

                z = images_zip(IMAGES_DIR)

                if z:

                    st.download_button(
                        "⬇️ Download All Images",
                        data=z,
                        file_name="images.zip",
                        mime="application/zip"
                    )


    # --------------------------------------------------------
    # LOGS TAB
    # --------------------------------------------------------

    with tab_logs:

        st.subheader("🧾 Execution Logs")

        if not st.session_state["logs"]:

            st.info("No logs available yet.")

        else:

            st.text_area(
                "Event Log",
                value="\n\n".join(
                    st.session_state["logs"][-80:]
                ),
                height=520
            )


else:

    st.info(
        "👈 Enter a topic in the sidebar and click "
        "**Generate Blog** to start."
    )