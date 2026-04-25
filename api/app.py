"""
api/app.py — Flask application entry point

Run with:
    python -m api.app
    OR
    python api/app.py

Server starts on http://localhost:5000
"""

from flask import Flask
from flask_cors import CORS
from api.routes import bp


def create_app():
    app = Flask(__name__)
    app.json.ensure_ascii = False  # DO NOT encode unicode (like Hindi text) as \uXXXX escapes
    CORS(app)  # Allow cross-origin requests (useful for testing from browser)
    app.register_blueprint(bp)
    return app


if __name__ == "__main__":
    app = create_app()
    print("=" * 50)
    print("  Normify Scraper API")
    print("  http://localhost:5000")
    print()
    print("  Endpoints:")
    print("    GET  /health")
    print("    POST /scrape/<source>   (mca, gst, cbic, income_tax,")
    print("                             epf, rbi, sebi, fssai, rss)")
    print("    POST /scrape/all")
    print("=" * 50)
    app.run(debug=True, port=5000)
