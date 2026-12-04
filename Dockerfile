FROM python:3.11-slim AS runtime
WORKDIR /app
COPY pyproject.toml README.md requirements.service.constraints.txt ./
COPY src ./src
ARG SERVICE_EXTRAS=api,service
RUN pip install --no-cache-dir -c requirements.service.constraints.txt -e ".[$SERVICE_EXTRAS]"
RUN case ",$SERVICE_EXTRAS," in *,documents,*) apt-get update && apt-get install -y --no-install-recommends poppler-utils libgl1 libglib2.0-0 ;; esac
COPY data/manifests/m7_git_manuals.json ./data/manifests/
COPY data/fixtures/tickets/fault_templates.json ./data/fixtures/tickets/
RUN mkdir -p /var/lib/agent && chown 65534:65534 /var/lib/agent
USER 65534:65534
EXPOSE 8000
CMD ["python","-m","uvicorn","enterprise_agent.api:app","--host","0.0.0.0","--port","8000","--no-access-log"]

FROM runtime AS bundled
COPY data/processed/m7_git_manuals.jsonl ./data/processed/
COPY data/processed/documents.jsonl ./data/processed/
