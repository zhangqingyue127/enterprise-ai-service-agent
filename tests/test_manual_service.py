from enterprise_agent.rag.efficient import ManualService


def test_cache_is_bounded_to_service_lifetime_and_sources(monkeypatch):
    from enterprise_agent.rag import efficient

    class Encoder:
        calls = 0

        def embed_query(self, question):
            self.calls += 1
            return [1.0]

    monkeypatch.setattr(efficient, "checked_docs", lambda: {"git-status": {"source_url": "public"}})
    monkeypatch.setattr(efficient, "manual_index", lambda *args: None)
    monkeypatch.setattr(efficient, "retrieve", lambda *a, **kw: [
        {"doc_id": "git-status", "start": 0, "end": 6, "text": "status"}])
    enc = Encoder()
    service = ManualService(enc)
    assert service.search("show --short")["cache"] == "miss"
    assert service.search("Please show --short")["cache"] == "semantic"
    assert service.search("Please show --short")["cache"] == "semantic" and enc.calls == 2
    assert service.search("Please show --SHORT")["cache"] == "miss"
    assert ManualService(enc).search("show --short")["cache"] == "miss"
    cached = service.search("show --short")
    cached["passages"][0]["text"] = "changed by caller"
    assert service.search("show --short")["passages"][0]["text"] == "status"
    assert service.isolated_cache().search("show --short")["cache"] == "miss"
    for i in range(65):
        service.search(f"item {i}")
    assert len(service.hits) == len(service.compacted) == 64 and service.search("show --short")["cache"] == "miss"
