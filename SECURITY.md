# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Use the repository's private reporting: open the Security tab and choose "Report a vulnerability". Include what you found, the steps to reproduce it, and the version or commit you tested. You will get an answer as soon as the maintainer can read it; this is a one-person project, so there is no fixed response time.

## What is in scope

The API, the WebSocket gateway and the frontend in this repository, as deployed from the documented configuration.

## Secrets

No real credential belongs in this repository. `.env` is ignored by git, `.env.example` and `.env.production.example` hold placeholders only, and a pre-commit hook refuses staged lines that look like credentials. If you find a secret in the history, report it privately so it can be revoked.

## More

The threat model, the audit and its fixes are in [docs/security/](docs/security/) and [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md). Settings that matter in production are listed in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/DEPLOYMENT_VERCEL_RENDER.md](docs/DEPLOYMENT_VERCEL_RENDER.md).
