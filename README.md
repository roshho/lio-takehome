<img src="assets/icon.svg" width="64" height="64" alt="">

# Lio take-home

Start with the [case instructions](instructions.md), [case brief](docs/starter-files/FDE-Case-Study.md), and [implementation starter](docs/starter-files/STARTER.md).

- [Development guide](docs/development.md)
- [Sample vendor quotes](data/quotes/)
- [How to win](docs/starter-files/How%20to%20win.pdf)

Run the app from the repository root with Docker Compose.

```sh
test -f .env || cp .env.example .env
docker compose up --build
```

Open the [app](http://localhost:3200) or the [API docs](http://localhost:7200/docs). Set `OPENAI_API_KEY` in the local `.env` to enable PDF extraction.

Run `make setup` to install development dependencies and `make verify` to run the backend tests, frontend type check, and Dev Kit checks. See the [development guide](docs/development.md) for local setup and demo accounts.
