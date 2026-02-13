1. scrape.py - extracts all metadata from your Ollama models
2. verify.py - verify model integrity by checking digests against a baseline

---

scrapy.py:

extracts comprehensive metadata from all ollama models, including:
- model digests (SHA256)
- layer digests (model, system, template, license layers)
- sizes and formats
- parameter counts and quantization levels
- family info

usage: 

//gen metadata for all models
python3 ollama_scrape.py > ollama-models.jsonl

//view the output
cat ollama-models.jsonl | python3 -m json.tool

//extract just model names and digests
cat ollama-models.jsonl | python3 -c "import sys, json; [print(f\"{json.loads(l)['name']}: {json.loads(l)['api_data']['digest']}\") for l in sys.stdin]"

//pretty print first object:
head -n 1 ollama-models.jsonl | python3 -m json.tool

output:
each line is a JSON object with:
- name: model name
- api_data: full API response with digest, size, details
- manifest_path: path to manifest file
- manifest: full manifest JSON
- layers: array of layer digests, sizes, and media types
- show_details: parsed output from ollama show command

---

verify.py:

verifies that models haven't been corrupted or tampered with by comparing current digests against a known baseline

usage:

//creates a JSON file with all model digests at this point in time
python3 ollama_verify.py --generate-baseline > ollama-baseline.json

//do this:
- after downloading/installing models
- after verifying models are working correctly

//verifying against baseline
python3 ollama_verify.py --verify ollama-baseline.json

//output
- ✅ checkmarks for models that match
- ❌ X's for models with mismatched digests
- ⚠️ warnings for config/template changes
- 📦 notifs for new models not in baseline

//what we are verifying
1. model digest - main model file integrity
2. layer digest - individ layer integrity (model, template, license, etc.)
3. config digest - config/template integrity
4. layer count - ensures no layers were added/removed

//use to:
- verify models after system updates
- check for corruption after disk issues
- ensure models match what you originally downloaded

//how bothunterX can use:
- generate baseline before sharing
- share baseline file (just digests, not models)
- bothunter can verify his downloaded models match your baseline
- ensures using model files which match what we want on the network

---

### Your Side (Before Sharing)

```bash
# 1. Generate baseline
python3 ollama_verify.py --generate-baseline > ollama-baseline.json

# 2. Share baseline.json with Will (via secure channel)
# 3. Share model digests (from baseline or scrape output)
```

### Will's Side (After Downloading)

```bash
# 1. Download models from your Ollama instance
ollama pull granite3.1-moe:1b

# 2. Verify against your baseline
python3 ollama_verify.py --verify ollama-baseline.json

# 3. Should see: ✅ Model 'granite3.1-moe:1b': Digest matches
```

---

## Quick Reference

### Extract All Metadata
```bash
python3 ollama_scrape.py > models-metadata.jsonl
```

### Generate Baseline
```bash
python3 ollama_verify.py --generate-baseline > baseline.json
```

### Verify Integrity
```bash
python3 ollama_verify.py --verify baseline.json
```

### Extract Just Digests (for sharing)
```bash
python3 ollama_scrape.py | python3 -c "
import sys, json
for line in sys.stdin:
    d = json.loads(line)
    print(f\"{d['name']}: {d['api_data']['digest']}\")
"
```

---

## Understanding Digests

### Model Digest
- **What**: SHA256 hash of the entire model
- **Changes when**: Model weights change, quantization changes, corruption
- **Use**: Primary integrity check

### Layer Digests
- **What**: SHA256 hash of individual layers
- **Layers include**:
  - `application/vnd.ollama.image.model` - The actual model weights
  - `application/vnd.ollama.image.template` - System prompt template
  - `application/vnd.ollama.image.license` - License file
  - `application/vnd.ollama.image.system` - System configuration
  - `application/vnd.ollama.image.params` - Model parameters

### Config Digest
- **What**: SHA256 hash of configuration/metadata
- **Changes when**: Template changes, system prompt modifications
- **Use**: Detect template/system prompt changes (may be intentional)

---

## Troubleshooting

### "Failed to connect to Ollama API"
- Make sure Ollama is running: `ollama serve`
- Check if service is accessible: `curl http://localhost:11434/api/tags`

### "Baseline file not found"
- Generate baseline first: `python3 ollama_verify.py --generate-baseline > baseline.json`
- Check file path is correct

### "Digest mismatch" but model works fine
- Model may have been updated/re-downloaded
- Generate new baseline if update was intentional
- If unexpected, investigate potential corruption

### "Model is missing"
- Model was deleted or not installed
- Re-download the model
- Or remove from baseline if no longer needed

---

## Files Created

- `ollama-models.jsonl` - Full metadata for all models (from scrape)
- `ollama-baseline.json` - Digest baseline for verification
- Both are JSON and can be shared/version controlled

---

## Security Notes

- **Baseline files are safe to share** - They only contain digests, not model data
- **Digests are one-way hashes** - Can't reconstruct models from digests
- **Verification is read-only** - Scripts don't modify models
- **Baseline can be version controlled** - Track model versions over time

---

*These scripts help ensure model integrity and make it easy to verify that models match between different installations.*