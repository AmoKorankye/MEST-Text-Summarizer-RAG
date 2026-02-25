"""
PDF processor service for Kwaks AI Assistant.

Extracts text content from uploaded PDF files using PyPDF2.
"""

import io
from typing import Union

from PyPDF2 import PdfReader
from PyPDF2.errors import PdfReadError

from server.utils.logger import get_logger, log_exception


logger = get_logger("kwaks.pdf")


class PDFProcessorError(Exception):
    """Custom exception for PDF processing errors."""
    pass


class PDFProcessor:
    """
    PDF processor service for extracting text from PDF files.
    """
    
    # Maximum file size in bytes (20 MB)
    MAX_FILE_SIZE = 20 * 1024 * 1024
    
    # Maximum number of pages to process
    MAX_PAGES = 100
    
    def __init__(self):
        """Initialize the PDF processor."""
        pass
    
    def validate_pdf(self, file_data: bytes, filename: str = "document.pdf") -> bool:
        """
        Validate the PDF file.
        
        Args:
            file_data: The PDF file content as bytes
            filename: Original filename for logging
            
        Returns:
            bool: True if PDF is valid
            
        Raises:
            PDFProcessorError: If PDF is invalid
        """
        if not file_data:
            raise PDFProcessorError("No file data provided")
        
        if len(file_data) > self.MAX_FILE_SIZE:
            size_mb = len(file_data) / (1024 * 1024)
            raise PDFProcessorError(
                f"File too large: {size_mb:.1f} MB. Maximum size is "
                f"{self.MAX_FILE_SIZE / (1024 * 1024):.0f} MB."
            )
        
        # Check PDF magic bytes
        if not file_data[:4] == b'%PDF':
            raise PDFProcessorError(
                "Invalid file format. Please upload a valid PDF file."
            )
        
        logger.debug(f"PDF validation passed for {filename}")
        return True
    
    def extract_text(
        self, 
        file_data: Union[bytes, io.BytesIO], 
        filename: str = "document.pdf"
    ) -> dict:
        """
        Extract text content from a PDF file.
        
        Args:
            file_data: The PDF file content as bytes or BytesIO
            filename: Original filename for logging and metadata
            
        Returns:
            dict: Dictionary containing:
                - content: Extracted text content
                - filename: Original filename
                - page_count: Number of pages processed
                - success: Whether extraction was successful
                
        Raises:
            PDFProcessorError: If text extraction fails
        """
        logger.info(f"Processing PDF: {filename}")
        
        # Convert to bytes if BytesIO
        if isinstance(file_data, io.BytesIO):
            file_data = file_data.getvalue()
        
        # Validate the PDF
        self.validate_pdf(file_data, filename)
        
        try:
            # Create a BytesIO object for PyPDF2
            pdf_stream = io.BytesIO(file_data)
            reader = PdfReader(pdf_stream)
            
            # Check if PDF is encrypted
            if reader.is_encrypted:
                try:
                    # Try to decrypt with empty password first
                    if not reader.decrypt(""):
                        raise PDFProcessorError(
                            "PDF is password-protected. Please provide an unencrypted file."
                        )
                except Exception:
                    raise PDFProcessorError(
                        "PDF is encrypted and cannot be processed. "
                        "Please provide an unencrypted file."
                    )
            
            page_count = len(reader.pages)
            logger.debug(f"PDF has {page_count} pages")
            
            if page_count == 0:
                raise PDFProcessorError("PDF appears to be empty (no pages found)")
            
            if page_count > self.MAX_PAGES:
                logger.warning(
                    f"PDF has {page_count} pages, processing only first {self.MAX_PAGES}"
                )
                page_count = self.MAX_PAGES
            
            # Extract text from all pages
            text_content = []
            for i in range(min(page_count, self.MAX_PAGES)):
                try:
                    page = reader.pages[i]
                    page_text = page.extract_text()
                    if page_text:
                        text_content.append(page_text.strip())
                        logger.debug(f"Extracted {len(page_text)} chars from page {i+1}")
                except Exception as e:
                    logger.warning(f"Could not extract text from page {i+1}: {e}")
                    continue
            
            combined_text = "\n\n".join(text_content)
            
            if not combined_text or len(combined_text.strip()) < 50:
                raise PDFProcessorError(
                    "Could not extract meaningful text from PDF. "
                    "The file might be image-based or corrupted. "
                    "Please ensure the PDF contains selectable text."
                )
            
            logger.info(
                f"Successfully extracted {len(combined_text)} characters "
                f"from {len(text_content)} pages of {filename}"
            )
            
            return {
                "content": combined_text,
                "filename": filename,
                "page_count": len(text_content),
                "success": True
            }
            
        except PDFProcessorError:
            raise
        except PdfReadError as e:
            log_exception(logger, e, f"PyPDF2 read error for {filename}")
            raise PDFProcessorError(
                f"Could not read PDF file: {str(e)}. "
                "The file might be corrupted or in an unsupported format."
            )
        except Exception as e:
            log_exception(logger, e, f"Unexpected error processing {filename}")
            raise PDFProcessorError(f"Failed to process PDF: {str(e)}")
