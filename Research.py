
import os
from dotenv import load_dotenv
from langchain_tavily import TavilySearch

load_dotenv()


# ============================================================
# 1. INITIALIZE TAVILY SEARCH
# ============================================================

tavily_api_key = os.getenv("TAVILY_API_KEY")

if not tavily_api_key:
    raise ValueError("TAVILY_API_KEY is missing from .env")


search_tool = TavilySearch(
    max_results=5,
    tavily_api_key=tavily_api_key
)


# ============================================================
# 2. RESEARCH NODE
# ============================================================

def research_node(state):
    """
    Search the web and collect relevant research evidence.

    Handles both dictionary and string search results.
    """

    topic = state["topic"]

    print("\nStarting web research...")

    query = f"""
    Find reliable and relevant information about:

    {topic}

    Include:
    - Important facts
    - Technical explanations
    - Examples
    - Statistics where available
    - Reliable source URLs
    """

    # Execute Tavily search
    results = search_tool.invoke(query)

    evidence = []

    # Handle different possible Tavily response formats
    if isinstance(results, dict):

        # Some versions return a dictionary containing results
        results = results.get("results", [results])

    if isinstance(results, str):

        # Handle a single string response
        evidence.append({
            "title": topic,
            "url": "",
            "content": results
        })

    elif isinstance(results, list):

        for index, result in enumerate(results, start=1):

            if isinstance(result, dict):

                evidence.append({
                    "title": result.get(
                        "title",
                        f"Source {index}"
                    ),

                    "url": result.get(
                        "url",
                        ""
                    ),

                    "content": result.get(
                        "content",
                        result.get("raw_content", "")
                    )
                })

            elif isinstance(result, str):

                evidence.append({
                    "title": f"Source {index}",
                    "url": "",
                    "content": result
                })

    print(
        f"Research completed. Sources collected: {len(evidence)}"
    )

    return {
        "evidence": evidence
    }
