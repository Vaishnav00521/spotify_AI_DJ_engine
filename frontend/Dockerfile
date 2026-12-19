FROM node:24.24.0-bookworm-slim
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm install -g npm@12.2.3 && npm ci && chown -R node:node /app
COPY --chown=node:node . .

USER 1000:1000
EXPOSE 5173
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:5173/').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"]
CMD ["npm", "run", "dev"]
