FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[api]"
COPY data/manifests/m7_git_manuals.json ./data/manifests/
COPY data/processed/m7_git_manuals.jsonl ./data/processed/
USER 65534:65534
EXPOSE 8000
CMD ["python","-m","uvicorn","enterprise_agent.api:app","--host","0.0.0.0","--port","8000","--no-access-log"]
