from sqlalchemy import ARRAY, JSON, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin


class ArticleEmbedding(Base, CreatedAtMixin):
    """Embedding of one distinct article description, shared by every article using it.

    Keyed by (sha256 of the text, model), so an edited description or a new model is simply
    "missing" and gets embedded on demand; old rows are harmless orphans. Vectors are plain
    float arrays today. To add an ANN index, switch ``embedding`` to pgvector's ``vector(N)``
    in a migration and replace the scoring loop in ``app.services.article_search``.
    """

    __tablename__ = "article_embeddings"

    text_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String, primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(
        JSON().with_variant(ARRAY(Float), "postgresql"), nullable=False
    )
