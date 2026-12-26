
import os

from typing import List

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langgraph.types import Send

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
# 2. DEFINE TASK SCHEMA
# ============================================================

class Task(BaseModel):

    task_id: int = Field(
        description="Unique task ID for each blog section"
    )

    title: str = Field(
        description="Title of the blog section"
    )

    instructions: str = Field(
        description="Detailed instructions for writing the section"
    )


# ============================================================
# 3. DEFINE BLOG PLAN SCHEMA
# ============================================================

class Plan(BaseModel):

    blog_title: str = Field(
        description="Main title of the blog"
    )

    tasks: List[Task] = Field(
        description="List of 2 to 3 blog-writing tasks"
    )


# ============================================================
# 4. CONFIGURE STRUCTURED OUTPUT
# ============================================================

planner_llm = llm.with_structured_output(Plan)


# ============================================================
# 5. ORCHESTRATOR NODE
# ============================================================

def orchestrator_node(state):
    """
    Create a blog outline with only 2 to 3 tasks.

    This reduces the number of parallel worker requests
    and helps control Groq token consumption.
    """

    topic = state["topic"]

    evidence = state.get("evidence", [])

    as_of = state.get("as_of", "")

    print("\nOrchestrator is creating the blog plan...")

    prompt = f"""
    You are an expert blog content planner.

    Create a professional and informative blog outline.

    Topic:
    {topic}

    Research Evidence:
    {evidence}

    Current Date:
    {as_of}

    REQUIREMENTS:

    1. Create an engaging and meaningful blog title.

    2. Divide the entire blog into ONLY 2 to 3 tasks.

    3. The introduction and conclusion must be included
       within these 2 to 3 tasks.

    4. Every task must have a unique task_id.

    5. Each task must have a clear and descriptive title.

    6. Provide detailed writing instructions for every task.

    7. Arrange tasks in a logical sequence.

    8. Cover the most important aspects of the topic.

    9. Avoid unnecessary repetition.

    10. Make the blog suitable for professional publication.

    11. Do not create more than 3 tasks under any condition.

    IMPORTANT:

    The goal is to reduce the number of parallel LLM requests.
    Therefore, generate only 2 or 3 tasks.

    Return the result using the required structured format.
    """

    response = planner_llm.invoke(prompt)

    plan = response.model_dump()

    # Safety validation
    if not 2 <= len(plan["tasks"]) <= 3:

        raise ValueError(
            f"Orchestrator generated {len(plan['tasks'])} tasks. "
            "Expected 2 to 3 tasks."
        )

    print("\nBlog plan generated successfully.")

    print(f"Blog title: {plan['blog_title']}")

    print(f"Total worker tasks: {len(plan['tasks'])}")

    for task in plan["tasks"]:

        print(
            f"Task {task['task_id']}: {task['title']}"
        )

    return {
        "plan": plan
    }


# ============================================================
# 6. FANOUT FUNCTION
# ============================================================

def fanout(state):
    """
    Distribute 2 to 3 tasks to parallel workers.

    LangGraph Send API executes the worker tasks
    in parallel.
    """

    plan = state["plan"]

    topic = state["topic"]

    evidence = state.get("evidence", [])

    as_of = state.get("as_of", "")

    sends = []

    for task in plan["tasks"]:

        sends.append(
            Send(
                "worker",
                {
                    "task_id": task["task_id"],
                    "title": task["title"],
                    "instructions": task["instructions"],
                    "topic": topic,
                    "evidence": evidence,
                    "as_of": as_of
                }
            )
        )

    print(
        f"\nDistributing {len(sends)} tasks to parallel workers..."
    )

    return sends
