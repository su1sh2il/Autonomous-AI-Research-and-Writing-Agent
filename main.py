
from __future__ import annotations

import os
import re
import operator
import base64
import time
import random
import requests

from datetime import date, timedelta
from pathlib import Path
from typing import TypedDict, List, Optional, Literal, Annotated

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from langgraph.graph import StateGraph, START, END

from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage


# ============================================================
# 1. CONFIGURATION
# ============================================================

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

MAX_WORKER_TASKS = 3
MAX_IMAGES = 3
WORKER_DELAY_SECONDS = 20
MAX_RETRIES = 5

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is missing from .env file.")

llm = ChatGroq(
    model=GROQ_MODEL,
    temperature=0.2,
    api_key=GROQ_API_KEY
)


# ============================================================
# 2. PYDANTIC SCHEMAS
# ============================================================

class Task(BaseModel):
    id: int
    title: str
    goal: str
    bullets: List[str] = Field(..., min_length=3, max_length=6)
    target_words: int = Field(default=300, ge=120, le=400)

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
    ] = "1536x1024"

    quality: Literal[
        "low",
        "medium",
        "high"
    ] = "medium"


class GlobalImagePlan(BaseModel):
    md_with_placeholders: str
    images: List[ImageSpec] = Field(default_factory=list)


# ============================================================
# 3. LANGGRAPH STATE
# ============================================================

class State(TypedDict, total=False):

    topic: str

    # Router and research
    mode: str
    needs_research: bool
    queries: List[str]
    evidence: List[EvidenceItem]

    # Planning
    plan: Optional[Plan]

    # Date and recency
    as_of: str
    recency_days: int

    # Workers
    sections: Annotated[
        List[tuple[int, str]],
        operator.add
    ]

    # Reducer and image generation
    merged_md: str
    md_with_placeholders: str
    image_specs: List[dict]

    final: str


# ============================================================
# 4. COMMON LLM RETRY FUNCTION
# ============================================================

def invoke_with_retry(messages, stage: str):
    """
    Invoke Groq with retry handling for rate limits.

    Waits and retries when Groq returns a 429 response.
    """

    for attempt in range(MAX_RETRIES):

        try:
            return llm.invoke(messages)

        except Exception as error:

            error_text = str(error).lower()

            is_rate_limit = (
                "429" in error_text
                or "rate_limit" in error_text
                or "rate limit" in error_text
                or "tokens per minute" in error_text
            )

            if not is_rate_limit:
                raise

            if attempt == MAX_RETRIES - 1:
                raise

            wait_time = (
                20 * (attempt + 1)
                + random.uniform(2, 5)
            )

            print(
                f"\n[{stage}] Groq rate limit reached."
                f"\n[{stage}] Waiting {wait_time:.1f} seconds..."
            )

            time.sleep(wait_time)

    raise RuntimeError(f"{stage} failed after retries.")


# ============================================================
# 5. ROUTER
# ============================================================

ROUTER_SYSTEM = """
You are a routing module for a technical blog planner.

Decide whether web research is needed before planning.

Available modes:

1. closed_book:
   Use for evergreen concepts.
   needs_research = false.

2. hybrid:
   Use for evergreen topics that also need current examples,
   tools, models, or technologies.
   needs_research = true.

3. open_book:
   Use for latest news, weekly updates, pricing, policies,
   and rapidly changing information.
   needs_research = true.

If research is needed:
- Generate 3 to 5 useful search queries.
- Keep queries relevant and specific.
- Avoid duplicate queries.

Return output matching RouterDecision.
"""


def router_node(state: State) -> dict:

    print("\n[Router] Analyzing topic...")

    decider = llm.with_structured_output(RouterDecision)

    decision = decider.invoke([
        SystemMessage(content=ROUTER_SYSTEM),

        HumanMessage(
            content=(
                f"Topic: {state['topic']}\n"
                f"As-of date: {state['as_of']}"
            )
        )
    ])

    if decision.mode == "open_book":
        recency_days = 7

    elif decision.mode == "hybrid":
        recency_days = 45

    else:
        recency_days = 3650

    print(f"[Router] Mode: {decision.mode}")
    print(f"[Router] Research required: {decision.needs_research}")

    return {
        "needs_research": decision.needs_research,
        "mode": decision.mode,
        "queries": decision.queries[:5],
        "recency_days": recency_days
    }


def route_next(state: State) -> str:

    if state.get("needs_research"):
        return "research"

    return "orchestrator"


# ============================================================
# 6. RESEARCH USING TAVILY
# ============================================================

def _tavily_search(
    query: str,
    max_results: int = 3
) -> List[dict]:

    if not os.getenv("TAVILY_API_KEY"):
        print("[Research] TAVILY_API_KEY missing.")
        return []

    try:

        from langchain_tavily import TavilySearch

        tool = TavilySearch(
            max_results=max_results,
            tavily_api_key=os.getenv("TAVILY_API_KEY")
        )

        results = tool.invoke({"query": query})

        if isinstance(results, dict):
            results = results.get("results", [])

        if isinstance(results, str):
            return []

        output = []

        for result in results or []:

            if not isinstance(result, dict):
                continue

            url = result.get("url", "")

            if not url:
                continue

            output.append({
                "title": result.get("title", "Untitled source"),
                "url": url,
                "snippet": (
                    result.get("content")
                    or result.get("snippet")
                    or ""
                )[:500],
                "published_at": (
                    result.get("published_date")
                    or result.get("published_at")
                ),
                "source": result.get("source")
            })

        return output

    except Exception as error:

        print(f"[Research] Search error: {error}")
        return []


def _iso_to_date(value: Optional[str]) -> Optional[date]:

    if not value:
        return None

    try:
        return date.fromisoformat(value[:10])

    except Exception:
        return None


def research_node(state: State) -> dict:

    print("\n[Research] Starting web research...")

    queries = (state.get("queries") or [])[:5]

    raw_results = []

    for query in queries:

        print(f"[Research] Searching: {query}")

        results = _tavily_search(
            query,
            max_results=3
        )

        raw_results.extend(results)

    # Deduplicate by URL.
    unique_results = {}

    for item in raw_results:

        url = item.get("url")

        if url and url not in unique_results:
            unique_results[url] = item

    evidence = list(unique_results.values())

    # Filter recent sources for open-book research.
    if state.get("mode") == "open_book":

        as_of = date.fromisoformat(state["as_of"])

        cutoff = as_of - timedelta(
            days=int(state.get("recency_days", 7))
        )

        evidence = [
            item
            for item in evidence
            if (
                _iso_to_date(item.get("published_at"))
                and _iso_to_date(item.get("published_at")) >= cutoff
            )
        ]

    evidence = [
        EvidenceItem(
            title=item.get("title") or "Untitled source",
            url=item["url"],
            snippet=item.get("snippet", ""),
            published_at=item.get("published_at"),
            source=item.get("source")
        )
        for item in evidence
    ]

    print(
        f"[Research] Research completed. "
        f"Sources collected: {len(evidence)}"
    )

    return {
        "evidence": evidence
    }


# ============================================================
# 7. ORCHESTRATOR
# ============================================================

ORCH_SYSTEM = """
You are a senior technical writer and developer advocate.

Create a detailed and actionable technical blog outline.

IMPORTANT:
- Create exactly 3 tasks.
- Do not create more than 3 tasks.
- Each task must cover a major section.
- Each task must have a clear goal.
- Each task must contain 3 to 5 bullet points.
- Each task should target approximately 250 to 300 words.
- Avoid unnecessary repetition.
- Arrange sections in a logical order.

Grounding rules:

closed_book:
- Use established and evergreen knowledge.

hybrid:
- Use research for current examples and tools.
- Mark relevant tasks as requiring research and citations.

open_book:
- Set blog_kind to news_roundup.
- Focus on recent events and their implications.
- Never invent events or claims.

Return output matching the Plan schema.
"""


def orchestrator_node(state: State) -> dict:

    print("\n[Orchestrator] Creating blog outline...")

    planner = llm.with_structured_output(Plan)

    mode = state.get("mode", "closed_book")

    evidence = state.get("evidence", [])

    # Send only a small amount of evidence to the planner.
    evidence_text = "\n".join(
        (
            f"- {item.title}\n"
            f"  URL: {item.url}\n"
            f"  Summary: {(item.snippet or '')[:250]}"
        )
        for item in evidence[:8]
    )

    forced_kind = (
        "news_roundup"
        if mode == "open_book"
        else None
    )

    plan = planner.invoke([
        SystemMessage(content=ORCH_SYSTEM),

        HumanMessage(
            content=(
                f"Topic: {state['topic']}\n"
                f"Mode: {mode}\n"
                f"As-of: {state['as_of']}\n"
                f"Recency days: {state.get('recency_days', 3650)}\n"
                f"{'Force blog_kind=news_roundup' if forced_kind else ''}\n\n"
                f"Research evidence:\n{evidence_text}"
            )
        )
    ])

    if forced_kind:
        plan.blog_kind = "news_roundup"

    # Enforce the task limit even if the model returns more.
    plan.tasks = plan.tasks[:MAX_WORKER_TASKS]

    if not plan.tasks:
        raise ValueError("Orchestrator did not generate any tasks.")

    # Normalize task word counts.
    for task in plan.tasks:
        task.target_words = min(task.target_words, 300)

    print(f"[Orchestrator] Blog title: {plan.blog_title}")
    print(f"[Orchestrator] Tasks created: {len(plan.tasks)}")

    return {
        "plan": plan
    }


# ============================================================
# 8. WORKER
# ============================================================

WORKER_SYSTEM = """
You are a senior technical writer and developer advocate.

Write ONE complete section of a technical blog in Markdown.

Requirements:
- Cover all supplied bullet points.
- Follow the target word count approximately.
- Start with ## followed by the section title.
- Use clear explanations and useful examples.
- Avoid repeating information.
- Prefer concise, informative writing.

Research rules:
- For open_book topics, use only supplied evidence for
  specific external claims.
- Cite supported claims using Markdown links.
- Never invent sources, facts, or URLs.
- For hybrid tasks requiring citations, cite supplied URLs.

Code rules:
- If requires_code is true, include a useful minimal code example.

Return only the Markdown section.
"""


def worker_node(state: State) -> dict:
    """
    Execute workers sequentially.

    This replaces parallel Send-based fanout.
    Sequential execution reduces simultaneous Groq requests.
    """

    plan = state.get("plan")

    if plan is None:
        raise ValueError("Worker received no blog plan.")

    tasks = plan.tasks[:MAX_WORKER_TASKS]

    evidence = state.get("evidence", [])

    sections = []

    print("\n[Workers] Starting sequential worker execution...")
    print(f"[Workers] Total workers: {len(tasks)}")

    for index, task in enumerate(tasks):

        print(
            f"\n[Worker {task.id}] Writing: {task.title}"
        )

        bullets_text = "\n".join(
            f"- {bullet}"
            for bullet in task.bullets
        )

        # Give each worker a compact evidence list.
        evidence_text = "\n".join(
            (
                f"- {item.title}\n"
                f"  URL: {item.url}\n"
                f"  Summary: {(item.snippet or '')[:220]}"
            )
            for item in evidence[:5]
        )

        user_prompt = f"""
Blog title: {plan.blog_title}
Audience: {plan.audience}
Tone: {plan.tone}
Blog kind: {plan.blog_kind}
Topic: {state['topic']}
Mode: {state.get('mode')}
As-of date: {state.get('as_of')}

Section title: {task.title}
Goal: {task.goal}
Target words: {task.target_words}

Requirements:
- Requires research: {task.requires_research}
- Requires citations: {task.requires_citations}
- Requires code: {task.requires_code}

Bullet points:
{bullets_text}

Research evidence (use only these URLs):
{evidence_text}

Write approximately 250-300 words.
Return only the Markdown section.
"""

        response = invoke_with_retry(
            [
                SystemMessage(content=WORKER_SYSTEM),
                HumanMessage(content=user_prompt)
            ],
            stage=f"Worker {task.id}"
        )

        section_md = response.content.strip()

        sections.append(
            (task.id, section_md)
        )

        print(f"[Worker {task.id}] Completed.")

        # Space out calls to reduce TPM pressure.
        if index < len(tasks) - 1:

            print(
                f"[Workers] Waiting {WORKER_DELAY_SECONDS} seconds "
                "before next worker..."
            )

            time.sleep(WORKER_DELAY_SECONDS)

    print("\n[Workers] All workers completed.")

    return {
        "sections": sections
    }


# ============================================================
# 9. REDUCER: MERGE CONTENT
# ============================================================

def merge_content(state: State) -> dict:

    print("\n[Reducer] Merging blog sections...")

    plan = state.get("plan")

    if plan is None:
        raise ValueError("Reducer received no blog plan.")

    ordered_sections = [
        markdown
        for _, markdown in sorted(
            state.get("sections", []),
            key=lambda item: item[0]
        )
    ]

    body = "\n\n".join(ordered_sections).strip()

    merged_md = (
        f"# {plan.blog_title}\n\n"
        f"{body}\n"
    )

    return {
        "merged_md": merged_md
    }


# ============================================================
# 10. LLM IMAGE PLANNING
# ============================================================

DECIDE_IMAGES_SYSTEM = """
You are an expert visual content designer.

Your task is to create visual assets for a professional technical blog.

MANDATORY REQUIREMENTS:
1. Generate at least 3 visual assets.
2. Include at least one architecture diagram or workflow diagram.
3. Include at least one colorful infographic.
4. Include one relevant chart or comparison visual when the
   research contains suitable numerical information.

VISUAL DESIGN:
- Modern professional infographic style.
- Colorful gradients and clean layouts.
- Clear visual hierarchy.
- High-quality technical illustrations.
- Landscape 16:9 composition.
- Relevant to the actual blog content.

Do not create generic decorative images.

Return:
- Markdown containing image placeholders.
- Image specifications with detailed generation prompts.
"""


def decide_images(state: State) -> dict:

    print("\n[Image Planner] Analyzing blog for visuals...")

    planner = llm.with_structured_output(GlobalImagePlan)

    merged_md = state["merged_md"]

    plan = state.get("plan")

    if plan is None:
        raise ValueError("Image planner received no plan.")

    # Reduce input tokens: send headings and a limited excerpt.
    headings = "\n".join(
        line
        for line in merged_md.splitlines()
        if line.startswith("#")
    )

    blog_excerpt = merged_md[:3500]

    image_plan = invoke_with_retry(
        [
            SystemMessage(content=DECIDE_IMAGES_SYSTEM),

            HumanMessage(
                content=(
                    f"Blog kind: {plan.blog_kind}\n"
                    f"Topic: {state['topic']}\n\n"
                    f"Blog headings:\n{headings}\n\n"
                    f"Blog content excerpt:\n{blog_excerpt}\n\n"
                    "Create no more than 3 useful visual prompts."
                )
            )
        ],
        stage="Image Planner"
    )

    # Structured output is applied below using the same model response
    # through a structured-output model.
    # This call is made directly with the structured model instead.
    #
    # The previous invocation above is not needed; use structured output
    # with the compact prompt.

    image_plan = planner.invoke([
        SystemMessage(content=DECIDE_IMAGES_SYSTEM),

        HumanMessage(
            content=(
                f"Topic: {state['topic']}\n"
                f"Blog kind: {plan.blog_kind}\n"
                f"Headings:\n{headings}\n\n"
                f"Content excerpt:\n{blog_excerpt}\n\n"
                "Create no more than 3 useful visuals. "
                "Return the complete Markdown with placeholders."
            )
        )
    ])

    images = image_plan.images[:MAX_IMAGES]

    print(f"[Image Planner] Images planned: {len(images)}")

    return {
        "md_with_placeholders": image_plan.md_with_placeholders,
        "image_specs": [
            image.model_dump()
            for image in images
        ]
    }


# ============================================================
# 11. CLOUDFLARE FLUX IMAGE GENERATION
# ============================================================

def _cloudflare_generate_image_bytes(prompt: str) -> bytes:
    """
    Generate images using Cloudflare FLUX.

    Required environment variables:
    CLOUDFLARE_ACCOUNT_ID
    CLOUDFLARE_API_TOKEN
    """

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    model = os.getenv(
        "CLOUDFLARE_IMAGE_MODEL",
        "@cf/black-forest-labs/flux-1-schnell"
    )

    if not account_id:
        raise RuntimeError(
            "CLOUDFLARE_ACCOUNT_ID is missing from .env."
        )

    if not api_token:
        raise RuntimeError(
            "CLOUDFLARE_API_TOKEN is missing from .env."
        )

    

    url = (
    "https://api.cloudflare.com/client/v4/accounts/"
    f"{account_id}/ai/run/{model}"
    )

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "prompt": prompt,
        "steps": 4
    }

    print("[Cloudflare] Generating image...")

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=180
    )

    response.raise_for_status()

    content_type = response.headers.get(
        "Content-Type",
        ""
    ).lower()

    # Some API responses return raw image bytes.
    if content_type.startswith("image/"):
        return response.content

    # Other responses return JSON with base64 image data.
    result = response.json()

    if not result.get("success", False):
        raise RuntimeError(
            f"Cloudflare API error: {result.get('errors', result)}"
        )

    image_data = result.get("result", {}).get("image")

    if not image_data:
        raise RuntimeError(
            f"No image data returned by Cloudflare: {result}"
        )

    if image_data.startswith("data:"):
        image_data = image_data.split(",", 1)[1]

    return base64.b64decode(image_data)


# ============================================================
# 12. IMAGE UTILITIES
# ============================================================

def _safe_slug(title: str) -> str:

    value = title.strip().lower()

    value = re.sub(
        r"[^a-z0-9 _-]+",
        "",
        value
    )

    value = re.sub(
        r"\s+",
        "_",
        value
    ).strip("_")

    return value or "blog"


def _safe_image_filename(filename: str) -> str:

    filename = Path(filename).name

    filename = re.sub(
        r"[^a-zA-Z0-9_.-]+",
        "_",
        filename
    )

    if not filename.lower().endswith(".png"):
        filename += ".png"

    return filename


# ============================================================
# 13. GENERATE AND INSERT IMAGES
# ============================================================

def generate_and_place_images(state: State) -> dict:

    print("\n[Reducer] Starting Cloudflare image generation...")

    plan = state.get("plan")

    if plan is None:
        raise ValueError("Image generation received no blog plan.")

    md = (
        state.get("md_with_placeholders")
        or state["merged_md"]
    )

    image_specs = state.get("image_specs", []) or []

    images_dir = Path("images")
    images_dir.mkdir(parents=True, exist_ok=True)

    if not image_specs:
        print("[Reducer] No images required.")

    for index, spec in enumerate(image_specs, start=1):

        placeholder = spec["placeholder"]

        filename = _safe_image_filename(
            spec["filename"]
        )

        alt = spec.get(
            "alt",
            "AI-generated illustration"
        )

        caption = spec.get("caption", "")
        prompt = spec["prompt"]

        output_path = images_dir / filename

        print(
            f"\n[Image {index}/{len(image_specs)}] {filename}"
        )

        try:

            if not output_path.exists():

                image_bytes = _cloudflare_generate_image_bytes(
                    prompt
                )

                output_path.write_bytes(image_bytes)

                print(
                    f"[Cloudflare] Image saved: {output_path}"
                )

            image_markdown = (
                f"![{alt}](images/{filename})\n\n"
                f"*{caption}*"
            )

            md = md.replace(
                placeholder,
                image_markdown
            )

        except Exception as error:

            print(
                f"[Cloudflare] Image {index} failed: {error}"
            )

            fallback = (
                f"> **Image generation failed:** {caption}\n\n"
                f"> **Visual description:** {prompt}\n"
            )

            md = md.replace(
                placeholder,
                fallback
            )

    # Remove any unused placeholders.
    md = re.sub(
        r"\[\[IMAGE_\d+\]\]",
        "",
        md
    )

    # Add source references.
    evidence = state.get("evidence", [])

    if evidence:

        references = "\n\n## References\n\n"

        for item in evidence:

            references += (
                f"- [{item.title}]({item.url})\n"
            )

        md += references

    # Save final Markdown.
    filename = f"{_safe_slug(plan.blog_title)}.md"

    output_path = Path(filename)

    output_path.write_text(
        md,
        encoding="utf-8"
    )

    print("\n[Reducer] Blog generation completed.")
    print(f"[Reducer] Markdown saved: {output_path}")

    print(
        f"[Reducer] Images directory: {images_dir.resolve()}"
    )

    return {
        "final": md
    }


# ============================================================
# 14. REDUCER SUBGRAPH
# ============================================================

reducer_graph = StateGraph(State)

reducer_graph.add_node(
    "merge_content",
    merge_content
)

reducer_graph.add_node(
    "decide_images",
    decide_images
)

reducer_graph.add_node(
    "generate_and_place_images",
    generate_and_place_images
)

reducer_graph.add_edge(
    START,
    "merge_content"
)

reducer_graph.add_edge(
    "merge_content",
    "decide_images"
)

reducer_graph.add_edge(
    "decide_images",
    "generate_and_place_images"
)

reducer_graph.add_edge(
    "generate_and_place_images",
    END
)

reducer_subgraph = reducer_graph.compile()


# ============================================================
# 15. MAIN LANGGRAPH
# ============================================================

graph = StateGraph(State)

graph.add_node(
    "router",
    router_node
)

graph.add_node(
    "research",
    research_node
)

graph.add_node(
    "orchestrator",
    orchestrator_node
)

graph.add_node(
    "worker",
    worker_node
)

graph.add_node(
    "reducer",
    reducer_subgraph
)

# Graph entry.
graph.add_edge(
    START,
    "router"
)

# Router conditional routing.
graph.add_conditional_edges(
    "router",
    route_next,
    {
        "research": "research",
        "orchestrator": "orchestrator"
    }
)

# Research to orchestrator.
graph.add_edge(
    "research",
    "orchestrator"
)

# Sequential workers: no Send fanout.
graph.add_edge(
    "orchestrator",
    "worker"
)

# Workers to reducer.
graph.add_edge(
    "worker",
    "reducer"
)

# Reducer to END.
graph.add_edge(
    "reducer",
    END
)

app = graph.compile()


# ============================================================
# 16. APPLICATION ENTRY POINT
# ============================================================

def main():

    print("\n" + "=" * 55)
    print(" AUTONOMOUS AI RESEARCH AND WRITING AGENT ")
    print("=" * 55)

    topic = input("\nEnter your blog topic: ").strip()

    if not topic:
        print("Please enter a valid topic.")
        return

    print("\nStarting autonomous blog generation...\n")

    initial_state = {
        "topic": topic,
        "as_of": date.today().isoformat(),
        "recency_days": 3650,
        "sections": [],
        "evidence": [],
        "image_specs": []
    }

    try:

        result = app.invoke(initial_state)

        print("\n" + "=" * 55)
        print(" BLOG GENERATION COMPLETED ")
        print("=" * 55)

        print("\nGenerated Markdown file:")

        plan = result.get("plan")

        if plan:

            filename = f"{_safe_slug(plan.blog_title)}.md"

            print(Path(filename).resolve())

        print("\nGenerated images:")

        images_dir = Path("images")

        if images_dir.exists():

            for image_file in images_dir.iterdir():

                if image_file.is_file():
                    print(f"- {image_file.name}")

        print("\nYou can now export the Markdown file to PDF.")

    except Exception as error:

        print("\nBLOG GENERATION FAILED")
        print(f"Error: {error}")

        raise


if __name__ == "__main__":
    main()
