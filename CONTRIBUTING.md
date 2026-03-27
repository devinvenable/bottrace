# Contributing to bottrace

We welcome contributions! bottrace is designed to be a robust, high-performance debugging controller for Python.

## Development Setup

```bash
# Create and activate virtual environment
python -m venv venv
source venv/bin/activate

# Install in editable mode
pip install -e .
```

## Running Tests

Before submitting a PR, please ensure all tests pass:

```bash
python -m pytest tests/
```

## Contribution Flow

1. **Open an Issue**: For non-trivial changes, please open an issue first to discuss the proposed changes.
2. **Keep PRs Focused**: Each PR should address a single concern.
3. **Follow Style**: Follow the existing code style and patterns in the codebase.
4. **No Unnecessary Changes**: Avoid large-scale refactorings or cosmetic changes unrelated to the feature or fix.

## Code of Conduct

Be professional and respectful in all interactions within this project.
