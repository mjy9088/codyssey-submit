set windows-shell := ["cmd.exe", "/D", "/C"]

compose := "docker compose"
demo_compose := compose + " --profile demo"
demo_url_command := demo_compose + " exec -T backend python -"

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
    @{{demo_compose}} up -d {{ if `docker compose --profile demo ps --status running --quiet backend` == "" { "--build" } else { "--no-recreate" } }} --wait --wait-timeout 90 backend
    @{{demo_compose}} stop tunnel
    @{{demo_compose}} exec -T backend python -c "from pathlib import Path; Path('/run/chat-recall-tunnel/cloudflared.log').unlink(missing_ok=True)"
    @{{demo_compose}} up -d --no-deps tunnel
    @{{demo_url_command}} < scripts/demo_url.py

# Verify and print the current Quick Tunnel URL
demo-url:
    @{{demo_url_command}} --verify < scripts/demo_url.py

demo-stop:
    @{{demo_compose}} stop
