from typing import Any

import logging
from uuid import NAMESPACE_URL, uuid4, uuid5

from fastembed.sparse import SparseTextEmbedding
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import AsyncQdrantClient, models

from src.core.retrieval import embed, rerank
from src.courses.application.knowledge.repos.vector import VectorSearchHit

logger = logging.getLogger(__name__)


class QdrantRepository:
    """
    Async RAG repository:

    Dense (embeddings) + BM25 + Qdrant + Reranker.
    """

    def __init__(
        self,
        client: AsyncQdrantClient,
        splitter: RecursiveCharacterTextSplitter,
        sparse_model: SparseTextEmbedding,
        collection_name: str = "MAIN_COLLECTION",
    ) -> None:
        self.client = client
        self.splitter = splitter
        self.collection_name = collection_name
        self.sparse_model = sparse_model

    async def create(
        self,
        text: str,
        metadata: dict[str, Any] | None = None,
        document_id: str | None = None,
    ) -> None:
        if not text.strip():
            logger.warning("Attempted to index empty text")
            return

        metadata = dict(metadata or {})

        chunks = self.splitter.split_text(text)
        points = []

        for index, chunk in enumerate(chunks):
            point_id = (
                str(uuid5(NAMESPACE_URL, f"{document_id}:{index}"))
                if document_id is not None
                else str(uuid4())
            )

            dense_vector = await embed(inputs=[chunk])
            sparse = next(iter(self.sparse_model.embed([chunk])))

            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        "dense": dense_vector[0],
                        "bm25": models.SparseVector(
                            indices=sparse.indices.tolist(),
                            values=sparse.values.tolist(),
                        ),
                    },
                    payload={
                        **metadata,
                        "text": chunk,
                        "chunk_index": index,
                    },
                )
            )

        if points:
            await self.client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )

    async def search(
        self,
        query: str,
        limit: int = 5,
        prefetch_limit: int = 25,
        metadata_filters: dict[str, Any] | None = None,
    ) -> list[VectorSearchHit]:
        """Hybrid search: Dense + BM25 + RRF + Rerank."""
        dense_query = (await embed(inputs=[query]))[0]
        sparse_query = next(iter(self.sparse_model.embed([query])))

        qdrant_filter = None
        if metadata_filters:
            conditions: list[models.FieldCondition] = []

            for key, value in metadata_filters.items():
                if isinstance(value, list):
                    conditions.append(
                        models.FieldCondition(
                            key=key,
                            match=models.MatchAny(any=value),
                        )
                    )
                else:
                    conditions.append(
                        models.FieldCondition(
                            key=key,
                            match=models.MatchValue(value=value),
                        )
                    )

            qdrant_filter = models.Filter(must=conditions)  # type: ignore

        response = await self.client.query_points(
            collection_name=self.collection_name,
            prefetch=[
                models.Prefetch(
                    query=dense_query,
                    using="dense",
                    limit=prefetch_limit,
                    filter=qdrant_filter,
                ),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=sparse_query.indices.tolist(),
                        values=sparse_query.values.tolist(),
                    ),
                    using="bm25",
                    limit=prefetch_limit,
                    filter=qdrant_filter,
                ),
            ],
            query=models.FusionQuery(
                fusion=models.Fusion.RRF,
            ),
            limit=prefetch_limit,
            with_payload=True,
        )

        payloads = [point.payload or {} for point in response.points]
        if not payloads:
            return []

        texts = [payload.get("text", "") for payload in payloads]
        rerank_results = await rerank(query=query, documents=texts, top_n=limit)
        return [
            VectorSearchHit(
                payload=payloads[item["index"]],
                relevance=round(item["relevance_score"], 2),
            )
            for item in rerank_results
        ]
