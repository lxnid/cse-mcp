# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org).

## [Unreleased]

## [0.2.0] - 2026-12-28

Four new read-only tools (14 in all), built on cse.lk's own announcement search.

- Dividend tracker: `get_dividends` (per-share amount, interim/final, XD/record/payment dates, status), `get_dividend_calendar` (upcoming XD and payment days) and `get_dividend_summary` (history, trailing 12-month dividends and yield).
- `search_announcements`: cse.lk's announcement archive (about 6 years), by company or watchlist (a company page's announcement list), loose category names ("dividend", "agm", "rights") and date range.
- Client: JSON POST and GET support, with a per-call cache time (15 minutes for the announcement search).
- Maintenance: httpx 0.29.0 and pytest-asyncio 1.5.0 in the lock file; GitHub Actions bumped (checkout, setup-node, upload-artifact, download-artifact). No change for installed users.

## [0.1.0] - 2026-11-10

First public release.

- 10 read-only tools: market overview, top movers, stock search, stock profile, price history, trades by price, sector indices, index history, daily market summary, announcements.
- Install options: Claude Desktop extension (`.mcpb`), PyPI (`uvx cse-mcp`), Claude Code plugin, MCP Registry.
- Optional Streamable HTTP mode (`cse-mcp --http`).
