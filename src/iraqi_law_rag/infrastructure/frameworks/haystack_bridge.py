from __future__ import annotations

from iraqi_law_rag.domain.exceptions import OptionalDependencyMissingError
from iraqi_law_rag.domain.models import ParsedLegalQuery


class HaystackPipelineFactory:
    def available(self) -> bool:
        try:
            import haystack  # type: ignore  # noqa: F401
        except ImportError:
            return False
        return True

    def build_query_pipeline(self, query_parser, retriever, answer_generator):
        try:
            from haystack import Pipeline, component  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency path
            raise OptionalDependencyMissingError(
                "Haystack adapter requested but `haystack-ai` is not installed."
            ) from exc

        @component
        class QueryParserComponent:
            @component.output_types(parsed_query=ParsedLegalQuery)
            def run(self, question: str, filters: dict | None = None):
                parsed = query_parser.parse(question, filters=filters)
                return {"parsed_query": parsed}

        @component
        class RetrieverComponent:
            @component.output_types(hits=list)
            def run(self, parsed_query: ParsedLegalQuery, top_k: int = 6):
                return {"hits": retriever.retrieve(parsed_query, top_k)}

        @component
        class GeneratorComponent:
            @component.output_types(answer=dict)
            def run(self, question: str, parsed_query: ParsedLegalQuery, hits: list):
                answer = answer_generator.generate(question, parsed_query, hits)
                return {"answer": answer}

        pipeline = Pipeline()
        pipeline.add_component("parser", QueryParserComponent())
        pipeline.add_component("retriever", RetrieverComponent())
        pipeline.add_component("generator", GeneratorComponent())
        pipeline.connect("parser.parsed_query", "retriever.parsed_query")
        pipeline.connect("parser.parsed_query", "generator.parsed_query")
        pipeline.connect("retriever.hits", "generator.hits")
        return pipeline

