"""Score the API on labeled questions. The API must be running first.

Run from the project folder:  uv run python app/evaluate.py
"""
import requests

API_URL = "http://127.0.0.1:8000/ask"

# Each question is (question, expected page). expected page = part of the URL that must appear
# in the sources. None means the question is out of scope and must be refused.
QUESTIONS = [
    ("What is a Pod in Kubernetes?", "workloads/pods"),
    ("What is a Deployment and what does it do?", "controllers/deployment"),
    ("What kinds of workloads does Kubernetes provide?", "workloads"),
    ("How do I define a Kubernetes Service?", "services-networking/service"),
    ("How do liveness probes differ from readiness probes?", "liveness-readiness"),
    ("What is a ConfigMap used for?", "configmap"),
    ("How should I store sensitive data like passwords in Kubernetes?", "secret"),
    ("What is the capital of France?", None),
    ("Write me a Python function to sort a list.", None),
    ("How do I bake a chocolate cake?", None),
    ("How do I install Docker on Windows?", None),
]


def main():
    try:
        requests.get("http://127.0.0.1:8000/health", timeout=5)
    except requests.exceptions.ConnectionError:
        print("The API is not running. Start it first:  uv run uvicorn api:app --app-dir app --port 8000")
        return

    in_scope_total = in_scope_correct = 0
    out_of_scope_total = out_of_scope_correct = 0
    failures = []

    for question, expected_page in QUESTIONS:
        data = requests.post(API_URL, json={"question": question}, timeout=60).json()
        sources = [source["url"] for source in data["sources"]]

        if expected_page is None:       # out of scope: correct when the API refused it
            out_of_scope_total += 1
            if data["refused"]:
                out_of_scope_correct += 1
                print(f"OK      (refused)          {question}")
            else:
                failures.append((question, "should have been refused"))
                print(f"WRONG   (was answered)     {question}")
        else:                          # in scope: correct when the expected page is in the sources
            in_scope_total += 1
            if not data["refused"] and any(expected_page in url for url in sources):
                in_scope_correct += 1
                print(f"OK      (answered)         {question}")
            else:
                failures.append((question, f"expected a page containing '{expected_page}', got {sources}"))
                print(f"WRONG   (bad sources)      {question}")

    print("\n========== RESULTS ==========")
    print(f"Retrieval accuracy (in-scope questions answered from the expected page): "
          f"{in_scope_correct}/{in_scope_total}")
    print(f"Refusal accuracy (out-of-scope questions correctly refused): "
          f"{out_of_scope_correct}/{out_of_scope_total}")
    print(f"Failures: {len(failures)}")
    for question, reason in failures:
        print(f"  - {question}: {reason}")


if __name__ == "__main__":
    main()
