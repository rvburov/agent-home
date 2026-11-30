# Private Gateway

Выбирай эту группу для задач сервера, сетевого клиента, сайта доступа и их контрактов. При изменении общего формата проверь обе стороны взаимодействия.

Состав и ссылки сверены 30 ноября 2026 года. Перед работой проверь актуальное состояние проекта.

## private-gateway

Платформа управления сетевым шлюзом, устройствами и конфигурациями подключений.

- Основная ветка `master`.
- Технологии — Go, PostgreSQL, Xray, веб-панель.
- Смежные по назначению проекты — [private-gateway-client](private-gateway.md#private-gateway-client), [private-gateway-web](private-gateway.md#private-gateway-web).
- В начале задачи проверь форматы подписок, API и совместимость клиентских конфигураций.

[Репозиторий](https://github.com/rvburov/private-gateway) · [AGENTS.md](https://github.com/rvburov/private-gateway/blob/master/AGENTS.md) · [README.md](https://github.com/rvburov/private-gateway/blob/master/README.md) · [Документация](https://github.com/rvburov/private-gateway/tree/master/docs)

## private-gateway-client

Клиент подключения к сетевому шлюзу для настольных и мобильных платформ.

- Основная ветка `master`.
- Технологии — C#/.NET, Avalonia, Kotlin/Android, Swift/iOS.
- Смежные по назначению проекты — [private-gateway](private-gateway.md#private-gateway), [private-gateway-web](private-gateway.md#private-gateway-web).
- В начале задачи проверь контракты серверного API, входа, подписок и обновлений клиента.

[Репозиторий](https://github.com/rvburov/private-gateway-client) · [AGENTS.md](https://github.com/rvburov/private-gateway-client/blob/master/AGENTS.md) · [CLAUDE.md](https://github.com/rvburov/private-gateway-client/blob/master/CLAUDE.md) · [README.md](https://github.com/rvburov/private-gateway-client/blob/master/README.md) · [Документация](https://github.com/rvburov/private-gateway-client/tree/master/docs)

## private-gateway-web

Сайт с регистрацией, входом, управлением доступом и загрузкой клиента.

- Основная ветка `master`.
- Технологии — Python, React, TypeScript, Docker.
- Смежные по назначению проекты — [private-gateway-client](private-gateway.md#private-gateway-client), [private-gateway](private-gateway.md#private-gateway).
- В начале задачи проверь контракты учетных записей и распространения клиентских версий.

[Репозиторий](https://github.com/rvburov/private-gateway-web) · [AGENTS.md](https://github.com/rvburov/private-gateway-web/blob/master/AGENTS.md) · [README.md](https://github.com/rvburov/private-gateway-web/blob/master/README.md) · [Документация](https://github.com/rvburov/private-gateway-web/tree/master/docs)
