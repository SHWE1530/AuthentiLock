# AuthentiLock CI/CD Guide (GitHub Actions + Docker Hub)

## 1. What GitHub Actions Does
GitHub Actions automates testing, Docker image building, and Docker Hub publishing in the cloud whenever code changes are pushed or proposed via pull requests, eliminating manual `docker build`, `docker tag`, and `docker push` steps.

## 2. When the Workflow Triggers
The workflow in `.github/workflows/docker-publish.yml` (`AuthentiLock Docker CI/CD`) runs on:
- **Push to `main`**: Runs all tests, builds the Docker image, and publishes to Docker Hub.
- **Pull Request targeting `main`**: Runs all tests and validates the Docker build + `/health` check, **without** logging into Docker Hub or publishing images.
- **Manual trigger (`workflow_dispatch`)**: Allows authorized maintainers to trigger a rebuild/republish from the GitHub Actions UI.

## 3. Continuous Integration (CI) vs. Continuous Delivery (CD)
- **CI (Continuous Integration)**: Automated dependency setup, `pytest` execution against an isolated in-memory SQLite database, and Docker image build validation on every PR and push.
- **CD (Continuous Delivery)**: Automated publishing of tested Docker images to `shwe3005/authentilock:latest` and `shwe3005/authentilock:<short-commit-sha>` after all CI tests pass on `main`.

## 4. Required GitHub Repository Secrets
Configure these two secrets in GitHub (**never** hardcode them in code or YAML):
- `DOCKERHUB_USERNAME`: Your Docker Hub username (`shwe3005`).
- `DOCKERHUB_TOKEN`: A Docker Hub Personal Access Token (PAT) with Read & Write permissions.

## 5. How to Create a Docker Hub Access Token Securely
1. Log in to [hub.docker.com](https://hub.docker.com).
2. Click your profile avatar -> **Account Settings** -> **Personal access tokens**.
3. Click **Generate new token**.
4. Give it a descriptive name (e.g., `github-actions-authentilock`), set **Read & Write** permissions, and copy the generated token once.

## 6. How to Add GitHub Repository Secrets
1. Open your repository on GitHub (`SHWE1530/AuthentiLock`).
2. Go to **Settings** -> **Secrets and variables** -> **Actions**.
3. Click **New repository secret**.
4. Add `DOCKERHUB_USERNAME` with value `shwe3005`.
5. Add `DOCKERHUB_TOKEN` with the Docker Hub PAT you generated.

## 7. How to Manually Run the Workflow
1. Open **Actions** tab on GitHub.
2. Select **AuthentiLock Docker CI/CD** in the left sidebar.
3. Click **Run workflow**, select branch `main`, and click **Run workflow**.

## 8. How to Inspect Workflow Logs
1. Open the **Actions** tab and click the latest workflow run.
2. Inspect the `Run Automated Tests (pytest)` and `Build & Publish Docker Image` jobs step by step.

## 9. How to Verify Docker Hub Image Tags
Visit `https://hub.docker.com/r/shwe3005/authentilock/tags` to confirm `latest` and the new `<short-commit-sha>` tag were pushed (while `v1` remains preserved).

## 10. How to Pull the Latest Image
```powershell
docker pull shwe3005/authentilock:latest
```

## 11. How to Update a Running Container Safely (Preserving Data)
Because persistent SQLite data (`authentilock.db`), uploads, and generated PDFs/QRs live in the named volume `authentilock-data` (`/app/instance`), you can safely recreate the container without losing data:
```powershell
docker pull shwe3005/authentilock:latest
docker stop authentilock
docker rm authentilock
docker run -d -p 5000:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret shwe3005/authentilock:latest
```
*(Never run `docker volume rm authentilock-data` or `docker compose down -v`, as that deletes the persistent database volume.)*

## 12. How to Roll Back Using a Previous Image Tag
If a new release introduces an issue, redeploy using a known-good commit SHA tag or `v1`:
```powershell
docker pull shwe3005/authentilock:<previous-short-sha>
docker stop authentilock
docker rm authentilock
docker run -d -p 5000:5000 --name authentilock -v authentilock-data:/app/instance -e SECRET_KEY=local-demo-secret shwe3005/authentilock:<previous-short-sha>
```

## 13. Automatic Image Publishing vs. Automatic Container Deployment
- **Automatic Image Publishing (Implemented)**: GitHub Actions builds and pushes the tested image to Docker Hub.
- **Automatic Container Deployment**: Would automatically SSH into a server or notify a cloud host to pull and restart the container. For this local/team prototype, pulling and restarting remains manual so running local demos and databases are never interrupted unexpectedly.

## 14. Local Development vs. Team Deployment in `docker-compose.yml`
- **Local development mode** (current `docker-compose.yml`): Uses `build: .` to build from your local working directory.
- **Team deployment mode** (optional later): Replace `build: .` with `image: shwe3005/authentilock:latest` so teammates can run `docker compose pull && docker compose up -d` without building locally.

## 15. How Teammates Contribute & Handle Failures
1. Create a feature branch from `main` (e.g., `git checkout -b feature/my-change`), commit, push, and open a Pull Request targeting `main`.
2. Wait for `AuthentiLock Docker CI/CD` to pass `pytest` and Docker build validation on the PR.
3. If a test or build fails, click the failed step in **Actions**, fix the issue locally, re-run `python -m pytest -v`, and push the fix to the PR branch.
