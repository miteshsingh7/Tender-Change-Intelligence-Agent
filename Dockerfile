FROM python:3.12-slim
WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-full.txt && useradd -m desk && mkdir downloads && chown desk downloads
COPY *.py sheet.css ./
COPY data ./data
COPY .streamlit/config.toml .streamlit/config.toml
USER desk
CMD ["python","-m","streamlit","run","app.py","--server.address=0.0.0.0"]
