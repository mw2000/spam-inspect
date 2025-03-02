import os
import sys

def setup_path():
    """
    Add the appropriate directories to sys.path to allow imports from the root package.
    This enables importing modules like utils.* from any script in the charts directory.
    
    This function handles various directory structures:
    1. Running from project root (spam-inspect/)
    2. Running from nested directory (spam-inspect/spam-inspect/)
    3. Running from charts directory (spam-inspect/charts/)
    
    Returns:
        bool: True if paths were added, False if they were already in sys.path
    """
    # Get the directory of this script
    current_dir = os.path.dirname(os.path.abspath(__file__))  # .../charts/common
    
    # Get charts directory (parent of common)
    charts_dir = os.path.dirname(current_dir)  # .../charts
    
    # Get potential project root (parent of charts)
    project_root = os.path.dirname(charts_dir)  # .../spam-inspect
    
    # Check if we need to go one level higher (in case of nested structure)
    potential_nested_root = os.path.dirname(project_root)
    
    paths_added = False
    
    # Try to find utils module to determine the correct root
    if os.path.exists(os.path.join(project_root, 'utils')):
        # Standard structure: spam-inspect/charts/common/path_setup.py
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
            paths_added = True
    elif os.path.exists(os.path.join(potential_nested_root, 'utils')):
        # Nested structure: spam-inspect/spam-inspect/charts/common/path_setup.py
        if potential_nested_root not in sys.path:
            sys.path.insert(0, potential_nested_root)
            paths_added = True
    else:
        # Try adding both paths as a fallback
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
            paths_added = True
        if potential_nested_root not in sys.path:
            sys.path.insert(0, potential_nested_root)
            paths_added = True
    
    # Also add the charts directory to allow imports like common.data_loader
    if charts_dir not in sys.path:
        sys.path.insert(0, charts_dir)
        paths_added = True
    
    return paths_added

if __name__ == "__main__":
    # If run directly, print the sys.path after setup
    setup_path()
    print("Python sys.path:")
    for path in sys.path:
        print(f"  - {path}") 