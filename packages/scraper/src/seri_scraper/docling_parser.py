# Copyright 2025 Timebom (Shvet Saravade)

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Docling parser for PDF and HTML documents.
Extracts markdown, JSON structure, and plain text.
"""

import logging
from io import BytesIO
from typing import Any, Dict, Optional

from docling.datamodel.base_models import InputFormat
from docling.document_converter import PdfFormatOption

logger = logging.getLogger(__name__)


class DoclingParser:
    """Parse PDFs and HTML using Docling with proper table/layout extraction"""

    def __init__(self):
        """Initialize docling converter with optimized settings"""
        self._converter = None
        self._initialize_converter()

    def _initialize_converter(self):
        """Lazy initialization of DocumentConverter"""
        try:
            from docling.datamodel.pipeline_options import (
                PdfPipelineOptions,
                TesseractOcrOptions,
            )
            from docling.document_converter import DocumentConverter

            # Configure pipeline options (correct API as per official docs)
            pipeline_options = PdfPipelineOptions()
            pipeline_options.do_ocr = True
            pipeline_options.ocr_options = TesseractOcrOptions()

            pdf_opt = PdfFormatOption(pipeline_options=pipeline_options)
            self._converter = DocumentConverter(
                format_options={InputFormat.PDF: pdf_opt}
            )
            logger.info("Docling converter initialized successfully")

        except ImportError as e:
            logger.warning(f"Docling not installed: {e}")
            self._converter = None
        except Exception as e:
            logger.error(f"Failed to initialize Docling: {e}")
            self._converter = None

    def parse_bytes(
        self,
        data: bytes,
        filename: str = "document.pdf"
    ) -> Dict[str, Any]:
        """
        Parse PDF bytes using Docling.

        Args:
            data: Raw PDF bytes
            filename: Original filename for type detection

        Returns:
            Dict with keys: markdown, json, title, tables
        """
        if not self._converter:
            raise ImportError("Docling not available")

        try:
            # Convert bytes to BytesIO stream
            stream = BytesIO(data)

            # Use DocumentConverter.convert with stream
            # Docling accepts file paths, URLs, or DocumentStream objects
            from docling_core.types.io import DocumentStream

            doc_stream = DocumentStream(
                name=filename,
                stream=stream
            )

            result = self._converter.convert(doc_stream)

            if not result or not result.document:
                raise ValueError("Docling conversion failed")

            # Extract markdown (primary format)
            markdown = result.document.export_to_markdown()

            # Extract JSON structure (complete document representation)
            json_dict = result.document.export_to_dict()

            # Extract title from first heading or metadata
            title = self._extract_title(result.document)

            # Extract tables as list of dataframes
            tables = self._extract_tables(result.document)

            return {
                "markdown": markdown,
                "json": json_dict,
                "title": title,
                "tables": tables,
                "page_count": len(result.document.pages) if hasattr(result.document, 'pages') else 1
            }

        except Exception as e:
            logger.error(f"Docling parsing failed: {e}")
            # Fallback to PyMuPDF
            return self._fallback_pymupdf(data)

    def parse_html(
        self,
        html_string: str,
        url: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Parse HTML string using Docling.

        Args:
            html_string: HTML content
            url: Optional source URL for resolving relative paths

        Returns:
            Dict with keys: markdown, json, title
        """
        if not self._converter:
            raise ImportError("Docling not available")

        try:
            # Use convert_string for HTML content
            from docling.datamodel.base_models import InputFormat

            result = self._converter.convert_string(
                content=html_string,
                format=InputFormat.HTML,
                name=url or "document.html"
            )

            if not result or not result.document:
                raise ValueError("Docling HTML conversion failed")

            # Extract markdown
            markdown = result.document.export_to_markdown()

            # Extract JSON structure
            json_dict = result.document.export_to_dict()

            # Extract title
            title = self._extract_title(result.document)

            return {
                "markdown": markdown,
                "json": json_dict,
                "title": title
            }

        except Exception as e:
            logger.error(f"Docling HTML parsing failed: {e}")
            return {
                "markdown": None,
                "json": None,
                "title": ""
            }

    def _extract_title(self, document) -> str:
        """Extract document title from first heading or metadata"""
        try:
            # Try to get from metadata
            if hasattr(document, 'name') and document.name:
                return document.name

            # Try to get from first heading
            for item in document.body.children:
                if hasattr(item, 'label') and 'heading' in item.label.lower():
                    if hasattr(item, 'text'):
                        return item.text[:200]  # Limit title length

            return "Document"

        except Exception as e:
            logger.debug(f"Title extraction failed: {e}")
            return "Document"

    def _extract_tables(self, document) -> list:
        """Extract tables from document"""
        try:
            tables = []
            for item in document.body.children:
                if hasattr(item, 'label') and item.label == 'table':
                    # Convert table to dict representation
                    if hasattr(item, 'to_dataframe'):
                        tables.append(item.to_dataframe().to_dict())
                    elif hasattr(item, 'data'):
                        tables.append(item.data)

            return tables

        except Exception as e:
            logger.debug(f"Table extraction failed: {e}")
            return []

    def _fallback_pymupdf(self, data: bytes) -> Dict[str, Any]:
        """Fallback to PyMuPDF if Docling fails"""
        try:
            import pymupdf  # Correct import (not fitz)

            # Open from bytes stream (correct API)
            doc = pymupdf.open(stream=data, filetype="pdf")

            title = doc.metadata.get("title", "PDF Document") if doc.metadata else "PDF Document"

            # Extract plain text
            text_parts = []
            for page in doc:
                text_parts.append(page.get_text())

            plain_text = "\n\n".join(text_parts)
            doc.close()

            return {
                "markdown": plain_text,  # Use plain text as markdown fallback
                "json": None,
                "title": title,
                "tables": [],
                "page_count": len(text_parts)
            }

        except ImportError:
            logger.error("PyMuPDF not installed for fallback")
            raise
        except Exception as e:
            logger.error(f"PyMuPDF fallback failed: {e}")
            raise


# Singleton instance
_parser_instance = None


def get_docling_parser() -> DoclingParser:
    """Get or create singleton DoclingParser instance"""
    global _parser_instance
    if _parser_instance is None:
        _parser_instance = DoclingParser()
    return _parser_instance
