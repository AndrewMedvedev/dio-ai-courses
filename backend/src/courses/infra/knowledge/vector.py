from fastembed.sparse import SparseTextEmbedding
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.core.qdrant import qdrant_client
from src.courses.application.knowledge.repos import VectorRepository
from src.courses.infra.knowledge.database.repos.vector_repo import QdrantRepository

_splitter = RecursiveCharacterTextSplitter(chunk_size=3072, chunk_overlap=150, length_function=len)
_sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")


def get_vector_repo() -> VectorRepository:
    return QdrantRepository(qdrant_client, _splitter, sparse_model=_sparse_model)
