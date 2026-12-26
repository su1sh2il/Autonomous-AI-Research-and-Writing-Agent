# 🚀 Autonomous AI Research & Writing Agent

<p align="center">
  <strong>Transform a simple topic into a structured, research-backed blog with AI-powered planning, research, content generation, and image creation.</strong>
</p>

<p align="center">
  <a href="https://autonomous-ai-research-and-writing-agent-lkeb6u9e3bnkjkbytmo2d.streamlit.app/">
    <img src="https://img.shields.io/badge/🚀_LIVE_DEMO-Open_Autonomous_AI_Agent-brightgreen?style=for-the-badge" alt="Live Demo"/>
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-blue?logo=python" alt="Python"/>
  <img src="https://img.shields.io/badge/LLM-Groq-orange" alt="Groq"/>
  <img src="https://img.shields.io/badge/Orchestration-LangGraph-green" alt="LangGraph"/>
  <img src="https://img.shields.io/badge/Research-Tavily-blueviolet" alt="Tavily"/>
  <img src="https://img.shields.io/badge/Frontend-Streamlit-red?logo=streamlit" alt="Streamlit"/>
  <img src="https://img.shields.io/badge/Image_Generation-Cloudflare_FLUX-orange" alt="Cloudflare FLUX"/>
</p>

---

## 🌟 Key Highlights

- 🧠 **State-Driven Agentic Architecture:** Built using LangGraph `StateGraph` to coordinate routing, research, planning, writing, and content reduction through a structured workflow.
- 🔀 **Five-Task Content Generation:** Automatically creates five writing tasks and processes them sequentially through a dedicated Worker node.
- 🔎 **Autonomous Web Research:** Integrates Tavily Search to retrieve relevant research evidence based on the selected execution strategy.
- 🎯 **Intelligent Query Routing:** Supports three execution strategies: `closed_book`, `hybrid`, and `open_book`.
- 📝 **Structured Blog Generation:** Converts a user-provided topic into an organized, multi-section blog.
- 🎨 **AI-Powered Image Generation:** Integrates Cloudflare Workers AI with the FLUX image-generation model to create relevant blog visuals.
- 🧩 **Dedicated Reducer Subgraph:** Separates content merging, image planning, and image generation into a dedicated processing pipeline.
- 🛡️ **API Rate-Limit Handling:** Implements request throttling, request locking, and retry delays to handle LLM rate-limit errors.
- 📊 **Live Execution Monitoring:** Streamlit dashboard provides Plan, Evidence, Markdown Preview, Images, and Logs views.
- 📥 **Multiple Export Formats:** Export generated blogs as Markdown, DOCX, or ZIP packages.
- 🗂️ **Blog History Management:** Save, load, view, and delete previously generated blog content.

---

## 📌 Project Overview

Traditional blog creation often involves several disconnected activities: topic research, outlining, writing, editing, and finding suitable visuals.

This project brings these activities together in an AI-powered workflow.

The application accepts a topic and execution preferences, routes the request through a LangGraph workflow, optionally collects web research, generates a structured writing plan, produces content, and processes images before delivering the final blog.

Rather than building a simple LLM chatbot, this project focuses on **agent orchestration, state management, conditional execution, API reliability, and end-to-end content delivery**.

## 📊 Project at a Glance

| Component | Implementation |
|---|---|
| Agent orchestration | LangGraph StateGraph |
| Language model | Groq — `openai/gpt-oss-120b` |
| Research integration | Tavily Search |
| Routing strategies | 3 execution modes |
| Writing plan | 5 generated tasks |
| Worker execution | 1 Worker node, sequential processing |
| Research configuration | Up to 3 search queries |
| Evidence retrieval | Up to 3 results per query, up to 9 before URL deduplication |
| Image planning | Maximum 2 planned images |
| Image generation | Cloudflare Workers AI — FLUX Schnell |
| API reliability | 10-second minimum request spacing and up to 3 attempts for rate-limit errors |
| Frontend | Streamlit |
| Document export | Markdown, DOCX, ZIP |
| Content storage | Local Markdown and image files |

*These are implementation limits and configuration values, not measured performance benchmarks.*

---

## 🏗️ System Architecture

The application is organized into a main LangGraph workflow and a dedicated Reducer subgraph.

### 1. Main Agent Architecture

```mermaid
flowchart TD
    A([🚀 User Input]) --> B[🎯 Router Node]
    
    B --> C{Execution Strategy}
    
    C -->|closed_book| D[🧠 Orchestrator]
    C -->|hybrid| E[🔎 Tavily Research]
    C -->|open_book| E
    
    E --> F[📚 Research Evidence]
    F --> D
    
    D --> G[📋 Generate 5 Writing Tasks]
    G --> H[✍️ Worker Node]
    
    H --> I[Task 1]
    I --> J[Task 2]
    J --> K[Task 3]
    K --> L[Task 4]
    L --> M[Task 5]
    
    M --> N[🧩 Reducer Subgraph]
    
    N --> O[📄 Final Markdown Blog]
    O --> P([📦 Output & Export])

    classDef input fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
    classDef routing fill:#fef3c7,stroke:#d97706,color:#78350f,stroke-width:2px
    classDef research fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
    classDef writing fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px
    classDef reducer fill:#ffedd5,stroke:#ea580c,color:#7c2d12,stroke-width:2px
    classDef output fill:#ccfbf1,stroke:#0f766e,color:#134e4a,stroke-width:2px
    
    class A input
    class B,C routing
    class E,F research
    class D,G,H,I,J,K,L,M writing
    class N reducer
    class O,P output
```

### 2. Five-Task Content Generation Workflow

The Orchestrator creates five focused writing tasks. The Worker node processes these tasks one after another and collects their outputs.

```mermaid
flowchart TD
    A[🧠 Orchestrator] --> B[📋 Generate Writing Plan]
    B --> C[✍️ Worker Node]
    
    C --> D[Task 1]
    D --> E[Task 2]
    E --> F[Task 3]
    F --> G[Task 4]
    G --> H[Task 5]
    
    H --> I[📚 Collect Generated Sections]
    I --> J[🧩 Pass Content to Reducer]
    
    classDef plan fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
    classDef task fill:#f3e8ff,stroke:#9333ea,color:#581c87,stroke-width:2px
    classDef result fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
    
    class A,B plan
    class C,D,E,F,G,H task
    class I,J result
```

### 3. Reducer Subgraph Architecture

The Reducer is responsible for consolidating generated content and handling the image workflow.

```mermaid
flowchart TD
    A[📥 Generated Sections] --> B[🧩 Merge Content]
    B --> C[🎨 Decide Image Requirements]
    C --> D[🖼️ Generate & Place Images]
    D --> E[📄 Final Markdown]
    
    D --> F[☁️ Cloudflare Workers AI]
    F --> G[⚡ FLUX Schnell]
    G --> H[🖼️ Validate PNG Output]
    H --> I[📁 Save Image Assets]
    I --> E
    
    classDef content fill:#dbeafe,stroke:#2563eb,color:#172554,stroke-width:2px
    classDef image fill:#fce7f3,stroke:#db2777,color:#831843,stroke-width:2px
    classDef output fill:#dcfce7,stroke:#16a34a,color:#14532d,stroke-width:2px
    
    class A,B,E content
    class C,D,F,G,H,I image
```

---

## ⚙️ How the Application Works

| Stage | Component | Responsibility |
|---|---|---|
| 1 | User Input | Accepts the topic and generation preferences. |
| 2 | Router | Selects the appropriate execution strategy. |
| 3 | Research | Retrieves web evidence when required. |
| 4 | Orchestrator | Creates a structured plan containing five writing tasks. |
| 5 | Worker | Generates each section sequentially using the LLM. |
| 6 | Reducer | Merges the generated sections and prepares image placement. |
| 7 | Image Generation | Generates and validates image assets using Cloudflare Workers AI. |
| 8 | Output | Produces the final Markdown blog and exportable files. |

---

## 🎯 Intelligent Execution Strategies

The Router determines how the application should handle the user's topic.

| Strategy | Description |
|---|---|
| `closed_book` | Generates content using the language model without Tavily web research. |
| `hybrid` | Combines model knowledge with web research using a broader recency window. |
| `open_book` | Uses web research with a recent-information-focused recency window. |

The research component can execute up to three search queries, retrieve up to three results per query, and remove duplicate URLs before passing evidence to the writing workflow.

---

## 💡 Engineering Challenges & Solutions

Building an end-to-end agentic application involved more than connecting an LLM to a user interface. The following engineering challenges required careful workflow design and implementation.

### 1. Designing a Structured Agent Workflow

**Challenge:**  
A simple sequential LLM chain would make it difficult to manage routing decisions, optional research, content planning, and image processing as separate responsibilities.

**Solution:**
- Implemented LangGraph `StateGraph` to organize the application into dedicated nodes.
- Introduced a Router to select the execution strategy.
- Separated research, orchestration, and writing responsibilities.
- Used structured application state to pass information between workflow stages.
- Implemented a dedicated Reducer subgraph for final content processing.

**Engineering value:** Modular workflow design, conditional routing, state management, and graph-based orchestration.

### 2. Maintaining Structured Content Across Multiple Writing Tasks

**Challenge:**  
Generating a complete blog in one LLM response can make it difficult to organize content into focused sections and consolidate the results.

**Solution:**
- Designed an Orchestrator that generates exactly five writing tasks.
- Used a dedicated Worker node to process each task sequentially.
- Collected generated sections into a structured result.
- Passed the collected content to the Reducer for consolidation.
- Added an explicit empty-content check to detect unsuccessful worker responses.

**Engineering value:** Task decomposition, structured generation, content aggregation, and output validation.

### 3. Handling LLM API Rate Limits

**Challenge:**  
Repeated LLM requests can encounter API rate limits, interrupting multi-stage content generation.

**Solution:**
- Implemented a global request lock to control access to the LLM request function.
- Enforced a minimum 10-second interval between requests.
- Added up to three attempts for rate-limit errors.
- Used increasing retry delays, beginning with 30 seconds and then 60 seconds.

**Engineering value:** API throttling, controlled request execution, and retry-based error handling.

### 4. Integrating AI-Generated Images into Markdown

**Challenge:**  
Generating images is only one part of the problem. The application must also validate the generated response, save the image, and place it correctly in the final blog.

**Solution:**
- Designed an image-planning stage to identify image requirements.
- Integrated Cloudflare Workers AI using the FLUX Schnell model.
- Validated generated image data using the PNG file signature.
- Saved image assets locally.
- Replaced image placeholders with the corresponding generated image references.
- Included fallback handling when image generation fails.

**Engineering value:** External AI service integration, binary-response validation, file management, and Markdown processing.

### 5. Building an End-to-End Content Delivery Interface

**Challenge:**  
A generated blog is not sufficient if users cannot inspect the research, monitor execution, revisit earlier results, or export their work.

**Solution:**
- Developed an interactive Streamlit interface.
- Organized the application into Plan, Evidence, Markdown Preview, Images, and Logs views.
- Implemented blog history management.
- Added Markdown, DOCX, and ZIP export functionality.
- Supported image assets alongside generated Markdown content.

**Engineering value:** Full-stack integration, document generation, file handling, and user-oriented application design.

---

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| **Python** | Core application development |
| **LangGraph** | State-driven agent orchestration and workflow management |
| **Groq** | LLM inference |
| **GPT-OSS-120B** | Blog planning and content generation |
| **LangChain Core** | LLM integration and application components |
| **Tavily Search** | Web research and evidence retrieval |
| **Cloudflare Workers AI** | AI image generation service |
| **FLUX.1 Schnell** | Image generation model |
| **Streamlit** | Interactive frontend |
| **Pydantic** | Structured data validation |
| **Python-dotenv** | Environment variable management |
| **Requests** | HTTP communication with external services |
| **python-docx** | DOCX document generation |
| **Mermaid** | Architecture and workflow diagrams |

---

## 🖥️ Application Features

### Interactive Streamlit Dashboard

The application provides dedicated views for inspecting the generation process and its results.

| Interface | Functionality |
|---|---|
| 📋 Plan | View the generated writing plan. |
| 🔎 Evidence | Inspect research evidence retrieved through Tavily. |
| 📝 Markdown Preview | Review the generated blog. |
| 🎨 Images | View generated image assets. |
| 📊 Logs | Monitor workflow execution and application logs. |

### Export & History Management

- Download the generated blog as a Markdown file.
- Export the blog as a DOCX document.
- Download a ZIP package containing Markdown and image assets.
- View previously generated blogs.
- Load and delete saved blog entries.

---

## 📂 Project Structure

```text
Autonomous-AI-Research-and-Writing-Agent/
│
├── frontend.py              # Streamlit user interface
├── backend.py               # LangGraph agent workflow
├── requirements.txt         # Python dependencies
├── .env                     # API credentials (not committed)
├── .gitignore               # Excluded files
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

Activate it on Windows:

```bash
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
CLOUDFLARE_ACCOUNT_ID=your_cloudflare_account_id
CLOUDFLARE_API_TOKEN=your_cloudflare_api_token
```

Obtain API credentials:

- Groq: https://console.groq.com/keys
- Tavily: https://app.tavily.com/
- Cloudflare: https://dash.cloudflare.com/

### 5. Run the Application

```bash
streamlit run frontend.py
```

Open the local URL displayed in your terminal.

---

## 🔐 Security & Configuration

- API keys are loaded through environment variables.
- Keep `.env` out of version control.
- Configure the Cloudflare token with the required Workers AI permissions.
- Do not commit private credentials or generated sensitive data.

Recommended `.gitignore` entries:

```gitignore
.env
.venv/
__pycache__/
*.pyc
```

---

## 🚧 Future Improvements

- ⚡ Introduce parallel worker execution for independent writing tasks.
- 🔁 Add dedicated recovery and retry mechanisms for empty or incomplete worker responses.
- 📚 Improve research source evaluation and citation verification.
- 💾 Add persistent database-backed blog and execution history.
- 📈 Introduce workflow performance monitoring and token-usage tracking.
- 🧪 Add automated testing for individual graph nodes and end-to-end workflows.
- 🚀 Explore containerization and scalable deployment.

---

## 🧠 Key Engineering Concepts Demonstrated

This project demonstrates practical implementation of:

- Agentic AI application development
- LangGraph StateGraph orchestration
- Conditional workflow routing
- Structured state management
- Task decomposition and sequential execution
- LLM API integration
- Web research integration
- Rate-limit handling and retry strategies
- AI image generation
- Markdown and DOCX document processing
- Streamlit application development
- File handling and export workflows

---

## 👨‍💻 Author

**Sushil Kumar**

M.Tech — Operations Research & Data Analytics

Interested in Artificial Intelligence, Machine Learning, Data Science, and Agentic AI.

- GitHub: https://github.com/su1sh2il
- Portfolio: https://patelsushil.github.io/

---

<p align="center">
  <strong>⭐ If you find this project interesting, consider giving it a star!</strong>
</p>

<p align="center">
  Built with Python, LangGraph, Groq, Tavily, Cloudflare Workers AI, and Streamlit.
</p>