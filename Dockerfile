# Cal AI — production container (Hugging Face Spaces, Fly.io, any Docker host).
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Hosts inject PORT (HF Spaces sets 7860); default 8000 locally.
ENV PORT=8000
EXPOSE 8000

# The Gemini key comes from the host's env dashboard, never baked into the image.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
