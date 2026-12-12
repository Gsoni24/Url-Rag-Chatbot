import os

import chromadb
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate

load_dotenv()

PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "You answer questions about Kubernetes using ONLY the context given below.\n"
     "If the context does not contain the answer, reply with exactly the single word: REFUSED\n"
     "Never use knowledge from outside the context."),
    ("human",
     "### CONTEXT:\n{context}\n\n"
     "### QUESTION:\n{question}\n\n"
     "### ANSWER (no preamble):")
])


class Chain:
    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise EnvironmentError("GROQ_API_KEY is not set.")

        self.llm = init_chat_model(
            model="openai/gpt-oss-120b",
            model_provider="groq",
            api_key=api_key,
            temperature=0            # 0 = the model repeats the same answer for the same question
        )

        client = chromadb.PersistentClient(path="data/chroma")
        self.collection = client.get_or_create_collection("k8s_docs")

    def answer(self, question):
        """Find the 3 most relevant chunks, then ask the LLM to answer from those chunks only."""
        if self.collection.count() == 0:
            raise Exception("ChromaDB is empty. Run: uv run python app/scraper.py")

        result = self.collection.query(query_texts=[question], n_results=3)
        documents, metadatas = result["documents"][0], result["metadatas"][0]

        chain = PROMPT | self.llm
        answer = chain.invoke({"context": "\n\n".join(documents), "question": question}).content

        if answer.strip().upper().startswith("REFUSED"):
            return {"answer": None, "refused": True, "sources": []}

        # sources come from the stored chunks, not from the LLM, so the model cannot invent them
        return {"answer": answer.strip(), "refused": False,
                "sources": [{"url": m["url"], "heading": m["heading"]} for m in metadatas]}
