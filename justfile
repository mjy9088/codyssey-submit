set windows-shell := ["cmd.exe", "/D", "/C"]

default:
    @just --list

start:
    @mise run setup
    @mise run db
    @mise exec -- python -m scripts.server start

stop:
    @mise exec -- python -m scripts.server stop

restart:
    @mise run setup
    @mise run db
    @mise exec -- python -m scripts.server restart

status:
    @mise exec -- python -m scripts.server status

db-start:
    @mise run db

db-stop: stop
    @docker compose stop db
