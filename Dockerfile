# Brieflet in a container: no Python setup needed. Your code stays on your machine; the model is your local Ollama.
#   Linux:      docker run --rm -v "$PWD:/repo" --user "$(id -u):$(id -g)" --add-host=host.docker.internal:host-gateway \
#                 ghcr.io/georgesarkis/brieflet
#   macOS:      docker run --rm -v "$PWD:/repo" ghcr.io/georgesarkis/brieflet
#   PowerShell: docker run --rm -v "${PWD}:/repo" ghcr.io/georgesarkis/brieflet
#   cmd:        docker run --rm -v "%cd%:/repo" ghcr.io/georgesarkis/brieflet
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory '*'
COPY pyproject.toml README.md LICENSE NOTICE /src/
COPY brieflet /src/brieflet
RUN pip install --no-cache-dir /src && rm -rf /src
ENV OLLAMA_URL=http://host.docker.internal:11434 \
    LLAMACPP_URL=http://host.docker.internal:8080 \
    HOME=/tmp
WORKDIR /repo
ENTRYPOINT ["brieflet"]
CMD ["init", "."]
