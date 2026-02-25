"""
Kwaks AI Assistant - Flask Application Entry Point

A witty and playful AI assistant that summarizes articles from URLs and PDFs
using Google's Gemini API and Playwright web scraping.

Created by an EIT (Entrepreneur in Training)
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from flask import Flask, jsonify
from flask_cors import CORS

from server.config import config
from server.routes import summarize_bp
from server.utils.logger import get_logger


# Initialize logger
logger = get_logger("kwaks")


def create_app() -> Flask:
    """
    Application factory for creating the Flask app.
    
    Returns:
        Flask: Configured Flask application instance
    """
    app = Flask(__name__)
    
    # Enable CORS for all routes
    CORS(app, resources={
        r"/*": {
            "origins": "*",
            "methods": ["GET", "POST", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"]
        }
    })
    
    # Configure app
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024  # 20 MB max upload
    app.config["JSON_SORT_KEYS"] = False
    
    # Register blueprints
    app.register_blueprint(summarize_bp)
    
    # Register error handlers
    register_error_handlers(app)
    
    # Register routes
    register_routes(app)
    
    logger.info("Kwaks AI Assistant initialized successfully! 🦆")
    
    return app


def register_error_handlers(app: Flask) -> None:
    """
    Register global error handlers for the application.
    
    Args:
        app: Flask application instance
    """
    
    @app.errorhandler(400)
    def bad_request(error):
        logger.warning(f"Bad request: {error}")
        return jsonify({
            "success": False,
            "error": {
                "message": "Bad request. Please check your input.",
                "type": "BadRequest"
            }
        }), 400
    
    @app.errorhandler(404)
    def not_found(error):
        logger.warning(f"Route not found: {error}")
        return jsonify({
            "success": False,
            "error": {
                "message": "Quack! This endpoint doesn't exist. Try /health or /summarize/url",
                "type": "NotFound"
            }
        }), 404
    
    @app.errorhandler(405)
    def method_not_allowed(error):
        logger.warning(f"Method not allowed: {error}")
        return jsonify({
            "success": False,
            "error": {
                "message": "Method not allowed for this endpoint.",
                "type": "MethodNotAllowed"
            }
        }), 405
    
    @app.errorhandler(413)
    def request_entity_too_large(error):
        logger.warning("Request entity too large")
        return jsonify({
            "success": False,
            "error": {
                "message": "File too large! Maximum upload size is 20 MB.",
                "type": "PayloadTooLarge"
            }
        }), 413
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.exception(f"Internal server error: {error}")
        return jsonify({
            "success": False,
            "error": {
                "message": "Oops! Something went wrong on our end. Please try again.",
                "type": "InternalError"
            }
        }), 500


def register_routes(app: Flask) -> None:
    """
    Register additional routes for the application.
    
    Args:
        app: Flask application instance
    """
    
    @app.route("/", methods=["GET"])
    def root():
        """Root endpoint with welcome message."""
        return jsonify({
            "message": "🦆 Quack! Welcome to Kwaks AI Assistant!",
            "description": "I'm a witty AI that summarizes articles from URLs and PDFs.",
            "version": "1.0.0",
            "endpoints": {
                "health": "GET /health - Check if I'm alive",
                "summarize_url": "POST /summarize/url - Summarize an article from URL",
                "summarize_pdf": "POST /summarize/pdf - Summarize a PDF document",
                "summarize_text": "POST /summarize/text - Summarize plain text",
                "summarize_multi": "POST /summarize/multi - Summarize multiple sources at once",
                "chat": "POST /summarize/chat - Chat with uploaded documents (RAG)",
                "chat_system": "POST /summarize/chat/system - Ask Kwaku about itself"
            },
            "creator": "EIT (Entrepreneur in Training)"
        }), 200
    
    @app.route("/health", methods=["GET"])
    def health_check():
        """Health check endpoint."""
        try:
            # Validate configuration
            config.validate()
            
            return jsonify({
                "status": "healthy",
                "message": "Kwaks is alive and quacking! 🦆",
                "services": {
                    "api": "operational",
                    "gemini": "configured"
                }
            }), 200
            
        except ValueError as e:
            logger.warning(f"Health check warning: {e}")
            return jsonify({
                "status": "degraded",
                "message": str(e),
                "services": {
                    "api": "operational",
                    "gemini": "not configured"
                }
            }), 200


# Create the application instance
app = create_app()


if __name__ == "__main__":
    logger.info(f"Starting Kwaks AI Assistant on {config.HOST}:{config.PORT}")
    logger.info("Press Ctrl+C to stop the server")
    
    app.run(
        host=config.HOST,
        port=config.PORT,
        debug=config.DEBUG
    )
