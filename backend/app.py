from __future__ import annotations

import json
import secrets
from io import BytesIO
from typing import Any, Dict, List

from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.exceptions import HTTPException

from contracts import TILES_8, SCHEMA_VERSION, normalize_ticker, is_valid_tile
from config import Config
from modules.extensions import db
from modules.models import User, AnalysisRun, AnalysisTileResult
from modules.analysis import generate_analysis_payload, default_headlines_for
from modules.tile_builders import build_company_info_tile, build_news_headlines, build_company_report_tile, build_data_visualizations_tile, build_financial_analysis_tile, build_scenario_analysis_tile, build_sentiment_analysis_tile, build_final_recommendation_tile, build_chatbot_tile, build_chatbot_reply


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # Step 5.8: trust reverse-proxy headers from nginx
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = "login"
    login_manager.init_app(app)

    # -------------------------
    # Step 5.6 — Production hardening (fail-soft)
    # -------------------------

    @app.get("/healthz")
    def healthz():
        # Fast, no DB dependency by design
        return jsonify({"status": "ok"}), 200

    @app.errorhandler(HTTPException)
    def handle_http_exception(e: HTTPException):
        # Ensure API clients always get JSON errors
        if request.path.startswith("/api/"):
            return jsonify({
                "error": {
                    "type": "http_error",
                    "code": e.code,
                    "name": getattr(e, "name", "HTTPException"),
                    "message": getattr(e, "description", "Request failed"),
                }
            }), e.code
        return e

    @app.errorhandler(500)
    def handle_500(_e):
        # Ensure API clients always get JSON errors
        if request.path.startswith("/api/"):
            return jsonify({
                "error": {
                    "type": "internal_error",
                    "code": 500,
                    "message": "Internal Server Error",
                }
            }), 500
        return ("Internal Server Error", 500)

    @app.after_request
    def add_security_headers(resp):
        # Basic security headers (safe defaults)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")

        # Avoid caching authenticated API responses
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp


    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id))

    @app.route("/")
    def home():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    # -------------------------
    # Auth: Login / Register
    # -------------------------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        error = None
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""

            user = User.query.filter_by(email=email).first()
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("dashboard"))
            error = "Invalid email or password."

        return render_template("login.html", error=error)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))

        error = None
        if request.method == "POST":
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            confirm = request.form.get("confirm_password") or ""

            if not email or not password:
                error = "Email and password are required."
            elif password != confirm:
                error = "Passwords do not match."
            elif User.query.filter_by(email=email).first():
                error = "An account with that email already exists."
            else:
                user = User(email=email)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                login_user(user)
                return redirect(url_for("dashboard"))

        return render_template("register.html", error=error)

    @app.route("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("login"))

    # -------------------------
    # Dashboard UI
    # -------------------------
    @app.route("/dashboard", methods=["GET"])
    @login_required
    def dashboard():
        # Step 5.3: Dashboard UI
        # - JS form calls /api/analyze then redirects to /analysis/<analysis_id>
        # - Recent runs list is best-effort and fail-soft (schema may vary)
        recent_runs = []
        try:
            q = AnalysisRun.query.filter_by(user_id=current_user.id)

            # Try common timestamp fields for ordering
            if hasattr(AnalysisRun, "created_at_utc"):
                q = q.order_by(AnalysisRun.created_at_utc.desc())
            elif hasattr(AnalysisRun, "created_at"):
                q = q.order_by(AnalysisRun.created_at.desc())
            elif hasattr(AnalysisRun, "created_at_ts"):
                q = q.order_by(AnalysisRun.created_at_ts.desc())
            else:
                # Fallback ordering
                if hasattr(AnalysisRun, "id"):
                    try:
                        q = q.order_by(AnalysisRun.id.desc())
                    except Exception:
                        pass

            runs = q.limit(25).all()
            for r in runs:
                analysis_id = (
                    getattr(r, "analysis_id", None)
                    or getattr(r, "id", None)
                    or getattr(r, "run_id", None)
                )
                ticker = getattr(r, "ticker", "") or getattr(r, "symbol", "") or ""
                created = (
                    getattr(r, "created_at_utc", None)
                    or getattr(r, "created_at", None)
                    or getattr(r, "created_at_ts", None)
                    or ""
                )
                status = getattr(r, "status", "") or ""
                if analysis_id:
                    recent_runs.append({
                        "analysis_id": str(analysis_id),
                        "ticker": str(ticker),
                        "created_at": str(created),
                        "status": str(status),
                    })
        except Exception:
            recent_runs = []

        return render_template("dashboard.html", recent_runs=recent_runs)

    @app.route("/api/analyze", methods=["POST"])
    @login_required
    def api_analyze():
        data = request.get_json(silent=True) or {}
        ticker = normalize_ticker(data.get("ticker") or "")

        if not ticker or len(ticker) > 10:
            return jsonify({"error": "Ticker is required."}), 400

        analysis_id = secrets.token_hex(16)

        # Base payload (legacy stub structure, still useful for meta + placeholders)
        payload = generate_analysis_payload(ticker) or {}
        payload.setdefault("meta", {})
        payload["meta"].setdefault("ticker", ticker)
        payload.setdefault("tiles", {})
        payload.setdefault("news", {})

        # Default headlines fallback (fail-soft)
        try:
            payload["news"].setdefault("headlines", default_headlines_for(ticker))
        except Exception:
            payload["news"].setdefault("headlines", [])

        # -------------------------
        # STEP 4: Real data for company_info + news (fail-soft)
        # -------------------------
        sec_ua = app.config.get("SEC_USER_AGENT") or "AlphaEdgeV2 (contact: admin@alphaedge.local)"

        company_status, company_tile, company_sources, company_errors, company_name = build_company_info_tile(
            ticker=ticker,
            sec_user_agent=sec_ua,
            market_user_agent="AlphaEdgeV2",
        )

        # Replace stub company_info tile with real connector-backed tile
        payload["tiles"]["company_info"] = company_tile

        # Real headlines via RSS (keep fallback if RSS returns empty)
        headlines, news_sources, news_errors = build_news_headlines(
            ticker=ticker,
            company_name=company_name,
            limit=12,
            user_agent="AlphaEdgeV2",
        )
        if headlines:
            payload["news"]["headlines"] = headlines
        payload["news"]["sources"] = news_sources
        payload["news"]["errors"] = news_errors

        # STEP 4.3: Company report grounded in filings + news (fail-soft)
        cik10 = (company_tile.get("overview") or {}).get("cik")
        report_status, report_tile, report_sources, report_errors = build_company_report_tile(
            ticker=ticker,
            company_name=company_name,
            cik10=cik10,
            sec_user_agent=sec_ua,
            headlines=payload.get("news", {}).get("headlines", []) or [],
            news_sources=news_sources,
        )
        payload["tiles"]["company_report"] = report_tile

        # STEP 4.6: Sentiment analysis (deterministic, fail-soft)
        sent_status, sent_tile, sent_sources, sent_errors = build_sentiment_analysis_tile(
            ticker=ticker,
            headlines=payload.get("news", {}).get("headlines", []) or [],
            filings=(report_tile.get("sec") or {}).get("recent_filings") or [],
            upstream_sources=(news_sources or []) + (report_sources or []),
        )
        payload["tiles"]["sentiment_analysis"] = sent_tile

        # STEP 4.7: Final recommendation (deterministic composite, fail-soft)
        final_status, final_tile, final_sources, final_errors = build_final_recommendation_tile(
            ticker=ticker,
            company_info=payload.get("tiles", {}).get("company_info") or {},
            sentiment=payload.get("tiles", {}).get("sentiment_analysis") or {},
            financial=payload.get("tiles", {}).get("financial_analysis") or {},
            scenario=payload.get("tiles", {}).get("scenario_analysis") or {},
            company_report=payload.get("tiles", {}).get("company_report") or {},
            upstream_sources=(company_sources or []) + (sent_sources or []) + (report_sources or []) + (news_sources or []),
        )
        payload["tiles"]["final_recommendation"] = final_tile

        # STEP 4.8: Chatbot tile (suggested questions + quick facts)
        chatbot_status, chatbot_tile, chatbot_sources, chatbot_errors = build_chatbot_tile(
            ticker=ticker,
            company_info=payload.get("tiles", {}).get("company_info") or {},
            company_report=payload.get("tiles", {}).get("company_report") or {},
            sentiment=payload.get("tiles", {}).get("sentiment_analysis") or {},
            final_recommendation=payload.get("tiles", {}).get("final_recommendation") or {},
            upstream_sources=(company_sources or []) + (news_sources or []) + (report_sources or []) + (sent_sources or []) + (final_sources or []),
        )
        payload["tiles"]["chatbot"] = chatbot_tile




        # STEP 4.4: Data visualizations from price history (fail-soft)
        viz_status, viz_tile, viz_sources, viz_errors = build_data_visualizations_tile(
            ticker=ticker,
            market_user_agent="AlphaEdgeV2",
        )
        payload["tiles"]["data_visualizations"] = viz_tile

        # STEP 4.5: Financial analysis + scenario analysis (deterministic DCF, fail-soft)
        cik10_for_fin = (company_tile.get("overview") or {}).get("cik")
        fin_status, fin_tile, fin_sources, fin_errors = build_financial_analysis_tile(
            ticker=ticker,
            cik10=cik10_for_fin,
            price_snapshot=company_tile.get("price"),
            sec_user_agent=sec_ua,
            market_user_agent="AlphaEdgeV2",
        )
        payload["tiles"]["financial_analysis"] = fin_tile

        scen_status, scen_tile, scen_sources, scen_errors = build_scenario_analysis_tile(
            ticker=ticker,
            financial_tile=fin_tile,
        )
        # Include the same upstream sources as financial_analysis for provenance
        scen_sources = (fin_sources or []) + (scen_sources or [])
        payload["tiles"]["scenario_analysis"] = scen_tile




        run = AnalysisRun(
            id=analysis_id,
            user_id=current_user.id,
            ticker=ticker,
            status="ready",
            payload_json=json.dumps(payload),
        )
        db.session.add(run)

        meta = payload.get("meta") or {"ticker": ticker}
        generated_at = meta.get("generated_at_utc", "")

        tiles_blob = payload.get("tiles") or {}

        # Persist per-tile result rows
        tile_statuses: Dict[str, str] = {}
        for tile_name in TILES_8:
            if tile_name == "company_info":
                status = company_status
                tile_payload = company_tile
                sources = company_sources
                errors = company_errors
            elif tile_name == "company_report":
                status = report_status
                tile_payload = report_tile
                sources = report_sources
                errors = report_errors
            elif tile_name == "data_visualizations":
                status = viz_status
                tile_payload = viz_tile
                sources = viz_sources
                errors = viz_errors
            elif tile_name == "financial_analysis":
                status = fin_status
                tile_payload = fin_tile
                sources = fin_sources
                errors = fin_errors
            elif tile_name == "scenario_analysis":
                status = scen_status
                tile_payload = scen_tile
                sources = scen_sources
                errors = scen_errors
            elif tile_name == "sentiment_analysis":
                status = sent_status
                tile_payload = sent_tile
                sources = sent_sources
                errors = sent_errors
            elif tile_name == "final_recommendation":
                status = final_status
                tile_payload = final_tile
                sources = final_sources
                errors = final_errors
            elif tile_name == "chatbot":
                status = chatbot_status
                tile_payload = chatbot_tile
                sources = chatbot_sources
                errors = chatbot_errors
            else:
                status = "ready"
                tile_payload = tiles_blob.get(tile_name, {})
                sources = [{
                    "type": "model",
                    "provider": "internal",
                    "as_of_utc": generated_at,
                }]
                errors = []

            row = AnalysisTileResult(
                analysis_id=analysis_id,
                tile_name=tile_name,
                status=status,
                payload_json=json.dumps(tile_payload),
                sources_json=json.dumps(sources),
                errors_json=json.dumps(errors),
            )
            db.session.add(row)
            tile_statuses[tile_name] = status

        db.session.commit()

        return jsonify({
            "analysis_id": analysis_id,
            "ticker": ticker,
            "status": run.status,
            "tiles": tile_statuses,
        })

    @app.route("/api/analysis/<analysis_id>/tile/<tile_name>")
    @login_required
    def api_tile(analysis_id: str, tile_name: str):
        if not is_valid_tile(tile_name):
            return jsonify({"error": "Unknown tile."}), 404

        run = AnalysisRun.query.filter_by(id=analysis_id, user_id=current_user.id).first()
        if not run:
            return jsonify({"error": "Analysis not found."}), 404

        payload: Dict[str, Any] = json.loads(run.payload_json or "{}")
        meta: Dict[str, Any] = payload.get("meta") or {"ticker": run.ticker}

        row = AnalysisTileResult.query.filter_by(analysis_id=analysis_id, tile_name=tile_name).first()

        # Backfill for analyses created before per-tile persistence existed
        if row is None:
            tiles_blob = payload.get("tiles") or {}
            tile_payload = tiles_blob.get(tile_name)
            if tile_payload is None:
                return jsonify({"error": "Unknown tile."}), 404

            row = AnalysisTileResult(
                analysis_id=analysis_id,
                tile_name=tile_name,
                status="ready",
                payload_json=json.dumps(tile_payload),
                sources_json=json.dumps([{
                    "type": "model",
                    "provider": "internal",
                    "as_of_utc": meta.get("generated_at_utc", ""),
                }]),
                errors_json="[]",
            )
            db.session.add(row)
            db.session.commit()

        tile_payload: Dict[str, Any] = json.loads(row.payload_json or "{}")
        sources: List[Dict[str, Any]] = json.loads(row.sources_json or "[]")
        errors: List[Dict[str, Any]] = json.loads(row.errors_json or "[]")

        return jsonify({
            "schema_version": SCHEMA_VERSION,
            "analysis_id": analysis_id,
            "tile_name": tile_name,
            "status": row.status,
            "meta": meta,
            "tile": tile_payload,
            "sources": sources,
            "errors": errors,
        })

    @app.route("/api/analysis/<analysis_id>/news")
    @login_required
    def api_news(analysis_id: str):
        run = AnalysisRun.query.filter_by(id=analysis_id, user_id=current_user.id).first()
        if not run:
            return jsonify({"error": "Analysis not found."}), 404

        payload: Dict[str, Any] = json.loads(run.payload_json or "{}")
        return jsonify({
            "meta": payload.get("meta", {}),
            "headlines": payload.get("news", {}).get("headlines", []),
            "sources": payload.get("news", {}).get("sources", []),
            "errors": payload.get("news", {}).get("errors", []),
        })

    @app.route("/api/analysis/<analysis_id>/report.pdf")
    @login_required
    def api_report_pdf(analysis_id: str):
        run = AnalysisRun.query.filter_by(id=analysis_id, user_id=current_user.id).first()
        if not run:
            return jsonify({"error": "Analysis not found."}), 404

        payload: Dict[str, Any] = json.loads(run.payload_json or "{}")
        meta = payload.get("meta", {})
        ticker = meta.get("ticker", run.ticker)

        buf = BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        width, height = letter

        c.setFont("Helvetica-Bold", 18)
        c.drawString(72, height - 72, "AlphaEdge — Research Report (Prototype)")

        c.setFont("Helvetica", 12)
        c.drawString(72, height - 100, f"Ticker: {ticker}")
        c.drawString(72, height - 118, f"Generated: {meta.get('generated_at_utc', '')}")

        c.setFont("Helvetica", 10)
        y = height - 150
        c.drawString(72, y, "This is a placeholder report to validate the end-to-end download flow.")
        y -= 18
        c.drawString(72, y, "Next steps: assemble tile outputs, citations, and assumptions into a cohesive PDF.")

        c.showPage()
        c.save()
        buf.seek(0)

        filename = f"{ticker}_AlphaEdge_Report.pdf"
        return send_file(
            buf,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=filename,
        )


    @app.route("/api/analysis/<analysis_id>/chat", methods=["POST"])
    @login_required
    def api_analysis_chat(analysis_id: str):
        data = request.get_json(silent=True) or {}
        message = (data.get("message") or data.get("question") or data.get("prompt") or "").strip()
        if not message:
            return jsonify({"error": "message is required"}), 400

        # Ensure analysis belongs to the current user
        q = AnalysisRun.query
        if hasattr(AnalysisRun, "analysis_id"):
            q = q.filter(getattr(AnalysisRun, "analysis_id") == analysis_id)
        if hasattr(AnalysisRun, "user_id"):
            q = q.filter(getattr(AnalysisRun, "user_id") == current_user.id)
        run = q.first()
        if not run:
            return jsonify({"error": "analysis not found"}), 404

        def _coerce(val):
            if val is None:
                return None
            if isinstance(val, (dict, list)):
                return val
            if isinstance(val, str):
                try:
                    return json.loads(val)
                except Exception:
                    return val
            return val

        def _first_attr(obj, names):
            for n in names:
                if hasattr(obj, n):
                    return getattr(obj, n)
            return None

        def _load_tile(tile_name: str):
            tq = AnalysisTileResult.query
            if hasattr(AnalysisTileResult, "analysis_id"):
                tq = tq.filter(getattr(AnalysisTileResult, "analysis_id") == analysis_id)
            elif hasattr(AnalysisTileResult, "analysis_run_id") and hasattr(run, "id"):
                tq = tq.filter(getattr(AnalysisTileResult, "analysis_run_id") == getattr(run, "id"))
            elif hasattr(AnalysisTileResult, "run_id") and hasattr(run, "id"):
                tq = tq.filter(getattr(AnalysisTileResult, "run_id") == getattr(run, "id"))

            if hasattr(AnalysisTileResult, "tile_name"):
                tq = tq.filter(getattr(AnalysisTileResult, "tile_name") == tile_name)

            if hasattr(AnalysisTileResult, "created_at"):
                tq = tq.order_by(getattr(AnalysisTileResult, "created_at").desc())

            r = tq.first()
            if not r:
                return {}, [], [], "missing"

            tile = _coerce(_first_attr(r, ["tile", "tile_json", "payload", "payload_json", "result", "result_json"])) or {}
            sources = _coerce(_first_attr(r, ["sources", "sources_json"])) or []
            errors = _coerce(_first_attr(r, ["errors", "errors_json"])) or []
            status = _first_attr(r, ["status"]) or "ready"
            return tile, sources, errors, status

        company_info_tile, ci_sources, ci_errors, _ = _load_tile("company_info")
        company_report_tile, cr_sources, cr_errors, _ = _load_tile("company_report")
        sentiment_tile, se_sources, se_errors, _ = _load_tile("sentiment_analysis")
        final_tile, fr_sources, fr_errors, _ = _load_tile("final_recommendation")

        upstream_sources = []
        for arr in (ci_sources, cr_sources, se_sources, fr_sources):
            if isinstance(arr, list):
                upstream_sources.extend(arr)

        # Prefer run.ticker if present; fallback to company_info tile
        tkr = (getattr(run, "ticker", None) or (company_info_tile.get("overview") or {}).get("ticker") or "UNKNOWN").strip() or "UNKNOWN"

        reply_status, reply, reply_sources, reply_errors = build_chatbot_reply(
            ticker=tkr,
            question=message,
            company_info=company_info_tile,
            company_report=company_report_tile,
            sentiment=sentiment_tile,
            final_recommendation=final_tile,
            upstream_sources=upstream_sources,
        )

        load_errors = []
        for earr in (ci_errors, cr_errors, se_errors, fr_errors):
            if isinstance(earr, list):
                load_errors.extend(earr)

        return jsonify({
            "analysis_id": analysis_id,
            "status": reply_status,
            "schema_version": SCHEMA_VERSION,
            "meta": {
                "ticker": tkr,
                "generated_at_utc": reply.get("generated_at_utc"),
            },
            "sources": reply_sources,
            "errors": (reply_errors or []) + (load_errors or []),
            "reply": reply,
        })


    # -------------------------


    # -------------------------
    # UI: Analysis results page (tiles preview)
    # -------------------------
    @app.route("/analysis/<analysis_id>", methods=["GET"])
    @login_required
    def analysis_ui(analysis_id: str):
        return render_template("analysis.html", analysis_id=analysis_id)

    # UI: Assistant page (calls /api/analysis/<id>/chat)
    # -------------------------
    @app.route("/assistant/<analysis_id>", methods=["GET"])
    @login_required
    def assistant_ui(analysis_id: str):
        return render_template("assistant.html", analysis_id=analysis_id)



    # -------------------------
    # Step 5.4 — PDF export (fail-soft)
    # -------------------------
    @app.route("/api/analysis/<analysis_id>/pdf", methods=["GET"])
    @login_required
    def api_analysis_pdf(analysis_id: str):
        # Ownership check: only allow exporting your own analysis
        run = None
        try:
            if hasattr(AnalysisRun, "analysis_id"):
                run = AnalysisRun.query.filter_by(user_id=current_user.id, analysis_id=analysis_id).first()
        except Exception:
            run = None

        if run is None:
            # Fallback: some schemas may use numeric primary key
            try:
                run = AnalysisRun.query.filter_by(user_id=current_user.id, id=int(analysis_id)).first()
            except Exception:
                run = None

        if run is None:
            return jsonify({"error": "analysis_not_found", "analysis_id": analysis_id}), 404

        ticker = (getattr(run, "ticker", None) or getattr(run, "symbol", None) or "").strip() or "UNKNOWN"

        def _load_tile(tile_name: str):
            # Best-effort: pull persisted JSON from AnalysisTileResult
            q = AnalysisTileResult.query

            # Filter by analysis_id when available
            try:
                if hasattr(AnalysisTileResult, "analysis_id"):
                    q = q.filter(AnalysisTileResult.analysis_id == analysis_id)
            except Exception:
                pass

            # Filter by run_id when available
            try:
                rid = getattr(run, "id", None)
                if rid is not None and hasattr(AnalysisTileResult, "run_id"):
                    q = q.filter(AnalysisTileResult.run_id == rid)
            except Exception:
                pass

            # Filter by tile name field
            try:
                if hasattr(AnalysisTileResult, "tile_name"):
                    q = q.filter(AnalysisTileResult.tile_name == tile_name)
                elif hasattr(AnalysisTileResult, "name"):
                    q = q.filter(AnalysisTileResult.name == tile_name)
            except Exception:
                pass

            row = q.first()
            if not row:
                return None

            payload = None
            for attr in ("payload", "payload_json", "tile_json", "result_json", "tile_payload", "data"):
                if hasattr(row, attr):
                    payload = getattr(row, attr)
                    break

            if isinstance(payload, str):
                try:
                    payload = json.loads(payload)
                except Exception:
                    payload = {"raw": payload}

            if isinstance(payload, dict):
                return payload

            return {"raw": payload}

        tiles = {}
        for tile_name in TILES_8:
            try:
                tiles[tile_name] = _load_tile(tile_name)
            except Exception:
                tiles[tile_name] = None

        # ---------- Build PDF ----------
        buf = BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        width, height = letter
        margin = 54
        y = height - margin
        line_h = 14

        def _page_break():
            nonlocal y
            c.showPage()
            y = height - margin
            c.setFont("Helvetica", 10)

        def heading(text: str, size: int = 14):
            nonlocal y
            if y < margin + 60:
                _page_break()
            c.setFont("Helvetica-Bold", size)
            c.drawString(margin, y, text)
            y -= size + 6
            c.setFont("Helvetica", 10)

        def wrap_lines(text: str, max_chars: int = 110):
            import textwrap
            return textwrap.wrap(text or "", width=max_chars) or [""]

        def write_lines(lines):
            nonlocal y
            for ln in lines:
                if y < margin + 40:
                    _page_break()
                c.drawString(margin, y, ln)
                y -= line_h

        # Title
        c.setFont("Helvetica-Bold", 18)
        c.drawString(margin, y, f"AlphaEdge Report — {ticker}")
        y -= 26
        c.setFont("Helvetica", 10)
        write_lines([f"Analysis ID: {analysis_id}", "Generated by AlphaEdge V2 (prototype)", ""])

        # Final Recommendation
        fr = tiles.get("final_recommendation") or {}
        fr_tile = fr.get("tile") if isinstance(fr, dict) else {}
        action = (fr_tile or {}).get("action") or "n/a"
        score = (fr_tile or {}).get("score_0_100")
        conf = (fr_tile or {}).get("confidence") or "n/a"
        rationale = (fr_tile or {}).get("rationale") or []

        heading("Final Recommendation", 14)
        write_lines([
            f"Action: {action.upper() if isinstance(action, str) else action}",
            f"Score: {score if score is not None else 'n/a'} / 100",
            f"Confidence: {conf}",
            ""
        ])
        if isinstance(rationale, list) and rationale:
            write_lines(["Rationale:"])
            for r in rationale[:10]:
                for ln in wrap_lines(f"- {r}"):
                    write_lines([ln])
            write_lines([""])

        # Company Info
        ci = tiles.get("company_info") or {}
        ci_tile = ci.get("tile") if isinstance(ci, dict) else {}
        ov = (ci_tile or {}).get("overview") or {}
        pr = (ci_tile or {}).get("price") or {}
        cpct = pr.get("change_pct")
        cpct_s = f"{cpct*100:.2f}%" if isinstance(cpct, (int, float)) else (str(cpct) if cpct is not None else "")

        heading("Company Info", 14)
        write_lines([
            f"Name: {ov.get('name','')}",
            f"Ticker: {ov.get('ticker','')}",
            f"CIK: {ov.get('cik','')}",
            f"Exchange(s): {', '.join(ov.get('exchanges') or [])}",
            f"SIC: {ov.get('sic','')} — {ov.get('sic_description','')}",
            f"Fiscal Year End: {ov.get('fiscal_year_end','')}",
            f"State of Incorporation: {ov.get('state_of_incorporation','')}",
            "",
            f"Price as of {pr.get('as_of_date','')}: {pr.get('close','')} {pr.get('currency','')}",
            f"1-day change: {pr.get('change','')} ({cpct_s})",
            ""
        ])

        # Company Report (key facts + filings)
        cr = tiles.get("company_report") or {}
        cr_tile = cr.get("tile") if isinstance(cr, dict) else {}
        key_facts = (cr_tile or {}).get("key_facts") or {}
        sec = (cr_tile or {}).get("sec") or {}
        news_top = ((cr_tile or {}).get("news") or {}).get("top_headlines") or []

        heading("Company Report (Prototype)", 14)
        write_lines([
            f"Entity type: {key_facts.get('entity_type','')}",
            f"Exchanges: {', '.join(key_facts.get('exchanges') or [])}",
            f"Fiscal Year End: {key_facts.get('fiscal_year_end','')}",
            f"SIC: {key_facts.get('sic','')} — {key_facts.get('sic_description','')}",
            f"State of Incorporation: {key_facts.get('state_of_incorporation','')}",
            ""
        ])

        # Filings
        heading("Recent SEC Filings", 14)

        def fmt_filing(f):
            if not isinstance(f, dict):
                return "n/a"
            form = f.get("form", "")
            fd = f.get("filing_date", "")
            url = f.get("filing_index_url", "") or f.get("primary_doc_url", "")
            return f"{form} filed {fd}: {url}"

        write_lines([
            f"Latest 10-K: {fmt_filing(sec.get('latest_10k'))}",
            f"Latest 10-Q: {fmt_filing(sec.get('latest_10q'))}",
            f"Latest 8-K: {fmt_filing(sec.get('latest_8k'))}",
            ""
        ])

        recents = sec.get("recent_filings") or []
        if isinstance(recents, list) and recents:
            write_lines(["Most recent filings (top 10):"])
            for f in recents[:10]:
                desc = f.get("description", "")
                for ln in wrap_lines(f"- {f.get('form','')} filed {f.get('filing_date','')}: {desc}"):
                    write_lines([ln])
                idx = f.get("filing_index_url") or ""
                if idx:
                    for ln in wrap_lines(f"  {idx}"):
                        write_lines([ln])
        else:
            write_lines(["(No recent filings available.)"])
        write_lines([""])

        # Sentiment Summary
        sa = tiles.get("sentiment_analysis") or {}
        sa_tile = sa.get("tile") if isinstance(sa, dict) else {}
        summ = (sa_tile or {}).get("summary") or {}
        heading("Headline Sentiment", 14)
        write_lines([
            f"Overall: {summ.get('headline_sentiment','n/a')} (avg_score={summ.get('headline_avg_score','n/a')})",
            f"Headlines analyzed: {summ.get('headlines_analyzed','n/a')}",
            f"Positive / Neutral / Negative: {summ.get('headlines_positive','n/a')} / {summ.get('headlines_neutral','n/a')} / {summ.get('headlines_negative','n/a')}",
            ""
        ])

        # Top Headlines
        heading("Top Headlines", 14)
        if isinstance(news_top, list) and news_top:
            for h in news_top[:8]:
                title = (h or {}).get("title", "")
                src = (h or {}).get("source", "")
                dt = (h or {}).get("published_at_utc", "")
                url = (h or {}).get("url", "")
                for ln in wrap_lines(f"- {title} ({src}, {dt})"):
                    write_lines([ln])
                if url:
                    for ln in wrap_lines(f"  {url}"):
                        write_lines([ln])
        else:
            write_lines(["(No headlines available.)"])
        write_lines([""])

        # Disclaimer & Sources
        heading("Disclaimer", 14)
        write_lines([
            "Prototype output. Not investment advice.",
            "Verify with primary sources (SEC filings, market data providers, and reputable news).",
            ""
        ])

        heading("Sources (as captured by tiles)", 14)
        srcs = []
        for t in tiles.values():
            if isinstance(t, dict):
                for s in (t.get("sources") or []):
                    if isinstance(s, dict):
                        srcs.append(s)

        seen = set()
        uniq = []
        for s in srcs:
            key = (s.get("provider"), s.get("type"), s.get("url"))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(s)

        if uniq:
            for s in uniq[:30]:
                prov = s.get("provider", "")
                typ = s.get("type", "")
                url = s.get("url", "")
                for ln in wrap_lines(f"- [{prov}] {typ}: {url}"):
                    write_lines([ln])
            if len(uniq) > 30:
                write_lines([f"... ({len(uniq) - 30} more)"])
        else:
            write_lines(["(No sources captured.)"])

        c.showPage()
        c.save()
        buf.seek(0)

        filename = f"{ticker}_alphaedge_report_{analysis_id}.pdf"
        try:
            return send_file(buf, mimetype="application/pdf", as_attachment=True, download_name=filename)
        except TypeError:
            return send_file(buf, mimetype="application/pdf", as_attachment=True, attachment_filename=filename)


    return app


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        db.create_all()
    app.run(debug=True)
