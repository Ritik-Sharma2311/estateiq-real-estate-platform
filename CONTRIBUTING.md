# Contributing

1. Fork and create a topic branch.
2. Set up the stack as described in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
3. Make a focused change with tests. Schema changes need an Alembic migration; new events need documentation in
   [docs/EVENTS.md](docs/EVENTS.md).
4. Run `make lint` and `make test` (and `make e2e` for UI changes) before opening a pull request.
5. Describe what changed and why; link any issue it closes.

Please do not commit secrets, `.env` files, database dumps or generated media. Report security problems privately
(see [docs/SECURITY.md](docs/SECURITY.md)).
