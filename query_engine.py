import os
import re
from dotenv import load_dotenv
from langchain_community.vectorstores import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI

# 1. Import TavilySearch directly instead of the hidden Wrapper
from langchain_tavily import TavilySearch

load_dotenv()


def guide_source(doc):
    """Describe where a passage came from. PyMuPDFLoader counts pages from 0; PDF viewers count from 1."""
    path = str(doc.metadata.get("source") or "Unknown guide")
    page = doc.metadata.get("page")
    return {
        "type": "guide",
        "title": re.split(r"[\\/]", path)[-1],
        "page": page + 1 if isinstance(page, int) else None,
        "url": None,
    }


def search_web(user_query: str):
    """Return Tavily results as a list. Raise if the search failed, so it isn't mistaken for 'nothing found'."""
    if not os.getenv("TAVILY_API_KEY"):
        raise RuntimeError("Web search needs a Tavily key. Add TAVILY_API_KEY to your .env file and restart the app.")

    # TavilySearch reads TAVILY_API_KEY from the environment
    response = TavilySearch(max_results=3, search_depth="advanced").invoke({"query": user_query})

    if isinstance(response, dict):
        if "error" in response:
            raise RuntimeError(f"Web search failed: {response['error']}")
        return response.get("results", [])
    return []  # Tavily returns a plain message when it finds nothing


def ask_oracle(user_query: str):
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_dir = os.path.join(base_dir, "oracle_tax_db")
    
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-2")
    vector_db = Chroma(persist_directory=db_dir, embedding_function=embeddings)
    llm = ChatGoogleGenerativeAI(model="gemini-3.8-flash", temperature=0.0)

    print("🔍 Checking local PDF database...")
    local_docs = vector_db.similarity_search(user_query, k=3)

    # Number every passage so the answer can point back to the exact page or link
    sources = [guide_source(doc) for doc in local_docs]
    pdf_context = "\n\n".join(f"[{n}] {doc.page_content}" for n, doc in enumerate(local_docs, start=1))

    router_prompt = (
        "Analyze the User Query and the provided PDF Context.\n"
        "Can the query be completely and accurately answered using ONLY this PDF context?\n"
        "Reply with exactly one word: 'YES' or 'NO'.\n\n"
        f"PDF Context:\n{pdf_context}\n\n"
        f"User Query: {user_query}"
    )
    
    # 🛠️ FIXED ROUTING SECTION START (Replaced the single line causing list.strip() error)
    response_router = llm.invoke([("user", router_prompt)])

    # Safely extract text if Gemini returns a list of blocks instead of a raw string
    if isinstance(response_router.content, list):
        raw_text = "".join([block.get("text", "") if isinstance(block, dict) else str(block) for block in response_router.content])
    else:
        raw_text = str(response_router.content)

    routing_decision = raw_text.strip().upper()
    # 🛠️ FIXED ROUTING SECTION END

    web_context = ""
    if "NO" in routing_decision:
        print("🌐 PDF context is insufficient. Triggering Tavily Web Search...")

        web_passages = []
        for result in search_web(user_query):
            url = result.get("url", "")
            title = result.get("title") or url
            sources.append({"type": "web", "title": title, "page": None, "url": url})
            web_passages.append(f"[{len(sources)}] {title}\n{url}\n{result.get('content', '')}")
        web_context = "\n\n".join(web_passages)
    else:
        print("✅ Found sufficient answer in local PDFs. Skipping Web Search.")

    system_prompt = (
        "You are a strict financial and tax compliance assistant. You answer questions "
        "using ONLY the verified contexts provided below.\n\n"
        "STRICT RULES:\n"
        "1. Ground every claim you make using the provided data.\n"
        "2. If the answer cannot be confidently answered from either context, explicitly reply with: "
        "'I am sorry, but I cannot find authentic or verifiable information on this topic.'\n"
        "3. Do NOT make assumptions or use pre-trained creative knowledge.\n"
        "4. Each passage starts with a number in square brackets. After each claim, cite the passages "
        "that support it, like [1] or [1][4]. Never cite a number that is not in the context.\n\n"
        f"--- START LOCAL PDF CONTEXT ---\n{pdf_context}\n--- END LOCAL PDF CONTEXT ---\n\n"
    )
    
    if web_context:
        system_prompt += f"--- START WEB SEARCH CONTEXT ---\n{web_context}\n--- END WEB SEARCH CONTEXT ---\n"

    print("🤖 Processing final grounded response...")
    
    # We apply the same safety unwrap logic to the final answer just in case
    response_final = llm.invoke([
        ("system", system_prompt),
        ("human", user_query)
    ])
    
    if isinstance(response_final.content, list):
        final_answer = "".join([block.get("text", "") if isinstance(block, dict) else str(block) for block in response_final.content])
    else:
        final_answer = str(response_final.content)

    # Keep the sources the answer cites. If it cites none, list everything that was checked.
    cited_numbers = {
        int(n)
        for group in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", final_answer)
        for n in group.split(",")
    }
    numbered = [{"number": n, **source} for n, source in enumerate(sources, start=1)]
    cited = [source for source in numbered if source["number"] in cited_numbers]

    cited_types = {source["type"] for source in cited}
    if cited_types == {"guide", "web"}:
        data_source = "Combined"
    elif cited_types == {"web"} or (not cited and "NO" in routing_decision):
        data_source = "Live Web Search"
    else:
        data_source = "Public user guides"

    return {
        "answer": final_answer,
        "source": data_source,
        "sources": cited or numbered,
        "cited": bool(cited),
    }


if __name__ == "__main__":
    # Test sample query
    query = "What are the latest updates on tax rulings for Oracle contracts or software licenses?"
    answer = ask_oracle(query)
    print("\n📝 ANSWER:\n", answer["answer"])
    print("\n📚 SOURCES:" if answer["cited"] else "\n📚 CHECKED, NOT CITED:")
    for source in answer["sources"]:
        location = source["url"] or (f"page {source['page']}" if source["page"] else "page not recorded")
        print(f"  [{source['number']}] {source['title']}, {location}")
