# Contributing to JARVIS

Contributions, benchmarks on additional hardware/APUs, language indexers for `code_intel`, and bug reports are welcome.

## 1. Local Development Setup

```bash
git clone https://github.com/cagritas/jarvis.git
cd jarvis
make setup
make lint
make test
```

## 2. Code Style & Testing Expectations

- **Formatting & Linting:** All Python modules under `brain/` must pass `ruff check brain/` with zero warnings (`E`, `F`, `I`, `W`, `UP`, `B`).
- **Tests:** Add unit or integration coverage under `brain/tests/` for any new router rule, security policy, sandbox guard, or DevCompany stage. Use mocked `httpx.MockTransport` clients so CI stays deterministic without requiring 17 GB GGUF weights.
- **Releasing & Versioning:** Keep `VERSION`, `brain/__init__.py`, `brain/pyproject.toml`, `README.md`, and `CHANGELOG.md` synchronized (enforced automatically by `test_semantic_version_sync` and `test_repo_portfolio_integrity`).
- **Security Hygiene:** Never introduce secrets, private IPs, or absolute user home paths (`/Users/...`, `/home/...`) into tracked files.

## 3. Reproducing Hardware Benchmarks

```bash
python3 infra/brain_stack/bench_models.py --slug <model_name> --model /opt/jarvis/models/<model>.gguf
```

Include RAM capacity, DDR bandwidth configuration (single vs. dual channel), `llama.cpp` build commit, and exact flags when submitting benchmark reports.
