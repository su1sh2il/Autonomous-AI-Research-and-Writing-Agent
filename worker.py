
import os
import time

from dotenv import load_dotenv
from groq import RateLimitError

from langchain_groq import ChatGroq


# ============================================================
# 1. LOAD ENVIRONMENT VARIABLES
# ============================================================

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY is missing in the .env file")


# ============================================================
# 2. INITIALIZE LLM
# ============================================================

llm = ChatGroq(
    model=GROQ_MODEL,
    temperature=0.3,
    api_key=GROQ_API_KEY
)


# ============================================================
# 3. WORKER NODE
# ============================================================

def worker_node(state):

    task_id = state.get("task_id", 0)
    title = state.get("title", "Blog Section")
    instructions = state.get("instructions", "")
    topic = state.get("topic", "")
    evidence = state.get("evidence", [])
    as_of = state.get("as_of", "")

    print(f"\nWorker {task_id}: Generating {title}")

    # --------------------------------------------------------
    # Prepare research evidence
    # --------------------------------------------------------

    evidence_text = ""

    for i, item in enumerate(evidence[:3], start=1):

        if isinstance(item, dict):

            source_title = item.get("title", "Unknown source")
            source_url = item.get("url", "")
            source_content = item.get("content", "")

            evidence_text += f"""
Source {i}:
Title: {source_title}
URL: {source_url}
Content: {source_content[:700]}
"""

        elif isinstance(item, str):

            evidence_text += f"""
Source {i}:
{item[:700]}
"""

    if not evidence_text:
        evidence_text = "No external research evidence available."

    # --------------------------------------------------------
    # Create worker prompt
    # --------------------------------------------------------

    prompt = f"""
You are an expert technical blog writer.

Your task is to write one section of a professional blog.

BLOG TOPIC:
{topic}

SECTION TITLE:
{title}

SECTION INSTRUCTIONS:
{instructions}

CURRENT DATE:
{as_of}

RESEARCH EVIDENCE:
{evidence_text}

WRITING REQUIREMENTS:

1. Write approximately 500-700 words.
2. Keep the content informative and technically accurate.
3. Use clear and professional language.
4. Avoid unnecessary repetition.
5. Explain technical concepts with practical examples.
6. Use Markdown formatting.
7. Use ## for the main section heading.
8. Use ### for subsections.
9. Use bullet points and numbered lists wherever useful.
10. Include code examples when relevant.
11. Use only the provided research URLs for citations.
12. Do not invent sources, statistics, or references.
13. Do not generate the main blog title using #.
14. Focus only on the assigned section.

Return only the completed Markdown section.
"""

    # --------------------------------------------------------
    # 4. INVOKE LLM WITH AUTOMATIC RETRIES
    # --------------------------------------------------------

    max_retries = 5
    response = None

    for attempt in range(max_retries):

        try:

            response = llm.invoke(prompt)

            print(
                f"Worker {task_id}: "
                f"Content generated successfully."
            )

            break

        except RateLimitError:

            if attempt == max_retries - 1:

                print(
                    f"Worker {task_id}: "
                    f"Maximum retry attempts reached."
                )

                raise

            # Exponential backoff
            wait_time = 15 * (2 ** attempt)

            print(
                f"Worker {task_id}: Groq rate limit reached. "
                f"Retrying in {wait_time} seconds..."
            )

            time.sleep(wait_time)

    # --------------------------------------------------------
    # 5. EXTRACT GENERATED CONTENT
    # --------------------------------------------------------

    if response is None:
        raise RuntimeError(
            f"Worker {task_id}: Failed to generate content."
        )

    generated_content = response.content

    # Handle non-string response content
    if not isinstance(generated_content, str):
        generated_content = str(generated_content)

    print(
        f"Worker {task_id}: "
        f"Section generation completed."
    )

    # --------------------------------------------------------
    # 6. RETURN RESULT TO LANGGRAPH
    # --------------------------------------------------------

    return {
        "sections": [
            (task_id, generated_content)
        ]
    }
