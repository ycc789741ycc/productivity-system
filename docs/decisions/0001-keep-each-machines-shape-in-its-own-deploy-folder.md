# 0001. Each machine's shape lives in its own folder in deploy/, named by .machine

**Status:** Accepted — 2026-11-08. Production's hosted database is replaced by ADR 0014; ADR 0015 adds a `ci` machine; ADR 0016 moves the tests into containers and renames `clean-up-infra` to `reset-infra`.

## Context

The stack ran from one set of compose files, `docker-compose.yml` with a
`docker-compose.dev.yml` or `docker-compose.prod.yml` overlay, chosen by
`make <target> MODE=dev|prod`. Both modes shared one compose project, one
`.env` and one set of host ports.

That gave three problems:

- **No separation.** Development and production could not both run. In
  practice the production app on the operator's Mac was the dev-mode stack
  pointed at the hosted database, so a development `make start` replaced
  production and wrote to its data.
- **`.env` mixed two kinds of value.** It held both what the application reads
  and how Docker should run it (ports). The defined local Postgres was never
  used.
- **`make reset` didn't reset.** The database used a bind mount, which
  `down -v` does not remove.

The operator's other project, career-polaris, solved the same problem
(its ADR 0062), and this repository follows the same layout so the two are run
the same way.

## Decision

- **One folder per machine.** Each folder holds two files, the app's and the
  infra's, run as two compose projects on one external network:

  ```
  deploy/compose.app.base.yaml     migrate, backend, frontend: build, command, .env, healthchecks, hardening
  deploy/compose.infra.base.yaml   postgres
  deploy/<machine>/compose.app.yaml
  deploy/<machine>/compose.infra.yaml
  ```

  A machine's file picks its services with `extends` and adds what depends on
  the machine: project and network names, the image stage, ceilings, published
  ports and, on `local`, the source mounts.
  - `local` is a developer's laptop. It runs its own Postgres in a named volume.
  - `compute-m5pro-48gb` is production on the operator's Mac. It runs no infra:
    its database is hosted.
- **A checkout names its machine in `.machine`.** It is one git-ignored line,
  and `.machine.example` says `local`. Every target that touches containers
  fails, saying what to write, while it is missing.
- **The machine decides the image, so `MODE` is gone.** Each side has one
  multi-stage Dockerfile.
  - `local` runs the `dev` stage, with the source mounted and reloading.
  - Every other machine runs the `prod` stage, with nothing mounted.
  - Passing `MODE=` fails with a pointer here.
- **Production runs from its own checkout.** That checkout is a clone whose
  `.machine` says `compute-m5pro-48gb`, beside the development clone, and is
  deployed by ADR 0002.
  - **Separate names.** Production's names are `productivity-system-app`,
    `productivity-system-infra` and `productivity_system_net`. `local`'s end in
    `-local`, so the two run side by side on the one Mac.
  - **Stack ownership.** Every target that starts or stops containers first
    refuses a project another checkout started, using compose's
    `com.docker.compose.project.working_dir` label
    (`scripts/check-stack-owner.sh`).
- **`.env` boundary.** `.env` holds what the application reads, plus secrets.
  - **In the machine's files, not `.env`:** published ports, ceilings and which
    services run. These are literals there.
  - **`make check-env`** compares `.env` with `.env.example`. It fails on a
    missing name or a blank required value and lists extras. It prints only
    values `.env.example` sets, so the template leaves every secret blank,
    `DATABASE_URL` included.
- **Ports.** `local` publishes on loopback from this repo's block: frontend
  24880, backend 24881, Postgres 24882. Production keeps 8088 and 8009 on every
  interface.

## Consequences

Easier:

- Development never touches production data, and both run at once.
- A machine's shape is reviewed in one file: a limit raised or a port moved is
  a pull request.
- `make clean-up-infra` really wipes local's database, and it refuses on every
  machine but `local`.
- A clone pointed at the other's machine is refused, not obeyed.

Harder:

- **The standard targets were renamed.** `make start` and the rest are gone in
  favor of the guideline's `build-app`, `start-infra`, `start-app` and so on.
- **A new machine is a new folder,** even for a one-off.
- **Prod images on a laptop.** A laptop runs only the `dev` images. Running the
  prod ones needs a second clone whose `.machine` names a deployed machine.
- **Two checkouts on one Mac.** Production's checkout must not be edited (ADR
  0002), and its `.env` must be kept there, not in the development clone.
- **Starting dev means starting infra first.** App targets never start infra,
  so `make start-app` before `make start-infra` fails with that hint.
- **Deviations from the design guideline**, which this record accepts:
  - There is no `MODE`, and no root `compose.yaml` with a `compose.dev.yaml`
    overlay.
  - Production publishes 8088 and 8009, common ports outside the port block,
    because devices on the LAN already use `http://<mac>:8088`.
  - Tests still run on the host (`uv run`, `npm run`) rather than in a
    container built from the app image. Moving them is a separate change.
- **Existing development data does not follow.** There was none: the old
  `./data/postgres` bind mount was never created.

## Alternatives considered

- **`envs/<mode>/` folders, each with an overlay and its own `.env`** (the
  first draft of this change). It lost because it kept `MODE`, put ports back in
  `.env`, and ran production from the development checkout, so one `git switch`
  changed what production runs. It also differed from career-polaris for no
  benefit.
- **Name the machine in `.env` or as a make argument.** Lost: it breaks the
  `.env` boundary, or must be typed on every command. Forgetting
  `MACHINE=` on the production checkout would start a development stack.
- **One self-contained file per machine, no bases.** Lost: every build, command
  and healthcheck would be written twice.
