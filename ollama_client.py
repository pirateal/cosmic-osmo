import json
import requests

OLLAMA_ENDPOINT = "http://localhost:11434/api/generate"

def generate_response(prompt: str, model: str = "llama2", temperature: float = 0.0) -> str:
    """
    Generates a response from the Ollama API.
    """
    try:
        response = requests.post(
            OLLAMA_ENDPOINT,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,  # We want the full response at once
                "options": {
                    "temperature": temperature,
                }
            }
        )
        response.raise_for_status()
        
        full_response_content = ""
        for line in response.iter_lines():
            if line:
                try:
                    json_line = json.loads(line)
                    if "response" in json_line:
                        full_response_content += json_line["response"]
                except json.JSONDecodeError:
                    pass # Ignore lines that are not valid JSON
        return full_response_content
    except requests.exceptions.ConnectionError as e:
        return f"Error: Could not connect to Ollama. Please ensure Ollama is running and accessible at {OLLAMA_ENDPOINT}. Details: {e}"
    except requests.exceptions.RequestException as e:
        return f"An unexpected error occurred with the Ollama request. Details: {e}"
