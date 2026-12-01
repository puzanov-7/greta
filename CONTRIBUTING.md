# Как участвовать

Спасибо за интерес к GRETA!

## Процесс

1. **Fork** репозитория
2. Создай ветку: `git checkout -b feature/my-feature`
3. Внеси изменения
4. Добавь тесты (если применимо)
5. **Commit**: `git commit -m "feat: добавлено X"`
6. **Push**: `git push origin feature/my-feature`
7. Открой **Pull Request**

## Стиль коммитов

Используем [Conventional Commits](https://www.conventionalcommits.org/):

```
feat:     новая функциональность
fix:      исправление бага
docs:     документация
style:    форматирование
refactor: рефакторинг
test:     тесты
chore:    служебное
```

## Что мы принимаем

- ✅ Исправления багов
- ✅ Улучшения UI
- ✅ Новые фетчеры данных
- ✅ Документация
- ✅ Тесты
- ✅ Переводы

## Что НЕ принимаем

- ❌ Изменения в приватных модулях (их нет в репо)
- ❌ Раскрытие алгоритмов
- ❌ Добавление секретов

## Разработка

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-dev.txt
pytest
```

## Вопросы

[GitHub Discussions](https://github.com/puzanov-7/greta/discussions)
