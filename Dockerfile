# One image for every target: local Docker, a remote host over SSH, and a Runpod Pod.
# Modelfiles and the startup script are baked in, so nothing depends on host bind mounts.
ARG OLLAMA_VERSION=latest
FROM ollama/ollama:${OLLAMA_VERSION}

COPY modelfiles/ /modelfiles/
COPY docker/entrypoint.sh /entrypoint.sh
# Strip CRLF in case the repo was checked out on Windows without .gitattributes.
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh

ENV OLLAMA_HOST=0.0.0.0:11434 \
    OLLAMA_KEEP_ALIVE=24h \
    OLLAMA_PULL="qwen2.5:1.5b bge-m3"

EXPOSE 11434
ENTRYPOINT ["/entrypoint.sh"]
