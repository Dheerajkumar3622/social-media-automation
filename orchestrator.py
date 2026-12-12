"""Master Company Orchestrator: Dual-Brain + 10-Role Multi-Agent Studio."""

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from agents.brains import DualBrainBus
from agents.ceo_agent import set_daily_directive
from agents.cto_agent import run_preflight_check
from agents.feedback_agent import evaluate_and_learn
from agents.insights_agent import analyze_channel_insights
from agents.manager_agent import manage_script_production
from agents.product_manager_agent import select_and_brief_product
from agents.research_team_agent import run_market_research
from agents.supervisor_agent import audit_rendered_video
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


def run_pipeline(
    dry_run: bool = False,
    keep_status: bool = False,
    skip_youtube: bool = False,
) -> None:
    """Execute the full Dual-Brain Company Multi-Agent pipeline end-to-end."""
    # 1. CTO Pre-flight Tech Governance
    print("[CTO] Auditing infrastructure, FFmpeg, and API readiness...")
    cto_report = run_preflight_check()
    print(f"[CTO] Preflight OK: {cto_report}")

    products_path = Path(os.environ.get("PRODUCTS_FILE", "products.json"))
    history_path = Path(os.environ.get("HISTORY_FILE", "history.json"))
    output_mp4 = Path(os.environ.get("OUTPUT_VIDEO", "output.mp4"))
    voice = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural").strip()
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    work_dir = Path("temp_assets")

    # 2. Dual-Brain Sync (Internal SystemBrain <-> Live RealWorldBrain)
    print("[DUAL-BRAIN] Syncing SystemBrain <-> RealWorldBrain...")
    brain_bus = DualBrainBus()
    dual_brain_state = brain_bus.sync_before_run()

    # 3. Insights + CEO + Research Team
    print("[INSIGHTS] Refreshing historical channel performance...")
    insights = analyze_channel_insights(history_path)

    print("[CEO] Setting daily campaign directive...")
    ceo_directive = set_daily_directive(dual_brain_state, insights)

    print("[RESEARCH TEAM] Analyzing live India market signals & hook hypotheses...")
    research_brief = run_market_research(dual_brain_state, insights)
    print(f"[RESEARCH TEAM] Summary: {research_brief.get('research_summary', '')}")

    products: list[dict[str, Any]] = load_json(products_path, default=[])
    errors_count = 0

    while True:
        pending = [p for p in products if str(p.get("Status", "")).lower() == "pending"]
        if not pending:
            print("[INFO] No Pending products remaining.")
            return

        # 4. Product Manager Selection & Verified Brief
        print("[PRODUCT MANAGER] Evaluating Pending SKUs against Research & CEO brief...")
        product_brief = select_and_brief_product(pending, ceo_directive, research_brief)
        product = product_brief["product"]
        print(
            f"[PRODUCT MANAGER] Selected: {product['Product_Name']} (₹{product['Price']}) "
            f"| Trend Score: {product_brief['trend_score']}/10"
        )

        # Download & prepare product studio visuals
        if work_dir.exists():
            shutil.rmtree(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)

        try:
            urls = parse_image_urls(product["Image_URLs"])
            images = download_product_images(urls, work_dir, product=product)
        except Exception as exc:
            print(f"[ERROR] Image download failed for {product['Product_Name']}: {exc}")
            product["Status"] = "Image_Error"
            save_json(products_path, products)
            errors_count += 1
            continue

        # 5. Manager + Script Writer <-> Supervisor Fact-Check Loop
        print("[MANAGER] Coordinating Script Writer <-> Supervisor Fact-Check QA...")
        script_data, audit = manage_script_production(
            product_brief, research_brief, insights, ceo_directive
        )
        print(f"[SCRIPT WRITER] Approved Script: {script_data['spoken_script']}")

        # 6. Video Editor (Studio Pro 1080x1920)
        print(f"[VIDEO EDITOR] Rendering Studio Pro 1080x1920 reel ({voice})...")
        total_dur = produce_cinematic_reel(
            script_data["spoken_script"],
            images,
            voice,
            work_dir,
            output_mp4,
            product=product,
            hook_badge=product_brief.get("hook_badge_text", "TRENDING SMART PICK"),
        )

        # 7. Supervisor Post-Render Media QA
        media_qa = audit_rendered_video(output_mp4)
        print(f"[SUPERVISOR] Media QA: {media_qa}")
        if not media_qa["passed"]:
            raise RuntimeError(f"Supervisor Media QA rejected render: {media_qa}")

        # 8. Social Media Tech Officer (YouTube Scheduled + Telegram Delivery)
        yt_result = None
        if not dry_run and not skip_youtube:
            print("[SOCIAL TECH] Checking YouTube Shorts OAuth upload...")
            yt_result = upload_youtube_short(
                output_mp4, product, script_data, ceo_directive["publish_slot_ist"]
            )
            if yt_result:
                print(f"[SOCIAL TECH] YouTube Short uploaded: {yt_result['youtube_url']}")

        summary = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "product": product["Product_Name"],
            "category": product.get("Category", ""),
            "price": product["Price"],
            "affiliate_link": product["Affiliate_Link"],
            "trend_score": product_brief["trend_score"],
            "trust_score": audit["trust_score"],
            "scheduled_ist": ceo_directive["publish_slot_ist"],
            "youtube_video_id": yt_result["youtube_video_id"] if yt_result else "",
            "youtube_url": yt_result["youtube_url"] if yt_result else "",
            "duration_sec": total_dur,
            "errors": errors_count,
        }

        if dry_run:
            print("[INFO] --dry-run enabled; skipping uploads and status mutation.")
        else:
            if tg_token and tg_chat_id:
                print(f"[SOCIAL TECH] Sending video & report to Telegram {tg_chat_id}...")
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

        # 9. Feedback & Self-Improvement Team -> Update Dual-Brain
        print("[FEEDBACK TEAM] Analyzing run quality & updating SystemBrain learnings...")
        feedback_report = evaluate_and_learn(summary, media_qa, research_brief, insights)
        print(
            f"[FEEDBACK TEAM] Grade: {feedback_report['quality_grade']} | "
            f"Directives: {feedback_report['next_run_directives']}"
        )
        brain_bus.sync_after_run(feedback_report)

        cleanup_temp_assets(work_dir)
        return
