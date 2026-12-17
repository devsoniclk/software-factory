# Changelog

## Unreleased

### Security
- The agents' `run_command` tool no longer runs arbitrary code or reaches outside the project. `npx` is gone, `python -c`, `node -e`, `find -exec/-delete`, `npm install/exec` and git global options, network and config commands are refused, and arguments that point outside the project are refused. Commands get no stdin.
- `search_files` passes the pattern with `-e` and `git_add` passes files after `--`, so a pattern or file name that starts with `-` is no longer read as an option. `git_add` refuses files outside the project.
- The rate limiter no longer believes `X-Forwarded-For` from any client, which let a client pick a new rate-limit bucket on every request. It is believed only from peers in `STUDIO_TRUSTED_PROXIES`, and the client is the rightmost hop that is not a trusted proxy.

## v1.0.0

First tagged release of 1024 Studio: the desktop app (Tauri + React) and the
FastAPI backend that serves projects, requirements, blueprints, work orders,
test cases, feedback, audit and the knowledge graph.

The release workflow that builds the installers is triggered by a `v*` tag and
now also by `workflow_dispatch`; see `.github/workflows/release.yml` for the
secrets needed to sign and notarize the macOS build.
