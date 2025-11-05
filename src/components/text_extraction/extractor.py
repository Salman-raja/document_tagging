import pypandoc
import os
import re
from typing import Dict, List, Union, Optional, Tuple
from bs4 import BeautifulSoup


class DocumentExtractor:
    """
    Extract document content while preserving formatting using pypandoc.
    Supports .doc, .docx, .pdf, .html and other formats.
    """
    
    def __init__(self, output_format: str = "html"):
        """
        Initialize the DocumentExtractor.
        
        Args:
            output_format: Default format to convert to ('markdown', 'html', 'plain')
                          - 'html': Best for preserving structure (recommended)
                          - 'markdown': Good for structure (# ## ### for headings)
                          - 'plain': Clean text but loses formatting
        """
        self.output_format = output_format
        self.heading_keywords_level1 = ['performance', 'overview', 'summary', 'introduction', 'conclusion']
        self.heading_keywords_level2 = ['factors', 'results', 'analysis', 'optimization', 'discussion']
        
        print(f"[EXTRACTOR] Initialized with output format: {output_format}")
    
    
    def extract(self, filename: str, output_format: Optional[str] = None) -> Dict[str, Union[str, List, bool]]:
        """
        Extract document content while preserving formatting.
        
        Args:
            filename: Path to document file
            output_format: Optional override for output format
        
        Returns:
            Dictionary containing:
            - success: bool
            - content: extracted text with formatting
            - word_count: number of words
            - format_used: output format used
            - structure_elements: list of identified structural elements
            - filename: original filename
            - file_extension: file extension
            - error: error message if failed
        """
        format_to_use = output_format or self.output_format
        
        print(f"\n[EXTRACTION] Starting: {filename}")
        print(f"[EXTRACTION] Output format: {format_to_use}")
        
        try:
            # Validate file exists
            if not os.path.exists(filename):
                return self._error_result(f"File not found: {filename}", filename)
            
            # Get file extension
            file_ext = os.path.splitext(filename)[1].lower()
            print(f"[EXTRACTION] File extension: {file_ext}")
            
            # Convert document
            print(f"[EXTRACTION] Converting document using pypandoc...")
            content = pypandoc.convert_file(filename, format_to_use)
           
            print(f"[EXTRACTION] Conversion successful. Length: {len(content)} chars")
            
            # Count words
            word_count = self._count_words(content)
            print(f"[EXTRACTION] Total words: {word_count}")
            
            # Analyze structure
            print(f"[EXTRACTION] Analyzing document structure...")
            structure_elements = self._analyze_structure(content, format_to_use)
            print(f"[EXTRACTION] Found {len(structure_elements)} structure elements")
            
            print(f"[EXTRACTION] Completed successfully\n")
            
            return {
                "success": True,
                "content": content,
                "format_used": format_to_use,
                "word_count": word_count,
                "structure_elements": structure_elements,
                "filename": filename,
                "file_extension": file_ext,
                "error": None
            }
            
        except Exception as e:
            print(f"[ERROR] Extraction failed: {str(e)}")
            return self._error_result(str(e), filename)
    
    
    def get_structured_content(self, extraction_result: Dict) -> str:
        """
        Convert extraction result into LLM-friendly format with structure indicators.
        
        Args:
            extraction_result: Result from extract()
        
        Returns:
            Formatted string with clear structure indicators for LLM
        """
        if not extraction_result["success"]:
            return f"ERROR: {extraction_result.get('error', 'Unknown error')}"
        
        content = extraction_result["content"]
        format_used = extraction_result["format_used"]
        
        # Reconstruct with proper structure
        content_unstructured = self._reconstruct_with_beautifulsoup(content)
        improved_content, _ = self._elements_to_markdown(content_unstructured)
        
        if format_used == "markdown":
            return f"""DOCUMENT STRUCTURE INDICATORS FOR LLM:
- Headings are marked with # (H1), ## (H2), ### (H3), etc.
- Bullet points are marked with * or -
- Numbered lists are marked with 1., 2., 3., etc.
- Regular paragraphs have no special markers
- Bold text headings have been converted to proper # headings

DOCUMENT CONTENT WITH PROPER STRUCTURE:
{improved_content}
"""
        elif format_used == "html":
            return f"""DOCUMENT STRUCTURE INDICATORS FOR LLM:
- Headings are in <h1>, <h2>, <h3> tags (h1=main heading, h2=subheading, etc.)
- Paragraphs are in <p> tags
- List items are in <li> tags
- Bold text is in <strong> or <b> tags
- Bold text headings have been identified and marked

DOCUMENT CONTENT WITH IDENTIFIED STRUCTURE:
{improved_content}
"""
        else:  # plain text
            return f"""DOCUMENT STRUCTURE INDICATORS FOR LLM:
- This is plain text format with identified structure
- HEADINGS are marked with proper indicators
- Paragraph breaks indicate new sections
- Structure has been analyzed and improved

DOCUMENT CONTENT WITH IMPROVED STRUCTURE:
{improved_content}
"""
    
    
    def extract_sections(self, extraction_result: Dict) -> List[Dict[str, str]]:
        """
        Convert document into a list of sections for individual processing.
        
        Args:
            extraction_result: Result from extract()
        
        Returns:
            List of dictionaries, each containing a section with type and content
        """
        if not extraction_result["success"]:
            return [{"type": "error", "content": extraction_result.get("error", "Unknown error")}]
        
        sections = []
        structure_elements = extraction_result.get("structure_elements", [])
        
        for element in structure_elements:
            if not element["content"].strip():
                continue
            
            section_data = {
                "type": element["type"],
                "content": element["content"],
                "original_format": extraction_result["format_used"]
            }
            
            # Add level for headings
            if "level" in element:
                section_data["level"] = element["level"]
                section_data["format_indicator"] = "#" * element["level"]
            elif element["type"] == "heading":
                section_data["level"] = 2
                section_data["format_indicator"] = "##"
            elif element["type"] == "bullet_point":
                section_data["format_indicator"] = "*"
            elif element["type"] == "numbered_list":
                section_data["format_indicator"] = f"{element.get('number', '1')}."
            else:
                section_data["format_indicator"] = ""
            
            sections.append(section_data)
        
        return sections
    
    
    # ========== PRIVATE HELPER METHODS ==========
    
    def _count_words(self, content: str) -> int:
        """Count words in document content"""
        if not content:
            return 0
        return len(content.split())
    
    
    def _error_result(self, error_msg: str, filename: str) -> Dict:
        """Create error result dictionary"""
        return {
            "success": False,
            "content": None,
            "error": error_msg,
            "filename": filename,
            "word_count": 0
        }
    
    
    def _analyze_structure(self, content: str, format_used: str) -> List[Dict[str, str]]:
        """
        Analyze document structure and identify formatting elements.
        
        Args:
            content: Document content
            format_used: Format used for extraction
        
        Returns:
            List of structure elements with types and content
        """
        elements = []
        lines = content.split('\n')
        
        if format_used == "markdown":
            elements = self._analyze_markdown_structure(lines)
        elif format_used == "html":
            elements = self._analyze_html_structure(content)
        else:  # plain text
            elements = self._analyze_plain_structure(lines)
        
        return elements
    
    
    def _analyze_markdown_structure(self, lines: List[str]) -> List[Dict]:
        """Analyze markdown structure"""
        elements = []
        
        for i, line in enumerate(lines):
            line = line.strip()
            if not line:
                continue
            
            # Markdown headings (# ## ###)
            if line.startswith('#'):
                heading_level = len(line) - len(line.lstrip('#'))
                heading_text = line.lstrip('#').strip()
                elements.append({
                    "type": "heading",
                    "level": heading_level,
                    "content": heading_text,
                    "line_number": i + 1,
                    "format_indicator": "#" * heading_level
                })
            
            # Bold text as headings
            elif self._is_bold_heading(line):
                heading_text = self._extract_bold_text(line)
                heading_level = self._determine_heading_level_from_text(heading_text)
                elements.append({
                    "type": "heading",
                    "level": heading_level,
                    "content": heading_text,
                    "line_number": i + 1,
                    "format_indicator": "#" * heading_level,
                    "original_format": "bold"
                })
            
            # Bullet points
            elif re.match(r'^[\*\-\+]\s+', line):
                bullet_text = re.sub(r'^[\*\-\+]\s+', '', line)
                elements.append({
                    "type": "bullet_point",
                    "content": bullet_text,
                    "line_number": i + 1,
                    "format_indicator": "*"
                })
            
            # Numbered lists
            elif re.match(r'^\d+\.\s+', line):
                number_match = re.match(r'^(\d+)\.\s+(.*)', line)
                if number_match:
                    number, text = number_match.groups()
                    elements.append({
                        "type": "numbered_list",
                        "number": int(number),
                        "content": text,
                        "line_number": i + 1,
                        "format_indicator": f"{number}."
                    })
            
            # Regular paragraphs
            else:
                elements.append({
                    "type": "paragraph",
                    "content": line,
                    "line_number": i + 1,
                    "format_indicator": ""
                })
        
        return elements
    
    
    def _analyze_html_structure(self, content: str) -> List[Dict]:
        """Analyze HTML structure"""
        elements = []
        
        # Find HTML headings
        heading_pattern = r'<h([1-6])[^>]*>(.*?)</h[1-6]>'
        heading_matches = list(re.finditer(heading_pattern, content, re.IGNORECASE | re.DOTALL))
        
        # If no headings, look for bold text as headings
        if not heading_matches:
            bold_pattern = r'<(?:strong|b)>(.*?)</(?:strong|b)>'
            for match in re.finditer(bold_pattern, content, re.IGNORECASE | re.DOTALL):
                text = match.group(1).strip()
                if text and self._looks_like_heading(text):
                    line_number = content[:match.start()].count('\n') + 1
                    elements.append({
                        "type": "heading",
                        "level": self._determine_heading_level_from_text(text),
                        "content": text,
                        "line_number": line_number,
                        "format_indicator": "#",
                        "html_tag": "strong",
                        "original_format": "bold"
                    })
        else:
            for match in heading_matches:
                level, text = match.groups()
                clean_text = re.sub(r'<[^>]+>', '', text).strip()
                elements.append({
                    "type": "heading",
                    "level": int(level),
                    "content": clean_text,
                    "html_tag": f"h{level}"
                })
        
        # Extract paragraphs
        para_pattern = r'<p[^>]*>(.*?)</p>'
        for match in re.finditer(para_pattern, content, re.IGNORECASE | re.DOTALL):
            text = match.group(1).strip()
            clean_text = re.sub(r'<[^>]+>', '', text).strip()
            
            if clean_text and not any(elem["content"] == clean_text for elem in elements):
                if re.search(r'<(?:strong|b)>', text, re.IGNORECASE):
                    bold_text = re.search(r'<(?:strong|b)>(.*?)</(?:strong|b)>', text, re.IGNORECASE)
                    if bold_text and self._looks_like_heading(bold_text.group(1)):
                        elements.append({
                            "type": "heading",
                            "level": self._determine_heading_level_from_text(bold_text.group(1)),
                            "content": bold_text.group(1).strip(),
                            "format_indicator": "#",
                            "html_tag": "p",
                            "original_format": "bold_in_paragraph"
                        })
                    else:
                        elements.append({
                            "type": "paragraph",
                            "content": clean_text,
                            "html_tag": "p"
                        })
                else:
                    elements.append({
                        "type": "paragraph",
                        "content": clean_text,
                        "html_tag": "p"
                    })
        
        # Extract list items
        list_pattern = r'<li[^>]*>(.*?)</li>'
        for match in re.finditer(list_pattern, content, re.IGNORECASE | re.DOTALL):
            text = match.group(1).strip()
            clean_text = re.sub(r'<[^>]+>', '', text).strip()
            if clean_text:
                elements.append({
                    "type": "list_item",
                    "content": clean_text,
                    "html_tag": "li"
                })
        
        return elements
    
    
    def _analyze_plain_structure(self, lines: List[str]) -> List[Dict]:
        """Analyze plain text structure"""
        elements = []
        
        for i, line in enumerate(lines):
            line = line.strip()
            if line:
                if self._looks_like_heading(line):
                    elements.append({
                        "type": "heading",
                        "level": self._determine_heading_level_from_text(line),
                        "content": line,
                        "line_number": i + 1,
                        "format_indicator": "#"
                    })
                else:
                    elements.append({
                        "type": "paragraph",
                        "content": line,
                        "line_number": i + 1
                    })
        
        return elements
    
    
    def _is_bold_heading(self, line: str) -> bool:
        """Check if line contains bold text that looks like a heading"""
        bold_patterns = [
            r'^\*\*(.*?)\*\*\s*$',  # **text**
            r'^__(.*?)__\s*$',      # __text__
        ]
        
        for pattern in bold_patterns:
            match = re.match(pattern, line.strip())
            if match:
                text = match.group(1).strip()
                return self._looks_like_heading(text)
        
        return False
    
    
    def _extract_bold_text(self, line: str) -> str:
        """Extract text from bold formatting"""
        line = line.strip()
        if line.startswith('**') and line.endswith('**'):
            return line[2:-2].strip()
        elif line.startswith('__') and line.endswith('__'):
            return line[2:-2].strip()
        return line
    
    
    def _looks_like_heading(self, text: str) -> bool:
        """Determine if text looks like a heading"""
        text = text.strip()
        
        if len(text) > 250:
            return False
        
        heading_keywords = [
            'performance', 'results', 'factors', 'optimization', 'analysis',
            'summary', 'overview', 'introduction', 'conclusion', 'background',
            'methodology', 'findings', 'recommendations', 'discussion'
        ]
        
        text_lower = text.lower()
        has_heading_keyword = any(keyword in text_lower for keyword in heading_keywords)
        
        if len(text) < 250 and not text.endswith('.'):
            return True
        
        if has_heading_keyword and len(text) < 250:
            return True
        
        if text.isupper() and len(text) < 250:
            return True
        
        return False
    
    
    def _determine_heading_level_from_text(self, text: str) -> int:
        """Determine heading level based on text content"""
        text_lower = text.lower()
        
        # Level 1 - main sections
        if any(word in text_lower for word in self.heading_keywords_level1):
            return 1
        # Level 2 - subsections
        elif any(word in text_lower for word in self.heading_keywords_level2):
            return 2
        # Level 3 - minor subsections
        else:
            return 3
    
    
    def _reconstruct_with_beautifulsoup(self, content: str) -> List[Dict]:
        """Parse HTML content and extract structural elements in document order"""
        elements = []
        soup = BeautifulSoup(content, 'html.parser')
        
        for element in soup.find_all(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li']):
            
            # Handle HTML headings
            if element.name in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6']:
                level = int(element.name[1])
                clean_text = element.get_text().strip()
                if clean_text:
                    elements.append({
                        "type": "heading",
                        "level": level,
                        "content": clean_text,
                        "html_tag": element.name
                    })
            
            # Handle paragraphs
            elif element.name == 'p':
                clean_text = element.get_text().strip()
                
                if not clean_text:
                    continue
                
                strong_tags = element.find_all(['strong', 'b'])
                
                if strong_tags:
                    bold_text_combined = ''.join([tag.get_text().strip() for tag in strong_tags])
                    
                    if len(bold_text_combined.strip()) == len(clean_text.strip()) or \
                       len(bold_text_combined.strip()) / len(clean_text.strip()) > 0.9:
                        
                        if self._looks_like_heading(bold_text_combined.strip()):
                            elements.append({
                                "type": "heading",
                                "level": self._determine_heading_level_from_text(bold_text_combined.strip()),
                                "content": bold_text_combined.strip(),
                                "format_indicator": "#",
                                "html_tag": "p",
                                "original_format": "bold_in_paragraph"
                            })
                        else:
                            elements.append({
                                "type": "paragraph",
                                "content": clean_text,
                                "html_tag": "p"
                            })
                    else:
                        elements.append({
                            "type": "paragraph",
                            "content": clean_text,
                            "html_tag": "p"
                        })
                else:
                    elements.append({
                        "type": "paragraph",
                        "content": clean_text,
                        "html_tag": "p"
                    })
            
            # Handle list items
            elif element.name == 'li':
                clean_text = element.get_text().strip()
                if clean_text:
                    elements.append({
                        "type": "list_item",
                        "content": clean_text,
                        "html_tag": "li"
                    })
        
        return elements
    
    
    def _elements_to_markdown(self, elements: List[Dict]) -> Tuple[str, str]:
        """Convert element dictionaries to markdown format"""
        format_used = "markdown"
        markdown_parts = []
        
        for element in elements:
            element_type = element.get("type", "")
            content = element.get("content", "").strip()
            
            if not content:
                continue
            
            if element_type == "heading":
                level = element.get("level", 1)
                heading_prefix = '#' * level
                markdown_parts.append(f"{heading_prefix} {content}")
            elif element_type == "paragraph":
                markdown_parts.append(content)
            elif element_type == "list_item":
                markdown_parts.append(f"- {content}")
            elif element_type == "numbered_list":
                number = element.get("number", 1)
                markdown_parts.append(f"{number}. {content}")
            elif element_type == "bullet_point":
                markdown_parts.append(f"* {content}")
            else:
                markdown_parts.append(content)
        
        return '\n\n'.join(markdown_parts), format_used