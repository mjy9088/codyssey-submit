set windows-shell := ["cmd.exe", "/D", "/C"]

[private]
default:
    @"{{just_executable()}}" --list

# Start PostgreSQL and the web server
start:
    @uv run scripts/local.py start

# Stop the web server
stop:
    @uv run scripts/local.py stop

restart:
    @uv run scripts/local.py restart

status:
    @uv run scripts/local.py status

db-start:
    @uv run scripts/local.py db-start

db-stop:
    @uv run scripts/local.py db-stop

test:
    @uv run scripts/local.py test

# Start the demo with real AI and a public URL
demo:
    @uv run scripts/demo.py

demo-stop:
    @uv run scripts/demo.py stop