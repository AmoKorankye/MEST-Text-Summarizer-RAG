"""
API routes for article summarization.

Provides endpoints for summarizing articles from URLs and PDF files.
"""

from flask import Blueprint, request, jsonify

from server.services.gemini_service import GeminiService, GeminiServiceError
from server.services.web_scraper import WebScraper, WebScraperError
from server.services.pdf_processor import PDFProcessor, PDFProcessorError
from server.services.cache import url_cache
from server.utils.logger import get_logger


logger = get_logger("kwaks.routes")

# Create blueprint
summarize_bp = Blueprint("summarize", __name__, url_prefix="/summarize")


@summarize_bp.route("/url", methods=["POST"])
def summarize_url():
    """
    Summarize an article from a URL.
    
    Request JSON:
        {
            "url": "https://example.com/article"
        }
        
    Response JSON:
        {
            "success": true,
            "data": {
                "title": "Article Title",
                "summary": "Kwaks-style summary...",
                "source_url": "https://example.com/article"
            }
        }
        
    Error Response:
        {
            "success": false,
            "error": {
                "message": "Error description",
                "type": "WebScraperError"
            }
        }
    """
    logger.info("Received URL summarization request")
    
    # Validate request
    if not request.is_json:
        logger.warning("Request is not JSON")
        return jsonify({
            "success": False,
            "error": {
                "message": "Request must be JSON with Content-Type: application/json",
                "type": "ValidationError"
            }
        }), 400
    
    data = request.get_json()
    url = data.get("url", "").strip()
    
    if not url:
        logger.warning("No URL provided in request")
        return jsonify({
            "success": False,
            "error": {
                "message": "URL is required. Please provide a 'url' field in your request.",
                "type": "ValidationError"
            }
        }), 400
    
    logger.info(f"Processing URL: {url}")
    
    try:
        # Scrape the article (check in-memory cache first)
        article = url_cache.get(url)
        if article is None:
            scraper = WebScraper()
            article = scraper.extract_article_content(url)
            url_cache.set(url, article)
            logger.info(f"Scraped and cached URL: {url}")
        else:
            logger.info(f"Cache hit for URL: {url}")
        
        # Summarize the content
        gemini = GeminiService()
        result = gemini.summarize_text(
            text=article["content"],
            title=article["title"],
            source_type="article"
        )
        
        logger.info(f"Successfully summarized article: {article['title']}")
        
        return jsonify({
            "success": True,
            "data": {
                "title": article["title"],
                "summary": result["summary"],
                "source_url": url
            }
        }), 200
        
    except WebScraperError as e:
        logger.error(f"Web scraping error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "WebScraperError"
            }
        }), 422
        
    except GeminiServiceError as e:
        logger.error(f"Gemini service error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500
        
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": "An unexpected error occurred. Please try again.",
                "type": "InternalError"
            }
        }), 500


@summarize_bp.route("/pdf", methods=["POST"])
def summarize_pdf():
    """
    Summarize a PDF document.
    
    Request:
        multipart/form-data with 'file' field containing the PDF
        
    Response JSON:
        {
            "success": true,
            "data": {
                "filename": "document.pdf",
                "page_count": 5,
                "summary": "Kwaks-style summary..."
            }
        }
        
    Error Response:
        {
            "success": false,
            "error": {
                "message": "Error description",
                "type": "PDFProcessorError"
            }
        }
    """
    logger.info("Received PDF summarization request")
    
    # Check if file is in request
    if "file" not in request.files:
        logger.warning("No file in request")
        return jsonify({
            "success": False,
            "error": {
                "message": "No file uploaded. Please include a PDF file in the 'file' field.",
                "type": "ValidationError"
            }
        }), 400
    
    file = request.files["file"]
    
    if file.filename == "":
        logger.warning("Empty filename")
        return jsonify({
            "success": False,
            "error": {
                "message": "No file selected. Please choose a PDF file to upload.",
                "type": "ValidationError"
            }
        }), 400
    
    # Check file extension
    if not file.filename.lower().endswith(".pdf"):
        logger.warning(f"Invalid file type: {file.filename}")
        return jsonify({
            "success": False,
            "error": {
                "message": "Invalid file type. Please upload a PDF file (.pdf extension).",
                "type": "ValidationError"
            }
        }), 400
    
    logger.info(f"Processing PDF: {file.filename}")
    
    try:
        # Read file content
        file_data = file.read()
        
        # Process PDF
        processor = PDFProcessor()
        pdf_result = processor.extract_text(file_data, file.filename)
        
        # Summarize the content
        gemini = GeminiService()
        result = gemini.summarize_text(
            text=pdf_result["content"],
            title=file.filename,
            source_type="PDF document"
        )
        
        logger.info(f"Successfully summarized PDF: {file.filename}")
        
        return jsonify({
            "success": True,
            "data": {
                "filename": file.filename,
                "page_count": pdf_result["page_count"],
                "summary": result["summary"]
            }
        }), 200
        
    except PDFProcessorError as e:
        logger.error(f"PDF processing error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "PDFProcessorError"
            }
        }), 422
        
    except GeminiServiceError as e:
        logger.error(f"Gemini service error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500
        
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": "An unexpected error occurred. Please try again.",
                "type": "InternalError"
            }
        }), 500


@summarize_bp.route("/text", methods=["POST"])
def summarize_text():
    """
    Summarize plain text content directly.
    
    Request JSON:
        {
            "text": "Content to summarize...",
            "title": "Optional title"
        }
        
    Response JSON:
        {
            "success": true,
            "data": {
                "title": "Optional title",
                "summary": "Kwaks-style summary..."
            }
        }
    """
    logger.info("Received text summarization request")
    
    if not request.is_json:
        return jsonify({
            "success": False,
            "error": {
                "message": "Request must be JSON with Content-Type: application/json",
                "type": "ValidationError"
            }
        }), 400
    
    data = request.get_json()
    text = data.get("text", "").strip()
    title = data.get("title", "").strip() or None
    
    if not text:
        return jsonify({
            "success": False,
            "error": {
                "message": "Text content is required. Please provide a 'text' field.",
                "type": "ValidationError"
            }
        }), 400
    
    if len(text) < 100:
        return jsonify({
            "success": False,
            "error": {
                "message": "Text is too short. Please provide at least 100 characters.",
                "type": "ValidationError"
            }
        }), 400
    
    try:
        gemini = GeminiService()
        result = gemini.summarize_text(
            text=text,
            title=title,
            source_type="text"
        )
        
        logger.info("Successfully summarized text content")
        
        return jsonify({
            "success": True,
            "data": {
                "title": title,
                "summary": result["summary"]
            }
        }), 200
        
    except GeminiServiceError as e:
        logger.error(f"Gemini service error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500
        
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": "An unexpected error occurred. Please try again.",
                "type": "InternalError"
            }
        }), 500


@summarize_bp.route("/multi", methods=["POST"])
def summarize_multi():
    """
    Summarize multiple sources (URLs, PDFs, texts) at once.
    
    Request:
        multipart/form-data with:
        - urls: JSON array of URLs (optional)
        - texts: JSON array of {text, title} objects (optional)
        - files: Multiple PDF files (optional)
        
    Response JSON:
        {
            "success": true,
            "data": {
                "summary": "Combined summary...",
                "sources_processed": 3,
                "context": "Combined content for chat..."
            }
        }
    """
    import json
    
    logger.info("Received multi-source summarization request")

    # ---- Enforce 5-source maximum ----------------------------------------
    try:
        _urls_pre = json.loads(request.form.get("urls", "[]"))
    except Exception:
        _urls_pre = []
    try:
        _texts_pre = json.loads(request.form.get("texts", "[]"))
    except Exception:
        _texts_pre = []
    _files_pre = request.files.getlist("files")

    total_requested = len(_urls_pre) + len(_texts_pre) + len(_files_pre)
    if total_requested > 5:
        logger.warning(f"Source limit exceeded: {total_requested} sources requested.")
        return jsonify({
            "success": False,
            "error": {
                "message": (
                    f"Too many sources ({total_requested}). "
                    "Maximum 5 sources allowed per request."
                ),
                "type": "ValidationError"
            }
        }), 400
    # -----------------------------------------------------------------------

    all_content = []
    sources_processed = 0
    
    # Process URLs
    urls_json = request.form.get("urls", "[]")
    try:
        urls = json.loads(urls_json)
        if urls:
            scraper = WebScraper()
            for url in urls:
                try:
                    article = url_cache.get(url)
                    if article is None:
                        article = scraper.extract_article_content(url)
                        url_cache.set(url, article)
                        logger.info(f"Scraped and cached URL: {url}")
                    else:
                        logger.info(f"Cache hit for URL: {url}")
                    all_content.append(f"## Source: {article['title']}\n\n{article['content']}")
                    sources_processed += 1
                except WebScraperError as e:
                    logger.warning(f"Failed to scrape {url}: {e}")
    except json.JSONDecodeError:
        logger.warning("Invalid URLs JSON")
    
    # Process texts
    texts_json = request.form.get("texts", "[]")
    try:
        texts = json.loads(texts_json)
        for item in texts:
            text = item.get("text", "").strip()
            title = item.get("title", "Untitled")
            if text and len(text) >= 50:
                all_content.append(f"## Source: {title}\n\n{text}")
                sources_processed += 1
                logger.info(f"Processed text: {title}")
    except json.JSONDecodeError:
        logger.warning("Invalid texts JSON")
    
    # Process PDF files
    files = request.files.getlist("files")
    processor = PDFProcessor()
    for file in files:
        if file.filename and file.filename.lower().endswith(".pdf"):
            try:
                file_data = file.read()
                pdf_result = processor.extract_text(file_data, file.filename)
                all_content.append(f"## Source: {file.filename}\n\n{pdf_result['content']}")
                sources_processed += 1
                logger.info(f"Processed PDF: {file.filename}")
            except PDFProcessorError as e:
                logger.warning(f"Failed to process {file.filename}: {e}")
    
    if sources_processed == 0:
        return jsonify({
            "success": False,
            "error": {
                "message": "No valid sources provided. Please add at least one URL, PDF, or text.",
                "type": "ValidationError"
            }
        }), 400
    
    combined_content = "\n\n---\n\n".join(all_content)

    # Optional user-supplied focus instruction
    user_prompt = request.form.get("prompt", "").strip() or None
    if user_prompt:
        logger.info(f"User prompt: {user_prompt[:120]}")

    try:
        gemini = GeminiService()
        result = gemini.summarize_text(
            text=combined_content,
            title=f"{sources_processed} sources",
            source_type="multiple documents",
            user_prompt=user_prompt,
        )
        
        logger.info(f"Successfully summarized {sources_processed} sources")
        
        return jsonify({
            "success": True,
            "data": {
                "summary": result["summary"],
                "sources_processed": sources_processed,
                "context": combined_content
            }
        }), 200
        
    except GeminiServiceError as e:
        logger.error(f"Gemini service error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500


@summarize_bp.route("/chat", methods=["POST"])
def chat_with_documents():
    """
    Chat with the uploaded documents using context.
    
    Request JSON:
        {
            "message": "User question",
            "context": "Combined document content",
            "history": [{"role": "user/assistant", "content": "..."}]
        }
        
    Response JSON:
        {
            "success": true,
            "data": {
                "response": "Kwaks response..."
            }
        }
    """
    logger.info("Received chat request")
    
    if not request.is_json:
        return jsonify({
            "success": False,
            "error": {
                "message": "Request must be JSON",
                "type": "ValidationError"
            }
        }), 400
    
    data = request.get_json()
    message = data.get("message", "").strip()
    context = data.get("context", "").strip()
    history = data.get("history", [])
    
    if not message:
        return jsonify({
            "success": False,
            "error": {
                "message": "Message is required",
                "type": "ValidationError"
            }
        }), 400
    
    if not context:
        return jsonify({
            "success": False,
            "error": {
                "message": "Context is required. Please upload documents first.",
                "type": "ValidationError"
            }
        }), 400
    
    try:
        gemini = GeminiService()
        response = gemini.chat_with_context(
            message=message,
            context=context,
            history=history
        )
        
        return jsonify({
            "success": True,
            "data": {
                "response": response
            }
        }), 200
        
    except GeminiServiceError as e:
        logger.error(f"Gemini service error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500


@summarize_bp.route("/chat/system", methods=["POST"])
def chat_system():
    """
    Answer questions about Kwaku itself before any documents are uploaded.

    Request JSON:
        {
            "message": "What can you do?",
            "history": [{"role": "user"|"assistant", "content": "..."}]  // optional
        }

    Response JSON:
        {
            "success": true,
            "data": { "response": "..." }
        }
    """
    logger.info("Received system chat request")

    if not request.is_json:
        return jsonify({
            "success": False,
            "error": {
                "message": "Request must be JSON",
                "type": "ValidationError"
            }
        }), 400

    data = request.get_json()
    message = data.get("message", "").strip()
    history = data.get("history", [])

    if not message:
        return jsonify({
            "success": False,
            "error": {
                "message": "Message is required",
                "type": "ValidationError"
            }
        }), 400

    if len(message) > 500:
        return jsonify({
            "success": False,
            "error": {
                "message": "Message too long for a system question (max 500 chars).",
                "type": "ValidationError"
            }
        }), 400

    try:
        gemini = GeminiService()
        response = gemini.chat_system(message=message, history=history)
        logger.info("System chat answered successfully")
        return jsonify({
            "success": True,
            "data": {"response": response}
        }), 200

    except GeminiServiceError as e:
        logger.error(f"System chat Gemini error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": str(e),
                "type": "GeminiServiceError"
            }
        }), 500

    except Exception as e:
        logger.exception(f"System chat unexpected error: {e}")
        return jsonify({
            "success": False,
            "error": {
                "message": "An unexpected error occurred. Please try again.",
                "type": "InternalError"
            }
        }), 500