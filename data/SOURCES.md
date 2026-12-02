# GitHub Docs corpus attribution and provenance

**Creator:** GitHub and the GitHub Docs contributors. **Material:** eight English
documentation articles from docs.github.com, published from the GitHub Docs project.
The upstream repository identifies the documentation and content license as Creative
Commons Attribution 4.0 International. Source links, titles and retrieval timestamps
are attached to each record in the [manifest](manifests/document_sources.csv).
[Upstream licensing statement](https://github.com/github/docs#license) ·
[License text](https://github.com/github/docs/blob/main/LICENSE) ·
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

**Snapshot.** The acquisition script requested the published English article with
`Accept: text/markdown`. Each preserved response has a UTC receipt and SHA-256 digest.
`source_path` is the verified final path on the published site. `revision` is a digest
of that response. The upstream repository commit backing the deployment was not exposed.
The final URL is the reader-facing citation. The initial URL records the whitelist entry.

**Changes made here.** GitHub rendered the articles to Markdown. Local processing
normalized newlines, removed decorative inline SVG icons and replaced platform/tool
wrappers with explicit labels for every alternative. Code block text, headings,
links, examples and notes were retained. Relative links use the source article as
their base. Images or linked articles were not downloaded. The raw bytes, JSON
receipts and processed JSONL are local artifacts ignored by Git.

**Frozen processed JSONL SHA-256**

```text
2f15380888b7a9e302fd4dbebd2778e8b4e5937a3fe4683ea3b1f13b4af25387
```

The [English fixture manifest](fixtures/manifest.json) describes the separate
project-authored test documents. The public corpus build only consumes the eight
registered GitHub responses. The [data report](../docs/DATA_REPORT.md) records source
review and operating limits. Evaluation labels live under `evaluation/`.
