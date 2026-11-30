FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY report_service ./report_service
EXPOSE 8001
CMD ["uvicorn", "report_service.app:app", "--host", "0.0.0.0", "--port", "8001"]
