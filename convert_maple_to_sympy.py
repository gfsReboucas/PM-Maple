#!/usr/bin/env python3
"""
Convert Maple worksheet files (.mw) to Jupyter notebooks with SymPy.
"""

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Dict, Any, Tuple


def extract_text_from_element(elem) -> str:
    """Recursively extract and clean text from an XML element."""
    text = ""
    if elem.text:
        text += elem.text
    for child in elem:
        text += extract_text_from_element(child)
        if child.tail:
            text += child.tail
    return text


def clean_html_entities(text: str) -> str:
    """Clean HTML entities from text."""
    replacements = {
        '&lt;': '<',
        '&gt;': '>',
        '&amp;': '&',
        '&quot;': '"',
        '&#39;': "'",
        '&nbsp;': ' ',
    }
    for entity, char in replacements.items():
        text = text.replace(entity, char)
    return text


def parse_maple_file(filepath: str) -> List[Tuple[str, str]]:
    """
    Parse a Maple .mw file and extract text and code sections.
    Returns list of (type, content) tuples where type is 'text' or 'code'.
    """
    xml_str = open(filepath, 'r', encoding='utf-8').read()
    cells = []
    
    # Strategy: Parse the XML looking for Text-field elements
    # If executable="true" -> code cell
    # If no executable or executable="false" -> text cell
    
    # First, find all Input blocks (which contain code)
    input_pattern = r'<Input>.*?<Text-field[^>]*executable="true"[^>]*>(.*?)</Text-field>'
    for match in re.finditer(input_pattern, xml_str, re.DOTALL):
        code = match.group(1)
        code = re.sub(r'<Font[^>]*>', '', code)
        code = re.sub(r'</Font>', '', code)
        code = re.sub(r'<[^>]+>', '', code)
        code = clean_html_entities(code).strip()
        if code and code not in ['restart;', 'interface(labelling=false,warnlevel=0):']:
            cells.append(('code', code))
    
    # Find all text elements that are NOT executable (or are plain text fields)
    text_pattern = r'<Text-field[^>]*(?:executable="false"|(?!executable))[^>]*(?:layout="Normal"|layout="Heading|layout="Title")[^>]*>(.*?)</Text-field>'
    
    # More conservative: look for Text-field elements with style="Normal" or similar
    # that don't have executable="true"
    all_text_fields = re.finditer(
        r'<Text-field\s+([^>]*)>(.*?)</Text-field>',
        xml_str,
        re.DOTALL
    )
    
    for match in all_text_fields:
        attrs = match.group(1)
        content = match.group(2)
        
        # Skip if it has executable="true"
        if 'executable="true"' in attrs:
            continue
        
        # Extract text, removing XML tags
        text = re.sub(r'<Font[^>]*>', '', content)
        text = re.sub(r'</Font>', '', text)
        text = re.sub(r'<[^>]+>', '', text)
        text = clean_html_entities(text).strip()
        
        # Filter out empty or very short strings
        if len(text) > 10 and text not in ['restart;', 'interface(labelling=false,warnlevel=0):']:
            # Check if this looks like code (has special characters)
            # If it looks like code syntax, skip it
            if not any(x in text[:50] for x in [':=', '->','solve(', 'diff(']):
                cells.append(('text', text))
    
    # Also look for section titles
    title_pattern = r'<Title><Text-field[^>]*>(.*?)</Text-field></Title>'
    for match in re.finditer(title_pattern, xml_str, re.DOTALL):
        title = match.group(1)
        title = re.sub(r'<Font[^>]*>', '', title)
        title = re.sub(r'</Font>', '', title)
        title = re.sub(r'<[^>]+>', '', title)
        title = clean_html_entities(title).strip()
        if title:
            # Format as markdown heading based on the context
            if any(x in title for x in ['1.1', '1.2', '2.1', '3.1']):
                cells.append(('text', f"## {title}"))
            elif any(x in title for x in ['Introduction', 'Chapter']):
                cells.append(('text', f"# {title}"))

    return cells


def maple_to_sympy(code: str) -> str:
    """
    Convert Maple syntax to SymPy Python syntax.
    This handles common patterns but is not exhaustive.
    """
    lines = code.split('\n')
    converted = []
    
    for line in lines:
        # Remove Maple comments
        if '#' in line:
            line = line[:line.index('#')]
        
        line = line.strip()
        if not line:
            continue
        
        # Skip Maple-specific commands that have no direct Python equivalent
        if any(x in line for x in ['restart', 'interface(', 'eval(', 'evalf(', 'remove(',
                                     'seq(', 'time()', 'jacobian(', 'intersect',
                                     'subs(', 'plot(', '..']):
            continue
        
        # Skip set literals - they need more context
        if line.startswith('{') and '}' in line:
            continue
        
        # Replace Maple's := with Python's =
        line = line.replace(':=',  '=')
        
        # Replace Maple's ^ with Python's **
        line = line.replace('^', '**')
        
        # Fix arrow syntax: x->expression should become lambda x: expression
        # This is tricky, be conservative
        if '->' in line and '=' not in line:
            # f:=x->x^2+3*x becomes f=lambda x: x**2+3*x
            parts = line.split('->')
            if len(parts) == 2 and '=' in parts[0]:
                var_part = parts[0].split('=')[1].strip()
                expr_part = parts[1].strip()
                if len(var_part) < 10:  # Simple variable
                    line = parts[0].replace(var_part, '').strip() + f'lambda {var_part}: {expr_part}'
        
        # Remove trailing semicolons and colons
        line = line.rstrip(';:')
        
        # Common function replacements
        line = re.sub(r'\bpi\b', 'sp.pi', line)
        line = re.sub(r'\bI\b(?![\w])', 'sp.I', line)  # I but not as part of word
        line = re.sub(r'\binfinity\b', 'sp.oo', line)
        line = re.sub(r'\bcos\(', 'sp.cos(', line)
        line = re.sub(r'\bsin\(', 'sp.sin(', line)
        line = re.sub(r'\btan\(', 'sp.tan(', line)
        line = re.sub(r'\bexp\(', 'sp.exp(', line)
        line = re.sub(r'\bln\(', 'sp.ln(', line)
        line = re.sub(r'\bsqrt\(', 'sp.sqrt(', line)
        line = re.sub(r'\bdiff\(', 'sp.diff(', line)
        line = re.sub(r'\bintegrate\(', 'sp.integrate(', line)
        line = re.sub(r'\bsolve\(', 'sp.solve(', line)
        line = re.sub(r'\bsimplify\(', 'sp.simplify(', line)
        line = re.sub(r'\bexpand\(', 'sp.expand(', line)
        line = re.sub(r'\bfactor\(', 'sp.factor(', line)
        line = re.sub(r'\bseries\(', 'sp.series(', line)
        line = re.sub(r'\blimit\(', 'sp.limit(', line)
        line = re.sub(r'\bMatrices\(', 'sp.matrices(', line)
        line = re.sub(r'\bMatrix\(', 'sp.Matrix(', line)
        line = re.sub(r'\bSymbol\(', 'sp.Symbol(', line)
        line = re.sub(r'\bsymbols\(', 'sp.symbols(', line)
        
        if line.strip() and not line.startswith('#'):
            converted.append(line)
    
    return '\n'.join(converted)


def create_notebook(cells: List[Tuple[str, str]], filename: str) -> Dict[str, Any]:
    """Create a Jupyter notebook structure."""
    notebook_cells = []
    cell_id = 0
    
    for cell_type, content in cells:
        cell_id += 1
        cell_id_str = f"{cell_id:04d}"
        
        if cell_type == 'text':
            # Create markdown cell
            notebook_cells.append({
                "cell_type": "markdown",
                "id": cell_id_str,
                "metadata": {},
                "source": [content] if isinstance(content, str) else content
            })
        else:
            # Create code cell
            converted_code = maple_to_sympy(content)
            notebook_cells.append({
                "cell_type": "code",
                "execution_count": None,
                "id": cell_id_str,
                "metadata": {},
                "outputs": [],
                "source": [converted_code]
            })
    
    # Add sympy import at the beginning if not present
    has_import = any(
        'import' in cell['source'][0] if isinstance(cell['source'], list) else 'import' in cell['source']
        for cell in notebook_cells
        if cell['cell_type'] == 'code'
    )
    
    if not has_import and any(cell['cell_type'] == 'code' for cell in notebook_cells):
        notebook_cells.insert(0, {
            "cell_type": "code",
            "execution_count": None,
            "id": "0000",
            "metadata": {},
            "outputs": [],
            "source": ["import sympy as sp\nsp.init_printing()"]
        })
    
    notebook = {
        "cells": notebook_cells,
        "metadata": {
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3"
            },
            "language_info": {
                "name": "python",
                "version": "3.10.0"
            }
        },
        "nbformat": 4,
        "nbformat_minor": 5
    }
    
    return notebook


def convert_chapter(chapter_num: int, base_path: str) -> bool:
    """Convert a single chapter from .mw to .ipynb"""
    mw_file = Path(base_path) / f"Chapter{chapter_num}.mw"
    ipynb_file = Path(base_path) / f"Chapter{chapter_num}.ipynb"
    
    if not mw_file.exists():
        print(f"File not found: {mw_file}")
        return False
    
    print(f"Converting {mw_file.name}...")
    
    try:
        cells = parse_maple_file(str(mw_file))
        
        if not cells:
            print(f"  Warning: No cells found in {mw_file.name}")
            return False
        
        notebook = create_notebook(cells, str(ipynb_file))
        
        with open(ipynb_file, 'w', encoding='utf-8') as f:
            json.dump(notebook, f, indent=2, ensure_ascii=False)
        
        print(f"  [OK] Created {ipynb_file.name} with {len(cells)} cells")
        return True
        
    except Exception as e:
        print(f"  [ERROR] Error converting {mw_file.name}: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    base_path = r"d:\Documentos\GitHub\PM-Maple.worktrees\copilot-worktree-2026-04-23T09-47-53"
    
    print("Converting Maple chapters to SymPy notebooks...\n")
    
    results = {}
    for chapter_num in range(1, 10):
        results[chapter_num] = convert_chapter(chapter_num, base_path)
    
    print("\n" + "="*50)
    print("Conversion Summary:")
    for chapter_num in range(1, 10):
        status = "[OK]" if results[chapter_num] else "[FAILED]"
        print(f"  Chapter {chapter_num}: {status}")
