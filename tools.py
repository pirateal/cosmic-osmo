import os
import subprocess
import json
import glob as py_glob # Use py_glob to avoid conflict with tool name 'glob'
import re

# Global variable to store the project root, will be set by main.py
PROJECT_ROOT = ""

def set_project_root(path: str):
    global PROJECT_ROOT
    PROJECT_ROOT = path

def _resolve_path(relative_path: str) -> str:
    """Resolves a relative path against the project root to an absolute path."""
    if not PROJECT_ROOT:
        raise ValueError("PROJECT_ROOT is not set. Call set_project_root() first.")
    return os.path.abspath(os.path.join(PROJECT_ROOT, relative_path))

def list_directory(path: str) -> str:
    """Lists the names of files and subdirectories within a specified directory path.
    Returns a JSON string of a list of entries."""
    try:
        abs_path = _resolve_path(path)
        if not os.path.isdir(abs_path):
            return json.dumps({"error": f"Directory not found at {abs_path}"})
        entries = os.listdir(abs_path)
        return json.dumps({"entries": entries})
    except Exception as e:
        return json.dumps({"error": f"Error listing directory {path}: {e}"})

def read_file(file_path: str) -> str:
    """Reads and returns the content of a specified file.
    Returns a JSON string with the content or an error."""
    try:
        abs_path = _resolve_path(file_path)
        if not os.path.isfile(abs_path):
            return json.dumps({"error": f"File not found at {abs_path}"})
        with open(abs_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return json.dumps({"content": content})
    except Exception as e:
        return json.dumps({"error": f"Error reading file {file_path}: {e}"})

def search_file_content(pattern: str, path: str = ".", include_glob: str = "*") -> str:
    """Searches for a regular expression pattern within the content of files.
    Returns a JSON string of matching lines with file paths and line numbers."""
    try:
        abs_path = _resolve_path(path)
        results = []
        for root, _, files in os.walk(abs_path):
            for file_path in py_glob.glob(os.path.join(root, include_glob)):
                if os.path.isfile(file_path):
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            for i, line in enumerate(f):
                                if re.search(pattern, line): # Use regex for pattern matching
                                    results.append({"file": file_path, "line_number": i + 1, "line_content": line.strip()})
                    except Exception:
                        # Ignore files that can't be read (e.g., binary)
                        pass
        return json.dumps({"search_results": results})
    except Exception as e:
        return json.dumps({"error": f"Error during file content search: {e}"})

def glob(pattern: str, path: str = ".") -> str:
    """Efficiently finds files matching specific glob patterns.
    Returns a JSON string of a list of absolute paths."""
    try:
        abs_path = _resolve_path(path)
        # Use Python's glob.glob for actual globbing
        matches = [os.path.abspath(p) for p in py_glob.glob(os.path.join(abs_path, pattern), recursive=True)]
        return json.dumps({"glob_results": matches})
    except Exception as e:
        return json.dumps({"error": f"Error during glob operation: {e}"})

def replace_in_file(file_path: str, old_string: str, new_string: str, expected_replacements: int = 1) -> str:
    """Replaces text within a file.
    Returns a success message or an error."""
    try:
        abs_path = _resolve_path(file_path)
        if not os.path.isfile(abs_path):
            return json.dumps({"error": f"File not found at {abs_path}"})
        
        with open(abs_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        new_content = content.replace(old_string, new_string, expected_replacements)
        
        if new_content == content:
            return json.dumps({"message": f"No occurrences of '{old_string}' found for replacement."})
        
        with open(abs_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        
        return json.dumps({"message": f"Successfully replaced text in {file_path}."})
    except Exception as e:
        return json.dumps({"error": f"Error replacing text in {file_path}: {e}"})

def write_file(file_path: str, content: str) -> str:
    """Writes content to a specified file.
    Returns a success message or an error."""
    try:
        abs_path = _resolve_path(file_path)
        # Ensure directory exists
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return json.dumps({"message": f"Successfully wrote to file {file_path}."})
    except Exception as e:
        return json.dumps({"error": f"Error writing to file {file_path}: {e}"})

def run_shell_command(command: str) -> str:
    """Executes a given shell command.
    Returns a JSON string with command output (stdout/stderr) or an error."""
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, check=True)
        output = f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
        return json.dumps({"command_output": output})
    except subprocess.CalledProcessError as e:
        error_output = f"Command failed with exit code {e.returncode}.\nSTDOUT:\n{e.stdout}\nSTDERR:\n{e.stderr}"
        return json.dumps({"command_error": error_output})
    except FileNotFoundError:
        return json.dumps({"command_error": "Error: Command not found. Please check the command name and ensure it's in your system's PATH."})
    except Exception as e:
        return json.dumps({"command_error": f"An unexpected error occurred during command execution: {e}"})

# Note: google_web_search and read_many_files are complex and require external APIs or more sophisticated implementation.
# For this autonomous agent, we'll keep them as placeholders or omit them for now to focus on core functionality.
# If the user explicitly asks for them, we can discuss implementation details.
