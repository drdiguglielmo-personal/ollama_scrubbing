#!/usr/bin/env python3
"""
Verify Ollama model integrity by checking digests against a baseline.

This script can:
  1. Generate a baseline digest file from current models
  2. Verify current models against a saved baseline
  3. Report any mismatches or missing models

Usage:
  # Generate baseline (save current state)
  python3 ollama_verify.py --generate-baseline > ollama-baseline.json
  
  # Verify against baseline
  python3 ollama_verify.py --verify ollama-baseline.json
  
  # Or do both: generate baseline and verify (should always pass)
  python3 ollama_verify.py --generate-baseline | python3 ollama_verify.py --verify -
"""

import json
import sys
import argparse
from pathlib import Path
from typing import Dict, List, Any, Optional
from urllib.request import urlopen
from urllib.error import URLError


def get_ollama_api_models() -> List[Dict[str, Any]]:
    """Fetch model list from Ollama API."""
    try:
        with urlopen("http://localhost:11434/api/tags", timeout=5) as resp:
            data = json.load(resp)
            return data.get("models", [])
    except URLError as e:
        print(
            f"Error: Failed to connect to Ollama API: {e}",
            file=sys.stderr,
        )
        print("Make sure Ollama is running (ollama serve)", file=sys.stderr)
        sys.exit(1)


def find_manifest_file(name: str) -> Optional[Path]:
    """Find the manifest JSON file for a model."""
    home = Path.home()
    root = home / ".ollama" / "models" / "manifests" / "registry.ollama.ai" / "library"

    if ":" in name:
        base, tag = name.split(":", 1)
    else:
        base, tag = name, "latest"

    manifest_path = root / base / tag
    
    if manifest_path.is_file():
        return manifest_path
    elif manifest_path.is_dir():
        files = list(manifest_path.iterdir())
        if files:
            return files[0]
    
    return None


def read_manifest(manifest_path: Path) -> Optional[Dict[str, Any]]:
    """Read and parse a manifest JSON file."""
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def extract_digests(api_model: Dict[str, Any], manifest: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Extract all relevant digests for a model:
    - Model digest (from API)
    - Config digest (from manifest)
    - Layer digests (from manifest)
    """
    digests = {
        "model_digest": api_model.get("digest", ""),
        "model_size": api_model.get("size", 0),
    }
    
    if manifest:
        # Config digest
        config = manifest.get("config", {})
        digests["config_digest"] = config.get("digest", "")
        digests["config_size"] = config.get("size", 0)
        
        # Layer digests
        layers = manifest.get("layers", [])
        digests["layers"] = []
        for layer in layers:
            layer_info = {
                "digest": layer.get("digest", ""),
                "size": layer.get("size", 0),
                "mediaType": layer.get("mediaType", ""),
            }
            digests["layers"].append(layer_info)
    
    return digests


def generate_baseline() -> Dict[str, Any]:
    """
    Generate a baseline digest file from current models.
    Returns a dict with model names as keys and digest info as values.
    """
    api_models = get_ollama_api_models()
    baseline = {
        "generated_at": None,  # Will be set by caller if needed
        "models": {},
    }
    
    for api_model in api_models:
        name = api_model.get("name", "")
        if not name:
            continue
        
        manifest_path = find_manifest_file(name)
        manifest_data = None
        
        if manifest_path:
            manifest_data = read_manifest(manifest_path)
        
        digests = extract_digests(api_model, manifest_data)
        
        baseline["models"][name] = {
            "name": name,
            "digests": digests,
            "api_details": {
                "parameter_size": api_model.get("details", {}).get("parameter_size", ""),
                "quantization_level": api_model.get("details", {}).get("quantization_level", ""),
                "family": api_model.get("details", {}).get("family", ""),
                "format": api_model.get("details", {}).get("format", ""),
            },
        }
    
    return baseline


def verify_against_baseline(baseline_path: str) -> tuple[bool, List[str]]:
    """
    Verify current models against a baseline file.
    Returns (all_match: bool, issues: List[str])
    """
    # Load baseline
    if baseline_path == "-":
        # Read from stdin
        baseline_data = json.load(sys.stdin)
    else:
        baseline_file = Path(baseline_path)
        if not baseline_file.exists():
            print(f"Error: Baseline file not found: {baseline_path}", file=sys.stderr)
            sys.exit(1)
        
        with open(baseline_file, "r", encoding="utf-8") as f:
            baseline_data = json.load(f)
    
    baseline_models = baseline_data.get("models", {})
    current_models = get_ollama_api_models()
    
    issues = []
    all_match = True
    
    # Check each model in baseline
    for name, baseline_info in baseline_models.items():
        # Find corresponding current model
        current_model = None
        for cm in current_models:
            if cm.get("name") == name:
                current_model = cm
                break
        
        if not current_model:
            issues.append(f"❌ Model '{name}' is missing (was in baseline)")
            all_match = False
            continue
        
        # Get current digests
        manifest_path = find_manifest_file(name)
        manifest_data = None
        if manifest_path:
            manifest_data = read_manifest(manifest_path)
        
        current_digests = extract_digests(current_model, manifest_data)
        baseline_digests = baseline_info.get("digests", {})
        
        # Compare model digest
        if current_digests.get("model_digest") != baseline_digests.get("model_digest"):
            issues.append(
                f"❌ Model '{name}': Digest mismatch!\n"
                f"   Baseline: {baseline_digests.get('model_digest', 'N/A')}\n"
                f"   Current:  {current_digests.get('model_digest', 'N/A')}"
            )
            all_match = False
        else:
            issues.append(f"✅ Model '{name}': Digest matches")
        
        # Compare layer digests
        baseline_layers = baseline_digests.get("layers", [])
        current_layers = current_digests.get("layers", [])
        
        if len(baseline_layers) != len(current_layers):
            issues.append(
                f"⚠️  Model '{name}': Layer count mismatch "
                f"(baseline: {len(baseline_layers)}, current: {len(current_layers)})"
            )
        else:
            for i, (bl, cl) in enumerate(zip(baseline_layers, current_layers)):
                if bl.get("digest") != cl.get("digest"):
                    issues.append(
                        f"❌ Model '{name}': Layer {i} digest mismatch!\n"
                        f"   Type: {bl.get('mediaType', 'unknown')}\n"
                        f"   Baseline: {bl.get('digest', 'N/A')}\n"
                        f"   Current:  {cl.get('digest', 'N/A')}"
                    )
                    all_match = False
        
        # Compare config digest
        if baseline_digests.get("config_digest") and current_digests.get("config_digest"):
            if baseline_digests.get("config_digest") != current_digests.get("config_digest"):
                issues.append(
                    f"⚠️  Model '{name}': Config digest mismatch "
                    f"(may indicate template/system prompt changes)"
                )
    
    # Check for new models not in baseline
    baseline_names = set(baseline_models.keys())
    current_names = {cm.get("name") for cm in current_models}
    
    new_models = current_names - baseline_names
    if new_models:
        issues.append(f"\n📦 New models found (not in baseline): {', '.join(new_models)}")
    
    return all_match, issues


def main():
    parser = argparse.ArgumentParser(
        description="Verify Ollama model integrity against a baseline"
    )
    parser.add_argument(
        "--generate-baseline",
        action="store_true",
        help="Generate a baseline digest file from current models",
    )
    parser.add_argument(
        "--verify",
        metavar="BASELINE_FILE",
        help="Verify current models against baseline file (use '-' for stdin)",
    )
    
    args = parser.parse_args()
    
    if args.generate_baseline:
        import datetime
        baseline = generate_baseline()
        baseline["generated_at"] = datetime.datetime.now().isoformat()
        print(json.dumps(baseline, indent=2))
    
    elif args.verify:
        all_match, issues = verify_against_baseline(args.verify)
        
        print("\n" + "=" * 60)
        print("VERIFICATION RESULTS")
        print("=" * 60 + "\n")
        
        for issue in issues:
            print(issue)
        
        print("\n" + "=" * 60)
        if all_match:
            print("✅ ALL CHECKS PASSED - Models match baseline")
        else:
            print("❌ VERIFICATION FAILED - Some models don't match baseline")
        print("=" * 60 + "\n")
        
        sys.exit(0 if all_match else 1)
    
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
