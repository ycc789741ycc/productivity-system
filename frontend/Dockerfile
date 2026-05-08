# syntax=docker/dockerfile:1.7

# --- Builder: install deps and produce static assets --------------------
FROM node:22-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .
RUN npm run build

# --- Runtime: nginx serving the SPA + reverse-proxying the API ----------
FROM nginx:1.27-alpine AS runtime

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

# Default nginx CMD ("nginx -g 'daemon off;'") is correct.
