"""Serveur bobotrun : expose l'agent en API REST avec LangServe (FastAPI + add_routes).

POST /invoke  corps {"input": "question"}  ->  {"output": "reponse", "metadata": {...}}
Seul /invoke est ouvert ; la documentation automatique est desactivee.
"""

import os

from fastapi import FastAPI
from langchain_core.runnables import RunnableLambda
from langserve import add_routes

from agent import build_agent, repondre

PORT = 8000


def creer_app(agent=None):
    """Cree l'application. L'agent est injectable (tests) ; sinon il est construit ici."""
    if agent is None:
        agent = build_agent()

    app = FastAPI(
        title="bobotrun",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    def _repondre(question: str) -> str:
        return repondre(agent, question)

    chaine = RunnableLambda(_repondre).with_types(input_type=str, output_type=str)
    add_routes(app, chaine, path="", enabled_endpoints=["invoke"])
    return app


if __name__ == "__main__":
    import uvicorn

    app = creer_app()
    uvicorn.run(app, host=os.environ.get("BOBOTRUN_HOST", "127.0.0.1"), port=PORT)
