"""Measure the repeated compact-excerpt path in isolation from HTTP serialization."""

from statistics import median
from time import perf_counter

from enterprise_agent.rag.efficient import ManualService


def main():
    service = ManualService()
    questions = ("git status --short", "git clone --bare", "git fetch --dry-run", "git log --reverse")
    expected = [service.search(q)["passages"] for q in questions]
    timings = []
    for _ in range(5):
        start = perf_counter()
        for i in range(400):
            assert service.search(questions[i % 4])["passages"] == expected[i % 4]
        timings.append(1000 * (perf_counter() - start) / 400)
    print(f"Median of five 400-call means: {median(timings):.4f} ms per warm lookup")


if __name__ == "__main__":
    main()
