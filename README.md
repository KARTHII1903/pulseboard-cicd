# PulseBoard CI/CD

A DevSecOps CI pipeline for a Python app, built with GitHub Actions.

## Pipeline
1. Ruff checks the code and the tests run
2. A Docker image is built
3. Trivy blocks fixable HIGH or CRITICAL vulnerabilities
4. An SBOM is created
5. The image is published to GHCR only if the scan passes
6. The image is signed, the SBOM attached and the signature verified

## Run locally
```
docker run -d -p 8000:8000 ghcr.io/karthii1903/pulseboard:sha-5f9a87e
```
Then open http://localhost:8000/healthz

