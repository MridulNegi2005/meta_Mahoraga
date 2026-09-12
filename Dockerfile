# Stage 1: Build the React Frontend
FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Build a portable CPU runtime; no CUDA or paid hardware required.
FROM python:3.10-slim-bookworm AS llama-builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fL https://github.com/ggml-org/llama.cpp/archive/refs/tags/b10930.tar.gz | tar xz --strip-components=1
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
    -DGGML_NATIVE=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF \
    && cmake --build build --target llama-server -j2

# Download the pinned base model once during the image build.
FROM python:3.10-slim-bookworm AS model-download
WORKDIR /download
COPY models/manifest.json models/manifest.json
COPY scripts/prepare_cpu_model.py scripts/prepare_cpu_model.py
RUN python scripts/prepare_cpu_model.py

# Stage 2: Setup Python Backend
FROM python:3.10-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=llama-builder /src/build/bin/llama-server /usr/local/bin/llama-server

# Create a non-root user with UID 1000 for Hugging Face Spaces
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR $HOME/app

# Copy requirements and install dependencies
COPY --chown=user:user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user:user requirements-llm.txt .
ARG INSTALL_LLM=false
RUN if [ "$INSTALL_LLM" = "true" ]; then pip install --no-cache-dir -r requirements-llm.txt; fi

# Copy backend files
COPY --chown=user:user . .

COPY --chown=user:user --from=model-download /download/models/qwen2.5-3b-instruct-q4_k_m.gguf ./models/
ENV MAHORAGA_LLM_BACKEND=llama-cpp

# Copy built frontend from Stage 1 into the static directory
COPY --chown=user:user --from=frontend-builder /app/frontend/dist ./frontend/dist

# Expose port 7860
EXPOSE 7860

# Run Uvicorn server on port 7860
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "7860"]
