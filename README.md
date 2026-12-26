# 🚀 Autonomous AI Research & Writing Agent

<p align="center">
  <strong>From Topic to Research-Backed Blog — An End-to-End Agentic AI Content Generation System</strong>
</p>

<p align="center">
  <a href="https://autonomous-ai-research-and-writing-agent-lkeb6u9e3bnkjkbytmo2d.streamlit.app/">
    <img src="https://img.shields.io/badge/🚀_LIVE_DEMO-TRY_THE_AI_AGENT-brightgreen?style=for-the-badge" alt="Live Demo"/>
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?logo=python"/>
  <img src="https://img.shields.io/badge/LLM-Groq-orange"/>
  <img src="https://img.shields.io/badge/Orchestration-LangGraph-green"/>
  <img src="https://img.shields.io/badge/Research-Tavily-blueviolet"/>
  <img src="https://img.shields.io/badge/Frontend-Streamlit-red?logo=streamlit"/>
  <img src="https://img.shields.io/badge/Image_Generation-Cloudflare_FLUX-orange"/>
</p>

---

## 🌟 Key Highlights

- 🧠 **Agentic Workflow Architecture:** LangGraph StateGraph coordinates routing, research, planning, writing, and content processing.
- 🔀 **Five-Task Content Generation:** Decomposes a blog into five focused writing tasks, processed sequentially through a dedicated Worker node.
- 🔎 **Autonomous Web Research:** Uses Tavily Search to retrieve relevant evidence for research-driven content.
- 🎯 **Intelligent Routing:** Supports `closed_book`, `hybrid`, and `open_book` execution strategies.
- 🧩 **Modular Reducer Subgraph:** Separates content merging, image planning, and image generation.
- 🎨 **AI Image Generation:** Integrates Cloudflare Workers AI with FLUX Schnell.
- 🛡️ **API Reliability:** Implements request locking, throttling, and rate-limit retry delays.
- 📊 **Live Execution Dashboard:** Provides Plan, Evidence, Markdown Preview, Images, and Logs views.
- 📥 **Multi-Format Export:** Downloads generated content as Markdown, DOCX, and ZIP.
- 🗂️ **Blog History Management:** Supports viewing, loading, and deleting previously generated blogs.

---

## 📌 Project Overview

Creating a high-quality blog involves multiple stages: understanding the topic, researching information, developing an outline, writing structured content, and preparing relevant visuals.

This project integrates these stages into a single agentic AI application.

A user provides a topic and generation preferences. The system routes the request, optionally performs web research, creates a structured five-task writing plan, generates the content, processes image requirements, and delivers the final blog through an interactive Streamlit interface.

**The core engineering focus is modular agent orchestration, conditional routing, structured state management, external AI integrations, and end-to-end content delivery.**

## 📊 Project at a Glance

| Component | Implementation |
|---|---|
| Agent orchestration | LangGraph StateGraph |
| LLM | Groq — `openai/gpt-oss-120b` |
| Research engine | Tavily Search |
| Execution strategies | 3 |
| Writing tasks | 5 per generated plan |
| Worker execution | 1 Worker node, sequential |
| Research queries | Up to 3 |
| Research results | Up to 9 before URL deduplication |
| Planned images | Maximum 2 |
| Image generation | Cloudflare Workers AI — FLUX Schnell |
| Request spacing | Minimum 10 seconds |
| Rate-limit attempts | Up to 3 |
| Frontend | Streamlit |
| Export formats | Markdown, DOCX, ZIP |
| Storage | Local Markdown and image files |

*These figures describe configured workflow limits, not measured performance benchmarks.*

---

# 🏗️ System Architecture

## 1. End-to-End Agentic AI Architecture

The following architecture illustrates the complete journey from user input to final blog delivery. It separates the user interface, orchestration layer, research integration, content-generation pipeline, image-generation service, and output layer.

```mermaid
flowchart TB

    USER(["👤 USER<br/>Blog Topic & Preferences"])

    subgraph FRONTEND["🖥️ PRESENTATION LAYER — STREAMLIT"]
        direction LR
        UI["Interactive Dashboard"]
        CONFIG["Generation Settings"]
        MONITOR["Live Workflow Views<br/>Plan • Evidence • Logs"]
        EXPORT["Export & Blog History"]
        UI --> CONFIG
        CONFIG --> MONITOR
        MONITOR --> EXPORT
    end

    subgraph ORCHESTRATION["🧠 AGENT ORCHESTRATION LAYER — LANGGRAPH"]
        direction TB
        ROUTER{"🎯 Intelligent Router"}
        MODE["Execution Strategy<br/>Closed Book • Hybrid • Open Book"]
        RESEARCH["🔎 Research Node"]
        ORCH["📋 Orchestrator<br/>Generate 5 Writing Tasks"]
        WORKER["✍️ Worker Node<br/>Sequential Task Execution"]
        REDUCER["🧩 Reducer Subgraph"]
        ROUTER --> MODE
        MODE -->|"Research required"| RESEARCH
        MODE -->|"No web research"| ORCH
        RESEARCH -->|"Research evidence"| ORCH
        ORCH --> WORKER
        WORKER --> REDUCER
    end

    subgraph SERVICES["☁️ EXTERNAL AI SERVICES"]
        direction LR
        GROQ["⚡ Groq API<br/>GPT-OSS-120B"]
        TAVILY["🌐 Tavily Search<br/>Web Evidence"]
        CLOUDFLARE["🎨 Cloudflare Workers AI<br/>FLUX Schnell"]
    end

    subgraph OUTPUT["📦 CONTENT DELIVERY LAYER"]
        direction LR
        MARKDOWN["📄 Final Markdown"]
        IMAGES["🖼️ Generated Images"]
        DOCX["📝 DOCX Export"]
        ZIP["🗜️ ZIP Package"]
        MARKDOWN --> DOCX
        MARKDOWN --> ZIP
        IMAGES --> ZIP
    end

    USER --> UI
    EXPORT -->|"Topic & settings"| ROUTER
    RESEARCH <-->|"Search requests & results"| TAVILY
    ORCH <-->|"Planning requests"| GROQ
    WORKER <-->|"Section generation"| GROQ
    REDUCER <-->|"Image generation"| CLOUDFLARE
    REDUCER --> MARKDOWN
    REDUCER --> IMAGES
    MARKDOWN --> UI
    IMAGES --> UI

    classDef user fill:#172554,stroke:#60a5fa,color:#ffffff,stroke-width:2px
    classDef frontend fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
    classDef router fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px
    classDef research fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
    classDef agent fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px
    classDef service fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px
    classDef output fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px

    class USER user
    class UI,CONFIG,MONITOR,EXPORT frontend
    class ROUTER,MODE router
    class RESEARCH research
    class ORCH,WORKER,REDUCER agent
    class GROQ,TAVILY,CLOUDFLARE service
    class MARKDOWN,IMAGES,DOCX,ZIP output

    style FRONTEND fill:#eff6ff,stroke:#2563eb,stroke-width:2px
    style ORCHESTRATION fill:#faf5ff,stroke:#9333ea,stroke-width:2px
    style SERVICES fill:#fff7ed,stroke:#ea580c,stroke-width:2px
    style OUTPUT fill:#f0fdfa,stroke:#0f766e,stroke-width:2px
```

## 2. LangGraph Execution Workflow

This diagram focuses on the actual graph execution logic: conditional routing, optional research, task planning, sequential writing, and reducer processing.

```mermaid
flowchart TD

    START(["🚀 START"]) --> ROUTER["🎯 ROUTER NODE"]

    ROUTER --> DECISION{"Select execution mode"}

    DECISION -->|"closed_book"| ORCH["🧠 ORCHESTRATOR"]
    DECISION -->|"hybrid"| RESEARCH["🔎 TAVILY RESEARCH"]
    DECISION -->|"open_book"| RESEARCH

    RESEARCH --> EVIDENCE["📚 Research Evidence"]
    EVIDENCE --> ORCH

    ORCH --> PLAN["📋 Structured Plan<br/>Exactly 5 Tasks"]
    PLAN --> WORKER["✍️ WORKER NODE"]

    subgraph WRITING["📝 SEQUENTIAL CONTENT GENERATION"]
        direction LR
        T1["Task 1"] --> T2["Task 2"]
        T2 --> T3["Task 3"]
        T3 --> T4["Task 4"]
        T4 --> T5["Task 5"]
    end

    WORKER --> T1
    T5 --> COLLECT["📥 Collect Generated Sections"]
    COLLECT --> REDUCER["🧩 REDUCER SUBGRAPH"]
    REDUCER --> END(["🏁 FINAL BLOG"])

    classDef start fill:#172554,stroke:#60a5fa,color:#fff,stroke-width:2px
    classDef routing fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px
    classDef research fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
    classDef writing fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px
    classDef reducer fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px
    classDef finish fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px

    class START start
    class ROUTER,DECISION routing
    class RESEARCH,EVIDENCE research
    class ORCH,PLAN,WORKER,T1,T2,T3,T4,T5,COLLECT writing
    class REDUCER reducer
    class END finish

    style WRITING fill:#faf5ff,stroke:#9333ea,stroke-width:2px
```

**Important implementation detail:** The five tasks are processed sequentially by one Worker node. Parallel worker execution is a potential future enhancement, not a current feature.

## 3. Reducer Subgraph — Content & Image Processing

The Reducer is designed as a separate subgraph so that content consolidation and image processing remain distinct from the main writing workflow.

```mermaid
flowchart TB

    INPUT["📥 Generated Writing Sections"]

    subgraph REDUCER["🧩 REDUCER SUBGRAPH"]
        direction TB

        MERGE["1️⃣ MERGE CONTENT<br/>Consolidate Generated Sections"]
        DECIDE["2️⃣ DECIDE IMAGES<br/>Plan Relevant Visuals"]
        GENERATE["3️⃣ GENERATE & PLACE IMAGES<br/>Create Image Assets"]

        MERGE --> DECIDE
        DECIDE --> GENERATE
    end

    subgraph IMAGE_SERVICE["🎨 IMAGE GENERATION PIPELINE"]
        direction LR
        PROMPT["Image Prompt"]
        API["Cloudflare Workers AI"]
        FLUX["FLUX Schnell"]
        VALIDATE["PNG Signature Validation"]
        SAVE["Save Image Locally"]

        PROMPT --> API --> FLUX --> VALIDATE --> SAVE
    end

    OUTPUT["📄 Final Markdown Blog"]
    ASSETS["🖼️ Image Assets"]

    INPUT --> MERGE
    GENERATE --> PROMPT
    SAVE --> ASSETS
    GENERATE --> OUTPUT
    ASSETS --> OUTPUT

    classDef input fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
    classDef reducer fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px
    classDef image fill:#fce7f3,stroke:#db2777,color:#831843,stroke-width:2px
    classDef output fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px

    class INPUT input
    class MERGE,DECIDE,GENERATE reducer
    class PROMPT,API,FLUX,VALIDATE,SAVE image
    class OUTPUT,ASSETS output

    style REDUCER fill:#faf5ff,stroke:#9333ea,stroke-width:2px
    style IMAGE_SERVICE fill:#fdf2f8,stroke:#db2777,stroke-width:2px
```

---

## ⚙️ Workflow Component Breakdown

| Component | Responsibility |
|---|---|
| Router | Determines the execution strategy. |
| Research Node | Retrieves relevant web evidence when required. |
| Orchestrator | Converts the topic into five writing tasks. |
| Worker Node | Generates each writing task sequentially. |
| Reducer | Consolidates generated sections. |
| Image Planner | Determines image requirements. |
| Image Generator | Generates and validates image assets. |
| Streamlit Frontend | Presents the workflow and generated results. |

## 🎯 Intelligent Execution Strategies

| Strategy | How It Works |
|---|---|
| `closed_book` | Uses the LLM without Tavily web research. |
| `hybrid` | Combines LLM knowledge with web research using a broader recency window. |
| `open_book` | Uses web research with a recent-information-focused recency window. |

The research component supports up to three search queries, with up to three results per query. Duplicate URLs are removed before evidence is passed to the writing workflow.

---

## 💡 Engineering Challenges & Solutions

### 1. Designing a Modular Agentic Workflow

**Challenge:** Managing routing, optional research, content planning, writing, and image generation in one unstructured chain would make the application difficult to maintain and extend.

**Solution:**
- Implemented LangGraph `StateGraph`.
- Separated workflow responsibilities into dedicated nodes.
- Added conditional routing for three execution strategies.
- Used structured state to pass information between workflow stages.
- Created a dedicated Reducer subgraph.

**Engineering concepts:** Agent orchestration, graph-based workflows, conditional routing, and state management.

### 2. Managing Multi-Section Content Generation

**Challenge:** Generating a complete blog in one response makes it harder to control the structure and organize individual sections.

**Solution:**
- Designed an Orchestrator that generates exactly five writing tasks.
- Used a dedicated Worker node to process tasks sequentially.
- Collected generated sections into a structured result.
- Passed the collected content to the Reducer.
- Added explicit validation to detect empty worker responses.

**Engineering concepts:** Task decomposition, structured generation, content aggregation, and validation.

### 3. Handling LLM API Rate Limits

**Challenge:** Repeated model calls can encounter API rate limits and interrupt multi-stage generation.

**Solution:**
- Implemented a global request lock.
- Enforced a minimum 10-second interval between requests.
- Added up to three attempts for rate-limit errors.
- Applied increasing retry delays beginning at 30 seconds.

**Engineering concepts:** Request throttling, retry strategies, error handling, and API reliability.

### 4. Integrating AI Image Generation

**Challenge:** Generated images must be validated, saved, and correctly referenced in the final Markdown document.

**Solution:**
- Created a separate image-planning stage.
- Integrated Cloudflare Workers AI with FLUX Schnell.
- Validated generated image data using the PNG signature.
- Saved image files locally.
- Replaced image placeholders with generated image references.
- Included fallback handling when image generation fails.

**Engineering concepts:** External API integration, binary data validation, file management, and Markdown processing.

### 5. Delivering a Complete User Experience

**Challenge:** Users need more than generated text. They should be able to inspect research, monitor execution, revisit previous blogs, and export their work.

**Solution:**
- Developed an interactive Streamlit dashboard.
- Added dedicated Plan, Evidence, Markdown Preview, Images, and Logs views.
- Implemented blog history management.
- Added Markdown, DOCX, and ZIP export functionality.

**Engineering concepts:** Full-stack integration, document processing, file handling, and application design.

---

## 🛠️ Technology Stack

| Technology | Role |
|---|---|
| Python | Core development language |
| LangGraph | Agent orchestration and graph-based workflow |
| LangChain Core | LLM integration components |
| Groq | LLM inference |
| GPT-OSS-120B | Planning and content generation |
| Tavily Search | Web research and evidence retrieval |
| Cloudflare Workers AI | Image-generation service |
| FLUX Schnell | AI image generation |
| Streamlit | Interactive frontend |
| Pydantic | Structured data validation |
| Python-dotenv | Environment configuration |
| Requests | HTTP communication |
| python-docx | DOCX generation |
| Mermaid | Architecture diagrams |

---

## 🖥️ Application Features

### Interactive Dashboard

| View | Functionality |
|---|---|
| 📋 Plan | Inspect the generated writing plan. |
| 🔎 Evidence | Review research evidence. |
| 📝 Markdown Preview | Read the generated blog. |
| 🎨 Images | View generated visuals. |
| 📊 Logs | Monitor workflow execution. |

### Export & History

- Download generated blogs as Markdown.
- Export content as DOCX.
- Download ZIP packages containing Markdown and image assets.
- View and load previously generated blogs.
- Delete saved blog entries.

---

## 📂 Project Structure

```text
Autonomous-AI-Research-and-Writing-Agent/
│
├── frontend.py              # Streamlit frontend
├── backend.py               # LangGraph workflow and agent logic
├── requirements.txt         # Python dependencies
├── .env                     # API credentials (not committed)
├── .gitignore
│
├── images/                  # Generated image assets
│
└── *.md                     # Generated blog files
```

---

## 🚀 Installation & Setup

### 1. Clone the Repository

```bash
git clone https://github.com/su1sh2il/Autonomous-AI-Research-and-Writing-Agent.git
cd Autonomous-AI-Research-and-Writing-Agent
```

### 2. Create a Virtual Environment

```bash
python -m venv .venv
```

Activate on Windows:

```bash
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure API Keys

Create a `.env` file:

```env
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
CLOUDFLARE_ACCOUNT_ID=your_cloudflare_account_id
CLOUDFLARE_API_TOKEN=your_cloudflare_api_token
```

Get credentials:

- Groq: https://console.groq.com/keys
- Tavily: https://app.tavily.com/
- Cloudflare: https://dash.cloudflare.com/

### 5. Launch the Application

```bash
streamlit run frontend.py
```

---

## 🚧 Future Improvements

- ⚡ Parallel execution of independent writing tasks.
- 🔁 Dedicated recovery for empty or incomplete worker responses.
- 📚 Improved research source evaluation and citation verification.
- 💾 Database-backed persistent blog history.
- 📈 Token usage and workflow performance monitoring.
- 🧪 Automated unit and end-to-end testing.
- 🚀 Containerization and scalable deployment.

---

## 🧠 Engineering Concepts Demonstrated

- Agentic AI application development
- LangGraph StateGraph architecture
- Conditional routing and workflow orchestration
- Structured state management
- Task decomposition and sequential execution
- LLM integration and API reliability
- Web research and evidence retrieval
- AI image generation
- Markdown and DOCX processing
- Streamlit application development
- File handling and export workflows

---

## 👨‍💻 Author

**Sushil Kumar**

M.Tech — Operations Research & Data Analytics

- GitHub: https://github.com/su1sh2il
- Portfolio: https://patelsushil.github.io/

<p align="center">
  <strong>⭐ If you find this project interesting, consider giving it a star!</strong>
</p>

<p align="center">
  Built with Python • LangGraph • Groq • Tavily • Cloudflare Workers AI • Streamlit
</p>