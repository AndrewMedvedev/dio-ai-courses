from pydantic import BaseModel, Field

from src.courses.ai.prompts.generation.research import SourceUrl


class BrowsePageInput(BaseModel):
    link: SourceUrl = Field(description="Полный HTTP(S) URL найденной страницы без Markdown.")


class PageResult(BaseModel):
    source: SourceUrl = Field(description="Открытый URL страницы.")
    text: str = Field(description="Извлечённый текст или сообщение об ошибке открытия.")


class SearchHit(BaseModel):
    title: str = Field(description="Заголовок страницы в выдаче.")
    href: str = Field(description="Адрес результата поиска.")
    body: str = Field(description="Поисковый фрагмент, не доказательство факта.")


class WebSearchInput(BaseModel):
    search_query: str = Field(
        pattern=r"\S",
        description="Поисковый запрос с предметными терминами и периодом, если он важен.",
    )


class KnowledgeSearchInput(BaseModel):
    search_query: str = Field(
        pattern=r"\S", description="Вопрос или тема для поиска в базе знаний курса."
    )
