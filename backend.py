from __future__ import annotations

import operator
import os
import re
import time
import base64
import threading

from datetime import date, timedelta
from pathlib import Path
from typing import TypedDict, List, Optional, Literal, Annotated
from urllib.parse import urlparse

import requests

from pydantic import BaseModel, Field

from langgraph.graph import StateGraph, START, END

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage

from dotenv import load_dotenv

load_dotenv(override=True)


# ============================================================
# 1. PROJECT PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
IMAGES_DIR = BASE_DIR / "images"

IMAGES_DIR.mkdir(parents=True, exist_ok=True)


# ============================================================
# 2. PYDANTIC SCHEMAS
# ============================================================

class Task(BaseModel):
    id: int
    title: str
    goal: str

    bullets: List[str] = Field(
        default_factory=list,
        min_length=3,
        max_length=5
    )

    target_words: int = 150

    tags: List[str] = Field(default_factory=list)

    requires_research: bool = False
    requires_citations: bool = False
    requires_code: bool = False


class Plan(BaseModel):
    blog_title: str
    audience: str
    tone: str

    blog_kind: Literal[
        "explainer",
        "tutorial",
        "news_roundup",
        "comparison",
        "system_design"
    ] = "explainer"

    constraints: List[str] = Field(default_factory=list)
    tasks: List[Task]


class EvidenceItem(BaseModel):
    title: str
    url: str

    published_at: Optional[str] = None
    snippet: Optional[str] = None
    source: Optional[str] = None


class RouterDecision(BaseModel):
    needs_research: bool

    mode: Literal[
        "closed_book",
        "hybrid",
        "open_book"
    ]

    reason: str

    queries: List[str] = Field(default_factory=list)
    max_results_per_query: int = 3


class ImageSpec(BaseModel):
    placeholder: str
    filename: str
    alt: str
    caption: str
    prompt: str

    size: Literal[
        "1024x1024",
        "1024x1536",
        "1536x1024"
    ] = "1024x1024"

    quality: Literal[
        "low",
        "medium",
        "high"
    ] = "medium"


class GlobalImagePlan(BaseModel):
    md_with_placeholders: str
    images: List[ImageSpec] = Field(default_factory=list)


class State(TypedDict):
    topic: str

    mode: str
    needs_research: bool
    queries: List[str]

    evidence: List[EvidenceItem]
    plan: Optional[Plan]

    as_of: str
    recency_days: int

    sections: Annotated[
        List[tuple[int, str]],
        operator.add
    ]

    merged_md: str
    md_with_placeholders: str

    image_specs: List[dict]

    final: str


# ============================================================
# 3. GROQ CONFIGURATION (WORKING VERSION)
# ============================================================

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0.2,
    max_tokens=4096,
    reasoning_effort="low",
    max_retries=0
)


# ============================================================
# 4. GLOBAL REQUEST THROTTLING
# ============================================================

GROQ_REQUEST_INTERVAL = 10

_LAST_LLM_REQUEST_AT = 0.0
_LLM_REQUEST_LOCK = threading.Lock()


def invoke_with_retry(
    model,
    messages,
    stage="LLM",
    max_retries=3
):
    global _LAST_LLM_REQUEST_AT

    for attempt in range(max_retries):
        try:
            with _LLM_REQUEST_LOCK:
                elapsed = time.monotonic() - _LAST_LLM_REQUEST_AT
                remaining = GROQ_REQUEST_INTERVAL - elapsed

                if remaining > 0:
                    print(
                        f"[{stage}] Waiting "
                        f"{remaining:.1f}s before Groq request..."
                    )
                    time.sleep(remaining)

                _LAST_LLM_REQUEST_AT = time.monotonic()
                response = model.invoke(messages)

            return response

        except Exception as e:
            error_text = str(e).lower()

            is_rate_limit = any(
                term in error_text
                for term in [
                    "429",
                    "rate_limit",
                    "rate limit",
                    "tokens per minute",
                    "too many requests",
                    "resource_exhausted"
                ]
            )

            if not is_rate_limit or attempt == max_retries - 1:
                raise

            wait_time = 30 * (attempt + 1)

            print(
                f"\n[{stage}] Groq rate limit reached."
                f"\nRetrying in {wait_time} seconds..."
            )
            time.sleep(wait_time)

    raise RuntimeError(f"{stage}: Maximum retry attempts exceeded.")


# ============================================================
# 5. ROUTER
# ============================================================

ROUTER_SYSTEM = """
You are a routing module for a technical blog writing agent.

Analyze the topic and decide whether web research is required.

Available modes:

1. closed_book:
   Use for evergreen concepts and established knowledge.

2. hybrid:
   Use for evergreen topics that benefit from recent
   tools, examples, releases, or developments.

3. open_book:
   Use for breaking news, latest updates, current events,
   recent weekly roundups, and changing information.

Rules:

- Generate a maximum of 3 focused research queries.
- Avoid duplicate queries.
- Keep queries short and specific.
- For weekly news, focus on the latest 7 days.
- Do not request unnecessary research.

Return the RouterDecision schema.
"""


def router_node(state: State) -> dict:
    print("\n[Router] Analyzing topic...")

    router = llm.with_structured_output(RouterDecision)

    decision = invoke_with_retry(
        router,
        [
            SystemMessage(content=ROUTER_SYSTEM),
            HumanMessage(
                content=(
                    f"Topic: {state['topic']}\n"
                    f"As-of date: {state['as_of']}"
                )
            )
        ],
        stage="Router"
    )

    if decision.mode == "open_book":
        recency_days = 7
    elif decision.mode == "hybrid":
        recency_days = 45
    else:
        recency_days = 3650

    queries = decision.queries[:3]

    print(f"[Router] Selected mode: {decision.mode}")
    print(f"[Router] Research queries: {len(queries)}")

    return {
        "needs_research": decision.needs_research,
        "mode": decision.mode,
        "queries": queries,
        "recency_days": recency_days
    }


def route_next(state: State) -> str:
    if state["needs_research"]:
        return "research"
    return "orchestrator"


# ============================================================
# 6. TAVILY RESEARCH
# ============================================================

def _tavily_search(
    query: str,
    max_results: int = 3
) -> List[dict]:
    if not os.getenv("TAVILY_API_KEY"):
        print("[Research] TAVILY_API_KEY is missing.")
        return []

    try:
        from langchain_tavily import TavilySearch

        tool = TavilySearch(
            max_results=max_results,
            topic="general"
        )

        results = tool.invoke({"query": query})

        if isinstance(results, dict):
            results = (
                results.get("results")
                or results.get("data")
                or []
            )

        output = []

        for result in results or []:
            output.append({
                "title": result.get("title") or "",
                "url": result.get("url") or "",
                "snippet": (
                    result.get("content")
                    or result.get("snippet")
                    or ""
                ),
                "published_at": (
                    result.get("published_date")
                    or result.get("published_at")
                ),
                "source": result.get("source")
            })

        return output

    except Exception as e:
        print(f"[Research] Tavily error: {e}")
        return []


def _iso_to_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except Exception:
        return None


def research_node(state: State) -> dict:
    print("\n[Research] Starting Tavily research...")

    queries = (state.get("queries") or [])[:3]
    raw_results = []

    for query in queries:
        print(f"[Research] Searching: {query}")
        results = _tavily_search(query, max_results=3)
        raw_results.extend(results)

    if not raw_results:
        print("[Research] No results found.")
        return {"evidence": []}

    dedup = {}

    for result in raw_results:
        url = (result.get("url") or "").strip()
        if not url or url in dedup:
            continue

        published_at = result.get("published_at")
        parsed_date = _iso_to_date(published_at)
        source = result.get("source") or urlparse(url).netloc

        item = EvidenceItem(
            title=(result.get("title") or "Untitled source")[:200],
            url=url,
            published_at=parsed_date.isoformat() if parsed_date else None,
            snippet=(result.get("snippet") or "")[:350],
            source=source
        )

        dedup[url] = item

    evidence = list(dedup.values())

    if state.get("mode") == "open_book":
        as_of = date.fromisoformat(state["as_of"])
        cutoff = as_of - timedelta(days=int(state["recency_days"]))

        evidence = [
            item
            for item in evidence
            if (
                item.published_at is None
                or (
                    _iso_to_date(item.published_at)
                    and _iso_to_date(item.published_at) >= cutoff
                )
            )
        ]

    evidence = evidence[:9]

    print(f"[Research] Evidence collected: {len(evidence)}")

    return {"evidence": evidence}


# ============================================================
# 7. ORCHESTRATOR
# ============================================================

ORCH_SYSTEM = """
You are a technical blog planning expert.

Create exactly 5 tasks for the requested blog.

Each task must contain:

- A unique section title.
- One-sentence goal.
- 3 concise bullets.
- Target words between 120 and 150.

Rules:

- Avoid overlapping sections.
- Give each section a distinct purpose.
- Use research evidence when relevant.
- Do not write the actual blog content.
- Keep the outline concise.

For open_book mode:
- Use blog_kind="news_roundup".
- Focus on recent developments.
- Do not invent events.

Return the Plan schema.
"""


def orchestrator_node(state: State) -> dict:
    print("\n[Orchestrator] Creating blog plan...")

    planner = llm.with_structured_output(Plan)

    mode = state.get("mode", "closed_book")
    evidence = state.get("evidence", [])

    evidence_text = "\n".join(
        f"- {item.title} | {item.url}"
        for item in evidence[:3]
    )

    plan = invoke_with_retry(
        planner,
        [
            SystemMessage(content=ORCH_SYSTEM),
            HumanMessage(
                content=(
                    f"Topic: {state['topic']}\n"
                    f"Mode: {mode}\n"
                    f"As-of: {state['as_of']}\n"
                    f"Recency days: {state['recency_days']}\n\n"
                    f"Research evidence:\n"
                    f"{evidence_text}"
                )
            )
        ],
        stage="Orchestrator"
    )

    if mode == "open_book":
        plan.blog_kind = "news_roundup"

    plan.tasks = plan.tasks[:5]

    if not plan.tasks:
        raise ValueError("Orchestrator returned an empty task list.")

    for task in plan.tasks:
        task.target_words = 150

    print(f"[Orchestrator] Tasks created: {len(plan.tasks)}")

    return {"plan": plan}


# ============================================================
# 8. WORKER
# ============================================================

WORKER_SYSTEM = """
You are a senior technical blog writer.

Write ONE section of a technical blog in Markdown.

Requirements:

- Target approximately 150 words.
- Never exceed 170 words.
- Cover all provided bullets.
- Start with the section heading.
- Avoid unnecessary introductions and conclusions.
- Do not repeat information from other sections.
- Use concise technical explanations.

Research grounding:

- For open_book, use only the provided evidence
  for factual claims about recent events.
- Never invent sources or URLs.
- Cite relevant provided sources.
- If information is unsupported, say so.

Code:

- If requires_code is true, include one minimal
  working code example.

Return only the Markdown section.
"""


def _extract_response_text(response) -> str:
    content = getattr(response, "content", "")

    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
        ).strip()

    return str(content or "").strip()


def worker_node(state: State) -> dict:
    plan = state.get("plan")
    if plan is None:
        raise ValueError("Worker received no plan.")

    evidence = state.get("evidence", [])

    evidence_text = "\n".join(
        (
            f"- {item.title}\n"
            f"  URL: {item.url}\n"
            f"  Date: {item.published_at or 'Unknown'}"
        )
        for item in evidence[:4]
    )

    sections = []
    tasks = plan.tasks[:5]

    for index, task in enumerate(tasks, start=1):
        print(
            f"\n[Worker {index}/{len(tasks)}] "
            f"Writing: {task.title}"
        )

        bullets_text = "\n- " + "\n- ".join(task.bullets)
        target_words = 150

        messages = [
            SystemMessage(content=WORKER_SYSTEM),
            HumanMessage(
                content=(
                    f"Blog title: {plan.blog_title}\n"
                    f"Audience: {plan.audience}\n"
                    f"Tone: {plan.tone}\n"
                    f"Blog kind: {plan.blog_kind}\n"
                    f"Constraints: {plan.constraints}\n"
                    f"Topic: {state['topic']}\n"
                    f"Mode: {state['mode']}\n"
                    f"As-of date: {state['as_of']}\n\n"
                    f"Section title: {task.title}\n"
                    f"Goal: {task.goal}\n"
                    f"Target words: {target_words}\n"
                    f"Maximum words: 170\n"
                    f"Tags: {task.tags}\n"
                    f"Requires research: {task.requires_research}\n"
                    f"Requires citations: {task.requires_citations}\n"
                    f"Requires code: {task.requires_code}\n\n"
                    f"Bullets:{bullets_text}\n\n"
                    f"Evidence:\n{evidence_text}"
                )
            )
        ]

        section_md = ""
        last_response = None

        for empty_attempt in range(2):
            last_response = invoke_with_retry(
                llm,
                messages,
                stage=f"Worker {index}"
            )

            section_md = _extract_response_text(last_response)

            if section_md:
                break

            print(
                f"[Worker {index}] Empty content on attempt {empty_attempt + 1}. "
                f"Metadata: {getattr(last_response, 'response_metadata', None)}"
            )

        if not section_md:
            raise ValueError(f"Worker {index} returned empty content.")

        sections.append((task.id, section_md))
        print(f"[Worker {index}] Completed: {task.title}")

    return {"sections": sections}


# ============================================================
# 9. REDUCER: MERGE CONTENT
# ============================================================

def merge_content(state: State) -> dict:
    plan = state.get("plan")
    if plan is None:
        raise ValueError("Reducer received no plan.")

    ordered_sections = [
        markdown
        for _, markdown in sorted(
            state["sections"],
            key=lambda x: x[0]
        )
    ]

    body = "\n\n".join(ordered_sections).strip()
    merged_md = f"# {plan.blog_title}\n\n{body}\n"

    print("\n[Reducer] Blog sections merged.")

    return {"merged_md": merged_md}


# ============================================================
# 10. REDUCER: IMAGE PLANNER
# ============================================================

DECIDE_IMAGES_SYSTEM = """
You are an expert technical blog editor and visual designer.

Your job is to ALWAYS plan exactly 2 colorful, high-impact visuals for the blog.

Rules:

- Plan exactly 2 images: [[IMAGE_1]] and [[IMAGE_2]].
- Make every prompt detailed and vivid: specify a colorful modern infographic,
  architecture diagram, flowchart, or conceptual illustration with vibrant
  gradients, clear hierarchy, clean layout, and crisp readable labels.
- Return the FULL original Markdown in `md_with_placeholders` with
  [[IMAGE_1]] and [[IMAGE_2]] placed on their own lines right after the
  most relevant section headings.
- Do NOT omit or summarize any part of the blog text.
- Never return an empty images list.

Return the GlobalImagePlan schema.
"""


def decide_images(state: State) -> dict:
    print("\n[Image Planner] Planning visuals...")

    planner = llm.with_structured_output(GlobalImagePlan)
    merged_md = state["merged_md"]
    plan = state.get("plan")

    if plan is None:
        raise ValueError("Image planner received no plan.")

    headings = "\n".join(
        line for line in merged_md.splitlines()
        if line.startswith("#")
    )

    image_plan = invoke_with_retry(
        planner,
        [
            SystemMessage(content=DECIDE_IMAGES_SYSTEM),
            HumanMessage(
                content=(
                    f"Topic: {state['topic']}\n"
                    f"Blog kind: {plan.blog_kind}\n\n"
                    f"Headings:\n{headings}\n\n"
                    f"Full blog Markdown:\n{merged_md}\n\n"
                    "Insert [[IMAGE_1]] and [[IMAGE_2]] in the best spots "
                    "and return colorful diagram/infographic specs for both."
                )
            )
        ],
        stage="Image Planner"
    )

    images = image_plan.images[:2]
    md_with_placeholders = image_plan.md_with_placeholders or merged_md

    for idx, image in enumerate(images, start=1):
        ph = image.placeholder or f"[[IMAGE_{idx}]]"
        image.placeholder = ph
        if ph not in md_with_placeholders:
            md_with_placeholders += f"\n\n{ph}\n"

    print(f"[Image Planner] Images planned: {len(images)}")

    return {
        "md_with_placeholders": md_with_placeholders,
        "image_specs": [image.model_dump() for image in images]
    }


# ============================================================
# 11. CLOUDFLARE IMAGE GENERATION
# ============================================================

def _cloudflare_generate_image_bytes(prompt: str) -> bytes:
    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    if not account_id:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID is missing.")
    if not api_token:
        raise RuntimeError("CLOUDFLARE_API_TOKEN is missing.")

    model = "@cf/black-forest-labs/flux-1-schnell"
    url = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/{model}"
    )

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "prompt": (
            "Vibrant, colorful modern technical infographic and diagram illustration, "
            "rich electric blue, teal, coral, and amber color palette, crisp vector-style "
            "flat design, clean light background, clear visual hierarchy, balanced layout, "
            "bold readable labels, high contrast, polished editorial blog graphic, no watermarks. "
            + prompt[:1800]
        ),
        "steps": 4
    }

    print("[Cloudflare] Generating image...")

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=180
        )
    except requests.RequestException as e:
        raise RuntimeError(f"Cloudflare connection error: {e}") from e

    if response.status_code != 200:
        try:
            details = response.json()
        except ValueError:
            details = response.text

        raise RuntimeError(
            f"Cloudflare HTTP {response.status_code}: {details}"
        )

    content_type = response.headers.get("content-type", "").lower()

    if content_type.startswith("image/"):
        image_bytes = response.content
    else:
        try:
            result = response.json()
        except ValueError as e:
            raise RuntimeError("Unexpected Cloudflare response.") from e

        if result.get("success") is False:
            raise RuntimeError(
                f"Cloudflare generation failed: {result.get('errors')}"
            )

        image_base64 = result.get("result", {}).get("image")
        if not image_base64:
            raise RuntimeError("Cloudflare returned no image data.")

        try:
            image_bytes = base64.b64decode(image_base64, validate=True)
        except Exception as e:
            raise RuntimeError("Unable to decode generated image.") from e

    if not (
        image_bytes.startswith(b"\x89PNG\r\n\x1a\n")  # PNG
        or image_bytes.startswith(b"\xff\xd8\xff")      # JPEG
        or image_bytes.startswith(b"RIFF")              # WebP
    ):
        raise RuntimeError(
            f"Generated file is not a valid image (first bytes: {image_bytes[:8]!r})."
        )

    print(f"[Cloudflare] Image generated: {len(image_bytes):,} bytes")

    return image_bytes


# ============================================================
# 12. IMAGE UTILITIES
# ============================================================

def _safe_slug(title: str) -> str:
    value = title.strip().lower()
    value = re.sub(r"[^a-z0-9 _-]+", "", value)
    value = re.sub(r"\s+", "_", value).strip("_")
    return value or "blog"


def _is_valid_png(path: Path) -> bool:
    try:
        if not path.exists() or path.stat().st_size < 100:
            return False

        with path.open("rb") as file:
            sig = file.read(8)

        return (
            sig.startswith(b"\x89PNG\r\n\x1a\n")
            or sig.startswith(b"\xff\xd8\xff")
            or sig.startswith(b"RIFF")
        )
    except OSError:
        return False


# ============================================================
# 13. REDUCER: GENERATE AND PLACE IMAGES
# ============================================================

def generate_and_place_images(state: State) -> dict:
    plan = state.get("plan")
    if plan is None:
        raise ValueError("Image generation received no plan.")

    md = state.get("md_with_placeholders") or state["merged_md"]
    image_specs = (state.get("image_specs") or [])[:2]

    markdown_filename = f"{_safe_slug(plan.blog_title)}.md"
    markdown_path = BASE_DIR / markdown_filename

    if not image_specs:
        markdown_path.write_text(md, encoding="utf-8")
        print("[Images] No images required.")
        print(f"[Blog] Markdown saved: {markdown_path}")
        return {"final": md}

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    successful_images = 0
    failed_images = 0

    for index, spec in enumerate(image_specs, start=1):
        placeholder = spec["placeholder"]
        image_filename = Path(spec["filename"]).name

        if not image_filename.lower().endswith(".png"):
            image_filename = Path(image_filename).stem + ".png"

        output_path = IMAGES_DIR / image_filename

        print(
            f"\n[Images {index}/{len(image_specs)}] "
            f"Processing {image_filename}"
        )

        if not _is_valid_png(output_path):
            try:
                image_bytes = _cloudflare_generate_image_bytes(spec["prompt"])
                output_path.write_bytes(image_bytes)

                if not _is_valid_png(output_path):
                    raise RuntimeError("Saved image failed image validation.")

                print(f"[Images] Saved: {output_path}")

            except Exception as e:
                failed_images += 1
                print(f"[Images] Generation failed: {e}")

                fallback = (
                    f"> **Image generation unavailable:** "
                    f"{spec.get('caption', '')}\n>\n"
                    f"> **Visual description:** "
                    f"{spec.get('alt', '')}\n"
                )
                md = md.replace(placeholder, fallback)
                continue
        else:
            print(f"[Images] Reusing existing image: {output_path}")

        successful_images += 1

        image_markdown = (
            f"![{spec.get('alt', '')}]"
            f"(images/{image_filename})\n\n"
            f"*{spec.get('caption', '')}*"
        )
        md = md.replace(placeholder, image_markdown)

    md = re.sub(r"\[\[IMAGE_\d+\]\]", "", md)
    markdown_path.write_text(md, encoding="utf-8")

    print("\n========== IMAGE SUMMARY ==========")
    print(f"Planned: {len(image_specs)}")
    print(f"Successful: {successful_images}")
    print(f"Failed: {failed_images}")
    print(f"Image directory: {IMAGES_DIR}")
    print(f"Markdown saved: {markdown_path}")
    print("====================================")

    return {"final": md}


# ============================================================
# 14. REDUCER SUBGRAPH
# ============================================================

reducer_graph = StateGraph(State)

reducer_graph.add_node("merge_content", merge_content)
reducer_graph.add_node("decide_images", decide_images)
reducer_graph.add_node("generate_and_place_images", generate_and_place_images)

reducer_graph.add_edge(START, "merge_content")
reducer_graph.add_edge("merge_content", "decide_images")
reducer_graph.add_edge("decide_images", "generate_and_place_images")
reducer_graph.add_edge("generate_and_place_images", END)

reducer_subgraph = reducer_graph.compile()


# ============================================================
# 15. MAIN LANGGRAPH
# ============================================================

g = StateGraph(State)

g.add_node("router", router_node)
g.add_node("research", research_node)
g.add_node("orchestrator", orchestrator_node)
g.add_node("worker", worker_node)
g.add_node("reducer", reducer_subgraph)

g.add_edge(START, "router")

g.add_conditional_edges(
    "router",
    route_next,
    {
        "research": "research",
        "orchestrator": "orchestrator"
    }
)

g.add_edge("research", "orchestrator")
g.add_edge("orchestrator", "worker")
g.add_edge("worker", "reducer")
g.add_edge("reducer", END)


# ============================================================
# 16. COMPILE APPLICATION
# ============================================================

app = g.compile()

print("[LangGraph] Autonomous AI Research and Writing Agent ready.")