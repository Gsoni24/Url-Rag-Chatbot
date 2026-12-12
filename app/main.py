import requests
import streamlit as st

API_URL = "http://127.0.0.1:8000/ask"


def create_streamlit_app():
    st.title("Kubernetes Docs Q&A")
    question = st.text_input("Ask a question about the Kubernetes docs:")

    if st.button("Ask"):
        try:
            response = requests.post(API_URL, json={"question": question}, timeout=60)
        except requests.exceptions.ConnectionError:
            st.error("Cannot reach the API. Start it first:  uv run uvicorn api:app --app-dir app --port 8000")
            return

        if response.status_code != 200:            # 422 bad question, 502 LLM error, 503 empty database
            st.error(f"API error ({response.status_code}): {response.json().get('detail')}")
            return

        data = response.json()
        if data["refused"]:
            st.warning("The documentation does not cover this question.")
            return

        st.markdown(data["answer"])
        st.subheader("Sources")
        for source in data["sources"]:
            st.markdown(f"- [{source['heading']}]({source['url']})")


if __name__ == "__main__":
    st.set_page_config(page_title="Kubernetes Docs Q&A", page_icon=":book:")
    create_streamlit_app()
