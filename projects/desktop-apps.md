# Настольные приложения

Выбирай эту группу для настольных утилит. Четыре варианта FileTree Explorer используют разные технологии. Сходство назначения помогает сверять поведение, а реализация остается в выбранном проекте.

Состав и ссылки сверены 30 ноября 2026 года. Перед работой проверь актуальное состояние проекта.

## backup-desktop-app

Настольное резервное копирование файлов и папок по расписанию.

- Основная ветка `master`.
- Технологии — Python, PyQt5, PyInstaller, pytest.
- В начале задачи проверь сохранность исходников, поведение при ошибках и существующие тесты копирования.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/backup-desktop-app) · [README.md](https://github.com/rvburov/backup-desktop-app/blob/master/README.md) · [Документация](https://github.com/rvburov/backup-desktop-app/tree/master/docs)

## excel-search-desktop-app

Настольный поиск данных в Excel-файлах с экспортом найденных строк.

- Основная ветка `master`.
- Технологии — Python, PySide6, pandas.
- Смежные по назначению проекты — [excel-scripts](documents-and-data.md#excel-scripts), [tree_view](documents-and-data.md#tree_view).
- В начале задачи проверь форматы книг, выбор столбцов и корректность результата на тестовых файлах.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/excel-search-desktop-app) · [README.md](https://github.com/rvburov/excel-search-desktop-app/blob/master/README.md)

## calendar_pyqt

Настольный календарь-планировщик с событиями и категориями.

- Основная ветка `master`.
- Технологии — Python, PyQt5, SQLite.
- Смежные по назначению проекты — [smartbase](documents-and-data.md#smartbase).
- В начале задачи проверь текущий режим хранения, повторяющиеся события и сценарии календаря.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/calendar_pyqt) · [README.md](https://github.com/rvburov/calendar_pyqt/blob/master/README.md) · [Документация](https://github.com/rvburov/calendar_pyqt/tree/master/docs)

## mouse-activity

Утилита Windows для движения курсора по расписанию и работы в трее.

- Основная ветка `master`.
- Технологии — Python, PyQt6, PyInstaller, Windows.
- В начале задачи проверь расписание, автозапуск, трей и сборку приложения на целевой ОС.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/mouse-activity) · [README.md](https://github.com/rvburov/mouse-activity/blob/master/README.md)

## filetree-explorer-electron

Просмотр дерева файлов с размерами каталогов и долями занятого места.

- Основная ветка `master`.
- Технологии — JavaScript, Electron, Node.js.
- Смежные по назначению проекты — [filetree-explorer-pyqt](desktop-apps.md#filetree-explorer-pyqt), [filetree-explorer-qt](desktop-apps.md#filetree-explorer-qt), [filetree-explorer-tauri](desktop-apps.md#filetree-explorer-tauri).
- В начале задачи проверь результат сканирования и поведение интерфейса при больших деревьях.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/filetree-explorer-electron) · [README.md](https://github.com/rvburov/filetree-explorer-electron/blob/master/README.md)

## filetree-explorer-pyqt

Вариант FileTree Explorer на Python и PyQt.

- Основная ветка `master`.
- Технологии — Python, PyQt5.
- Смежные по назначению проекты — [filetree-explorer-electron](desktop-apps.md#filetree-explorer-electron), [filetree-explorer-qt](desktop-apps.md#filetree-explorer-qt), [filetree-explorer-tauri](desktop-apps.md#filetree-explorer-tauri).
- В начале задачи проверь фоновое сканирование, права доступа и расчет размеров.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/filetree-explorer-pyqt) · [README.md](https://github.com/rvburov/filetree-explorer-pyqt/blob/master/README.md)

## filetree-explorer-qt

Вариант FileTree Explorer на C++ и Qt.

- Основная ветка `master`.
- Технологии — C++17, Qt6, CMake.
- Смежные по назначению проекты — [filetree-explorer-electron](desktop-apps.md#filetree-explorer-electron), [filetree-explorer-pyqt](desktop-apps.md#filetree-explorer-pyqt), [filetree-explorer-tauri](desktop-apps.md#filetree-explorer-tauri).
- В начале задачи проверь сборку под нужную ОС и соответствие сценариев другим вариантам.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/filetree-explorer-qt) · [README.md](https://github.com/rvburov/filetree-explorer-qt/blob/master/README.md)

## filetree-explorer-tauri

Вариант FileTree Explorer с оболочкой Tauri и сканером на Rust.

- Основная ветка `master`.
- Технологии — Rust, Tauri, HTML, CSS, JavaScript.
- Смежные по назначению проекты — [filetree-explorer-electron](desktop-apps.md#filetree-explorer-electron), [filetree-explorer-pyqt](desktop-apps.md#filetree-explorer-pyqt), [filetree-explorer-qt](desktop-apps.md#filetree-explorer-qt).
- В начале задачи проверь границу Rust/frontend, разрешения оболочки и фоновое сканирование.
- Точку входа и проверки определяй по README, исходникам и конфигурации проекта.

[Репозиторий](https://github.com/rvburov/filetree-explorer-tauri) · [README.md](https://github.com/rvburov/filetree-explorer-tauri/blob/master/README.md)
