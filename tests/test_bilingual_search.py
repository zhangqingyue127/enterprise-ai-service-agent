import json

import pytest

from enterprise_agent.rag.bilingual import BilingualSearch, ROOT, bilingual_terms


def test_bilingual_tokens_preserve_flags_and_chinese_substrings():
    assert {"--global", "密钥", "钥匙"} <= set(bilingual_terms("Git --global 密钥匙"))


def test_supplied_translation_searches_the_same_index_and_cites_source():
    service = BilingualSearch()
    translation = "本地仓库的远程仓库名称"
    direct = service.search(translation)
    supplied = service.search("Which remote?", translation=translation)
    assert supplied["passages"] == direct["passages"]
    assert supplied["query_mode"] == "supplied_translation"
    assert supplied["passages"][0]["language"] == "zh"
    for hit in supplied["passages"]:
        source = (ROOT / "data/m13" / f"{hit['doc_id']}.md").read_bytes().decode()
        assert source[hit["start"]:hit["end"]] == hit["text"]
    with pytest.raises(ValueError):
        service.search("Which remote?", translation=" ")


def test_bilingual_corpus_rejects_drift(tmp_path):
    row = json.loads((ROOT / "data/manifests/m13_sources.json").read_text(encoding="utf-8"))[0]
    manifest = tmp_path / "data/manifests/m13_sources.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps([row]), encoding="utf-8")
    doc = tmp_path / row["path"]
    doc.parent.mkdir(parents=True)
    doc.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed M13 document"):
        BilingualSearch(tmp_path)
