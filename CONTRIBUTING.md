# Contributing

Bug reports, real-world false positives, support for common patterns, and docs
improvements are welcome. Before large features, open an issue to discuss scope.

1. Create a virtual environment and install with `python -m pip install -e .`.
2. Add a small regression test to `tests/`.
3. Run `python -m unittest discover -s tests -v`.
4. Open a pull request explaining the user problem and test evidence.

Keep test fixtures synthetic. Never include actual credentials, source files
from customers, or real .env files. Prefer standard-library solutions and
conservative detection to speculative matches.
