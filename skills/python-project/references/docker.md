# Docker

Use this procedure to add a Docker image to a Python project that uses uv. The image uses two stages and an official `slim` Python image.

If the user asks only for a review or an explanation, do not change files and do not build the image.

**Do not use this procedure for a project in a uv workspace.** The Dockerfile needs `uv.lock` in the project directory, but a workspace keeps it in the workspace root. Tell the user, and stop.

## Add the Docker files

1. Make sure that `uv.lock` exists and that `pyproject.toml` contains a `[build-system]` table. If there is no `[build-system]` table, read "Projects without a package" below.
2. Copy [the Dockerfile](../templates/Dockerfile) to `Dockerfile`. Copy [the ignore file](../templates/dockerignore) to `.dockerignore`. If one of these files exists, show the differences to the user first.
3. Set the values in `Dockerfile`:
   - `PYTHON_IMAGE`: use the version from `.python-version`, for example `python:3.13-slim`.
   - `UV_IMAGE`: use the version from `uv --version`.
   - `CMD`: use a command from `[project.scripts]`, or the start command of the server.
4. For a server, add `EXPOSE <port>`. Make the server listen on `0.0.0.0`, not on `127.0.0.1`.
5. Build the image and start it one time:

   ```bash
   docker build -t <name> .
   docker run --rm <name>
   ```

   For a server, publish the port and send one request. Then stop the container.
6. Make sure that the output is correct. Tell the user the image size.

If Docker is not available, tell the user that you did not test the image.

## Image rules

- **Use a `slim` image for both stages.** Do not use the full `python` image unless the user agrees.
- **Do not use different images in the two stages.** The `slim` and `alpine` images use different C libraries, and `.venv` does not work in the other image.
- **Use `alpine` only if the user asks for it.** Packages without a musl wheel must compile, which is slow and can fail. To try it, use `--build-arg PYTHON_IMAGE=python:3.13-alpine`.
- **If a package must compile,** install the build tools in the `builder` stage only.
- **If a package needs a system library at runtime,** install only that library in the last stage.
- **Do not copy secrets into the image.** Give secrets to the container when it starts.

- **Keep `UV_PYTHON_PREFERENCE=only-system` in the builder.** The project permits only a Python that uv installs, but this image already contains Python.

## Free-threaded Python

Use this section only if `.python-version` contains `t` or `+freethreaded`, for example `3.14t`. The official Python and uv images have no free-threaded version, so uv must install Python in the image. Change the Dockerfile:

1. Set `PYTHON_IMAGE` to `debian:trixie-slim`.
2. In the builder `ENV`, replace `UV_PYTHON_DOWNLOADS` and `UV_PYTHON_PREFERENCE` with `UV_PYTHON_INSTALL_DIR=/python`.
3. In the builder, add these lines after `WORKDIR /app`:

   ```dockerfile
   COPY .python-version ./
   RUN uv python install
   ```

4. In the last stage, add these lines before the other `COPY` line. Without the certificates, HTTPS requests fail.

   ```dockerfile
   RUN apt-get update \
       && apt-get install -y --no-install-recommends ca-certificates \
       && rm -rf /var/lib/apt/lists/*
   COPY --from=builder /python /python
   ```

Start the container with `python -c "import sys; print(sys._is_gil_enabled())"`, and import the dependencies in the same command. If the result is `True`, a package does not support free-threading and started the GIL again. Tell the user.

## Projects without a package

A project without a `[build-system]` table is not installed in `.venv`. The last stage then does not contain the application code.

Recommend that the user adds a build system. If the user does not agree, change the Dockerfile:

1. Remove `--no-editable` from both `uv sync` commands.
2. In the last stage, copy the source files that the application needs, for example `COPY main.py /app/`.
3. Set `CMD` to start the file, for example `CMD ["python", "main.py"]`.

## Troubleshooting

| Symptom | Solution |
|---|---|
| uv finds no Python interpreter in the builder | The version in `.python-version` and the version of `PYTHON_IMAGE` are different, or `UV_PYTHON_PREFERENCE=only-system` is missing. |
| The build cannot find `README.md` or a license file | `.dockerignore` excludes a file that `pyproject.toml` uses. Remove that line. |
| `uv sync --locked` fails | `uv.lock` is out of date. Run `uv lock`, and then build again. |
| A shared library (`.so`) is missing when the container starts | Install the runtime library in the last stage. |
| The application cannot write files | The container does not run as root. Use a volume, or make a directory that user 10001 can write to. |
