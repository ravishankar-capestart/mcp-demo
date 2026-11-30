# Sandbox for Code Mode scripts. Build:  uv run python -m codemode.sandbox build
# Run flags (set by codemode/sandbox.py): --network none, --read-only, --cap-drop ALL,
# --memory 256m, --cpus 1, --pids-limit 64, non-root user, 20 s wall-clock limit.
FROM python:3.12-slim

COPY runner.py /sandbox/runner.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python", "-I", "-u", "/sandbox/runner.py"]
