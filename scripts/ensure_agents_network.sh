#!/usr/bin/env sh
# Создаёт Docker-сеть `agents`, если её ещё нет (нужна для docker-compose: networks.agents.external).
set -e
if ! docker network inspect agents >/dev/null 2>&1; then
  echo "Creating Docker network: agents"
  docker network create agents
else
  echo "Docker network agents already exists"
fi
