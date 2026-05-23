.PHONY: help setup bootstrap-db build-admin check run-api run-api-dev run-worker run-scheduler up down restart status logs

SERVICE ?= api

help:
	@bash tools/dev.sh help

setup:
	@bash tools/dev.sh setup

bootstrap-db:
	@bash tools/dev.sh bootstrap-db

build-admin:
	@bash tools/dev.sh build-admin

check:
	@bash tools/dev.sh check

run-api:
	@bash tools/dev.sh run-api

run-api-dev:
	@bash tools/dev.sh run-api-dev

run-worker:
	@bash tools/dev.sh run-worker

run-scheduler:
	@bash tools/dev.sh run-scheduler

up:
	@bash tools/dev.sh up

down:
	@bash tools/dev.sh down

restart:
	@bash tools/dev.sh restart

status:
	@bash tools/dev.sh status

logs:
	@bash tools/dev.sh logs "$(SERVICE)"
