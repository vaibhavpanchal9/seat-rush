# Three stages:
#   base  Python and the packages of the service
#   test  base, plus the tools for lint and tests, the race and the load runs
#   live  base, plus the service. It is last, so a plain "docker build ." makes this one.

FROM python:3.12.16-slim-trixie AS base
WORKDIR /srv
COPY requirements.txt .
# --no-deps installs only what the file lists. "pip check" fails the build if one of these needs a
# package that is not there. It cannot see that one of our own, like uvicorn, is missing.
RUN pip install --no-cache-dir --no-deps -r requirements.txt && pip check


FROM base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir --no-deps -r requirements-dev.txt && pip check
COPY pyproject.toml .
COPY app ./app
COPY race ./race
COPY load ./load
COPY tests ./tests
# Tests compare the numbers in these documents with the result files and with the code.
COPY README.md .
COPY docs/api.md docs/load.md docs/testing.md ./docs/
COPY .env.example .
COPY results ./results
# Another one compares the recorded rush of the page with the trial that it comes from.
COPY web/src/recorded.json ./web/src/
# Lint, then all tests. If lint finds something, the run is red and the tests do not start.
CMD ["sh", "-c", "ruff check . && pytest"]


FROM base AS live
COPY app ./app
# A user without rights. Whoever breaks into the service is not root.
RUN useradd --system --no-create-home seatrush
USER seatrush
# Tables, evenings, service, all in one process. No shell stands between it and the host, so it gets
# the stop signal itself and can end cleanly.
CMD ["python", "-m", "app.start"]
