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
FROM nginx:1.30.7-alpine AS prod

# Packages the base ships carry HIGH CVEs whose fixes Alpine has released;
# they are upgraded here until an nginx tag ships them, then each goes, and
# `make scan` shows it is safe to drop (docs/decisions/0015):
#   busybox, busybox-binsh, ssl_client 1.37.0-r31   CVE-2026-140044
#   libcrypto3, libssl3 3.5.9-r0                    CVE-2026-107494, CVE-2026-124709
#   libxml2 2.13.9-r2                               CVE-2026-11979, -86138, -86144
# Named, not pinned: Alpine keeps only the newest build of a package, so a pin
# stops resolving when the next one lands.
RUN apk upgrade --no-cache busybox busybox-binsh ssl_client libcrypto3 libssl3 libxml2

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

# Default nginx CMD ("nginx -g 'daemon off;'") is correct.
