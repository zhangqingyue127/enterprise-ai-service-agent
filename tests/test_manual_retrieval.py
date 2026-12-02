from enterprise_agent.rag.manual_retrieval import retrieve, rewrite


def test_parent_interval_matches_source_and_budget():
    text = "0123456789" * 500

    class Candidates:
        def search(self, question, limit):
            assert limit == 12
            return [{"doc_id": "git-example", "start": 500, "end": 2400}]

    hit, = retrieve("example", Candidates(), {"git-example": {"content": text}}, parent=True)
    assert (hit["start"], hit["end"]) == (100, 2100)
    assert hit["text"] == text[100:2100]


def test_rewrite_retains_literal_flag():
    result = rewrite("How can I locate a folder with --show-toplevel?")
    assert "--show-toplevel" in result and "directory" in result
