"""
decodGear CLI — command-line interface.

Usage:
    python -m decodgear reindex
    python -m decodgear search "process_data"
    python -m decodgear symbol MyClass
    python -m decodgear imports pandas
    python -m decodgear deps src/myfile.py
    python -m decodgear files [--lang python]
    python -m decodgear docs search "reservoir simulation"
    python -m decodgear docs files [--fmt pdf]
    python -m decodgear stats
    python -m decodgear serve [--port 8000]
"""

import argparse
import sys
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich import print as rprint

console = Console()

_BASE = Path(__file__).parent.parent
_SRC_ROOTS = [_BASE / "src"]
_DOC_ROOTS = [_BASE / "docs"]


def cmd_reindex(args):
    from .indexer import Indexer
    console.print("[bold blue]decodGear[/] — reindexing...")
    idx = Indexer(root_dirs=_SRC_ROOTS, doc_dirs=_DOC_ROOTS)

    last_report = [0]

    def _progress(stats):
        total = stats["files_indexed"] + stats["files_skipped"]
        if total - last_report[0] >= 100:
            last_report[0] = total
            console.print(
                f"  [dim]{total} files seen · "
                f"{stats['files_indexed']} indexed · "
                f"{stats['symbols_added']} symbols · "
                f"{stats['elapsed_s']}s[/]"
            )

    stats = idx.reindex(incremental=not args.full, progress_callback=_progress)
    console.print("[green]✓ Done[/]")
    table = Table(show_header=False, box=None)
    for k, v in stats.items():
        table.add_row(f"  {k}", f"[cyan]{v}[/]")
    console.print(table)


def cmd_search(args):
    from .searcher import search_text
    results = search_text(
        args.query,
        _SRC_ROOTS,
        language=args.lang,
        case_sensitive=args.case,
        max_results=args.limit,
    )
    if not results:
        console.print(f"[yellow]No results for:[/] {args.query}")
        return
    table = Table("File", "Line", "Match", show_header=True, header_style="bold blue")
    for r in results:
        table.add_row(
            f"[dim]{r['file']}[/]",
            f"[cyan]{r['line']}[/]",
            r["text"].strip(),
        )
    console.print(table)
    console.print(f"\n[dim]{len(results)} result(s)[/]")


def cmd_symbol(args):
    from .searcher import find_symbol, find_usages
    defs = find_symbol(args.name, language=args.lang)
    usages = find_usages(args.name, _SRC_ROOTS, language=args.lang, max_results=50)

    if not defs:
        console.print(f"[yellow]Symbol not found:[/] {args.name}")
    else:
        table = Table("File", "Line", "Kind", "Signature", header_style="bold blue")
        for d in defs:
            table.add_row(
                f"[dim]{d['path']}[/]",
                f"[cyan]{d['line_start']}[/]",
                f"[green]{d['kind']}[/]",
                d.get("signature", "")[:60],
            )
        console.print(table)

    console.print(f"\n[dim]{len(usages)} usage(s) found (syntactic)[/]")
    for u in usages[:10]:
        console.print(f"  [dim]{u['file']}[/]:[cyan]{u['line']}[/]  {u['text'].strip()}")
    if len(usages) > 10:
        console.print(f"  ... and {len(usages) - 10} more")


def cmd_imports(args):
    from .searcher import find_imports
    results = find_imports(args.module)
    if not results:
        console.print(f"[yellow]No files import:[/] {args.module}")
        return
    table = Table("File", "Module", "Alias", "Line", header_style="bold blue")
    for r in results:
        table.add_row(f"[dim]{r['path']}[/]", r["module"], r.get("alias", "") or "—", str(r["line"]))
    console.print(table)


def cmd_deps(args):
    from .searcher import get_dependencies
    results = get_dependencies(str(Path(args.file).resolve()))
    if not results:
        console.print(f"[yellow]No imports found in:[/] {args.file}")
        return
    table = Table("Module", "Alias", "Line", header_style="bold blue")
    for r in results:
        table.add_row(r["module"], r.get("alias", "") or "—", str(r["line"]))
    console.print(table)


def cmd_files(args):
    from .searcher import list_files
    results = list_files(language=args.lang)
    table = Table("Path", "Language", "Lines", "Size", header_style="bold blue")
    for f in results:
        table.add_row(
            f"[dim]{f['path']}[/]",
            f"[green]{f['language']}[/]",
            str(f["line_count"]),
            f"{f['size_bytes']:,}",
        )
    console.print(table)
    console.print(f"\n[dim]{len(results)} file(s)[/]")


def cmd_docs_search(args):
    from .searcher import search_docs
    results = search_docs(args.query, fmt=args.fmt, limit=args.limit)
    if not results:
        console.print(f"[yellow]No document results for:[/] {args.query}")
        return
    table = Table("File", "Format", "Section", "Page", "Excerpt", header_style="bold blue")
    for r in results:
        excerpt = (r.get("body") or "")[:80].replace("\n", " ")
        table.add_row(
            f"[dim]{r['file']}[/]",
            f"[green]{r['fmt']}[/]",
            r.get("section") or r.get("title") or "—",
            str(r.get("page") or "—"),
            excerpt,
        )
    console.print(table)
    console.print(f"\n[dim]{len(results)} chunk(s) matched[/]")


def cmd_docs_files(args):
    from .searcher import list_files
    from .doc_parsers import DOC_EXTENSION_MAP
    doc_formats = set(DOC_EXTENSION_MAP.values())
    results = list_files(language=args.fmt)
    if not args.fmt:
        results = [r for r in results if r["language"] in doc_formats]
    table = Table("Path", "Format", "Size", header_style="bold blue")
    for f in results:
        table.add_row(f"[dim]{f['path']}[/]", f"[green]{f['language']}[/]", f"{f['size_bytes']:,}")
    console.print(table)
    console.print(f"\n[dim]{len(results)} document(s)[/]")


def cmd_stats(args):
    from .searcher import get_stats
    s = get_stats()
    console.print(f"\n[bold blue]decodGear index stats[/]")
    console.print(f"  Files:   [cyan]{s['files']}[/]")
    console.print(f"  Symbols: [cyan]{s['symbols']}[/]")
    console.print(f"  Imports: [cyan]{s['imports']}[/]")
    console.print(f"  Chunks:  [cyan]{s.get('chunks', 0)}[/]  (document paragraphs)")
    console.print("\n  [bold]Languages / Formats:[/]")
    for lang, cnt in s["languages"].items():
        console.print(f"    {lang:<18} {cnt}")


def cmd_serve(args):
    import uvicorn
    console.print(f"[bold blue]decodGear[/] API server at [link]http://127.0.0.1:{args.port}[/link]")
    uvicorn.run(
        "decodgear.api:app",
        host="127.0.0.1",
        port=args.port,
        reload=False,
        log_level="warning",
    )


def main():
    from . import __version__
    parser = argparse.ArgumentParser(
        prog="decodgear",
        description="decodGear — Intelligent Local Code Search",
    )
    parser.add_argument("--version", action="version", version=f"decodGear {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # reindex
    p_idx = sub.add_parser("reindex", help="Index/reindex source files")
    p_idx.add_argument("--full", action="store_true", help="Force full reindex (ignore hashes)")

    # search
    p_search = sub.add_parser("search", help="Full-text search")
    p_search.add_argument("query")
    p_search.add_argument("--lang", default=None)
    p_search.add_argument("--case", action="store_true", help="Case-sensitive")
    p_search.add_argument("--limit", type=int, default=50)

    # symbol
    p_sym = sub.add_parser("symbol", help="Symbol definition + usages")
    p_sym.add_argument("name")
    p_sym.add_argument("--lang", default=None)

    # imports
    p_imp = sub.add_parser("imports", help="Find files that import a module")
    p_imp.add_argument("module")

    # deps
    p_dep = sub.add_parser("deps", help="List imports of a file")
    p_dep.add_argument("file")

    # files
    p_files = sub.add_parser("files", help="List indexed files")
    p_files.add_argument("--lang", default=None)

    # docs
    p_docs = sub.add_parser("docs", help="Document search commands")
    docs_sub = p_docs.add_subparsers(dest="docs_command", required=True)

    p_dsearch = docs_sub.add_parser("search", help="Search document chunks")
    p_dsearch.add_argument("query")
    p_dsearch.add_argument("--fmt", default=None, help="pdf | docx | html | text")
    p_dsearch.add_argument("--limit", type=int, default=50)

    p_dfiles = docs_sub.add_parser("files", help="List indexed documents")
    p_dfiles.add_argument("--fmt", default=None, help="pdf | docx | html | text")

    # stats
    sub.add_parser("stats", help="Show index statistics")

    # serve
    p_srv = sub.add_parser("serve", help="Start the API + Web UI server")
    p_srv.add_argument("--port", type=int, default=8000)

    args = parser.parse_args()

    if args.command == "docs":
        docs_dispatch = {"search": cmd_docs_search, "files": cmd_docs_files}
        docs_dispatch[args.docs_command](args)
        return

    dispatch = {
        "reindex": cmd_reindex,
        "search":  cmd_search,
        "symbol":  cmd_symbol,
        "imports": cmd_imports,
        "deps":    cmd_deps,
        "files":   cmd_files,
        "stats":   cmd_stats,
        "serve":   cmd_serve,
    }
    dispatch[args.command](args)
