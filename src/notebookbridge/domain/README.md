# Pure Core Domain (`domain/`)

Pure domain layer with **zero external third-party runtime dependencies**, defining entities, value objects, state aggregates, protocols, and domain exceptions.

```mermaid
flowchart TB
    Models["models.py"] --> State["state.py"]
    Proto["protocols.py"] --> Target["target.py"]
    Audio["audio_studio.py"] --> Citation["citation_lineage.py"]
    Exc["exceptions.py"]
```

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Domain exports |
| [audio_studio.py](audio_studio.py) | Audio overview profiles, host focus configs, and studio result models |
| [citation_lineage.py](citation_lineage.py) | Source lineage and citation verification graph entities |
| [exceptions.py](exceptions.py) | Domain error hierarchy (`DomainError`, `InterfaceDriftError`, `ContentLossBlockedError`, etc.) |
| [models.py](models.py) | `SourceDocument`, `ConsolidatedSource`, `ContentHash`, `ContextMetadata` |
| [protocols.py](protocols.py) | Structural `Protocol` interfaces (`NotebookLMGateway`, `StateRepository`, `AudioDownloadGatewayProtocol`) |
| [state.py](state.py) | `IngestionState` aggregate tracking synced source hashes |
| [target.py](target.py) | `TargetProvider` domain protocol and target configuration value objects |
