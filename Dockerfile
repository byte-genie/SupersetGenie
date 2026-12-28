FROM node:22-bookworm-slim AS node

FROM python:3.12-slim-bookworm AS extension-builder
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && pip install --no-cache-dir apache-superset-extensions-cli==0.1.0

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./frontend/
RUN npm --prefix frontend ci

COPY extension.json ./
COPY backend ./backend
COPY frontend ./frontend
RUN npm --prefix frontend run typecheck \
 && superset-extensions bundle

FROM apache/superset:6.1.0-dev
COPY --chown=superset:superset dev /app/dev
COPY --from=extension-builder --chown=superset:superset /build/dist /app/extension/dist
COPY --from=extension-builder --chown=superset:superset /build/superset-genie-*.supx /app/extension/
USER superset
CMD ["/bin/sh", "/app/dev/start.sh"]
