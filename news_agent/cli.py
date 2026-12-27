"""CLI interface: `python -m news_agent check|run [--dry-run] [--limit N]`."""

from __future__ import annotations

import argparse
import functools
import http.server
import sys
import webbrowser
from datetime import datetime, timedelta, timezone

import httpx

from news_agent.collector import RobotsCache, parse_feed_xml
from news_agent.config import (
    MissingApiKeyError,
    PROJECT_ROOT,
    load_api_key,
    load_config,
    load_sources,
    resolve_inside_project,
)
from news_agent.db import StateDB
from news_agent.gemini_client import GeminiClient
from news_agent.pipeline import RunLockError, run_pipeline
from news_agent.rate_limiter import RateLimiter
from news_agent.reporter import rebuild_reader_index
from news_agent.security import configure_logging, mask_secrets, register_secret, safe_fetch


def cmd_check() -> int:
    cfg = load_config(PROJECT_ROOT)
    sources = load_sources(PROJECT_ROOT)
    logs_dir = resolve_inside_project(cfg.paths.logs_dir, PROJECT_ROOT)
    configure_logging(logs_dir)

    # 1. Key presence check (reports ONLY "key found" or "key missing").
    api_key = load_api_key(PROJECT_ROOT, required=False)
    if api_key:
        register_secret(api_key)
        print("API key: key found")
    else:
        print("API key: key missing")
        env_path = resolve_inside_project(".env", PROJECT_ROOT)
        print(f"  -> Paste your key into {env_path} on the GEMINI_API_KEY= line (no quotes, no spaces).")

    # 2. Check configured models if key is available.
    model_ok = True
    if api_key:
        db_path = resolve_inside_project(cfg.paths.db_file, PROJECT_ROOT)
        try:
            with StateDB(db_path) as db:
                limiter = RateLimiter(db=db, models=cfg.models, api_config=cfg.api)
                client = GeminiClient(api_key=api_key, config=cfg, rate_limiter=limiter)
                available = client.list_available_models()
                print(f"Models accessible to key: {len(available)}")
                configured_ids: list[str] = []
                for role, mcfg in cfg.models.items():
                    configured_ids.append(mcfg.model_id)
                    for fb in mcfg.fallbacks:
                        configured_ids.append(fb.model_id)
                for mid in dict.fromkeys(configured_ids):
                    exists = mid in available
                    if not exists and mid == cfg.models["filter"].model_id:
                        exists = client.decision_model_works()
                    status = "OK" if exists else "NOT FOUND"
                    if not exists:
                        model_ok = False
                    print(f"  - {mid}: {status}")
        except Exception as exc:
            model_ok = False
            print(f"Model check failed: {mask_secrets(str(exc))}")
    else:
        print("Models: skipped (key missing)")

    # 3. Check enabled feeds.
    print("\nFeeds:")
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    feed_ok = 0
    feed_fail = 0
    with httpx.Client(
        verify=True,
        follow_redirects=False,
        timeout=httpx.Timeout(cfg.http.timeout_seconds),
    ) as client:
        robots = RobotsCache(cfg.http, client=client)
        for src in sources:
            if src.corroborate_only and src.enabled:
                kind_note = " (second sources only)"
            else:
                kind_note = ""
            if not src.enabled:
                print(f"  - [DISABLED] {src.name}: {src.notes or 'no native feed'}")
                continue
            try:
                if src.kind == "hn_algolia":
                    url = f"{src.url}?tags=story&numericFilters=points>100&hitsPerPage=5"
                    resp = safe_fetch(url, cfg.http, client=client, accept="application/json")
                    if resp.status_code == 200:
                        feed_ok += 1
                        print(f"  - [OK] {src.name} (HTTP {resp.status_code})")
                    else:
                        feed_fail += 1
                        print(f"  - [FAIL] {src.name} (HTTP {resp.status_code})")
                else:
                    if not robots.allowed(src.url):
                        feed_fail += 1
                        print(f"  - [SKIP] {src.name} (blocked by robots.txt)")
                        continue
                    resp = safe_fetch(
                        src.url,
                        cfg.http,
                        client=client,
                        accept="application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.5",
                    )
                    if resp.status_code == 200:
                        parsed = parse_feed_xml(resp.content, src, since_dt=cutoff)
                        feed_ok += 1
                        print(f"  - [OK] {src.name} (HTTP 200, {len(parsed)} recent items){kind_note}")
                    else:
                        feed_fail += 1
                        print(f"  - [FAIL] {src.name} (HTTP {resp.status_code})")
            except Exception as exc:
                feed_fail += 1
                print(f"  - [FAIL] {src.name} ({type(exc).__name__}: {mask_secrets(str(exc))[:120]})")

    print(f"\nFeed summary: {feed_ok} OK, {feed_fail} failed/skipped.")
    return 0 if (api_key and model_ok) or (not api_key and feed_ok > 0) else 1


def cmd_run(*, dry_run: bool = False, limit: int | None = None, no_resume: bool = False) -> int:
    try:
        result = run_pipeline(dry_run=dry_run, limit=limit, resume=not no_resume)
    except MissingApiKeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except RunLockError as exc:
        print(str(exc), file=sys.stderr)
        return 3

    if dry_run:
        clusters = result["clusters"]
        print("=== DRY RUN COMPLETE (no API calls made) ===")
        print(f"Sources checked: {result['sources_checked']}")
        print(f"Raw articles fetched: {result['raw_articles']}")
        print(f"Dropped duplicates/seen: {result['dropped_duplicates_or_seen']}")
        print(f"Story clusters: {len(clusters)}")
        if result["errors"]:
            print(f"Source errors/skips ({len(result['errors'])}):")
            for err in result["errors"]:
                print(f"  - {err}")
        print("\nTop clustered stories:")
        for idx, c in enumerate(clusters[:20], start=1):
            print(
                f"  {idx:2d}. [{c.lead_article.source_type:9s}] ({c.independent_source_count} src) "
                f"{c.canonical_title}"
            )
            print(f"      -> {c.lead_article.normalized_url}")
        return 0

    print("=== RUN COMPLETE ===")
    print(f"Sources checked: {result['sources_checked']}")
    print(f"Stories found: {result['stories_found']} | Kept: {result['stories_kept']} | Rejected: {result['stories_rejected']} | Restored: {result['stories_restored']}")
    print(f"Main/top stories processed: {result['top_stories_count']} | Also seen: {result['also_seen_count']}")
    print(f"Markdown report: {result['md_path']}")
    print(f"HTML report:     {result['html_path']}")
    print(f"Rejected CSV:    {result['rejected_csv']}")
    if result["api_calls"]:
        print("API calls per model:", ", ".join(f"{k}={v}" for k, v in sorted(result["api_calls"].items())))
    if result["errors"]:
        print(f"Warnings/errors ({len(result['errors'])}):")
        for e in result["errors"]:
            print(f"  - {mask_secrets(e)}")
    return 0


def cmd_app(port: int) -> int:
    """Show the reader page with the reports on this computer. Reachable from this computer only."""

    class Handler(http.server.SimpleHTTPRequestHandler):
        def translate_path(self, path: str) -> str:
            name = path.split("?", 1)[0].split("#", 1)[0]
            if name.startswith("/reports/"):
                file = name.removeprefix("/reports/")
                # Only plain report files, never another path in the project.
                safe = file.endswith(".json") and "/" not in file and "\\" not in file and ".." not in file and "%" not in file
                return str(PROJECT_ROOT / "reports" / file) if safe else str(PROJECT_ROOT / "docs" / "missing")
            return super().translate_path(path)

        def end_headers(self) -> None:
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, *_args: object) -> None:
            pass

    handler = functools.partial(Handler, directory=str(PROJECT_ROOT / "docs"))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        url = f"http://localhost:{port}/"
        print(f"Reader page: {url}  (press Ctrl+C to stop)")
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Stopped.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m news_agent", description="Fact-checked AI News Agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Verify API key presence, available models, and news feeds")
    app_p = sub.add_parser("app", help="Open the reader page with the reports on this computer")
    app_p.add_argument("--port", type=int, default=8765)
    idx = sub.add_parser("build-index", help="List all reports in a folder for the reader page")
    idx.add_argument("folder", nargs="?", default="reports", help="Path inside this project")
    exp = sub.add_parser("export-state", help="Write a copy of the state database without article text")
    exp.add_argument("target", help="Path inside this project")
    run_p = sub.add_parser("run", help="Run the AI news pipeline")
    run_p.add_argument("--dry-run", action="store_true", help="Collect and group only, no API calls")
    run_p.add_argument("--limit", type=int, default=None, help="Process at most N top stories")
    run_p.add_argument("--no-resume", action="store_true", help="Start fresh instead of resuming an incomplete run")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        return cmd_check()
    if args.command == "app":
        return cmd_app(args.port)
    if args.command == "build-index":
        print(f"Written: {rebuild_reader_index(resolve_inside_project(args.folder, PROJECT_ROOT)).name}")
        return 0
    if args.command == "export-state":
        cfg = load_config(PROJECT_ROOT)
        with StateDB(resolve_inside_project(cfg.paths.db_file, PROJECT_ROOT)) as db:
            db.export_clean_copy(resolve_inside_project(args.target, PROJECT_ROOT))
        print("State exported without article text.")
        return 0
    if args.command == "run":
        if args.limit is not None and args.limit < 1:
            print("--limit must be a positive integer.", file=sys.stderr)
            return 2
        return cmd_run(dry_run=args.dry_run, limit=args.limit, no_resume=args.no_resume)
    return 2
