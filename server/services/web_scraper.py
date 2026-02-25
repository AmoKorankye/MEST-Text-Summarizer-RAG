"""
Web scraper service for Kwaks AI Assistant.

Uses Playwright to fetch and extract article content from URLs.
"""

from typing import Optional
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from playwright.sync_api import Error as PlaywrightError

from server.config import config
from server.utils.logger import get_logger, log_exception


logger = get_logger("kwaks.scraper")


class WebScraperError(Exception):
    """Custom exception for web scraping errors."""
    pass


class WebScraper:
    """
    Web scraper service using Playwright for JavaScript-rendered pages.
    """
    
    def __init__(self):
        """Initialize the web scraper."""
        self.timeout = config.BROWSER_TIMEOUT
        self.headless = config.HEADLESS
    
    def validate_url(self, url: str) -> bool:
        """
        Validate that the URL is properly formatted.
        
        Args:
            url: The URL to validate
            
        Returns:
            bool: True if URL is valid
            
        Raises:
            WebScraperError: If URL is invalid
        """
        try:
            result = urlparse(url)
            if not all([result.scheme, result.netloc]):
                raise WebScraperError(f"Invalid URL format: {url}")
            if result.scheme not in ("http", "https"):
                raise WebScraperError(f"URL must use http or https: {url}")
            return True
        except Exception as e:
            if isinstance(e, WebScraperError):
                raise
            raise WebScraperError(f"URL validation failed: {str(e)}")
    
    def extract_article_content(self, url: str) -> dict:
        """
        Extract article content from a URL using Playwright.
        
        Args:
            url: The URL to scrape
            
        Returns:
            dict: Dictionary containing:
                - title: Article title
                - content: Main article text
                - url: Original URL
                - success: Whether extraction was successful
                
        Raises:
            WebScraperError: If scraping fails
        """
        logger.info(f"Starting to scrape URL: {url}")
        
        # Validate URL first
        self.validate_url(url)
        
        try:
            with sync_playwright() as p:
                logger.debug("Launching browser...")
                browser = p.chromium.launch(headless=self.headless)
                
                context = browser.new_context(
                    user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
                
                page = context.new_page()
                
                try:
                    logger.debug(f"Navigating to {url}...")
                    page.goto(url, timeout=self.timeout, wait_until="domcontentloaded")
                    
                    # Wait for main content to load
                    page.wait_for_load_state("networkidle", timeout=self.timeout)
                    
                except PlaywrightTimeout:
                    logger.warning(f"Page load timeout for {url}, proceeding with available content")
                
                # Extract title
                title = self._extract_title(page)
                logger.debug(f"Extracted title: {title}")
                
                # Extract main content
                content = self._extract_content(page)
                logger.debug(f"Extracted content length: {len(content)} characters")
                
                browser.close()
                
                if not content or len(content.strip()) < 100:
                    raise WebScraperError(
                        "Could not extract meaningful content from the page. "
                        "The page might be behind a paywall or require authentication."
                    )
                
                logger.info(f"Successfully scraped {url}")
                
                return {
                    "title": title,
                    "content": content,
                    "url": url,
                    "success": True
                }
                
        except PlaywrightError as e:
            log_exception(logger, e, f"Playwright error for {url}")
            raise WebScraperError(f"Browser error while accessing {url}: {str(e)}")
        except WebScraperError:
            raise
        except Exception as e:
            log_exception(logger, e, f"Unexpected error scraping {url}")
            raise WebScraperError(f"Failed to scrape URL: {str(e)}")
    
    def _extract_title(self, page) -> str:
        """
        Extract the article title from the page.
        
        Args:
            page: Playwright page object
            
        Returns:
            str: The article title
        """
        # Try various selectors for title
        selectors = [
            "h1",
            "article h1",
            "[class*='title'] h1",
            "[class*='headline']",
            "meta[property='og:title']",
            "title"
        ]
        
        for selector in selectors:
            try:
                if selector.startswith("meta"):
                    element = page.query_selector(selector)
                    if element:
                        title = element.get_attribute("content")
                        if title:
                            return title.strip()
                else:
                    element = page.query_selector(selector)
                    if element:
                        title = element.inner_text()
                        if title and len(title.strip()) > 5:
                            return title.strip()
            except Exception:
                continue
        
        return "Untitled Article"
    
    def _extract_content(self, page) -> str:
        """
        Extract the main article content from the page.
        
        Args:
            page: Playwright page object
            
        Returns:
            str: The article content
        """
        # Try various selectors for main content
        content_selectors = [
            "article",
            "[role='main']",
            "main",
            "[class*='article-body']",
            "[class*='post-content']",
            "[class*='entry-content']",
            "[class*='content']",
            ".story-body",
            "#content",
        ]
        
        for selector in content_selectors:
            try:
                element = page.query_selector(selector)
                if element:
                    # Get all paragraph text within the content area
                    paragraphs = element.query_selector_all("p")
                    if paragraphs:
                        content = "\n\n".join([
                            p.inner_text().strip() 
                            for p in paragraphs 
                            if p.inner_text().strip()
                        ])
                        if len(content) > 200:
                            return content
                    
                    # Fallback to full text content
                    content = element.inner_text()
                    if len(content.strip()) > 200:
                        return content.strip()
            except Exception:
                continue
        
        # Last resort: get all paragraph text from body
        try:
            paragraphs = page.query_selector_all("body p")
            content = "\n\n".join([
                p.inner_text().strip() 
                for p in paragraphs 
                if len(p.inner_text().strip()) > 50
            ])
            return content if content else ""
        except Exception:
            return ""
