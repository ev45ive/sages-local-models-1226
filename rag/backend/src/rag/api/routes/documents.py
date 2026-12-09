from fastapi import APIRouter

from rag.api import db
from rag.api.deps import Pool

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("/facets", response_model=db.Facets)
async def facets(pool: Pool) -> db.Facets:
    return await db.facets(pool)
