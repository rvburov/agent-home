# Документы, справочники и данные

Выбирай эту группу для регистрации КД, PDF, OCR, классификаторов, Excel и связанных настольных инструментов. Проверки изменения данных выполняй на копиях по правилам проекта.

Состав и ссылки сверены 30 ноября 2026 года. Перед работой проверь актуальное состояние проекта.

## smartbase

Настольный конструктор баз данных с календарем, задачами и расширениями.

- Основная ветка `main`.
- Технологии — C#/.NET, Avalonia, SQLite, PostgreSQL.
- Смежные по назначению проекты — [DocRegistry](documents-and-data.md#docregistry), [doc-registry-bot](documents-and-data.md#doc-registry-bot), [document-library](documents-and-data.md#document-library).
- В начале задачи проверь форматы данных, миграции и существующие компоненты интерфейса.

[Репозиторий](https://github.com/rvburov/smartbase) · [AGENTS.md](https://github.com/rvburov/smartbase/blob/main/AGENTS.md) · [README.md](https://github.com/rvburov/smartbase/blob/main/README.md) · [Документация](https://github.com/rvburov/smartbase/tree/main/docs)

## document-library

Настольная библиотека для поиска, просмотра и организации PDF-документов.

- Основная ветка `master`.
- Технологии — C#/.NET, Avalonia, EF Core, SQLite.
- Смежные по назначению проекты — [smartbase](documents-and-data.md#smartbase), [document-text-recognition](documents-and-data.md#document-text-recognition).
- В начале задачи проверь индекс документов, пути к PDF и правила изменения пользовательских файлов.

[Репозиторий](https://github.com/rvburov/document-library) · [AGENTS.md](https://github.com/rvburov/document-library/blob/master/AGENTS.md) · [README.md](https://github.com/rvburov/document-library/blob/master/README.md) · [Документация](https://github.com/rvburov/document-library/tree/master/docs)

## DocRegistry

Настольная регистрация конструкторских документов с журналом CSV.

- Основная ветка `master`.
- Технологии — C#/.NET, Avalonia, CSV.
- Смежные по назначению проекты — [doc-registry-bot](documents-and-data.md#doc-registry-bot), [smartbase](documents-and-data.md#smartbase).
- В начале задачи проверь совместимость CSV с выгрузкой бота и правила выдачи обозначений.

[Репозиторий](https://github.com/rvburov/DocRegistry) · [AGENTS.md](https://github.com/rvburov/DocRegistry/blob/master/AGENTS.md) · [README.md](https://github.com/rvburov/DocRegistry/blob/master/README.md) · [Документация](https://github.com/rvburov/DocRegistry/tree/master/docs)

## doc-registry-bot

Бот регистрации конструкторских документов и ведения журнала.

- Основная ветка `master`.
- Технологии — Python, PostgreSQL, Docker.
- Смежные по назначению проекты — [DocRegistry](documents-and-data.md#docregistry), [smartbase](documents-and-data.md#smartbase).
- В начале задачи проверь совместимость журнала, уникальность обозначений и повторную обработку операций.

[Репозиторий](https://github.com/rvburov/doc-registry-bot) · [AGENTS.md](https://github.com/rvburov/doc-registry-bot/blob/master/AGENTS.md) · [README.md](https://github.com/rvburov/doc-registry-bot/blob/master/README.md) · [Документация](https://github.com/rvburov/doc-registry-bot/tree/master/docs)

## document-text-recognition

Распознавание реквизитов конструкторских документов и переименование PDF.

- Основная ветка `master`.
- Технологии — C#/.NET, OCR, Tesseract, PaddleOCR.
- Смежные по назначению проекты — [document-library](documents-and-data.md#document-library), [smartbase](documents-and-data.md#smartbase).
- В начале задачи проверь точность распознавания, шаблоны и результат переименования на копиях файлов.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/document-text-recognition) · [README.md](https://github.com/rvburov/document-text-recognition/blob/master/README.md) · [Документация](https://github.com/rvburov/document-text-recognition/tree/master/docs)

## tree_products

Проверка номенклатуры по классификатору изделий с отчетом в Excel.

- Основная ветка `main`.
- Технологии — Python, PyQt5, openpyxl.
- Смежные по назначению проекты — [excel-scripts](documents-and-data.md#excel-scripts), [data-constructor-excel-vba](documents-and-data.md#data-constructor-excel-vba).
- В начале задачи проверь структуру классификатора и правила нормализации из инструкций проекта.

[Репозиторий](https://github.com/rvburov/tree_products) · [CLAUDE.md](https://github.com/rvburov/tree_products/blob/main/CLAUDE.md) · [README.md](https://github.com/rvburov/tree_products/blob/main/README.md)

## tree_view

Инструмент работы с конструкторской и технологической документацией и выгрузками.

- Основная ветка `main`.
- Технологии — Python, Excel, настольный интерфейс.
- Смежные по назначению проекты — [tree_products](documents-and-data.md#tree_products), [excel-scripts](documents-and-data.md#excel-scripts).
- В начале задачи проверь форматы исходных данных, иерархий и экспортируемых файлов.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/tree_view) · [README.md](https://github.com/rvburov/tree_view/blob/main/README.md)

## excel-scripts

Коллекция макросов и сценариев обработки Excel.

- Основная ветка `master`.
- Технологии — VBA, Excel.
- Смежные по назначению проекты — [data-constructor-excel-vba](documents-and-data.md#data-constructor-excel-vba), [tree_products](documents-and-data.md#tree_products), [tree_view](documents-and-data.md#tree_view).
- В начале задачи проверь нужную папку сценария, ожидаемые столбцы и сохранность формул и исходной книги.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/excel-scripts) · [README.md](https://github.com/rvburov/excel-scripts/blob/master/README.md)

## data-constructor-excel-vba

Макросы сравнения, переноса, анализа и подготовки табличных данных.

- Основная ветка `master`.
- Технологии — VBA, Excel.
- Смежные по назначению проекты — [excel-scripts](documents-and-data.md#excel-scripts).
- В начале задачи проверь соответствие листов и столбцов, повторный запуск и результат на копии книги.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/data-constructor-excel-vba) · [README.md](https://github.com/rvburov/data-constructor-excel-vba/blob/master/README.md)
