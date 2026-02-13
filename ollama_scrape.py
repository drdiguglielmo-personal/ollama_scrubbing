#!/usr/bin/env python3
"""
Scrape metadata for all local Ollama models.

What it does:
  - Uses Ollama API (http://localhost:11434/api/tags) to get model metadata
  - Reads and parses manifest JSON files from:
        ~/.ollama/models/manifests/registry.ollama.ai/library
  - Reads blob digests and layer information from manifests
  - Emits one JSON object per model to stdout (JSON Lines format).

Usage:
  python3 ollama_scrape.py > ollama-models.jsonl
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.request import urlopen
from urllib.error import URLError


def get_ollama_api_models() -> List[Dict[str, Any]]:
    """
    Fetch model list from Ollama API.
    Returns list of model dicts with full metadata.
    """
    try:
        with urlopen("http://localhost:11434/api/tags", timeout=5) as resp:
            data = json.load(resp)
            return data.get("models", [])
    except URLError as e:
        print(
            json.dumps(
                {
                    "error": "Failed to connect to Ollama API",
                    "message": str(e),
                    "hint": "Make sure Ollama is running (ollama serve)",
                }
            ),
            file=sys.stderr,
        )
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(
            json.dumps(
                {
                    "error": "Failed to parse Ollama API response",
                    "message": str(e),
                }
            ),
            file=sys.stderr,
        )
        sys.exit(1)


def find_manifest_file(name: str) -> Optional[Path]:
    """
    Find the manifest JSON file for a given model name.
    For example:
      name = "llama3.2:latest"
      -> base = "llama3.2", tag = "latest"
      -> ~/.ollama/models/manifests/registry.ollama.ai/library/llama3.2/latest
    
    Returns Path if found, None otherwise.
    """
    home = Path(os.path.expanduser("~"))
    root = home / ".ollama" / "models" / "manifests" / "registry.ollama.ai" / "library"

    if ":" in name:
        base, tag = name.split(":", 1)
    else:
        base, tag = name, "latest"

    manifest_path = root / base / tag
    
    # The manifest is a file, not a directory
    if manifest_path.is_file():
        return manifest_path
    elif manifest_path.is_dir():
        # Sometimes it might be a directory with files inside
        files = list(manifest_path.iterdir())
        if files:
            return files[0]
    
    return None


def read_manifest(manifest_path: Path) -> Optional[Dict[str, Any]]:
    """
    Read and parse a manifest JSON file.
    Returns parsed JSON dict, or None if file doesn't exist or isn't valid JSON.
    """
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        return None


def parse_manifest_layers(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Extract layer information from manifest.
    Returns list of layer dicts with digest, size, mediaType.
    """
    layers = manifest.get("layers", [])
    return [
        {
            "digest": layer.get("digest", ""),
            "size": layer.get("size", 0),
            "mediaType": layer.get("mediaType", ""),
        }
        for layer in layers
    ]


def get_model_details_from_show(name: str) -> Dict[str, Any]:
    """
    Try to get additional details using `ollama show` command.
    Parses the text output to extract information.
    Returns dict with parsed fields.
    """
    import subprocess
    
    try:
        proc = subprocess.run(
            ["ollama", "show", name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
        
        if proc.returncode != 0:
            return {"error": proc.stderr.strip()}
        
        output = proc.stdout
        details = {}
        
        # Parse common fields from text output
        lines = output.splitlines()
        current_section = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Section headers
            if line == "Model":
                current_section = "model"
                continue
            elif line == "Capabilities":
                current_section = "capabilities"
                continue
            elif line == "System":
                current_section = "system"
                continue
            elif line == "License":
                current_section = "license"
                continue
            
            # Parse key-value pairs
            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip().lower().replace(" ", "_")
                value = value.strip()
                
                if current_section:
                    if current_section not in details:
                        details[current_section] = {}
                    details[current_section][key] = value
                else:
                    details[key] = value
        
        return details
        
    except Exception as e:
        return {"error": str(e)}


def main() -> None:
    # 1. Get models from Ollama API
    api_models = get_ollama_api_models()
    
    if not api_models:
        print(
            json.dumps({"error": "No models found via Ollama API"}),
            file=sys.stderr,
        )
        sys.exit(1)
    
    # 2. For each model, gather all metadata
    for api_model in api_models:
        name = api_model.get("name", "")
        if not name:
            continue
        
        # Find manifest file
        manifest_path = find_manifest_file(name)
        manifest_data = None
        layers = []
        
        if manifest_path:
            manifest_data = read_manifest(manifest_path)
            if manifest_data:
                layers = parse_manifest_layers(manifest_data)
        
        # Get additional details from `ollama show`
        show_details = get_model_details_from_show(name)
        
        # Combine all metadata
        record = {
            "name": name,
            "api_data": api_model,  # Full API response
            "manifest_path": str(manifest_path) if manifest_path else None,
            "manifest": manifest_data,
            "layers": layers,
            "show_details": show_details,
        }
        
        # Emit as JSON Lines
        print(json.dumps(record))


if __name__ == "__main__":
    main()
