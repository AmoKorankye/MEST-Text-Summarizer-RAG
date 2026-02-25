"""
Logging utility for Kwaks AI Assistant.

Provides centralized logging configuration with console and file handlers.
"""

import logging
import sys
from pathlib import Path
from typing import Optional

# Store logger instances to avoid duplicate handlers
_loggers: dict = {}


def get_logger(name: str = "kwaks", log_level: Optional[str] = None) -> logging.Logger:
    """
    Get or create a configured logger instance.
    
    Args:
        name: Name for the logger (default: "kwaks")
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
                   If not provided, reads from config
    
    Returns:
        logging.Logger: Configured logger instance
    """
    # Return existing logger if already configured
    if name in _loggers:
        return _loggers[name]
    
    # Import config here to avoid circular imports
    from server.config import config
    
    # Determine log level
    level_str = log_level or config.LOG_LEVEL
    level = getattr(logging, level_str.upper(), logging.INFO)
    
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    
    # Prevent duplicate handlers
    if logger.handlers:
        return logger
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(filename)s:%(lineno)d | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    simple_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%H:%M:%S"
    )
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(simple_formatter)
    logger.addHandler(console_handler)
    
    # File handler
    try:
        log_file = Path(__file__).parent.parent / config.LOG_FILE
        log_file.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(detailed_formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        logger.warning(f"Could not create log file handler: {e}")
    
    # Store logger instance
    _loggers[name] = logger
    
    return logger


def log_exception(logger: logging.Logger, exc: Exception, context: str = "") -> None:
    """
    Log an exception with context information.
    
    Args:
        logger: Logger instance to use
        exc: The exception to log
        context: Additional context about where/why the exception occurred
    """
    error_msg = f"{context}: {type(exc).__name__}: {str(exc)}" if context else f"{type(exc).__name__}: {str(exc)}"
    logger.error(error_msg, exc_info=True)
