# Курсы, задания и сессии теории: изменения API для фронтенда

Сравнение `origin/main` (`4f1d98e`) и `task/SGK-062` (`98b8475`). Пути указаны после `/api/v1`. Документ описывает HTTP-контракты и поведение по коду, а не требования к интерфейсу. Для перечисленных маршрутов старые примеры из `courses.md` больше не актуальны.

## Что изменилось

| Раньше | Теперь |
| --- | --- |
| Курс одновременно описывал доступ, содержание и состояние публикации | Курс определяет доступ и запись. Программа, её настройки, модули и уроки относятся к версии курса. |
| `GET/PUT /courses/{id}`, `PATCH /courses/{id}/status`, `POST /courses/{id}/invite-only` | Описание и публикация переехали в `/versions`, доступность — в `/courses/{courseId}/settings`. Старых обработчиков нет. |
| Задания создавались и проверялись через `/agents/tests`, `/agents/practices`, `/agents/check/...` | Отдельные ресурсы: задание, редакция задания, попытка и оценка. Отправка ответа больше не возвращает оценку. |
| История теории по `/progress/theory-sessions/{lessonId}/users/{userId}` | История по `/progress/theory-sessions/{lessonId}/members/{memberId}`. Прогресс и сессии относятся к конкретному участию в курсе. |

### Как различать идентификаторы

Все идентификаторы ниже — UUID. Поле `version` внутри объекта версии — порядковый номер, не UUID.

| Значение | Откуда берётся и где используется |
| --- | --- |
| `courseId` | `course.id` при создании или `id` карточки курса. Доступность, запись, прогресс курса, поиск попыток и оценок. |
| `courseVersionId` | `version.id` при создании курса, `versionId` карточки в списке автора. `publishedVersionId` указывает на текущую публикацию и может быть `null`. У студента закреплена своя версия. |
| `memberId` | `id` ответа при записи или `memberId` прогресса курса. Это не `userId` и не `id` самого прогресса. |
| `unitId` | ID объекта, к которому привязано задание: версии курса (`course_version`), модуля (`module`) или урока (`lesson`). Для `course_version` это не `courseId`. |
| `assignmentId` / `versionId` в попытке | ID задания и ID конкретной редакции **задания**. Поле `courseVersionId` в истории относится к программе, а не к заданию. |
| `attemptId` / `evaluationId` | ID одной сдачи и ID отдельной проверки. У одной попытки может быть несколько проверок. |

Например, после публикации программы № 3 у ранее записанного студента может остаться программа № 2. Для него актуальны уроки и задания № 2, даже если в каталоге уже отображается № 3. При копировании программы модули и уроки получают новые ID.

## Курс и программа

### Создание, списки и доступность

`POST /courses` → `201 {course, version}` вместо одного объекта курса. В теле обязательны `title`, `description`. Допустимы `difficulty` (`beginner` по умолчанию, также `intermediate`, `advanced`, `expert`), `tags`, `imageId`, `learningObjectives`. Лишние поля запрещены. Настройки не входят в этот запрос.

- `course`: `id`, `createdAt`, `updatedAt`, `creatorId`, `organizationId`, `popularity`, `visibility`, `enrollmentMode`, `publishedVersionId`. Начальные значения доступности — `private` и `open`. Публикация сама по себе не делает курс публичным.
- `version`: `id`, `courseId`, `version`, `status`, поля описания, `courseSettings`, `assignmentSettings`, `changelog`. Первая версия создаётся как `draft`.

`POST /courses/search` возвращает страницу публичных опубликованных курсов с описанием и номером версии. Пагинация передаётся в теле, `search`, `sort`, `tags`, `difficulty` — в query. `POST /courses/my-courses` возвращает страницу курсов автора в текущей организации. В карточке дополнительно есть `versionId`, `versionStatus`, `publishedVersion` (номер публикации или `null`). Черновик и опубликованная версия могут различаться.

`GET/PATCH /courses/{courseId}/settings` → `200` с полями `visibility` (`public`, `unlisted`, `private`) и `enrollmentMode` (`open`, `invite_only`). Это независимые параметры. Самостоятельная запись `POST /members/{courseId}/enroll` → `201` доступна при `open`, видимости не `private` и наличии опубликованной программы. Сервер закрепляет её за участником. Повторная запись не создаёт второе участие. `DELETE /courses/{courseId}` → `204` помечает весь курс удалённым.

### Версии курса

| Метод и путь | Контракт |
| --- | --- |
| `GET /versions/courses/{courseId}` | `200`, страница версий, сначала новые. |
| `POST /versions/courses/{courseId}` | `201`, новая версия. Тело: `sourceVersionId`, необязательные `copyAssessments` (по умолчанию `true`) и `changelog`. Источник — `published` или `archived` того же курса. Вторую рабочую версию создать нельзя. |
| `GET /versions/{versionId}` | `200`, метаданные версии и настройки, без дерева уроков. |
| `GET /versions/{versionId}/basic-info` | `200`, описание, настройки, `assignmentTypes` и краткий список `modules` с `id`, `title`, `rank`. |
| `PATCH /versions/{versionId}` | `200`, обновлённая версия. Частичное изменение полей описания и `changelog` в черновике. Только `imageId` и `changelog` допускают явный `null`. |
| `POST /versions/{versionId}/publish` | `200`, опубликованная версия. Предыдущая публикация становится `archived`, меняется `course.publishedVersionId`. Повтор для текущей публикации возвращает её без изменений. |
| `DELETE /versions/{versionId}` | `204`, удаление черновика. Единственную активную версию удалить нельзя. |

Статусы программы: `in_generation`, `draft`, `published`, `archived`. `invite_only` теперь режим записи, а не статус программы. Публикация не переводит существующих студентов на новую версию.

### Настройки конкретной версии

Оба маршрута поддерживают `GET` и частичный `PATCH` → `200` с полным набором соответствующих настроек. Изменения разрешены в `draft`. Пропущенное поле сохраняет значение, явный `null` запрещён. Логические значения передаются как JSON boolean.

| Путь | Поля и значения по умолчанию |
| --- | --- |
| `/versions/{versionId}/settings` | `navigationPolicy: free`, `completionPolicy: all_lessons`, `mentorEnabled: true` |
| `/versions/{versionId}/assignment-settings` | `creationPolicy: teacher_only`, `evaluationPolicy: teacher_only`, `autoGenerateMissing: false`, `practiceEnabled: true`, `testsEnabled: true`, `poolSize: 1` (целое ≥ 0) |

`creationPolicy` и `evaluationPolicy` независимо принимают `teacher_only`, `ai_only`, `hybrid`. Наличие `autoGenerateMissing` не гарантирует выдачу задания: при пустом пуле обработчик старта возвращает ошибку. В полном объекте версии оба набора настроек объявлены как словари: вложенные ключи могут быть в `snake_case`. Отдельные маршруты настроек возвращают типизированные DTO с `camelCase`.

`navigationPolicy` определяет доступ к уроку, в том числе к созданию сессии и старту задания урока:

- `free` — нет проверки предыдущего урока.
- `sequential` — достаточно записи прогресса предыдущего урока, завершение не требуется.
- `require_completion` — у предыдущего урока нужна отметка теории и отметки практики и теста, если соответствующие типы включены в программе. Сервер проверяет эти флаги, а не только наличие заданий у урока.

### Структура программы и генерация

`GET /courses/{courseId}/learning` объявлен для активного студента. Это путь **без** `/progress`. По DTO ответ содержит `versionId`, `version`, описание, настройки, `assignmentTypes`, `modules[].lessons[]`. На уровнях модуля и урока есть `id`, `title`, `rank`, `description`, `learningObjectives`, `assignmentTypes`, у урока также `estimatedTimeMinutes`. `assignmentTypes` — типы заданий, не сами вопросы и не список попыток. Ограничение реализации этого маршрута описано ниже.

`GET /modules/{moduleId}` возвращает краткие ссылки на уроки, `GET /lessons/{lessonId}` — описание урока. Блоки теории читаются отдельно через `GET /lessons/{lessonId}/theory`. Встроенный блок `quiz` относится к теории, а тип сдаваемого задания называется `test`.

В ответе `ModuleResponse` и теле `PATCH /modules/{moduleId}/move` вместо `courseId` используется `courseVersionId`. Позиция задаётся через `position.beforeId` или `position.afterId`. Для урока родитель по-прежнему `moduleId`.

У `POST /agents/courses/interviewer` больше нет ID в пути. У `POST /agents/modules/interviewer/{uid}` и `POST /agents/lessons/interviewer/{uid}` параметр `uid` указывает на версию курса.

## Задания: авторская часть

Задание хранит `id`, `type` (`test` или `practice`), `source` (`teacher` или `ai`), `status`, `unitType`, `unitId`, даты создания и изменения. Заголовок, описание, содержимое и правила хранятся в редакции. Поэтому одного списка заданий недостаточно для чтения вопросов.

| Метод и путь | Результат |
| --- | --- |
| `POST /assignments/unit/{unitType}/{unitId}` | `201 {assignment, version}`. Новое задание в `draft`, редакция № 1. |
| `GET /assignments/unit/{unitType}/{unitId}` | `200`, страница заданий раздела. |
| `GET /assignments/{assignmentId}` | `200`, метаданные задания. |
| `POST /assignments/{assignmentId}/versions` | `201`, новая редакция. Тело как при создании, но без верхнего `type`. Это полное содержимое, не частичный PATCH. |
| `GET /assignments/{assignmentId}/versions` | `200`, страница редакций. |
| `GET /assignments/{assignmentId}/versions/{versionId}` | `200`, авторская редакция с эталонными ответами и полными правилами. |
| `POST /assignments/{assignmentId}/publish` | `200`, перевод задания из `draft` в `published`. Это не публикация курса. |
| `POST /assignments/{assignmentId}/archive` | `204`, перевод в `archived`. |
| `DELETE /assignments/{assignmentId}` | `204`, только для задания в `draft`. |

Изменения заданий возможны в черновике программы. Архивное задание не редактируется. Публикуется само задание, а не отдельная редакция. Для новой попытки сервер рассматривает последнюю редакцию опубликованного задания.

Пример тела создания теста:

```json
{
  "type": "test",
  "title": "HTTP-статусы",
  "description": "Выберите один ответ",
  "content": {
    "type": "test",
    "testType": "multiple_choice",
    "questions": [
      {"text": "Какой код означает создание ресурса?", "options": ["200", "201"], "correctAnswer": 1}
    ]
  },
  "rules": {"required": true, "maxScore": 10, "minScore": 6, "maxAttempts": 2, "timeLimitSeconds": 600}
}
```

Варианты `content`:

- `test` + `multiple_choice`: непустой `questions`, у каждого вопроса `text`, минимум два `options` и **один** индекс `correctAnswer`, начиная с нуля.
- `test` + `detailed_answer`: непустой `questions`, у каждого вопроса `text` и `expectedAnswer`.
- `practice`: `instructions`, непустой массив строк `tasks`, массив `evaluationCriteria`, непустая строка `submissionInstructions`, необязательный `allowedExtensions` (по умолчанию `["*"]`).

Обязательные `rules`: `required`, целые `maxScore > 0` и `minScore ≥ 0`. Дополнительно: `availableFrom` включительно, `dueAt` исключительно (даты с часовым поясом, начало раньше конца), положительный `timeLimitSeconds`, `maxAttempts` на участника и редакцию. `maxAttempts: 0` запрещает старт, `null` или отсутствие лимита означает неограниченное число попыток.

## Попытка студента и проверка

### Старт и продолжение

`POST /attempts/unit/{unitId}/unit-type/{unitType}/assignment-type/{assignmentType}` без тела → `200 {attemptId, version}`. Например, для теста урока путь заканчивается на `/unit-type/lesson/assignment-type/test`. В запросе нет `assignmentId`.

Сервер проверяет участие и закреплённую программу. Для того же раздела и типа он возвращает незавершённую попытку, если срок не истёк. Иначе выбирает случайное доступное задание из опубликованных с учётом сроков и лимита попыток. Пустой пул и пул без доступных сейчас вариантов — разные ошибки: в первом случае задание не найдено, во втором старт недопустим.

`version` содержит `id`, `assignmentId`, номер `version`, `title`, `description`, `content`, `rules` и даты. У студента нет `correctAnswer`, `expectedAnswer`, `required`, `maxScore`, `minScore`. Отдельное чтение `GET /assignments/{assignmentId}/versions/{versionId}/member` доступно только для последней редакции опубликованного задания в закреплённой программе, не для произвольной истории.

При старте нет поля `expiresAt`. Оно есть в деталях попытки. Срок — более ранний из `dueAt` и времени старта плюс `timeLimitSeconds`; если нет обоих ограничений, срок равен `null`. Повторный старт той же попытки не обнуляет таймер.

### Отправка

`POST /attempts/{attemptId}/unit/{unitId}/unit-type/{unitType}/submit` → `202`, без оценки. Тело — один JSON-объект без обёртки `answers`, без исходного задания и без лишних полей.

Тест с выбором одного варианта на вопрос (оба индекса с нуля):

```json
{"type":"test","testType":"multiple_choice","responses":[{"questionIndex":0,"optionIndex":1}]}
```

Развёрнутый ответ (`text` от 1 до 20 000 символов):

```json
{"type":"test","testType":"detailed_answer","responses":[{"questionIndex":0,"text":"Сервер создал ресурс."}]}
```

Практика — ссылка на один сохранённый файл, не `multipart/form-data`:

```json
{"type":"practice","storedObjectId":"38cdaa38-e93d-4c32-884e-073a41c63f1c"}
```

Файл загружается отдельно: `POST /attachments/presigned-upload`, загрузка по выданному URL, `POST /attachments/confirm-upload/{uploadId}`. В ответе на задание используется `id` подтверждённого объекта, не `uploadId` и не URL.

Сдать можно только свою `in_progress` попытку в том же разделе. При достижении срока попытка становится `expired`, сдача отклоняется. Повторная отправка уже сданной попытки не является повторной проверкой. Статусы попытки: `in_progress`, `submitted`, `expired`, `cancelled`. `submitted` не означает зачёт.

### История, оценки и ручная проверка

| Метод и путь | Данные |
| --- | --- |
| `GET /attempts/my/unit/{unitId}/unit-type/{unitType}/type/{assignmentType}` | Страница своих попыток: `id`, `assignmentId`, `versionId`, `memberId`, `courseVersionId`, `courseVersion`, `title`, `attempt`, `status`, `createdAt`. В пути истории именно `type`, не `assignment-type`. |
| `GET /attempts/{attemptId}/my/courses/{courseId}` | Своя попытка, включая номер `attempt`, `answers`, `expiresAt` и статус. Внутри `answers` сохраняются ключи `snake_case`, например `test_type`, `question_index`, `stored_object_id`. |
| `GET /courses/{courseId}/evaluations/my/attempt/{attemptId}` | Страница своих проверок. Сразу после `202` она может быть пустой. |
| `GET /attempts/courses/{courseId}?needs_review=true` | Страница кратких записей для преподавателя. Фильтр `needs_review` необязателен. Полные ответы в список не входят. |
| `GET /attempts/{attemptId}/courses/{courseId}` | Детали попытки ученика для проверяющего. |
| `GET /courses/{courseId}/evaluations/attempt/{attemptId}` | Страница проверок попытки для преподавателя. |
| `GET /courses/{courseId}/evaluations/{evaluationId}` | Одна оценка. |
| `POST /courses/{courseId}/evaluations/{attemptId}` | `201`, ручная оценка: `result`, `score` от 0 до `maxScore`, `feedback`. |
| `PUT /courses/{courseId}/evaluations/{evaluationId}` | `200`, изменение своей оценки проверяющим. Поля `result`, `score`, `feedback` необязательны. |

Оценка содержит `id`, `examinerType` (`ai`, `teacher`, `hybrid`), `status` (`pending`, `processing`, `completed`, `error`), `result` (`passed`, `failed`, `needs_revision`), `score`, `feedback`, `completedAt`. Статус описывает ход проверки, результат — её исход.

При `teacher_only` проверяет преподаватель, при `ai_only` ручная оценка запрещена. При `hybrid` ручная оценка доступна после завершённой автоматической проверки. В текущем коде завершённая AI-проверка с `passed` может обновить прогресс урока и при `hybrid`, не дожидаясь преподавателя. Изменение прогресса происходит через событие, не в ответе `submit`.

## Сессия теории и прогресс

Сессия описывает один сеанс чтения. Прогресс фиксирует прохождение урока. **`completedAt` сессии не устанавливает `theoryCompletedAt` урока.**

| Метод и путь | Контракт |
| --- | --- |
| `POST /progress/theory-sessions/{lessonId}` | `201`, новая сессия текущего студента без тела запроса. Каждый вызов создаёт отдельную запись, не возобновляет предыдущую. |
| `PATCH /progress/theory-sessions/{theorySessionId}` | `200`, обновлённая сессия. В пути `id` из ответа создания, не ID урока. Доступна только владельцу участия в соответствующей организации. |
| `GET /progress/theory-sessions/{lessonId}/members/{memberId}` | `200`, массив сессий без обёртки страницы. Участие должно быть активным и соответствовать курсу и версии урока. Для чужой истории нужны права управления и чтения сессий. |

Ответ сессии: `id`, `createdAt`, `updatedAt`, `completedAt` (изначально `null`), `activeTimeSeconds` и `maxScrollDepthPercent` (изначально `0`). `memberId` и `lessonId` в этом DTO не возвращаются.

Пример частичного обновления:

```json
{"activeTimeSeconds":145,"maxScrollDepthPercent":82,"completedAt":"2026-12-18T12:15:00Z"}
```

Сервер заменяет переданные значения: не прибавляет секунды и не вычисляет максимум прокрутки. Например, отправка `10` после `145` сохранит `10`. Пропущенные поля и явный `null` игнорируются, поэтому `completedAt: null` не отменяет завершение. В истории `createdFrom` включает нижнюю границу, `createdTo` исключает верхнюю. Это фильтры по созданию, не по завершению. Без `sort` сначала идут ранние сессии.

### Прогресс по участию

Записи связаны последовательно: участие → прогресс курса → прогресс модуля → прогресс урока. В путях создания передаются ID учебных объектов, а не ID записей прогресса.

| Объект | Создание (`201`) | Чтение (`200`) |
| --- | --- | --- |
| Курс | `POST /progress/courses/{courseId}` | `GET /progress/courses/{courseId}` |
| Модуль | `POST /progress/courses/{courseId}/modules/{moduleId}` | `GET /progress/modules/{moduleId}` |
| Урок | `POST /progress/module/{moduleId}/lessons/{lessonId}` | `GET /progress/lessons/{lessonId}` |

Прогресс курса содержит `memberId`, `courseId`, `progressPercent`; модуля — `courseProgressId`, `moduleId`; урока — `moduleProgressId`, `lessonId` и три независимые даты завершения. До прохождения соответствующая дата равна `null`.

- `PATCH /progress/lessons/{lessonId}` без тела ставит серверное время в `theoryCompletedAt` существующего прогресса. `practiceCompletedAt` и `testCompletedAt` обновляет сервер по успешной проверке задания уровня `lesson`.
- `PATCH /progress/courses/{courseId}` пересчитывает процент по закреплённой программе. Старый query-параметр `total_lessons` больше не нужен. При `all_lessons` учитываются теория и включённые типы заданий, при отсутствии уроков результат `0`. Значения `all_assignments`, `all_required`, `custom` допустимы в настройках, но этот пересчёт для них возвращает ошибку состояния.
- `GET /progress/courses/{courseId}/students` возвращает страницу прогресса участников с курсорной пагинацией.

## Ограничения текущей реализации

Два расхождения в `98b8475` видны при чтении кода. Успешная работа этих сценариев по HTTP не подтверждена:

1. [Чтение программы студента](../src/courses/api/learning/v1/course.py) вызывает `get_student_learning_program` и `select_learning_structure_by_version`. Методы объявлены в протоколах, но в [SQL-репозиториях каталога](../src/courses/infra/catalog/database/repos/) их реализаций нет. Описание `/learning` выше основано на DTO. Публичная карточка не эквивалентна закреплённой программе.
2. В [POST /modules/{uid}](../src/courses/api/catalog/v1/module.py) проверка доступа ищет курс по `uid`, а [обработчик создания](../src/courses/api/dependencies/catalog/module.py) использует тот же `uid` как `courseVersionId`. Однозначного рабочего контракта для этого параметра в текущем коде нет.

## Форматы ошибок и источники

Доменные и прикладные ошибки возвращают `error.code`, `error.message`, `error.details`. У `ValueError` — HTTP `400` с `error.grant: VALIDATION_ERROR` вместо `error.code`. Ошибки валидации запроса FastAPI — `422` с `detail`; у `HTTPException` также используется `detail`. Отсутствие оценки после `202` само по себе не является ошибкой.

Источники: [каталог и версии](../src/courses/api/catalog/v1/), [DTO каталога](../src/courses/application/catalog/dtos/), [контракты заданий](../src/courses/application/assessment/dtos/), [старт и сдача](../src/courses/api/dependencies/assessment/attempt.py), [правила сроков](../src/courses/application/assessment/attempt_rules.py), [проверки](../src/courses/api/dependencies/assessment/evaluation.py), [навигация](../src/courses/application/learning/access.py), [сессии](../src/courses/api/learning/v1/theory_session.py), [пересчёт прогресса](../src/courses/api/dependencies/learning/course_progress.py), [ошибки](../src/shared/api/exception_handler.py).
