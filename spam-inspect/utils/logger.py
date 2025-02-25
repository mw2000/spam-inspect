import logging
import os
from datetime import datetime
from pathlib import Path

def setup_logger(name: str = None, log_level: str = "INFO") -> logging.Logger:
    """
    Configure and return a logger instance with standardized formatting and handlers.
    
    Args:
        name: Logger name (defaults to root logger if None)
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    # Create logs directory if it doesn't exist
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Get or create logger
    logger = logging.getLogger(name) if name else logging.getLogger()
    logger.setLevel(getattr(logging, log_level.upper()))
    
    # Clear any existing handlers
    logger.handlers.clear()
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler - daily rotating log file
    current_date = datetime.now().strftime('%Y-%m-%d')
    file_handler = logging.FileHandler(
        filename=log_dir / f"{current_date}.log",
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger