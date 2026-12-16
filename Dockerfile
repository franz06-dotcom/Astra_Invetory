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
COPY assets ./assets
COPY reflex.lock ./reflex.lock
EXPOSE 10000
CMD ["sh", "-ec", "export REFLEX_API_URL=\"$RENDER_EXTERNAL_URL\" REFLEX_DEPLOY_URL=\"$RENDER_EXTERNAL_URL\"; exec python -m reflex run --env prod --backend-host 0.0.0.0 --frontend-port \"${PORT:-10000}\""]
