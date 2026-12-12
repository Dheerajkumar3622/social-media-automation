"""Master 6-Agent Orchestrator for Cinematic Affiliate Automation."""

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from agents.fact_check_agent import verify_script
from agents.insights_agent import analyze_channel_insights
from agents.script_agent import generate_psychology_script
from agents.trend_agent import select_best_product
from agents.uploader_agent import (
    cleanup_temp_assets,
    send_telegram_report,
    upload_youtube_short,
)
from agents.utils import load_json, save_json
from agents.video_agent import (
    download_product_images,
    parse_image_urls,
    produce_cinematic_reel,
)

load_dotenv()


def _generate_verified_script(
    product: dict[str, Any],
    trend_pick: dict[str, Any],
    insights: dict[str, Any],
    max_rewrites: int = 2,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run Script Agent <-> Fact-Check Agent self-healing loop (trust_score >= 8)."""
    feedback = ""
    script_data: dict[str, Any] = {}
    audit: dict[str, Any] = {}

    for attempt in range(1, max_rewrites + 2):
        script_data = generate_psychology_script(product, trend_pick, insights, feedback)
        audit = verify_script(product, script_data)
        print(
            f"[INFO] Fact-Check attempt {attempt}: "
            f"status={audit['status']}, score={audit['trust_score']}/10"
        )
        if audit["status"] == "PASS":
            return script_data, audit
        issues_str = "; ".join(audit.get("issues", []))
        feedback = f"{audit.get('fix_instruction', '')} Issues: {issues_str}".strip()

    print("[WARN] Fact-Check max retries reached; proceeding with latest script.")
    return script_data, audit


def run_pipeline(
    dry_run: bool = False,
    keep_status: bool = False,
    skip_youtube: bool = False,
) -> None:
    """Execute the full 6-agent pipeline end-to-end with self-healing and cleanup."""
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise EnvironmentError("GEMINI_API_KEY environment variable is required.")

    products_path = Path(os.environ.get("PRODUCTS_FILE", "products.json"))
    history_path = Path(os.environ.get("HISTORY_FILE", "history.json"))
    output_mp4 = Path(os.environ.get("OUTPUT_VIDEO", "output.mp4"))
    voice = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural").strip()
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    work_dir = Path("temp_assets")

    # Agent 2: Insights Analysis
    print("[AGENT 2] Running Insights Analyst...")
    insights = analyze_channel_insights(history_path)
    print(f"[INFO] Insights: {insights['insight_summary']} (Peak IST: {insights['optimal_publish_ist']})")

    products: list[dict[str, Any]] = load_json(products_path, default=[])
    errors_count = 0

    while True:
        pending = [p for p in products if str(p.get("Status", "")).lower() == "pending"]
        if not pending:
            print("[INFO] No Pending products remaining.")
            return

        # Agent 1: Trend Analysis & Product Pick
        print("[AGENT 1] Running Trend Analyst...")
        trend_pick = select_best_product(pending, insights)
        product = trend_pick["product"]
        print(
            f"[INFO] Selected: {product['Product_Name']} (₹{product['Price']}) "
            f"| Trend Score: {trend_pick['trend_score']}/10"
        )

        # Prepare images with self-healing fallback
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            urls = parse_image_urls(product["Image_URLs"])
            images = download_product_images(urls, work_dir)
        except Exception as exc:
            print(f"[ERROR] Image download failed for {product['Product_Name']}: {exc}")
            product["Status"] = "Image_Error"
            save_json(products_path, products)
            errors_count += 1
            continue

        # Agent 3 & Agent 4: Psychology Script + Fact-Check Loop
        print("[AGENT 3 & 4] Generating & Fact-Checking Psychology Script...")
        script_data, audit = _generate_verified_script(product, trend_pick, insights)
        print(f"[INFO] Approved Script: {script_data['spoken_script']}")

        # Agent 5: Cinematic Video Engine
        print(f"[AGENT 5] Rendering 1080x1920 cinematic reel ({voice})...")
        total_dur = produce_cinematic_reel(
            script_data["spoken_script"], images, voice, work_dir, output_mp4
        )
        size_mb = output_mp4.stat().st_size / (1024 * 1024)
        print(f"[SUCCESS] Rendered {output_mp4} ({total_dur:.1f}s, {size_mb:.2f} MB)")

        # Agent 6: Smart Scheduler, YouTube Upload & Telegram Report
        yt_result = None
        if not dry_run and not skip_youtube:
            print("[AGENT 6] Checking YouTube Shorts OAuth upload...")
            yt_result = upload_youtube_short(
                output_mp4, product, script_data, insights["optimal_publish_ist"]
            )
            if yt_result:
                print(f"[SUCCESS] YouTube Short uploaded: {yt_result['youtube_url']}")

        summary = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "product": product["Product_Name"],
            "category": product.get("Category", ""),
            "price": product["Price"],
            "affiliate_link": product["Affiliate_Link"],
            "trend_score": trend_pick["trend_score"],
            "trust_score": audit["trust_score"],
            "scheduled_ist": insights["optimal_publish_ist"],
            "youtube_video_id": yt_result["youtube_video_id"] if yt_result else "",
            "youtube_url": yt_result["youtube_url"] if yt_result else "",
            "errors": errors_count,
        }

        if dry_run:
            print("[INFO] --dry-run enabled; skipping uploads and status mutation.")
        else:
            if tg_token and tg_chat_id:
                print(f"[AGENT 6] Sending video & report to Telegram {tg_chat_id}...")
                send_telegram_report(tg_token, tg_chat_id, output_mp4, summary)
                print("[SUCCESS] Delivered to Telegram!")
            else:
                print("[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set; skipped Telegram.")

            if not keep_status:
                product["Status"] = "Posted"
                save_json(products_path, products)
                history = load_json(history_path, default=[])
                history.append(summary)
                save_json(history_path, history)

        cleanup_temp_assets(work_dir)
        return
