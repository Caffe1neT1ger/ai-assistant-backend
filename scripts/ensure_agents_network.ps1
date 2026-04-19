# Создаёт Docker-сеть `agents`, если её ещё нет (нужна для docker-compose: networks.agents.external).
$ErrorActionPreference = 'Stop'
docker network inspect agents *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Creating Docker network: agents'
    docker network create agents
} else {
    Write-Host 'Docker network agents already exists'
}
