"""Build (or refresh) the Chroma index of past projects and run a test search.

Run:  uv run python -m scripts.build_index
The first run downloads the embedding model (a few hundred MB), so it needs internet and some minutes.
"""
from __future__ import annotations

import argparse

from app.core.config import get_settings
from app.services.projects import load_projects
from app.services.retrieval import ChromaRetriever, build_embedding_function
from app.services.rfp import load_rfp


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Chroma index of past projects")
    parser.add_argument("--rfp", default="rfp_1", help="RFP id to use for the test search (default rfp_1)")
    args = parser.parse_args()

    settings = get_settings()
    projects = load_projects(settings.data_dir / "past_projects.json")
    print(f"Loading embedding model: {settings.embedding_model}")
    retriever = ChromaRetriever(projects, settings.chroma_dir, build_embedding_function(settings.embedding_model))
    print(f"Index ready in {settings.chroma_dir}")

    text = load_rfp(args.rfp, settings.data_dir)
    print(f"\nTop matches for {args.rfp}:")
    for project, score in retriever.search(text):
        print(f"  {score:.3f}  {project.id}  {project.title}")


if __name__ == "__main__":
    main()
