# Источники и аналоги

| Аналог | Назначение | Интеграция и использование | Ограничение для задачи проекта |
|---|---|---|---|
| [Dostoevsky](https://github.com/bureaucratic-labs/dostoevsky) | Русскоязычный анализ тональности с моделью fastText, обученной на RuSentiment | Библиотека Python, локальная обработка | Интерфейс, история и отчёт требуют отдельной реализации |
| [RuBERT для RuSentiment](https://huggingface.co/blanchefort/rubert-base-cased-sentiment-rusentiment) | Модель классификации русскоязычных сообщений | Карточка модели и интеграция через Transformers | Нужен отдельный пользовательский сценарий импорта и представления результатов |
| [Azure Language Sentiment Analysis](https://learn.microsoft.com/azure/ai-services/language-service/sentiment-opinion-mining/overview) | Анализ тональности документов и предложений, извлечение оценок аспектов | Управляемый API с настройкой ресурса и аутентификации. Русский язык указан в [списке языков](https://learn.microsoft.com/azure/ai-services/language-service/sentiment-opinion-mining/language-support) | Для облачной схемы требуется внешний ресурс, тарификация зависит от плана Microsoft |
| Разрабатываемое приложение | Три класса для текста и пакета, сводка, фильтр, история и CSV | Локальное веб-приложение с REST API | Результаты зависят от области обучения, автоматический сбор сообщений отсутствует |

Метрики аналогов получены на разных корпусах и наборах классов. Сравнение точности на общей выборке в рамках обзора не проводится.

## Данные и технические источники

- [Smetanin, Komarov. Sentiment Analysis of Product Reviews in Russian using CNNs](https://publications.hse.ru/en/chapters/413169458), [RuReviews](https://github.com/sismetanin/rureviews).
- [Smetanin, Komarov. RuSentiTweet](https://peerj.com/articles/cs-1039/), [официальный репозиторий](https://github.com/sismetanin/rusentitweet).
- [Rogers et al. RuSentiment](https://aclanthology.org/C18-1064/).
- [Документация scikit-learn по извлечению текстовых признаков](https://scikit-learn.org/1.7/modules/feature_extraction.html#text-feature-extraction) и [метрикам](https://scikit-learn.org/1.7/modules/model_evaluation.html).
- [C4 Model](https://c4model.com/), [FastAPI](https://fastapi.tiangolo.com/tutorial/body/), [SQLite](https://www.sqlite.org/whentouse.html), [Python CSV](https://docs.python.org/3.12/library/csv.html).
