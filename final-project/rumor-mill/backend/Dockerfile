FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml deploy_app.py demo_scenarios.py live_budget.py ./
COPY rumor_mill ./rumor_mill
RUN pip install --no-cache-dir .
USER 65534:65534
CMD ["sh", "-c", "exec uvicorn --factory deploy_app:create_public_app --host 0.0.0.0 --port ${PORT:-8080}"]
