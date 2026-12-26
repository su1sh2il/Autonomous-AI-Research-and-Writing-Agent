
import os
import re
import base64
import requests

from pathlib import Path
from typing import TypedDict, List, Tuple

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END

load_dotenv()


# ============================================================
# 1. INITIALIZE GROQ LLM
# ============================================================

llm = ChatGroq(
    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
    temperature=0.2,
    api_key=os.getenv("GROQ_API_KEY")
)


# ============================================================
# 2. IMAGE PLANNING SCHEMAS
# ============================================================

class ImageSpec(BaseModel):

    heading: str = Field(
        description="Exact Markdown heading where the image should appear"
    )

    prompt: str = Field(
        description="Detailed image generation prompt"
    )

    alt_text: str = Field(
        description="Accessible Markdown image description"
    )


class GlobalImagePlan(BaseModel):

    images: List[ImageSpec] = Field(
        description="List of images required for the complete blog"
    )


image_planner = llm.with_structured_output(GlobalImagePlan)


# ============================================================
# 3. REDUCER STATE
# ============================================================

class ReducerState(TypedDict, total=False):

    topic: str
    plan: dict
    sections: List[Tuple[int, str]]
    evidence: list

    final_blog: str
    image_plan: list
    final_output: str


# ============================================================
# 4. MERGE WORKER OUTPUTS
# ============================================================

def merge_content(state: ReducerState):
    """
    Merge all worker-generated sections.

    Sorting by task_id ensures the blog sections
    appear in the correct order.
    """

    sections = state.get("sections", [])

    sorted_sections = sorted(
        sections,
        key=lambda item: item[0]
    )

    blog_title = state.get("plan", {}).get(
        "blog_title",
        state.get("topic", "Generated Blog")
    )

    # Create the main Markdown title
    final_blog = f"# {blog_title}\n\n"

    # Add topic metadata
    final_blog += (
        f"**Topic:** {state.get('topic', '')}\n\n"
    )

    # Add all sections
    for task_id, content in sorted_sections:

        final_blog += content.strip()
        final_blog += "\n\n"

    print("\nAll worker sections merged successfully.")

    return {
        "final_blog": final_blog
    }


# ============================================================
# 5. CREATE IMAGE PLAN
# ============================================================


def decide_images(state: ReducerState):

    print("\nCreating image plan...")

    blog = state.get("final_blog", "")

    # Extract only headings instead of sending the entire blog
    headings = [
        line.strip()
        for line in blog.splitlines()
        if line.strip().startswith("##")
    ]

    # Keep only a limited number of headings
    headings = headings[:10]

    topic = state.get("topic", "General topic")

    headings_text = "\n".join(headings)

    prompt = f"""
You are an expert blog visual planner.

Topic: {topic}

Blog headings:
{headings_text}

Create exactly 2 relevant image specifications.

Requirements:
1. Images must be relevant to the topic.
2. Use different visual concepts.
3. Each heading must match one of the provided headings exactly.
4. Prompts must be detailed and suitable for AI image generation.
5. Alt text must be concise.

Return structured output only.
"""

    try:
        response = image_planner.invoke(prompt)

        print("Image plan generated successfully.")

        return {
            "image_plan": response.images
        }

    except Exception as e:
        print(f"Image planning failed: {e}")

        return {
            "image_plan": []
        }



# ============================================================
# 6. GENERATE IMAGE USING CLOUDFLARE FLUX
# ============================================================

def cloudflare_generate_image_bytes(prompt: str):
    """
    Generate an image using Cloudflare FLUX.

    Returns image bytes.
    """

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN")

    if not account_id or not api_token:

        raise ValueError(
            "CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN is missing."
        )

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{account_id}/ai/run/"
        f"@cf/black-forest-labs/flux-1-schnell"
    )

    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json"
    }

    payload = {
        "prompt": prompt,
        "steps": 4
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=180
    )

    response.raise_for_status()

    result = response.json()

    image_base64 = result.get("result", {}).get("image")

    if not image_base64:

        raise ValueError(
            f"Cloudflare did not return an image: {result}"
        )

    return base64.b64decode(image_base64)


# ============================================================
# 7. INSERT GENERATED IMAGES INTO MARKDOWN
# ============================================================

def generate_and_place_images(state: ReducerState):
    """
    Generate images and insert them under the relevant headings.

    If image generation fails, the Markdown blog is preserved.
    """

    final_blog = state["final_blog"]
    image_plan = state.get("image_plan", [])

    # Create images directory
    image_dir = Path("images")
    image_dir.mkdir(parents=True, exist_ok=True)

    generated_count = 0

    for index, image_spec in enumerate(image_plan, start=1):

        heading = image_spec.heading
        prompt = image_spec.prompt
        alt_text = image_spec.alt_text

        image_path = image_dir / f"blog_image_{index}.png"

        try:

            print(f"\nGenerating image {index}...")

            image_bytes = cloudflare_generate_image_bytes(prompt)

            # Save image
            with open(image_path, "wb") as file:
                file.write(image_bytes)

            generated_count += 1

            # Create Markdown image syntax
            markdown_image = (
                f"\n\n![{alt_text}]"
                f"(images/blog_image_{index}.png)\n\n"
            )

            # Match the exact heading as a Markdown heading
            escaped_heading = re.escape(heading.strip())

            pattern = (
                r"(?m)^(#{1,6}\s+)"
                + escaped_heading
                + r"\s*$"
            )

            updated_blog, replacements = re.subn(
                pattern,
                lambda match: match.group(0) + markdown_image,
                final_blog,
                count=1
            )

            if replacements > 0:

                final_blog = updated_blog

            else:

                print(
                    f"Heading not found for image {index}: {heading}"
                )

                # Append image at the end if heading is unavailable
                final_blog += markdown_image

            print(f"Image {index} generated successfully.")

        except Exception as error:

            print(
                f"Image {index} generation failed: {error}"
            )

    # Add source references at the end of the blog
    evidence = state.get("evidence", [])

    if evidence:

        final_blog += "\n\n## References\n\n"

        for index, source in enumerate(evidence, start=1):

            title = source.get("title", f"Source {index}")
            url = source.get("url", "")

            if url:

                final_blog += (
                    f"{index}. [{title}]({url})\n"
                )

    print(
        f"\nReducer completed. Generated images: {generated_count}"
    )

    return {
        "final_blog": final_blog,
        "final_output": final_blog
    }


# ============================================================
# 8. BUILD REDUCER SUBGRAPH
# ============================================================

def build_reducer_graph():
    """
    Build the reducer subgraph.

    Workflow:

    START
      |
      v
    merge_content
      |
      v
    decide_images
      |
      v
    generate_and_place_images
      |
      v
    END
    """

    reducer_graph = StateGraph(ReducerState)

    # Register reducer nodes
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

    # Define reducer workflow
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

    return reducer_graph.compile()


# ============================================================
# 9. COMPILE REDUCER SUBGRAPH
# ============================================================

reducer_subgraph = build_reducer_graph()


# Optional wrapper if you want to invoke the reducer directly
def reducer_node(state):
    return reducer_subgraph.invoke(state)
