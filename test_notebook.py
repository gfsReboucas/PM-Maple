#!/usr/bin/env python3
"""Test a notebook by executing its code cells."""

import json
import sys
import random

def test_notebook(filename):
    """Test a notebook by running its code cells."""
    with open(filename, 'r') as f:
        nb = json.load(f)
    
    print(f"Testing {filename} with {len(nb['cells'])} cells\n")
    
    error_count = 0
    tested_count = 0
    code_cells = [cell for cell in nb['cells'] if cell['cell_type'] == 'code']
    
    # Test a sample of code cells (first 15 or random if more than 30)
    if len(code_cells) > 30:
        test_cells = code_cells[:10] + random.sample(code_cells[10:], min(10, len(code_cells) - 10))
    else:
        test_cells = code_cells[:15]
    
    for i, cell in enumerate(test_cells):
        source = ''.join(cell['source']) if isinstance(cell['source'], list) else cell['source']
        tested_count += 1
        
        # Show source
        if len(source) > 80:
            print(f'Cell {i}: {source[:80]}...')
        else:
            print(f'Cell {i}: {source}')
        
        # Try to execute
        try:
            exec(source)
            print('  [OK]\n')
        except Exception as e:
            error_count += 1
            err_msg = str(e)
            if len(err_msg) > 100:
                err_msg = err_msg[:100]
            print(f'  [ERROR] {type(e).__name__}: {err_msg}\n')
    
    print(f"\n{'='*60}")
    print(f"Results: Tested {tested_count} cells, {error_count} errors")
    return error_count == 0

if __name__ == '__main__':
    if len(sys.argv) > 1:
        filename = sys.argv[1]
    else:
        filename = 'Chapter1.ipynb'
    
    success = test_notebook(filename)
    sys.exit(0 if success else 1)
