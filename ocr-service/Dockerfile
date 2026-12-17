# Node runs the service; Python prepares the pages (python/preprocess.py).
FROM node:22-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY python/requirements.txt python/requirements.txt
RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir -r python/requirements.txt

COPY package.json package-lock.json ./
RUN npm ci --omit=dev

COPY src ./src
COPY python ./python

USER node
ENV HOST=0.0.0.0 PORT=3000 PYTHON_COMMAND=/opt/venv/bin/python
EXPOSE 3000
CMD ["node", "src/server.js"]
