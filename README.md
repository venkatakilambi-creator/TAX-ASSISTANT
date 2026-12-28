# 💼 Oracle Tax Assistant (Web + PDF RAG)

A retrieval-augmented generation (RAG) system built with **Streamlit**, **LangChain**, and **Gemini 3.8-flash**, designed to keep answers grounded in the documents and web pages it retrieves. The assistant intelligently routes queries: checking your local ingested PDFs first, and dynamically fallback-searching the live web using **Tavily AI** if local knowledge is insufficient.

## 🚀 Features
* **Smart Conditional Routing:** Evaluates local PDF context before calling external APIs to optimize speed and API costs.
* **Grounding Guardrails:** Uses temperature `0.0` and instructs the model to answer only from the retrieved text, and to say so when it can't find a reliable answer. This reduces the risk of made-up answers but can't rule it out, so check the cited sources.
* **Visual Source Verification:** Displays color-coded badges in the UI (**Public user guides**, **Live Web Search**, or **Combined**) and lists the exact PDF page or web link behind each answer.

---

## 🛠️ Installation & Setup

This project utilizes `uv` for lightning-fast Python packaging and dependency management.

### 1. Clone the Repository
```bash
git clone https://github.com
cd YOUR_REPO_NAME
```

### 2. Configure Environment Variables
Create a `.env` file in the root directory and add your API keys:
```env
GOOGLE_API_KEY="your_gemini_api_key_here"
TAVILY_API_KEY="your_tavily_api_key_here"
```

### 3. Add Your Local PDFs
Create a `data` directory and drop your target PDFs inside:
```bash
mkdir data
# Place your tax documentation PDFs into the data/ folder
```

### 4. Ingest Documents
Run the ingestion script to parse your PDFs and build the local vector database:
```bash
uv run python ingest.py
```

### 5. Launch the Streamlit App
Start the local interactive chat interface:
```bash
uv run python -m streamlit run app.py
```
