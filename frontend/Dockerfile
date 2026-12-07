# syntax=docker/dockerfile:1.7
#
# One Dockerfile, one stage per use (ADR 0001). A machine's compose file picks
# the stage with `build.target`: `local` runs `dev`, every deployed machine
# runs `prod`.
#
#   deps   node_modules from the lockfile, shared by both
#   dev    the Vite dev server; the source is bind-mounted at /app by
#          deploy/local/, and an anonymous volume keeps the image's node_modules
#   test   the source and tests baked in, for make's test targets and gates
#          (ADR 0016)
#   build  the `vite build` bundle
#   prod   nginx serving the bundle and reverse-proxying /api (nginx.conf)

# --- deps --------------------------------------------------------------------
FROM node:22-alpine AS deps

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

# --- dev ---------------------------------------------------------------------
FROM deps AS dev

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# --- test --------------------------------------------------------------------
# The dev dependencies with the source and tests baked in: what `make
# test-unit`, `lint` and `typecheck` run, with nothing mounted (ADR 0016).
FROM deps AS test

COPY . .

# --- build -------------------------------------------------------------------
FROM deps AS build

COPY . .
RUN npm run build

# --- prod --------------------------------------------------------------------
FROM nginx:1.31.0-alpine AS prod

# The base ships Alpine packages with HIGH and CRITICAL CVEs whose fixes Alpine
# has already released (1.31.0-alpine: brotli, c-ares, curl, expat, libuuid,
# libxslt, musl, openssl, pcre2, tiff, zlib, busybox, libxml2, ...). The list
# changes with every nginx tag, so every installed package is upgraded rather
# than a named few; `make scan` is the check (docs/decisions/0015). nginx
# itself comes from nginx.org's repository, which the base image removes after
# installing it, so this never moves nginx's own version.
RUN apk upgrade --no-cache

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

# Default nginx CMD ("nginx -g 'daemon off;'") is correct.
