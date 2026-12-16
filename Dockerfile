FROM node:24-bookworm-slim AS node
FROM python:3.12-slim-bookworm
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 REFLEX_USE_NPM=1 REFLEX_USE_GRANIAN=false ASTRA_SECURE_COOKIES=on
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY rxconfig.py ./
COPY astra ./astra
COPY astra-logo.svg ./assets/astra-logo.svg
COPY elc-004.svg elc-010.svg elc-015.svg elc-021.svg fst-012.svg fst-020.svg fst-031.svg plb-008.svg plb-015.svg plb-022.svg plb-030.svg pnt-003.svg pnt-009.svg pnt-014.svg tls-001.svg tls-002.svg tls-005.svg tls-008.svg tls-011.svg ./assets/products/
COPY package.json package-lock.json ./reflex.lock/
EXPOSE 10000
CMD ["sh", "-ec", "export REFLEX_API_URL=\"$RENDER_EXTERNAL_URL\" REFLEX_DEPLOY_URL=\"$RENDER_EXTERNAL_URL\"; exec python -m reflex run --env prod --backend-host 0.0.0.0 --frontend-port \"${PORT:-10000}\""]
