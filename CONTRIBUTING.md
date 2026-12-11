# Contributing to NotebookLM Ingestion Software Factory

Thank you for your interest in contributing!

## 🧪 Development Workflow

1. **Fork & Clone**:
   ```bash
   git clone https://github.com/markmaxey/notebooklm-ingest.git
   cd notebooklm-ingest
   ```

2. **Virtual Environment**:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   playwright install
   ```

3. **Domain & Architecture Reference**:
   - Before making structural changes, review [GLOSSARY.md](GLOSSARY.md) and [docs/adr/](docs/adr/).
   - Maintain the DDD architecture (`extractors/`, `consolidator/`, `notebooklm/`, [cli.py](cli.py), `gui/`).

4. **PII Safety Rule**:
   - Never commit real names, email addresses, or API secrets to git.
   - Place all personal configuration in local [config.json](config.json) (gitignored) or use anonymized placeholders (`YOUR_NAME`, `YOUR_EMAIL`) in `examples/`.

5. **Testing**:
   ```bash
   pytest
   ```

6. **Submitting Pull Requests**:
   - Open a pull request against `main`. Ensure all tests pass in GitHub Actions.
