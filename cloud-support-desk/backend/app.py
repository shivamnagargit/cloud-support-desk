from datetime import datetime, timezone
import logging
import os
import time

from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("cloud-support-desk")
db = SQLAlchemy()
STATUSES = {"Open", "In Progress", "Resolved"}
PRIORITIES = {"Low", "Medium", "High", "Critical"}


class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    category = db.Column(db.String(60), nullable=False, default="General")
    priority = db.Column(db.String(20), nullable=False, default="Medium")
    status = db.Column(db.String(20), nullable=False, default="Open")
    created_at = db.Column(
        db.DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def as_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "priority": self.priority,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def create_app():
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://appuser:local-dev-password@db:5432/supportdesk",
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)

    @app.get("/api/health")
    def health():
        # Liveness says whether the API process is responding.
        return jsonify({"status": "ok", "service": "api"})

    @app.get("/api/ready")
    def ready():
        # Readiness also checks the API's dependency on PostgreSQL.
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ready", "database": "connected"})
        except Exception:
            logger.exception("Readiness check failed: database is unavailable")
            return jsonify({"status": "not_ready", "database": "unavailable"}), 503

    @app.get("/api/tickets")
    def list_tickets():
        tickets = Ticket.query.order_by(Ticket.created_at.desc(), Ticket.id.desc()).all()
        return jsonify([ticket.as_dict() for ticket in tickets])

    @app.post("/api/tickets")
    def create_ticket():
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 400
        title = str(payload.get("title", "")).strip()
        if not title:
            return jsonify({"error": "Title is required."}), 400
        if len(title) > 160:
            return jsonify({"error": "Title must be 160 characters or fewer."}), 400
        priority = payload.get("priority", "Medium")
        category = str(payload.get("category", "General")).strip() or "General"
        if not isinstance(priority, str) or priority not in PRIORITIES:
            return jsonify({"error": "Priority must be Low, Medium, High, or Critical."}), 400

        ticket = Ticket(
            title=title,
            description=str(payload.get("description", "")).strip(),
            category=category[:60],
            priority=priority,
            status="Open",
        )
        db.session.add(ticket)
        db.session.commit()
        logger.info("Created ticket id=%s priority=%s", ticket.id, ticket.priority)
        return jsonify(ticket.as_dict()), 201

    @app.patch("/api/tickets/<int:ticket_id>")
    def update_ticket(ticket_id):
        ticket = db.session.get(Ticket, ticket_id)
        if ticket is None:
            return jsonify({"error": "Ticket not found."}), 404
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be a JSON object."}), 400
        if "status" in payload:
            if not isinstance(payload["status"], str) or payload["status"] not in STATUSES:
                return jsonify({"error": "Status must be Open, In Progress, or Resolved."}), 400
            ticket.status = payload["status"]
        if "priority" in payload:
            if not isinstance(payload["priority"], str) or payload["priority"] not in PRIORITIES:
                return jsonify({"error": "Priority must be Low, Medium, High, or Critical."}), 400
            ticket.priority = payload["priority"]
        db.session.commit()
        logger.info("Updated ticket id=%s status=%s", ticket.id, ticket.status)
        return jsonify(ticket.as_dict())

    @app.get("/api/stats")
    def stats():
        tickets = Ticket.query.all()
        return jsonify({
            "total": len(tickets),
            "open": sum(ticket.status == "Open" for ticket in tickets),
            "in_progress": sum(ticket.status == "In Progress" for ticket in tickets),
            "resolved": sum(ticket.status == "Resolved" for ticket in tickets),
            "critical": sum(
                ticket.priority == "Critical" and ticket.status != "Resolved"
                for ticket in tickets
            ),
        })

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        logger.exception("Unhandled API error: %s", error)
        return jsonify({"error": "Internal server error. Check the API logs."}), 500

    return app


app = create_app()


def initialize_database():
    # PostgreSQL can take a few seconds to accept its first connection.
    for attempt in range(1, 16):
        try:
            with app.app_context():
                db.create_all()
                if Ticket.query.count() == 0:
                    db.session.add_all([
                        Ticket(
                            title="VPN access fails after password reset",
                            description="User can sign in to email but VPN rejects the new password.",
                            category="Identity & Access", priority="High", status="In Progress",
                        ),
                        Ticket(
                            title="New laptop cannot reach internal DNS",
                            description="Device receives an IP address but internal hostnames do not resolve.",
                            category="Networking", priority="Critical", status="Open",
                        ),
                        Ticket(
                            title="Request read-only access to billing dashboard",
                            description="Team lead approved temporary access for month-end review.",
                            category="Access Request", priority="Medium", status="Open",
                        ),
                    ])
                    db.session.commit()
            logger.info("Database is available; schema is initialized")
            return
        except OperationalError:
            logger.warning("Database not ready (attempt %s/15); retrying in 2 seconds", attempt)
            time.sleep(2)
    raise RuntimeError("Could not connect to PostgreSQL after 15 attempts")


if __name__ == "__main__":
    initialize_database()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
