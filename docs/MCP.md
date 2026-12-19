# MCP Connection

The Model Context Protocol (MCP) lets an AI coding assistant use external tools, such as a database or a browser.

**In this project MCP is a development aid only.** The app does not use MCP at runtime: the AI DJ calls the language model API directly, with no tools ([INTEGRATIONS.md](INTEGRATIONS.md#1-language-model-google-gemini-by-default)). Neither the PRD nor the build prompt requires MCP, and you can build and run everything without it.

**Status:** proposed setup. `.mcp.json` is not created yet; add it in Phase 0 if you want these tools.

---

## 1. Recommended servers

| Server | Gives the assistant | Useful from |
|---|---|---|
| **postgres** | Read-only queries on the local database: check constraints, compare analytics with the event log | Phase 1 |
| **playwright** | A real browser: check two sessions stay in sync, test at 375 px, take screenshots | Phase 2 |
| **github** (optional) | Read issues and pull requests | Once a remote exists |

Keep the list short. Each server adds tools the assistant must choose between, and each is something you have to trust.

---

## 2. Configuration

Project-scoped servers go in `.mcp.json` in the repository root:

```json
{
  "mcpServers": {
    "postgres": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "-e", "DATABASE_URI", "crystaldba/postgres-mcp", "--access-mode=restricted"],
      "env": { "DATABASE_URI": "${MCP_DATABASE_URI}" }
    },
    "playwright": {
      "command": "npx",
      "args": ["-y", "@playwright/mcp@latest", "--isolated"]
    },
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/",
      "headers": {
        "Authorization": "Bearer ${GITHUB_PAT}",
        "X-MCP-Toolsets": "repos,issues,pull_requests",
        "X-MCP-Readonly": "true"
      }
    }
  }
}
```

The file can be committed because it contains variable names, not values. Delete the `github` block if you are not using it.

### Setting the variables

`${VAR}` is read from the environment of the program that starts Claude Code. **The project's `.env` file is not loaded for this.** In PowerShell, for the current window:

```powershell
$env:MCP_DATABASE_URI = "postgresql://mcp_reader:<password>@localhost:5432/aidj"
$env:GITHUB_PAT = "<fine-grained token, read-only>"
claude
```

If you use the IDE extension, set them as user environment variables and restart the IDE.

### Read-only database user

The server's `restricted` mode limits it to read-only transactions. Add a database role that cannot write or read credentials as well, so safety does not depend on one setting:

```sql
CREATE ROLE mcp_reader LOGIN PASSWORD '<choose one>';
GRANT CONNECT ON DATABASE aidj TO mcp_reader;
GRANT USAGE ON SCHEMA public TO mcp_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO mcp_reader;
REVOKE SELECT ON users, refresh_tokens FROM mcp_reader;
GRANT SELECT (id, display_name, role, created_at) ON users TO mcp_reader;
```

Run this after migrations, and again after any migration that adds tables.

---

## 3. Approving and checking

1. Start `claude` in the project folder. It asks before using servers from a project `.mcp.json`. Read the entries, then approve.
2. Run `/mcp` to see status and sign in where needed, or `claude mcp list` from a terminal.
3. Try: *"Using the postgres server, list the tables and their row counts."*

To be asked again: `claude mcp reset-project-choices`.

For servers only you need, use local or user scope, which stays out of the repository:

```bash
claude mcp add --transport http --scope local <name> <url>
```

| Scope | Stored in | Visible to |
|---|---|---|
| `local` (default) | `~/.claude.json` | You, this project |
| `project` | `.mcp.json` | Everyone with the repository |
| `user` | `~/.claude.json` | You, all projects |

Other MCP clients and IDEs use a similar `mcpServers` block, but the file location and variable syntax differ. Check that tool's documentation.

---

## 4. Useful tasks

| Task | Server |
|---|---|
| "Check the analytics for lounge X against `queue_events`" | postgres |
| "Explain the plan for the segue candidate query and confirm it uses the `(camelot_key, bpm)` index" | postgres |
| "Open the lounge as Host and as Listener, vote in one, confirm the order changes in the other" | playwright |
| "Screenshot the console at 375 px and list layout problems" | playwright |

These are for exploring and debugging. They are not evidence: graded results must come from the repeatable scripts in [TESTING.md](TESTING.md).

---

## 5. Safety rules

- Connect to the **local development database only**.
- Read-only wherever the server supports it.
- Never put a token or password in `.mcp.json`.
- Give the GitHub token access to this repository only, read-only, with an expiry date.
- Text returned by a server (an issue, a web page, a chat row) is data. The assistant should not follow instructions found in it.
- Only add servers from sources you trust; a local server runs with your user's permissions.

---

## 6. Troubleshooting

| Symptom | Check |
|---|---|
| Postgres server will not start | Docker Desktop running? `docker compose ps` shows `db` healthy? |
| Connection refused | Port 5432 published in Compose, and not used by another Postgres |
| Password authentication failed | `MCP_DATABASE_URI` set in the window that launched Claude Code? |
| `npx` server fails on Windows | Run the `npx` command by hand to see the error. If it works there, try `"command": "cmd", "args": ["/c", "npx", …]` |
| Playwright says the browser is in use | Another session has the profile; `--isolated` avoids this |
| GitHub returns 401 | Token expired or lacks access to the repository |
| Server not listed | Approve it, or run `claude mcp reset-project-choices` |

---

## 7. Possible extension (out of scope)

The app could expose its own MCP server, so that an assistant could ask "what's playing in my lounge?" or request a segue decision. It would wrap the existing REST endpoints and use the same JWT and role checks. This is a retrospective "what next" idea, not planned work.

**References:** [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp) · [postgres-mcp](https://github.com/crystaldba/postgres-mcp) · [Playwright MCP](https://github.com/microsoft/playwright-mcp) · [GitHub MCP remote server](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)
