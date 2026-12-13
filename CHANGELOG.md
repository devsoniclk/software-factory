# Changelog

## v1.0.0

First tagged release of 1024 Studio: the desktop app (Tauri + React) and the
FastAPI backend that serves projects, requirements, blueprints, work orders,
test cases, feedback, audit and the knowledge graph.

The release workflow that builds the installers is triggered by a `v*` tag and
now also by `workflow_dispatch`; see `.github/workflows/release.yml` for the
secrets needed to sign and notarize the macOS build.
