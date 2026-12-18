# free-code

Free AI coding assistant for your terminal. A free alternative to Claude Code, Cursor, and GitHub Copilot.

Powered by [Free.ai](https://free.ai).

## Install

The one-liner needs no Python or Node setup:

```bash
curl -fsSL https://free.ai/install.sh | sh        # macOS / Linux
irm https://free.ai/install.ps1 | iex             # Windows PowerShell
```

Or with npm (needs Python 3.9+):

```bash
npm install -g freeai-code
```

Or with pip:

```bash
pip install freeai-code
```

Full install and setup guide (sign-in, models, uninstall, troubleshooting): https://free.ai/code/cli/

## Quick Start

```bash
cd your-project/
free-code                          # Interactive coding session
free-code ask "How does auth work?" # One-shot question
free-code run "Add unit tests"     # Execute a task
```

## Requirements

- Python 3.9+ (the npm package will attempt to install Python dependencies automatically)
- Node.js 14+ (for npm installation method only)

## What is this?

This npm package is a thin wrapper around the `free-code` Python CLI. On `npm install`, it installs the matching Python release via pip in a private virtual environment (requires Python venv support). The `free-code` command then delegates to the Python binary.

If you already have Python, you can skip npm and install directly:

```bash
pip install freeai-code
```

## Features

- AI-powered code reading, writing, and editing
- Shell command execution (with confirmation)
- Git integration
- Test runner auto-detection
- Streaming output with syntax highlighting
- Context-aware codebase understanding
- Multiple AI providers (Free.ai, OpenAI, Anthropic, Google, OpenRouter)

## License

MIT
