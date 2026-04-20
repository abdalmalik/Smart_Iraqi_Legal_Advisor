# ADR 0002: Arabic Legal Chunking Strategy

## Status

Accepted

## Context

Generic sentence or paragraph chunking performs poorly on Iraqi legal texts because legal meaning is often anchored to article numbers, numbered clauses, and amendment-aware structure.

## Decision

The system chunks legal text hierarchically:

- document level metadata
- article level chunks as the primary retrieval unit
- clause level chunks as secondary evidence units where enumerations exist

The normalized search form preserves original text separately so that retrieval can tolerate Alef/Hamza, diacritics, Arabic digit variants, and punctuation noise without corrupting the canonical legal quotation.

## Consequences

- Direct article lookup becomes deterministic.
- Evidence display can show original quoted legal text.
- Future amendment/version tracking can attach to article identifiers cleanly.

