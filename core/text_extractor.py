import fitz
import os

from core import locked
from typing import List, Optional

def extract_text_from_page(pdf_path: str, page_num: int) -> str:
    """
    """
    doc = None
    try:
        doc = locked.open_pdf(pdf_path)
        if page_num < 0 or page_num >= len(doc):
            raise ValueError("The page number is incorrect.")
        return doc[page_num].get_text()
    except Exception as e:
        raise RuntimeError(f"The text of page {page_num} could not be read: {str(e)}")
    finally:
        if doc:
            doc.close()

def extract_text_from_pages(pdf_path: str, page_numbers: Optional[List[int]] = None) -> str:
    """
    """
    doc = None
    try:
        doc = locked.open_pdf(pdf_path)
        texts = []
        
        pages_to_extract = page_numbers if page_numbers is not None else list(range(len(doc)))
        
        for p in pages_to_extract:
            if p >= 0 and p < len(doc):
                texts.append(f"--- Page {p + 1} ---")
                texts.append(doc[p].get_text())
                texts.append("")
            else:
                raise ValueError(f"Invalid page number: {p}")
                
        return "\n".join(texts)
    except Exception as e:
        raise RuntimeError(f"The text could not be read: {str(e)}")
    finally:
        if doc:
            doc.close()

def extract_text_to_file(pdf_path: str, output_path: str, page_numbers: List[int] = None) -> None:
    """
    """
    try:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        text = extract_text_from_pages(pdf_path, page_numbers)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception as e:
        if isinstance(e, RuntimeError):
            raise e
        raise RuntimeError(f"Failed to save text to File: {str(e)}")
