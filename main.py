"""CLI entrypoint for the 6-Agent Cinematic AI Affiliate Automation System."""

import argparse

from orchestrator import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description="6-Agent Cinematic AI Affiliate Reel System")
    parser.add_argument("--dry-run", action="store_true", help="Skip uploads and status updates")
    parser.add_argument("--keep-status", action="store_true", help="Keep product Status as Pending")
    parser.add_argument("--skip-youtube", action="store_true", help="Skip YouTube Shorts upload")
    args = parser.parse_args()

    run_pipeline(
        dry_run=args.dry_run,
        keep_status=args.keep_status,
        skip_youtube=args.skip_youtube,
    )


if __name__ == "__main__":
    main()
