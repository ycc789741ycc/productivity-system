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

COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

# Default nginx CMD ("nginx -g 'daemon off;'") is correct.
