# Pre-Mortem Fragility Audit: Feature 14.3 Source Lineage & Citation Verification Graph

**Date:** 2026-12-10
**Feature:** 14.3 Source Lineage & Citation Verification Graph
**Parent Capability:** Capability 14 (Audio Overview & Multimodal Studio Generation)

---

## 1. System Context & Target Modules
Feature 14.3 constructs a traceability graph connecting claims and segments in synthesized Audio Overviews/transcripts back to original ingested source document chunks and metadata.

### Modules Touched & Extended:
- [src/notebooklm/domain/citation_lineage.py](../../../src/notebookbridge/domain/citation_lineage.py) (New Domain Models: `CitationNode`, `CitationEdge`, `SourceLineageGraph`)
- [src/notebooklm/services/citation_service.py](../../../src/notebookbridge/services/citation_service.py) (New Service: `CitationVerificationService`)
- [tests/features/layer14_3_citation_lineage.feature](../../../tests/features/layer14_3_citation_lineage.feature) (Gherkin BDD Acceptance Test Suite)
- [tests/step_defs/test_layer14_3_citation_lineage.py](../../../tests/step_defs/test_layer14_3_citation_lineage.py) (pytest-bdd step definitions)

---

## 2. Identified Fragility Risks & Mitigations

### Risk 1: Paraphrased Audio Transcript Claim Matching (Severity: High)
- **Risk**: Audio Overviews synthesize source ideas using natural language paraphrasing, making exact text string matching ineffective.
- **Mitigation**: Implement n-gram token overlap and fuzzy similarity confidence scoring (`match_confidence: float`) in `CitationNode`.

### Risk 2: Circular Citation References (Severity: Medium)
- **Risk**: Complex multi-source consolidations could introduce circular references in lineage graph traversal.
- **Mitigation**: Implement cycle detection guards (`visited_nodes` set) during graph depth-first traversal.

### Risk 3: Unanchored Source Document References (Severity: Medium)
- **Risk**: Claims referencing deleted or missing source documents could break lineage graph resolution.
- **Mitigation**: Mark missing source links explicitly as `unanchored` node types with orphan warnings.

---

## 3. Hardening Checklist for EGM Design Spec
- [x] Fuzzy similarity confidence scoring for paraphrased transcript claims
- [x] Cycle detection in citation graph traversal
- [x] Unanchored source fallback node handling
- [x] Strict `ty check` type hint compliance
- [x] Executable Gherkin feature coverage in [tests/features/layer14_3_citation_lineage.feature](../../../tests/features/layer14_3_citation_lineage.feature)
