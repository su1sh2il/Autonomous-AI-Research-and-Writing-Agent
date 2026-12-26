
import os
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq

load_dotenv()

# Initialize Groq LLM
llm = ChatGroq(
    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
    temperature=0,
    api_key=os.getenv("GROQ_API_KEY")
)


# Structured output schema for routing
class RouterDecision(BaseModel):

    next: Literal["research", "orchestrator"] = Field(
        description="Choose research or orchestrator"
    )

    reasoning: str = Field(
        description="Explain why this route was selected"
    )


# Configure LLM for structured output
router_llm = llm.with_structured_output(RouterDecision)


def router_node(state):
    """
    Decide whether external research is required.
    """

    topic = state["topic"]

    prompt = f"""
    You are an intelligent blog-writing routing agent.

    Analyze the following topic:

    Topic: {topic}

    Choose one route:

    1. research:
       Choose this when the topic requires factual information,
       technical details, statistics, current information,
       or external references.

    2. orchestrator:
       Choose this when the topic is general, creative,
       or can be written without external research.

    Return your decision in the required structured format.
    """

    response = router_llm.invoke(prompt)

    return {
        "next": response.next,
        "reasoning": response.reasoning
    }


def route_next(state):
    """
    Conditional routing function.
    """

    return state["next"]
