# AI Article Summarizer

An AI-powered article summarizer built as part of the **EIT (Entrepreneur in Training)** program. It uses Google's Gemini AI to generate clear, structured summaries from URLs, PDFs, and plain text — and lets you follow up with questions through a chat interface.

## Features

- **URL Summarization** - Paste any article link and get a comprehensive summary via Playwright web scraping
- **PDF Summarization** - Upload PDF documents (up to 20 MB) for instant summarization
- **Text Summarization** - Directly summarize any pasted text content
- **Document Chat** - Ask follow-up questions about your summarized content
- **Multi-Source Input** - Combine up to 5 sources (URLs, PDFs, and text) in a single request
- **Response Caching** - In-memory TTL cache prevents redundant API calls for repeated URLs
- **Logging** - Comprehensive logging to console and file for debugging and monitoring
- **Error Handling** - Graceful handling of errors with descriptive messages

## Project Structure

```
ai-agent-assignment/
├── .env.example          # Environment variables template
├── .gitignore            # Git ignore rules
├── README.md             # This file
├── client/               # Next.js frontend
│   ├── app/              # App router pages
│   ├── components/       # React components
│   │   └── kwaks-summarizer.tsx  # Main UI component
│   ├── lib/              # Utilities and API client
│   └── package.json      # Node dependencies
└── server/
    ├── app.py            # Flask application entry point
    ├── config.py         # Configuration management
    ├── routes/
    │   ├── __init__.py
    │   └── summarize.py  # API endpoints
    ├── services/
    │   ├── __init__.py
    │   ├── gemini_service.py       # Gemini AI integration
    │   ├── pdf_processor.py        # PDF text extraction
    │   ├── web_scraper.py          # Playwright web scraping
    │   ├── cache.py                # In-memory TTL cache
    │   └── extractive_summarizer.py
    ├── utils/
    │   ├── __init__.py
    │   └── logger.py     # Logging configuration
    └── requirements.txt  # Python dependencies
```

## Prerequisites

- **Python 3.9+** - [Download Python](https://www.python.org/downloads/)
- **Node.js 18+** - [Download Node.js](https://nodejs.org/)
- **Google Gemini API Key** - [Get your API key](https://aistudio.google.com/app/apikey)

## Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd ai-agent-assignment
```

### 2. Create a Virtual Environment (Recommended)

```bash
# Create virtual environment
python3 -m venv venv

# Activate it
# On macOS/Linux:
source venv/bin/activate

# On Windows:
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r server/requirements.txt
```

### 4. Install Playwright Browsers

Playwright requires browser binaries for web scraping:

```bash
playwright install chromium
```

### 5. Configure Environment Variables

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your Gemini API key
# You can use any text editor:
nano .env
# or
code .env
```

**Required variable:**
```env
GEMINI_API_KEY=your_actual_api_key_here
```

### 6. Install Client Dependencies

```bash
cd client
npm install
```

## Running the Application

### Start the Backend Server

```bash
# From project root
cd server
python app.py
```

The API server will start at `http://localhost:5000`

### Start the Frontend Client

```bash
# In a new terminal, from project root
cd client
npm run dev
```

The client will start at `http://localhost:3000`

### Production Mode

**Backend (with Gunicorn):**

```bash
cd server
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

## API Documentation

### Base URL
```
http://localhost:5000
```

### Endpoints

#### `GET /` - Welcome Message
Returns information about the API and available endpoints.

**Response:**
```json
{
  "message": "Welcome to the AI Article Summarizer API!",
  "description": "An AI-powered service that summarizes articles from URLs, PDFs, and plain text.",
  "version": "1.0.0",
  "endpoints": {
    "health": "GET /health - Check service status",
    "summarize_url": "POST /summarize/url - Summarize an article from URL",
    "summarize_pdf": "POST /summarize/pdf - Summarize a PDF document",
    "summarize_text": "POST /summarize/text - Summarize plain text"
  }
}
```

---

#### `GET /health` - Health Check
Check if the service is running and configured properly.

**Response:**
```json
{
  "status": "healthy",
  "message": "Service is operational.",
  "services": {
    "api": "operational",
    "gemini": "configured"
  }
}
```

---

#### `POST /summarize/url` - Summarize URL

Summarize an article from a given URL.

**Request:**
```bash
curl -X POST http://localhost:5000/summarize/url \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/article"}'
```

**Request Body:**
```json
{
  "url": "https://example.com/interesting-article"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "data": {
    "title": "Article Title",
    "summary": "Summary of the article...",
    "source_url": "https://example.com/interesting-article"
  }
}
```

**Error Response (422):**
```json
{
  "success": false,
  "error": {
    "message": "Could not extract meaningful content from the page.",
    "type": "WebScraperError"
  }
}
```

---

#### `POST /summarize/pdf` - Summarize PDF

Summarize an uploaded PDF document.

**Request:**
```bash
curl -X POST http://localhost:5000/summarize/pdf \
  -F "file=@/path/to/document.pdf"
```

**Success Response (200):**
```json
{
  "success": true,
  "data": {
    "filename": "document.pdf",
    "page_count": 5,
    "summary": "Summary of the document content..."
  }
}
```

**Error Response (422):**
```json
{
  "success": false,
  "error": {
    "message": "PDF is password-protected. Please provide an unencrypted file.",
    "type": "PDFProcessorError"
  }
}
```

---

#### `POST /summarize/text` - Summarize Text

Summarize plain text content directly.

**Request:**
```bash
curl -X POST http://localhost:5000/summarize/text \
  -H "Content-Type: application/json" \
  -d '{"text": "Your article text here...", "title": "Optional Title"}'
```

**Request Body:**
```json
{
  "text": "Long article text that needs summarizing...",
  "title": "Optional Article Title"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "data": {
    "title": "Optional Article Title",
    "summary": "Summary of the provided text..."
  }
}
```

## Logging

Logs are written to both the console and a file:

- **Console**: Simplified format with timestamps
- **File**: Detailed format at `server/logs/app.log`

Log levels can be configured via the `LOG_LEVEL` environment variable:
- `DEBUG` - Detailed debugging information
- `INFO` - General operational messages (default)
- `WARNING` - Warning messages
- `ERROR` - Error messages only

## Configuration Options

All configuration is done through environment variables. See `.env.example` for all options:

| Variable | Description | Default |
|----------|-------------|---------|
| `GEMINI_API_KEY` | **Required.** Google Gemini API key | - |
| `HOST` | Server host address | `0.0.0.0` |
| `PORT` | Server port | `5000` |
| `DEBUG` | Enable Flask debug mode | `False` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |
| `BROWSER_TIMEOUT` | Playwright timeout (ms) | `30000` |
| `HEADLESS` | Run browser headlessly | `True` |
| `GEMINI_MODEL` | Gemini model to use | `gemini-1.5-flash` |
| `MAX_OUTPUT_TOKENS` | Max tokens in response | `1024` |
| `URL_CACHE_TTL` | URL cache time-to-live (seconds) | `3600` |

## Troubleshooting

### "GEMINI_API_KEY is required"
Make sure you've created a `.env` file with your API key:
```bash
cp .env.example .env
# Then edit .env and add your key
```

### "playwright install" fails
Try installing with sudo or ensure you have proper permissions:
```bash
# On macOS/Linux
sudo playwright install chromium

# Or install dependencies first
playwright install-deps
```

### "Could not extract meaningful content"
The web scraper may be blocked. Common causes:
- Paywalled articles
- Sites requiring login
- Heavy JavaScript sites with bot protection

Use the `/summarize/text` endpoint with manually copied content as an alternative.

### "File too large"
Maximum upload size is 20 MB. For larger PDFs:
- Split the PDF into smaller parts
- Extract the text and use the `/summarize/text` endpoint instead

### Rate limit errors
Gemini API has usage quotas. If you hit them:
- Wait a few minutes before retrying
- Consider upgrading your Google AI Studio plan

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is created for educational purposes as part of the EIT program.

## Author

Created by an EIT (Entrepreneur in Training)
