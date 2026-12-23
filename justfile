set windows-shell := ["cmd.exe", "/D", "/C"]

compose := "docker compose"

[private]
default:
    @"{{just_executable()}}" --list

# Prepare Python and dependencies for development
bootstrap:
    @uv run scripts/local.py bootstrap

# Start all, web, ai, or db
start target="all":
    @uv run scripts/local.py start "{{target}}"

# Stop all, web, ai, or db
stop target="all":
    @uv run scripts/local.py stop "{{target}}"

# Restart all, web, ai, or db
restart target="all":
    @uv run scripts/local.py restart "{{target}}"

status:
    @uv run scripts/local.py status

test:
    @uv run scripts/local.py test

# Start the demo with real AI and a public URL
demo:
    @{{compose}} --profile demo up --build --abort-on-container-exit --attach chat-provider --attach tunnel

demo-stop:
    @{{compose}} --profile demo stop
